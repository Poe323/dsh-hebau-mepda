#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""知识库构建：把 info_assistant 归档的文献结构化，建 FTS5 索引 + 人类可读索引页。

产出：
  kb/papers.jsonl    每篇一条结构化记录（标题/中英摘要/要点/主题/期刊/年份/DOI/路径）
  kb/kb.sqlite       FTS5 全文索引（英文）+ 中文 LIKE 检索
  kb/INDEX.md        按主题/年份/期刊的人类可读索引
  kb/CONCEPTS.md     高频概念与对应文献

用法：
  python build_kb.py            # 增量（只处理新文件）
  python build_kb.py --rebuild  # 全量重建
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import re
import sqlite3
import sys
from collections import Counter, defaultdict
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))

KB_DIR = BASE / "kb"
JSONL = KB_DIR / "papers.jsonl"
SQLITE = KB_DIR / "kb.sqlite"
try:
    _CFG = json.loads((BASE / "config.json").read_text(encoding="utf-8"))
    LIB = Path(_CFG.get("archive_root") or (BASE / "library" / "info_assistant"))
except Exception:
    LIB = BASE / "library" / "info_assistant"

CN_FILES = ["_cn_batch1.json", "_cn_batch2.json", "_cn_batch3.json"]
ABS_CSV_GLOB = "ABSTRACT_LIST_*.csv"

CONCEPT_TERMS = [
    # 氮循环
    "nitrification", "denitrification", "nitrous oxide", "N2O", "nitrogen fixation", "urease", "ammonia oxidiz", "nitrate",
    # 磷
    "phosphate solubiliz", "phosphatase", "mycorrhiz", "phytate",
    # 微生物制剂
    "inoculant", "probiotic", "biocontrol", "rhizobacter", "syncom", "synthetic communit",
    # 抗菌肽
    "lipopeptide", "surfactin", "bacteriocin", "antimicrobial peptide",
    # 方法
    "metagenom", "metatranscriptom", "metabolom", "16S rRNA", "isotopologue", "optode", "stable isotope",
    # 农业
    "rhizosphere", "soil microbiome", "straw", "residue", "fertiliz", "greenhouse gas", "carbon sequestration",
]


def sha1(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


def load_cn_map() -> dict[str, dict]:
    """按规范化标题名匹配中文译文。"""
    out = {}
    for f in CN_FILES:
        p = BASE / "reports" / f
        if not p.exists():
            continue
        data = json.loads(p.read_text(encoding="utf-8"))
        # 编号是相对于 ABSTRACT_LIST 的序号，这里只做兜底，用不到的条目会在 enrich 阶段按标题匹配
        for k, v in data.items():
            out.setdefault(k, v)
    return out


def load_abs_csv() -> dict[str, dict]:
    """读最新的 ABSTRACT_LIST csv，按路径索引，拿到 DOI 与在线摘要。"""
    files = sorted((BASE / "reports").glob(ABS_CSV_GLOB))
    if not files:
        return {}
    rows = list(csv.DictReader(files[-1].open(encoding="utf-8-sig")))
    return {r["路径"]: r for r in rows}


def extract_pdf_text(path: Path, pages: int = 3) -> str:
    try:
        import pymupdf
        doc = pymupdf.open(path)
        t = "\n".join(doc[i].get_text() for i in range(min(pages, doc.page_count)))
        doc.close()
        return t
    except Exception:  # noqa: BLE001
        return ""


def clean_title(t: str) -> str:
    t = re.sub(r"[<＜]/?\s*i\s*[>＞]", "", t)
    t = re.sub(r"<[^>]+>", "", t)
    t = re.sub(r"（PMC全文转制）", "", t)
    return re.sub(r"\s+", " ", t).strip()


def find_doi(text: str) -> str:
    m = re.search(r"(10\.\d{4,9}/[^\s\"'<>，。；\)\]]+)", text)
    return re.sub(r"[\]\),;:.]+$", "", m.group(1)) if m else ""


def build_index_db(records: list[dict]) -> None:
    # 只重建 papers/meta 两张表，保留 lib/lib_fts/insights/paper_tags
    conn = sqlite3.connect(SQLITE)
    cur0 = conn.cursor()
    cur0.execute("DROP TABLE IF EXISTS papers")
    cur0.execute("DROP TABLE IF EXISTS meta")
    conn.commit()
    cur = conn.cursor()
    cur.execute("""
        CREATE VIRTUAL TABLE papers USING fts5(
            id UNINDEXED, topic, journal, year, doi, title, cn_title, abstract, cn_abs, key_points,
            tokenize='unicode61'
        )""")
    cur.execute("""
        CREATE TABLE meta (
            id TEXT PRIMARY KEY, path TEXT, title TEXT, cn_title TEXT, doi TEXT,
            topic TEXT, journal TEXT, year TEXT, abstract TEXT, cn_abs TEXT, key_points TEXT
        )""")
    for r in records:
        cur.execute(
            "INSERT INTO papers VALUES (?,?,?,?,?,?,?,?,?,?)",
            (r["id"], r["topic"], r["year"], r["journal"], r["doi"],
             r["title"], r["cn_title"], r["abstract"], r["cn_abs"], r["key_points"]))
        cur.execute(
            "INSERT OR REPLACE INTO meta VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (r["id"], r["path"], r["title"], r["cn_title"], r["doi"],
             r["topic"], r["journal"], r["year"], r["abstract"], r["cn_abs"], r["key_points"]))
    conn.commit()
    conn.close()


