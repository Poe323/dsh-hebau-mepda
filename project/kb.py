#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""统一知识库检索：精读库（53 篇，含中英摘要与要点）+ 大库（4363 篇，标题/主题）。

用法：
  python kb.py stats                                 # 两库统计
  python kb.py search "denitrification N2O"          # 两库一起搜
  python kb.py search "硝化" --scope lib             # 只搜大库
  python kb.py search "rhizosphere" --scope kb       # 只搜精读库
  python kb.py show <id>                             # 看精读库某篇详情
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
SQLITE = BASE / "kb" / "kb.sqlite"


def connect() -> sqlite3.Connection:
    if not SQLITE.exists():
        print("知识库不存在，先运行 build_kb.py")
        sys.exit(1)
    return sqlite3.connect(SQLITE)


def search(query: str, scope: str, topic: str, limit: int, tag: str = "") -> None:
    terms = [t for t in query.replace(",", " ").split() if t]
    conn = connect()
    cur = conn.cursor()
    results = []  # (source, topic, title, meta, snippet)

    # ① 精读库：FTS
    if scope in ("all", "kb") and terms:
        try:
            cur.execute(
                """SELECT id, topic, journal, year, doi, title,
                          snippet(papers, 7, '[', ']', '…', 16)
                   FROM papers WHERE papers MATCH ? LIMIT ?""",
                (" OR ".join(terms), limit * 2))
            for rid, tpc, jr, yr, doi, title, snip in cur.fetchall():
                results.append(("精读库", tpc, title, f"{yr} · {jr} · {doi}", snip))
        except sqlite3.OperationalError:
            pass
        # 精读库：中文 LIKE
        if len(results) < limit:
            where, params = [], []
            for w in (terms or [query])[:6]:
                where.append("(cn_title LIKE ? OR cn_abs LIKE ? OR key_points LIKE ?)")
                params += [f"%{w}%"] * 3
            cur.execute(
                "SELECT id, topic, journal, year, doi, title, substr(coalesce(nullif(cn_abs,''),abstract),1,140) "
                "FROM meta WHERE (" + " OR ".join(where) + ") LIMIT ?",
                (*params, limit * 2))
            seen = {r[2] for r in results}
            for rid, tpc, jr, yr, doi, title, snip in cur.fetchall():
                if title not in seen:
                    results.append(("精读库·中文", tpc, title, f"{yr} · {jr} · {doi}", snip))

    # ② 大库：FTS（标题/主题）
    if scope in ("all", "lib") and terms:
        try:
            cur.execute(
                """SELECT l.id, l.title, l.year, l.collection, l.topic1, l.topic2, l.rel
                   FROM lib_fts f JOIN lib l ON l.id = f.rowid
                   WHERE lib_fts MATCH ? LIMIT ?""",
                (" OR ".join(terms), limit * 2))
            for _i, title, yr, coll, t1, t2, rel in cur.fetchall():
                topic_label = " / ".join(x for x in (coll, t1, t2) if x)
                results.append(("大库", topic_label[:26], title or Path(rel).stem,
                                f"{yr} · {Path(rel).name[:40]}", ""))
        except sqlite3.OperationalError:
            pass
        # 大库：中文 LIKE（路径里常有中文）
        if len(results) < limit:
            where, params = [], []
            for w in (terms or [query])[:6]:
                where.append("(rel LIKE ? OR title LIKE ? OR topic1 LIKE ? OR topic2 LIKE ?)")
                params += [f"%{w}%"] * 4
            cur.execute("SELECT rel, title, year, collection, topic1, topic2 FROM lib WHERE (" +
                        " OR ".join(where) + ") LIMIT ?", (*params, limit))
            for rel, title, yr, coll, t1, t2 in cur.fetchall():
                results.append(("大库·中文", " / ".join(x for x in (coll, t1, t2) if x)[:26],
                                title or Path(rel).stem, f"{yr} · {Path(rel).name[:40]}", ""))

    if topic:
        results = [r for r in results if topic in (r[1] or "")]
    if tag:
        # 标签优先：先取该标签下的文献，再用查询词做二次过滤
        conn2 = connect()
        cur2 = conn2.cursor()
        tagged = []
        for pid, ttl, yr, rel, topic, ab in cur2.execute(
                """SELECT t.paper_id, coalesce(l.title,''), coalesce(l.year,''), coalesce(l.rel,''),
                          coalesce(l.topic,''), coalesce(l.abstract,'')
                   FROM paper_tags t JOIN lib l ON l.id = t.paper_id
                   WHERE t.source='lib' AND t.tag=? LIMIT 200""", (tag,)):
            tagged.append(("大库·标签", topic, ttl or Path(rel).stem, f"{yr} · {Path(rel).name[:40]}", ab[:120]))
        for pid, ttl, tpc, jr, yr in cur2.execute(
                """SELECT t.paper_id, coalesce(m.title,''), coalesce(m.topic,''),
                          coalesce(m.journal,''), coalesce(m.year,'')
                   FROM paper_tags t JOIN meta m ON m.id = t.paper_id
                   WHERE t.source='kb' AND t.tag=? LIMIT 100""", (tag,)):
            tagged.append(("精读库·标签", tpc, ttl, f"{yr} · {jr}", ""))
        conn2.close()
        words = terms or [query]
        def hit(row):
            hay = f"{row[2]} {row[4]}".lower()
            return any(w.lower() in hay for w in words) if query else True
        results = [r for r in tagged if hit(r)] or tagged

    # 去重（按标题）
    seen, uniq = set(), []
    for r in results:
        key = re.sub(r"[^a-z0-9]+", "", (r[2] or "").lower())[:60]
        if key and key in seen:
            continue
        seen.add(key)
        uniq.append(r)
    uniq = uniq[:limit]

    n_kb = sum(1 for r in uniq if r[0].startswith("精读库"))
    n_lib = sum(1 for r in uniq if r[0].startswith("大库"))
    print(f"查询 “{query}”{' · 主题 ' + topic if topic else ''} → {len(uniq)} 条"
          f"（精读库 {n_kb} / 大库 {n_lib}）\n")
    for i, (src, tpc, title, meta, snip) in enumerate(uniq, 1):
        print(f"{i}. [{src}] [{tpc}] {title[:88]}")
        print(f"   {meta}")
        if snip:
            print(f"   …{re.sub(chr(10), ' ', snip)[:150]}…")
        print()
    conn.close()


