# -*- coding: utf-8 -*-
r"""机器预填 read_struct 的三列：numbers（定量结果）/ method（方法条件）/ anchor（原文页码）

设计要点：
  · numbers —— 复用得分的定量句，但**记录它来自第几页**，写进 anchor
  · method  —— 只抓方法条件型的片段（pH/温度/转速/接种量/酶比/时间/菌株）
  · anchor  —— 形如 "2026年11月之前的文献\…\X.pdf#p12-18"，可直接跳回原文
  · snippet —— 保留原文首句原样，供引用核对（≤200 字）

幂等：已存在且 filled_by='machine' 的记录默认跳过，--refresh 可覆盖重算。

用法：
  python _read_struct.py --dry --limit 50
  python _read_struct.py --apply --limit 200
  python _read_struct.py --apply            # 全库（后台跑）
"""
import argparse
import os
import re
import sqlite3
import sys
import time
import unicodedata
import warnings

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "pylib"))

import fitz  # noqa: E402
from _struct_core import kw, pick_nums_best  # noqa: E402

fitz.TOOLS.mupdf_display_errors(False)
fitz.TOOLS.mupdf_display_warnings(False)

DB = os.path.join(HERE, "kb", "kb.sqlite")
ROOT = os.environ.get("DSH_LITERATURE_ROOT") or os.path.join(HERE, "library")
MAXPAGES = 18   # 默认；--pages 可覆盖

NUMUNIT = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|‰|mg/kg|mg/L|g/L|U/mL|U/g|U/mg|μg/mL|μmol|mmol|"
    r"mg|g|kg|mL|L|℃|h|min|d|倍|CFU|"
    r"mm|cm|nm|μm|um|kV|mV|V|mA|A|mM|μM|nM|mol|rpm|r/min|r·min|"
    r"kDa|Da|OD\d{3}|IU|μg|ng|pg|ppm|ppb|Gy|J|W|Pa|MPa|kPa|Hz|kHz|MHz)", re.I)
METHOD_CUE = re.compile(
    r"pH|温度|℃|转速|r/min|rpm|接种|装液|培养|酶解|水解|发酵|提取|纯化|"
    r"上柱|洗脱|流速|梯度|底物|酶与底物|E/S|料液比|料水比|灭菌|离心|"
    r"摇床|发酵罐|菌株|培养基|诱导|补料|溶氧|DO", re.I)
TERM = re.compile(r"[。；;.!?！？]$")
BAD = re.compile(r"参考文献|权利要求|申请号|公布号|授权公告|说明书|"
                 r"http|www\.|doi|通信作者|收稿|基金项目|中图分类|目录")
# 目录条目 / 参考文献行：结尾页码、[J] 类标识、"等." 引用、期刊卷期
TOC = re.compile(r"[\.…]{3,}|\s\d{1,3}\s*$|\[[JDMCRN]\]|等[.．]|"
                 r"(学报|杂志|科学|研究)\s*\d{4}|20\d{2}\s*[,，]\s*\d{1,3}\s*[（(]")
STRAIN = re.compile(r"(?:[A-Z][a-z]+\.?\s+[a-z]{3,}|[A-Z]{1,4}\d{1,5}|\b[A-Z][a-z]{2,}\s?[A-Z]?\d{1,4}\b)")


def norm(s):
    s = unicodedata.normalize("NFKC", s or "")
    s = s.replace("．", ".").replace("／", "/").replace("％", "%")
    return re.sub(r"\s+", " ", s).strip()


NOISE = re.compile(r"[*^~`@#$&\\|{}<>\[\]=+]")


def tidy(s):
    """OCR 常见间距问题归一：30 mmol/ L → 30 mmol/L，pH 6. 0 → pH 6.0"""
    s = norm(s)
    s = re.sub(r"/\s+([A-Za-z])", r"/\1", s)
    s = re.sub(r"(\d)\s*\.\s*(\d)", r"\1.\2", s)
    s = re.sub(r"(pH)\s*(\d)", r"pH \2", s, flags=re.I)
    s = re.sub(r"(\d)\s*(℃|%|mmol|μmol)", r"\1 \2", s)
    return re.sub(r"\s{2,}", " ", s).strip()


