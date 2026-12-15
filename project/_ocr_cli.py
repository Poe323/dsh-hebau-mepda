# -*- coding: utf-8 -*-
r"""OCR 工具链 CLI（供 dsh-ocr-suite 插件调用）

子命令：
  check  环境自检（python / pymupdf / rapidocr / 数据库 / 目录）
  status 总体进度（JSON）
  list   待 OCR 清单（JSON）
  read   读取某篇的 OCR 正文（分片）

设计原则：
  · 所有查询只读，不修改知识库
  · 输出统一 UTF-8 JSON（--json 默认开启），便于插件解析
  · 真正执行 OCR 仍由 _ocr_scans.py 负责（避免重复实现）
"""
import argparse
import json
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WS = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(WS, "pylib"))

DB = os.path.join(HERE, "kb", "kb.sqlite")
ROOT = os.environ.get("DSH_LITERATURE_ROOT") or os.path.join(HERE, "library")


def _conn():
    return sqlite3.connect(DB)


def env_check():
    out = {"ok": True, "items": []}

    def add(name, ok, detail):
        out["items"].append({"name": name, "ok": bool(ok), "detail": detail})
        if not ok:
            out["ok"] = False

    add("python", True, sys.version.split()[0])
    try:
        import fitz
        add("pymupdf", True, getattr(fitz, "__doc__", "") and
            (fitz.VersionBind if hasattr(fitz, "VersionBind") else "ok"))
    except Exception as e:
        add("pymupdf", False, f"{type(e).__name__}: {e}")
    try:
        import rapidocr_onnxruntime as r
        add("rapidocr", True, getattr(r, "__version__", "ok"))
    except Exception as e:
        add("rapidocr", False, f"{type(e).__name__}: {e}")
    add("database", os.path.isfile(DB), DB)
    add("archive_root", os.path.isdir(ROOT), ROOT)
    add("scanner", os.path.isfile(os.path.join(HERE, "_ocr_scans.py")),
        "_ocr_scans.py")
    return out


def status():
    conn = _conn()
    tot = conn.execute("SELECT COUNT(*) FROM lib").fetchone()[0]
    try:
        done = conn.execute("SELECT COUNT(*) FROM ocr_text").fetchone()[0]
        agg = conn.execute("SELECT SUM(chars),SUM(pages) FROM ocr_text").fetchone()
        chars, pages = agg[0] or 0, agg[1] or 0
    except sqlite3.OperationalError:
        done, chars, pages = 0, 0, 0
    noted = conn.execute(
        "SELECT COUNT(*) FROM lib WHERE key_points LIKE '【已OCR%'").fetchone()[0]
    auto = conn.execute(
        "SELECT COUNT(*) FROM lib WHERE key_points LIKE '【自动摘要%'").fetchone()[0]
    aband = conn.execute(
        "SELECT COUNT(*) FROM lib WHERE key_points LIKE '【已放弃%'").fetchone()[0]
    conn.close()
    return dict(database=DB, lib_total=tot, ocr_done=done, ocr_pages=pages,
                ocr_chars=chars, noted=noted, auto_summary=auto,
                abandoned=aband)


def pending(limit=0):
    """待 OCR = 有 PDF、未放弃、尚未 OCR，且（无文字层 或 文字密度 <60 字/页）

    2026-12-13 修正：原实现只扫 `key_points LIKE '【自动摘要%'` 的记录，
    把「结构化提取 / 往期笔记」等其他笔记类型的无字层扫描件全漏掉，
    显示「待 OCR 0」而实际还有两百多篇（见 _ocr_gap.py 的核对）。
    """
    sys.path.insert(0, HERE)
    from _ocr_scans import probe_notext  # noqa: E402
    conn = _conn()
    try:
        done = {r[0] for r in conn.execute(
            "SELECT rel FROM ocr_text WHERE chars>=300")}
    except sqlite3.OperationalError:
        done = set()
    rows = conn.execute(
        "SELECT id,title,rel,pages,chars FROM lib WHERE rel<>'' AND rel IS NOT NULL "
        "AND key_points NOT LIKE '【已放弃%' AND key_points NOT LIKE '【L1已标注·PDF打不开%' "
        "ORDER BY rel").fetchall()
    conn.close()
    out = []
    for rid, t, rel, pg, ch in rows:
        if not rel or rel in done:
            continue
        try:
            dens = int(ch or 0) / max(int(pg or 0), 1)
        except Exception:
            dens = 0
        # 先用库内字数做廉价预筛，避免为了几百条状态去打开六千个 PDF
        if dens >= 60 and int(ch or 0) > 300:
            continue
        if probe_notext(rel) or (int(pg or 0) > 6 and dens < 60):
            out.append(dict(id=rid, title=t or "", rel=rel,
                            pages=int(pg or 0), chars=int(ch or 0)))
        if limit and len(out) >= limit:
            break
    return out