def show(rid: str) -> None:
    conn = connect()
    cur = conn.cursor()
    cur.execute("SELECT path,title,cn_title,doi,topic,journal,year,abstract,cn_abs,key_points FROM meta WHERE id=?", (rid,))
    r = cur.fetchone()
    conn.close()
    if not r:
        print("未找到")
        return
    keys = ["路径", "标题", "中文标题", "DOI", "主题", "期刊", "年份", "摘要", "中文摘要", "要点"]
    for k, v in zip(keys, r):
        if v:
            print(f"{k}: {v}")
            print()


def insights(topic: str = "") -> None:
    conn = connect()
    cur = conn.cursor()
    sql = "SELECT scope,topic,kind,priority,statement,evidence FROM insights"
    params: tuple = ()
    if topic:
        sql += " WHERE topic LIKE ?"
        params = (f"%{topic}%",)
    sql += " ORDER BY priority, topic"
    rows = cur.execute(sql, params).fetchall()
    conn.close()
    print(f"库内认识 {len(rows)} 条\n")
    for scope, tpc, kind, pri, stmt, ev in rows:
        print(f"[{scope}] {tpc} · {kind}（优先级 {pri}）")
        print(f"  {stmt}")
        print(f"  ↳ 证据：{ev}\n")


def tags() -> None:
    conn = connect()
    cur = conn.cursor()
    print("能力标签分布：\n")
    for src, label in (("lib", "大库"), ("kb", "精读库")):
        print(f"[{label}]")
        for tag, n in cur.execute(
                "SELECT tag, COUNT(*) FROM paper_tags WHERE source=? GROUP BY tag ORDER BY COUNT(*) DESC", (src,)):
            print(f"  {tag}: {n}")
        print()
    conn.close()


def stats() -> None:
    conn = connect()
    cur = conn.cursor()
    n_kb = cur.execute("SELECT COUNT(*) FROM meta").fetchone()[0]
    n_lib = cur.execute("SELECT COUNT(*) FROM lib").fetchone()[0]
    print(f"精读库: {n_kb} 篇（含中英摘要、精读要点）")
    print(f"大库  : {n_lib} 篇（标题/主题/路径）")
    print(f"合计  : {n_kb + n_lib} 篇\n")
    print("精读库按主题:")
    for t, n in cur.execute("SELECT topic, COUNT(*) FROM meta GROUP BY topic ORDER BY COUNT(*) DESC"):
        print(f"  {t}: {n}")
    print("\n大库按年代:")
    for y, n in cur.execute("SELECT year, COUNT(*) FROM lib GROUP BY year ORDER BY year DESC LIMIT 8"):
        print(f"  {y}: {n}")
    conn.close()


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("search")
    s.add_argument("query", nargs="?", default="")
    s.add_argument("--scope", choices=["all", "kb", "lib"], default="all")
    s.add_argument("--topic", default="")
    s.add_argument("--tag", default="", help="按能力标签过滤：机制类/田间类/组学类/菌株类/综述类/化学合成类/生态类/工程类")
    s.add_argument("--limit", type=int, default=8)
    sh = sub.add_parser("show")
    sh.add_argument("id")
    sub.add_parser("stats")
    ins = sub.add_parser("insights")
    ins.add_argument("--topic", default="")
    sub.add_parser("tags")
    args = ap.parse_args()

    if args.cmd == "search":
        search(args.query, args.scope, args.topic, args.limit, args.tag)
    elif args.cmd == "show":
        show(args.id)
    elif args.cmd == "insights":
        insights(args.topic)
    elif args.cmd == "tags":
        tags()
    else:
        stats()


if __name__ == "__main__":
    main()