def readable(s):
    """挡掉 OCR 乱码：符号噪声过高、或有效字符占比过低的不收"""
    if not s:
        return False
    cjk = len(re.findall(r"[\u4e00-\u9fa5]", s))
    alpha = sum(1 for c in s if c.isalnum())
    noise = len(NOISE.findall(s))
    if noise >= 3 and noise * 4 > max(cjk, 1):
        return False
    if cjk == 0:
        return alpha / max(len(s), 1) >= 0.62
    return cjk / max(len(s), 1) >= 0.25


def good_sentence(s):
    s = tidy(s)
    if len(s) < 10 or len(s) > 200 or BAD.search(s):
        return ""
    if not readable(s):
        return ""
    if TOC.search(s) and not NUMUNIT.search(s):
        return ""
    if not TERM.search(s) and len(s) < 20:
        return ""
    if not NUMUNIT.search(s):
        return ""
    return s


def pick_method(text):
    """抓方法条件：按分句切，取「有线索词 + 有数字」的短句，去章节号残尾"""
    hits, seen = [], set()
    for clause in re.split(r"[。；;，,\n]", text):
        c = tidy(clause)
        if len(c) < 8 or len(c) > 70 or BAD.search(c):
            continue
        # 先剥章节编号（"3.3 " / "（2）"），再判断是否真有证据
        c = re.sub(r"^[\d.\s、（）()]{1,8}", "", c)
        c = re.sub(r"[。；;，,]$", "", c).strip()
        if len(c) < 8 or not METHOD_CUE.search(c) or not re.search(r"\d", c):
            continue
        if not readable(c) or TOC.search(c):
            continue
        k = re.sub(r"[^0-9a-z\u4e00-\u9fa5]", "", c.lower())[:16]
        if k in seen:
            continue
        seen.add(k)
        hits.append(c)
        if len(hits) >= 4:
            break
    return "；".join(hits)


def scan_pdf(rel, ocr_map, maxpages=None):
    """返回 (text_all, page_sentences)
    page_sentences: [(page_no, sentence), ...]
    """
    if rel in ocr_map:
        txt = ocr_map[rel] or ""
        # OCR 无分页信息，按 3000 字估算页
        sents = []
        for i, s in enumerate(re.split(r"[。\n]", txt)):
            p = i * 3000 // max(len(txt), 1) + 1
            sents.append((p, s))
        return txt, sents
    p = os.path.join(ROOT, (rel or "").replace("/", os.sep))
    if not os.path.isfile(p):
        return "", []
    try:
        d = fitz.open(p)
        all_text, sents = "", []
        for i in range(min(d.page_count, maxpages or MAXPAGES)):
            t = d.load_page(i).get_text("text") or ""
            all_text += t
            for s in re.split(r"[。；;]", t):
                if s.strip():
                    sents.append((i + 1, s))
        n = d.page_count
        d.close()
        return all_text, sents
    except Exception:
        return "", []