def read_text(ident, rel=None, offset=0, max_chars=60000):
    conn = _conn()
    try:
        conn.execute("SELECT 1 FROM ocr_text LIMIT 1")
    except sqlite3.OperationalError:
        conn.close()
        return dict(ok=False, error="尚无 OCR 结果（ocr_text 表为空）")
    if rel:
        row = conn.execute(
            "SELECT rel,pages,chars,conf,text,ts FROM ocr_text WHERE rel=?",
            (rel,)).fetchone()
    else:
        row = conn.execute(
            "SELECT o.rel,o.pages,o.chars,o.conf,o.text,o.ts FROM ocr_text o "
            "JOIN lib l ON l.rel=o.rel WHERE l.id=?", (ident,)).fetchone()
    conn.close()
    if not row:
        return dict(ok=False, error="未找到该篇的 OCR 文本")
    r, pages, chars, conf, text, ts = row
    text = text or ""
    sl = text[offset:offset + max_chars]
    return dict(ok=True, rel=r, pages=pages, chars=chars, conf=conf, ts=ts,
                offset=offset, returned=len(sl),
                next_offset=(offset + len(sl) if offset + len(sl) < len(text) else None),
                text=sl)


def gpu_probe():
    """探测 GPU OCR 能力：pylib_gpu 里的 onnxruntime 是否带 DirectML"""
    import subprocess
    import glob
    WS = os.path.dirname(HERE)
    gpudir = os.path.join(WS, "pylib_gpu")
    info = dict(ok=False, gpuDir=gpudir, present=os.path.isdir(gpudir),
                ort_version="", providers=[], gpu_name="", note="")
    if not info["present"]:
        info["note"] = "未安装 pylib_gpu（GPU 版 onnxruntime 目录不存在）"
        return info
    probe = (
        "import sys,json; sys.path.insert(0,%r);"
        "import onnxruntime as o;"
        "print(json.dumps(dict(v=o.__version__,p=o.get_available_providers())))"
        % gpudir
    )
    try:
        r = subprocess.run([sys.executable, "-c", probe], capture_output=True,
                           text=True, timeout=60, encoding="utf-8", errors="replace")
        d = json.loads((r.stdout or "").strip().splitlines()[-1])
        info["ort_version"] = d.get("v", "")
        info["providers"] = d.get("p", [])
        info["ok"] = "DmlExecutionProvider" in info["providers"]
    except Exception as e:                       # noqa: BLE001
        info["note"] = f"探测失败：{type(e).__name__}: {e}"
        return info
    # 显卡型号（有 nvidia-smi 才取）
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=name,memory.total",
                            "--format=csv,noheader"], capture_output=True,
                           text=True, timeout=20, encoding="utf-8", errors="replace")
        line = (r.stdout or "").strip().splitlines()
        if line:
            info["gpu_name"] = line[0].strip()
    except Exception:
        pass
    if not info["ok"]:
        info["note"] = "onnxruntime 无 DmlExecutionProvider"
    return info


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check")
    sub.add_parser("gpu")
    sub.add_parser("status")
    p_list = sub.add_parser("list")
    p_list.add_argument("--limit", type=int, default=0)
    p_read = sub.add_parser("read")
    p_read.add_argument("--id", type=int, default=0)
    p_read.add_argument("--rel", default="")
    p_read.add_argument("--offset", type=int, default=0)
    p_read.add_argument("--max-chars", type=int, default=60000)
    a = ap.parse_args()

    if a.cmd == "check":
        r = env_check()
    elif a.cmd == "gpu":
        r = gpu_probe()
    elif a.cmd == "status":
        r = status()
        r["pending"] = len(pending())
    elif a.cmd == "list":
        r = dict(pending=pending(a.limit))
    else:
        r = read_text(a.id, a.rel or None, a.offset, a.max_chars)
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(r, ensure_ascii=False))


if __name__ == "__main__":
    main()
