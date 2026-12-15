# -*- coding: utf-8 -*-
r"""read_struct 查询器（单位感知，防误配）

解决演示里发现的坑：
  查 "U/g" 命中 "cfu/g" —— 菌落数被当成酶活
  查 "g/L" 命中 "mg/L" —— 单位包含关系

做法：
  · 关键词转成正则，加边界与负向前瞻
  · 内置单位冲突表（U/g ↔ cfu/g、g/L ↔ mg/L 等）
  · 支持 --field/--kw/--ids/--limit 组合，也支持 --sql 直查

用法：
  python _struct_query.py --field numbers --kw "U/g" --limit 5
  python _struct_query.py --field method --kw "接种量" --limit 5
  python _struct_query.py --ids 5036,5126 --full
  python _struct_query.py --sql "SELECT lib_id,numbers FROM read_struct LIMIT 3"
"""
import argparse
import json
import os
import re
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "kb", "kb.sqlite")

# 单位冲突：查左值时若右侧单位出现，则该命中无效
CONFLICT = {
    "U/g": ["cfu/g", "CFU/g", "亿/g", "个/g", "10^", "×10"],
    "U/mL": ["cfu/mL", "CFU/mL", "个/mL", "×10", "10^"],
    "U/mg": ["cfu/mg"],
    "g/L": ["mg/L", "μg/L", "mg/ml"],
    "mg/kg": ["g/kg", "μg/kg"],
    "℃": [],
    "h": ["min", "d"],
}
FIELD_LABEL = {"question": "研究问题", "system": "体系", "method": "方法/条件",
               "numbers": "定量结果", "strength": "结论强弱",
               "limits": "局限", "utility": "本组可用性",
               "anchor": "原文锚点", "snippet": "原文引句",
               "level": "证据等级", "filled_by": "填充来源"}


def unit_regex(kw):
    """把关键词变成防误配的正则"""
    esc = re.escape(kw)
    # 单位大小写敏感 + 前后不接字母数字
    pat = rf"(?<![A-Za-z0-9]){esc}(?![A-Za-z])"
    for other in CONFLICT.get(kw, []):
        pat = rf"(?!{re.escape(other)})" + pat
    return pat


def run_query(field, kw, ids, limit, sql, full, use_regex=True):
    conn = sqlite3.connect(DB, timeout=60)
    if sql:
        rows = conn.execute(sql).fetchall()
        conn.close()
        return rows, None
    fields = ["lib_id", "numbers", "method", "anchor", "snippet",
              "strength", "limits", "utility", "level"] if full else \
             ["lib_id", "numbers", "method", "anchor"]
    sel = ", ".join("r." + f for f in fields)
    where, args = [], []
    if ids:
        ph = ",".join("?" for _ in ids)
        where.append(f"r.lib_id IN ({ph})")
        args += ids
    rows = conn.execute(
        f"SELECT {sel}, l.title FROM read_struct r "
        f"LEFT JOIN lib l ON l.id=r.lib_id "
        + ("WHERE " + " AND ".join(where) if where else ""), args).fetchall()
    conn.close()
    if kw:
        rx = re.compile(unit_regex(kw) if use_regex else re.escape(kw))
        keep = []
        for r in rows:
            blob = " ".join(str(x) for x in r[:len(fields)] if x)
            if rx.search(blob):
                keep.append(r)
        rows = keep
    if limit:
        rows = rows[:limit]
    return rows, fields


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--field", default="any")
    ap.add_argument("--kw", default="")
    ap.add_argument("--ids", default="")
    ap.add_argument("--limit", type=int, default=8)
    ap.add_argument("--sql", default="")
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--status", action="store_true",
                    help="输出结构化覆盖统计（JSON）")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")

    if a.status:
        conn = sqlite3.connect(DB, timeout=60)

        def cnt(where):
            try:
                return conn.execute(
                    "SELECT COUNT(*) FROM read_struct WHERE " + where).fetchone()[0]
            except sqlite3.OperationalError:
                return 0

        out = dict(
            rows=cnt("1=1"),
            nums=cnt("numbers<>'' AND numbers IS NOT NULL"),
            meth=cnt("method<>'' AND method IS NOT NULL"),
            anc=cnt("anchor LIKE '%#p%'"),
            str=cnt("strength<>'' AND strength IS NOT NULL"),
            lim=cnt("limits<>'' AND limits IS NOT NULL"),
            uti=cnt("utility<>'' AND utility IS NOT NULL"),
            lib=conn.execute("SELECT COUNT(*) FROM lib").fetchone()[0],
        )
        conn.close()
        print(json.dumps(out, ensure_ascii=False))
        return

    ids = [int(x) for x in re.findall(r"\d+", a.ids)] if a.ids else []
    if not os.path.isfile(DB):
        sys.exit(f"数据库不存在：{DB}")
    rows, fields = run_query(a.field, a.kw, ids, a.limit, a.sql, a.full)

    if a.json:
        out = [dict(zip(fields + ["title"], r)) for r in rows] if fields else \
              [list(r) for r in rows]
        print(json.dumps(out, ensure_ascii=False, indent=1))
        return

    if not rows:
        print("（无命中）")
        return
    print(f"命中 {len(rows)} 条" + (f"（关键词 {a.kw}）" if a.kw else ""))
    for r in rows:
        title = r[-1] if fields else ""
        print("=" * 70)
        print(f"id={r[0]}  {(title or '')[:56]}")
        if fields:
            for name, val in zip(fields[1:], r[1:-1]):
                if val:
                    print(f"  {FIELD_LABEL.get(name, name):<8} {str(val)[:150]}")
        else:
            print(f"  {r}")


if __name__ == "__main__":
    main()