def build_fields(rel, ocr_map, maxpages=None):
    text, sents = scan_pdf(rel, ocr_map, maxpages)
    if len(text) < 300:
        return None
    # numbers：逐句打分，保留带页码
    cand = []
    for pg, s in sents:
        g = good_sentence(s)
        if g and NUMUNIT.search(g):
            cand.append((pg, g))
    if not cand:
        for s in (pick_nums_best(text, n=6) or []):
            g = good_sentence(s)
            if g:
                cand.append((0, g))
    picked, seen = [], set()
    for pg, s in cand:
        k = re.sub(r"[^0-9a-z\u4e00-\u9fa5]", "", s.lower())[:22]
        if k in seen:
            continue
        seen.add(k)
        picked.append((pg, s))
        if len(picked) >= 3:
            break
    if not picked:
        return None
    numbers = "；".join(s for _, s in picked)
    pages = [pg for pg, _ in picked if pg]
    anchor_pages = ""
    if pages:
        anchor_pages = f"#p{min(pages)}" if min(pages) == max(pages) \
                       else f"#p{min(pages)}-{max(pages)}"
    method = pick_method(text)
    snippet = picked[0][1][:200]
    return dict(numbers=numbers, method=method,
                anchor=(rel or "") + anchor_pages,
                snippet=snippet)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--pages", type=int, default=0, help="每篇最多读多少页")
    ap.add_argument("--only-missing", action="store_true", help="只补缺行")
    ap.add_argument("--ids", default="", help="限定 id，逗号分隔")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    conn = sqlite3.connect(DB, timeout=120)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS read_struct(
        lib_id INTEGER PRIMARY KEY, question TEXT, system TEXT, method TEXT,
        numbers TEXT, strength TEXT, limits TEXT, utility TEXT,
        anchor TEXT, snippet TEXT, level TEXT, filled_by TEXT, checked_at TEXT)""")
    conn.commit()

    try:
        ocr_map = {r[0]: (r[1] or "")
                   for r in conn.execute("SELECT rel,text FROM ocr_text")}
    except sqlite3.OperationalError:
        ocr_map = {}

    done = {r[0] for r in conn.execute(
        "SELECT lib_id FROM read_struct WHERE filled_by='machine' "
        "AND numbers IS NOT NULL AND numbers<>''")}
    rows = conn.execute(
        "SELECT id,title,rel FROM lib WHERE key_points NOT LIKE '【已放弃%' "
        "AND rel<>'' AND rel IS NOT NULL").fetchall()
    todo = [r for r in rows if a.refresh or r[0] not in done]
    if a.only_missing:
        todo = [r for r in todo if r[0] not in done]
    if a.ids:
        want = {int(x) for x in re.findall(r"\d+", a.ids)}
        todo = [r for r in todo if r[0] in want]
    if a.limit:
        todo = todo[:a.limit]
    print(f"待预填 {len(todo)} 条（已完成 {len(done)} 条）")

    ok = fail = 0
    t0 = time.time()
    for i, (rid, title, rel) in enumerate(todo, 1):
        f = build_fields(rel, ocr_map, a.pages or None)
        if not f:
            fail += 1
        else:
            ok += 1
            if a.apply:
                conn.execute(
                    "INSERT INTO read_struct(lib_id,method,numbers,anchor,"
                    "snippet,filled_by,checked_at) VALUES(?,?,?,?,?,?,?) "
                    "ON CONFLICT(lib_id) DO UPDATE SET method=excluded.method,"
                    "numbers=excluded.numbers,anchor=excluded.anchor,"
                    "snippet=excluded.snippet,filled_by=excluded.filled_by,"
                    "checked_at=excluded.checked_at",
                    (rid, f["method"], f["numbers"], f["anchor"],
                     f["snippet"], "machine",
                     time.strftime("%Y-%m-%d %H:%M:%S")))
                if i % 25 == 0:
                    conn.commit()
            if i <= 3 or i % 200 == 0:
                print(f"  [{i}/{len(todo)}] id={rid} {title[:32]}")
                print(f"      numbers: {f['numbers'][:90]}")
                print(f"      method : {f['method'][:90]}")
                print(f"      anchor : {f['anchor'][-40:]}")
        if i % 200 == 0:
            conn.commit()
            print(f"  ... {i}/{len(todo)}  {(time.time()-t0)/60:.1f} 分  "
                  f"成 {ok} 败 {fail}")
    conn.commit()

    n = conn.execute("SELECT COUNT(*) FROM read_struct").fetchone()[0]
    filled = conn.execute("SELECT COUNT(*) FROM read_struct "
                          "WHERE numbers<>'' AND method<>''").fetchone()[0]
    conn.close()
    print(f"\n{'【试跑】' if not a.apply else '✅'} 成 {ok}，败 {fail}，"
          f"{(time.time()-t0)/60:.1f} 分钟")
    print(f"read_struct 行数 {n}，其中 numbers+method 双全 {filled} 条")


if __name__ == "__main__":
    main()
