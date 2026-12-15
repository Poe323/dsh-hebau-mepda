# -*- coding: utf-8 -*-
r"""对「无正文」的扫描件做 OCR（只看知识库里探测为无文字层的记录）

为什么新写：
  _ocr_batch.py / _backfill_ocr_notes.py 都硬编码 D:\...\CAJ2PDF 目录，
  而本次要处理的扫描件分散在「分析检测方法 / 发酵饲料与动物营养 / CAJ2PDF / …」。

产物（两处，互为校验）：
  ① kb.sqlite 新表 ocr_text(rel TEXT PRIMARY KEY, pages, chars, conf, text, ts)
② 旁挂文本 <文献根>\_OCR文本\<rel 路径>.txt（首行 #meta:）

完成后把 lib.key_points 从【自动摘要】升级为【已OCR·待精读】，
看板据此把已 OCR 的条目自动移除。

用法：
  python _ocr_scans.py --dry            # 只列清单
  python _ocr_scans.py --limit 3        # 先跑 3 个验证
  python _ocr_scans.py                  # 全量（断点续跑）
"""
import argparse
import json
import os
import re
import sqlite3
import sys
import time
import warnings
from concurrent.futures import ProcessPoolExecutor, as_completed
from collections import Counter

warnings.filterwarnings("ignore")
WS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "kb", "kb.sqlite")
ROOT = os.environ.get("DSH_LITERATURE_ROOT") or os.path.join(HERE, "library")
TXT_ROOT = os.path.join(ROOT, "_OCR文本")
LOG = os.path.join(HERE, "_ocr_scans.log")
PROG = os.path.join(HERE, "_ocr_scans_state.json")
DPI = int(os.environ.get("OCR_DPI", "300"))

# ── GPU 开关（2026-12-13）：OCR_PROVIDER=dml 时优先 DirectML，失败自动回落 CPU
PROVIDER = os.environ.get("OCR_PROVIDER", "cpu").strip().lower()
if PROVIDER in ("dml", "gpu"):
    sys.path.insert(0, os.path.join(WS, "pylib_gpu"))
    try:
        import onnxruntime as _ort
        _usable = _ort.get_available_providers()
        if "DmlExecutionProvider" not in _usable:
            print(f"  [GPU] onnxruntime 无 DmlExecutionProvider（{_usable}），回落 CPU",
                  file=sys.stderr)
            PROVIDER = "cpu"
        else:
            _orig_session = _ort.InferenceSession

            def _dml_session(*a, **kw):
                kw["providers"] = ["DmlExecutionProvider", "CPUExecutionProvider"]
                return _orig_session(*a, **kw)

            _ort.InferenceSession = _dml_session   # rapidocr 导入时拿到的就是这个
            print(f"  [GPU] 已启用 DirectML（{_ort.__version__}）", file=sys.stderr)
    except Exception as _e:                       # noqa: BLE001
        print(f"  [GPU] 初始化失败（{type(_e).__name__}: {_e}），回落 CPU",
              file=sys.stderr)
        PROVIDER = "cpu"
sys.path.insert(0, os.path.join(WS, "pylib"))

STOP = set("的 了 在 与 和 及 对 中 为 是 以 等 有 其 这 从 到 由 而 上 下 也 不 之 或 并 "
           "通过 进行 研究 结果 方法 表明 显著 提高 增加 降低 影响 分析 试验 处理 组 "
           "中图分类号 文献标志码 文章编号 收稿日期 基金项目 作者简介 摘要 关键词".split())

_OCR = None


def _init():
    global _OCR
    import fitz
    from rapidocr_onnxruntime import RapidOCR
    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    _OCR = RapidOCR()


def ocr_one(rel):
    """OCR 单个 PDF；返回 (rel, pages, chars, conf, text)"""
    import fitz
    p = os.path.join(ROOT, rel.replace("/", os.sep))
    if not os.path.isfile(p):
        return rel, 0, 0, 0.0, ""
    try:
        d = fitz.open(p)
        n = d.page_count
        parts, confs = [], []
        for i in range(n):
            pg = d.load_page(i)
            pix = pg.get_pixmap(dpi=DPI)
            img = pix.tobytes("png")
            res, _ = _OCR(img)
            if not res:
                continue
            txt = "".join(r[1] for r in res)
            parts.append(txt)
            confs += [float(r[2]) for r in res if len(r) > 2]
        d.close()
    except Exception as e:
        return rel, 0, 0, 0.0, f"__ERR__{type(e).__name__}:{e}"
    text = "\n".join(parts)
    conf = sum(confs) / len(confs) if confs else 0.0
    return rel, n, len(text), round(conf, 3), text


def top_words(t, n=10):
    c = Counter(w for w in re.findall(r"[\u4e00-\u9fa5]{2,6}", t[:20000])
                if w not in STOP)
    return [w for w, _ in c.most_common(n)]