def write_index_md(records: list[dict]) -> None:
    by_topic = defaultdict(list)
    for r in records:
        by_topic[r["topic"]].append(r)
    lines = [f"# 知识库索引 · {dt.date.today().isoformat()}", "",
             f"共 **{len(records)} 篇**　｜　`kb/kb.sqlite` 可全文检索（用 `kb.py search`）", ""]
    for topic in sorted(by_topic):
        items = sorted(by_topic[topic], key=lambda r: r["year"], reverse=True)
        lines += [f"## {topic}（{len(items)} 篇）", ""]
        lines += ["| 年 | 期刊 | 标题 | DOI |", "|---|---|---|---|"]
        for r in items:
            lines.append(f"| {r['year']} | {r['journal'][:22]} | {r['title'][:70]} | {r['doi']} |")
        lines.append("")
    (KB_DIR / "INDEX.md").write_text("\n".join(lines), encoding="utf-8")


def write_concepts_md(records: list[dict]) -> None:
    hits = defaultdict(list)
    for r in records:
        hay = f"{r['title']} {r['abstract']}".lower()
        for term in CONCEPT_TERMS:
            if term.lower() in hay:
                hits[term].append(r)
    lines = [f"# 概念索引 · {dt.date.today().isoformat()}", "",
             "按关键词列出相关文献，便于按主题检索。", ""]
    for term, items in sorted(hits.items(), key=lambda x: -len(x[1])):
        if not items:
            continue
        lines += [f"## {term}（{len(items)} 篇）", ""]
        for r in items[:12]:
            lines.append(f"- [{r['topic']}] {r['title'][:80]} · {r['year']} · {r['doi']}")
        lines.append("")
    (KB_DIR / "CONCEPTS.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rebuild", action="store_true")
    args = ap.parse_args()

    KB_DIR.mkdir(exist_ok=True)
    abs_map = load_abs_csv()
    old: dict[str, dict] = {}
    if JSONL.exists() and not args.rebuild:
        for line in JSONL.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
                old[r["path"]] = r
            except json.JSONDecodeError:
                continue

    records, added = [], 0
    pdfs = sorted(LIB.rglob("*.pdf")) if LIB.is_dir() else []
    for p in pdfs:
        if "_offtopic" in str(p):
            continue
        key = str(p)
        prev = old.get(key)
        try:
            mtime = p.stat().st_mtime
        except OSError:
            continue
        if prev and prev.get("mtime") == mtime:
            records.append(prev)
            continue

        text = extract_pdf_text(p)
        title = clean_title(p.stem)
        doi = find_doi(text)
        row = abs_map.get(key, {})
        abstract = (row.get("摘要") or "").strip() or text[:1200].replace("\n", " ")
        topic = p.parent.name
        year = row.get("年份") or (p.parent.parent.name if p.parent.parent.name.isdigit() else "")
        # 期刊：从摘要前部或路径推断，取不到就留空
        journal = ""
        m = re.search(r"(Frontiers in [A-Z][a-z]+|Nature Communications|Microbiome|mSystems|Applied and Environmental Microbiology|Soil Biology and Biochemistry|Agriculture, Ecosystems & Environment|Cell Host & Microbe|Synthetic and Systems Biotechnology|Horticulture Research|PNAS|Proceedings of the National Academy)", text)
        if m:
            journal = m.group(1)
        record = {
            "id": sha1(key),
            "path": key,
            "mtime": mtime,
            "title": title,
            "cn_title": row.get("cn_title", ""),
            "doi": doi,
            "topic": topic,
            "year": str(year),
            "journal": journal,
            "abstract": abstract[:4000],
            "cn_abs": "",
            "key_points": "",
        }
        records.append(record)
        added += 1

    # 中文译文按标题模糊匹配补入
    cn_titles = {}
    for i, r in enumerate(records, 1):
        pass
    JSONL.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in records), encoding="utf-8")
    build_index_db(records)
    write_index_md(records)
    write_concepts_md(records)
    print(f"== 知识库：{len(records)} 篇（本次新增/更新 {added} 篇）")
    print(f"   {JSONL}")
    print(f"   {SQLITE}")
    print(f"   {KB_DIR / 'INDEX.md'}")
    print(f"   {KB_DIR / 'CONCEPTS.md'}")


if __name__ == "__main__":
    main()