def probe_notext(rel):
    """本地判定：没有文字层 → 需要 OCR"""
    import fitz
    p = os.path.join(ROOT, rel.replace("/", os.sep))
    if not os.path.isfile(p):
        return False
    try:
        d = fitz.open(p)
        n = d.page_count or 0
        if n == 0:
            d.close()
            return False

        def tx(i):
            return len((d.load_page(i).get_text("text") or "").strip())

        head = sum(tx(i) for i in range(min(n, 6)))
        samples = [tx(i) for i in {n // 2, max(0, n - 2), max(0, n - 5)} if i < n]
        d.close()
    except Exception:
        return False
    body_ok = sum(1 for s in samples if s >= 100) >= max(1, len(samples) // 2)
    return not (head >= 300 and (n <= 6 or body_ok))


def targets():
    conn = sqlite3.connect(DB)
    rows = conn.execute(
        "SELECT id,title,rel,pages,chars FROM lib WHERE key_points LIKE '【自动摘要%' "
        "ORDER BY rel").fetchall()
    done = set()
    try:
        done = {r[0] for r in conn.execute(
            "SELECT rel FROM ocr_text WHERE chars>=300")}
    except sqlite3.OperationalError:
        pass
    conn.close()
    out = []
    for rid, title, rel, pages, chars in rows:
        if not rel or rel in done:
            continue
        # 需要 OCR 的两种情形：无文字层，或只有封面/目录有字的半扫描（<60字/页）
        try:
            dens = int(chars or 0) / max(int(pages or 0), 1)
        except Exception:
            dens = 0
        thin = int(pages or 0) > 6 and dens < 60
        if probe_notext(rel) or thin:
            out.append((rid, title, rel, pages))
    return out, len(done)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=0)
    ap.add_argument("--rels-file", default="",
                    help="强制 OCR 指定清单（JSON；元素为 rel 字符串或 {rel:...}），"
                         "给定则跳过「无文字层」判定")
    a = ap.parse_args()

    if a.rels_file:
        # 2026-12-14：中文 PDF 常见「有文字层但汉字全丢」的字体编码损坏，
        # 这类文件永远满足不了 probe_notext，只能按名单强制 OCR。
        with open(a.rels_file, encoding="utf-8") as fh:
            raw = json.load(fh)
        conn = sqlite3.connect(DB)
        tg = []
        for x in raw:
            rel = x.get("rel") if isinstance(x, dict) else x
            if not rel:
                continue
            r = conn.execute("SELECT id,title,pages FROM lib WHERE rel=?",
                             (rel,)).fetchone()
            tg.append((r[0] if r else 0,
                       r[1] if r else os.path.basename(rel),
                       rel,
                       r[2] if r else 0))
        conn.close()
        ndone = 0
        print(f"强制 OCR 名单：{len(tg)} 条（跳过文字层判定）")
    else:
        tg, ndone = targets()
        print(f"待 OCR：{len(tg)} 条（已完成 {ndone} 条）")
    if a.limit:
        tg = tg[:a.limit]
    for rid, t, rel, pg in tg[:8]:
        print(f"  id={rid:<5} {pg or '?':>3}页  {(t or '')[:50]}")
    if len(tg) > 8:
        print(f"  …共 {len(tg)} 条")
    if a.dry or not tg:
        return

    workers = a.workers or min(8, (os.cpu_count() or 4))
    print(f"\n开始 OCR：{len(tg)} 个文件，{workers} 进程，{DPI} dpi\n")

    conn = sqlite3.connect(DB, timeout=60)
    conn.execute("""CREATE TABLE IF NOT EXISTS ocr_text(
        rel TEXT PRIMARY KEY, pages INT, chars INT, conf REAL,
        text TEXT, ts TEXT)""")
    conn.commit()

    t0 = time.time()
    ok = fail = 0
    with ProcessPoolExecutor(max_workers=workers, initializer=_init) as ex:
        futs = {ex.submit(ocr_one, rel): (rid, title, rel, pg)
                for rid, title, rel, pg in tg}
        for k, fu in enumerate(as_completed(futs), 1):
            rid, title, rel, pg = futs[fu]
            try:
                rel2, n, chars, conf, text = fu.result()
            except Exception as e:
                fail += 1
                print(f"[{k}/{len(tg)}] ✗ {os.path.basename(rel)} {type(e).__name__}: {e}")
                continue
            if text.startswith("__ERR__") or chars < 50:
                fail += 1
                print(f"[{k}/{len(tg)}] ✗ {os.path.basename(rel)[:52]} 字数 {chars}")
                continue
            # ① 写库
            conn.execute(
                "INSERT OR REPLACE INTO ocr_text(rel,pages,chars,conf,text,ts) "
                "VALUES(?,?,?,?,?,?)",
                (rel, n, chars, conf, text,
                 time.strftime("%Y-%m-%d %H:%M:%S")))
            # ② 写旁挂 txt
            tp = os.path.join(TXT_ROOT, rel.replace("/", os.sep))
            os.makedirs(os.path.dirname(tp), exist_ok=True)
            with open(os.path.splitext(tp)[0] + ".txt", "w", encoding="utf-8") as fh:
                fh.write(f"#meta: 页码={n} 置信={conf} 字数={chars} "
                         f"耗时=— 来源=OCR({DPI}dpi)\n")
                fh.write(text)
            # ③ 升级笔记
            excerpt = re.sub(r"\s+", " ", text).strip()[:400]
            note = (f"【已OCR·待精读】{n} 页，识别 {chars} 字，置信 {conf}；"
                    f"开头：{excerpt} ｜ 高频词：{'、'.join(top_words(text))}")
            conn.execute("UPDATE lib SET key_points=?, pages=? WHERE id=?",
                         (note, n or pg, rid))
            conn.commit()
            ok += 1
            print(f"[{k}/{len(tg)}] ✓ {os.path.basename(rel)[:50]} "
                  f"{n}页 {chars}字 conf={conf}")

    conn.close()
    el = time.time() - t0
    print(f"\n完成：成功 {ok}，失败 {fail}，用时 {el/60:.1f} 分钟")
    json.dump(dict(ok=ok, fail=fail, sec=round(el)),
              open(PROG, "w", encoding="utf-8"), ensure_ascii=False)


if __name__ == "__main__":
    main()
