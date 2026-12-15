# -*- coding: utf-8 -*-
r"""篇目锚点解析（严格版）

识别路径（按可靠性排序）：
  ① 显式锚点：`id=6190` / `id＝6190`
  ② 数字锚点：正文中的 4 位数字（1000–9999，排除 1990–2031 的年份），
     且该数字是库内真实 id，且【库内标题与正文至少有 4 个连续中文字的重合】
     —— 双重校验，避免"正文提到 Bacillus 就把全库 Bacillus 论文都算上"

产出每篇：序号、库内 id、标题、年、DOI、页数、证据等级
门禁会逐行回库核对，所以"本批读了哪些文献"是可验证的。
"""
import os
import re
import sqlite3

DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                  "kb", "kb.sqlite")

YEAR_LO, YEAR_HI = 1990, 2031
_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _norm(s):
    return re.sub(r"\s+", "", _CTRL.sub("", s or ""))


def _cjk4(text):
    """正文中所有 4 字中文片段（用于与标题比对）"""
    return set(w for w in re.findall(r"[\u4e00-\u9fa5]{4,}", text)
               for i in range(len(w) - 3)
               for w in [w[i:i + 4]])


def load_anchors(md_text, overrides=None, default_level="A", max_title=44,
                 exclude=None):
    """exclude: 显式排除的库内 id 集合（前置元数据 exclude_ids）。

    用途：通用术语会与不相干文献的标题产生 4 字重合，从而误召回。
    例如正文反复出现「脲酶抑制剂」，就会把标题含该词、但本批根本没读的
    文献拉进篇目清单。排除项必须在正文「核查与存疑」里写明理由，
    门禁只核清单与库内 id，不会替人判断该不该排除。
    """
    overrides = overrides or {}
    exclude = {int(x) for x in (exclude or set())}
    norm = _norm(md_text)
    grams = _cjk4(md_text)

    conn = sqlite3.connect(DB)
    rows = conn.execute("SELECT id, title, year, pages, doi FROM lib").fetchall()
    conn.close()
    byid = {r[0]: r for r in rows}

    # ① 显式 id=
    picked = {}
    for tok in re.findall(r"\bid\s*[=＝]\s*(\d{4,5})", md_text):
        rid = int(tok)
        if rid in byid and rid not in exclude:
            picked[rid] = byid[rid]

    # ② 4 位数字：出现在标题行 或 与库内标题有 4 字重合，二者之一即可
    head_nums = set()
    for line in md_text.splitlines():
        if re.match(r"^#{1,4}\s", line):
            head_nums |= set(re.findall(r"(?<!\d)(\d{4})(?!\d)", line))
    for tok in set(re.findall(r"(?<!\d)(\d{4})(?!\d)", md_text)):
        rid = int(tok)
        if rid in picked or rid not in byid or rid in exclude:
            continue
        if YEAR_LO <= rid <= YEAR_HI:      # 年份，跳过
            continue
        if tok in head_nums:               # 标题行里的编号，直接采信
            picked[rid] = byid[rid]
            continue
        title = byid[rid][1] or ""
        tnorm = _norm(title)
        # 标题里必须有一段 4 字中文，出现在正文的中文片段集合中
        if any(g in grams for g in
               (tnorm[i:i + 4] for i in range(max(0, len(tnorm) - 3))
                if re.fullmatch(r"[\u4e00-\u9fa5]{4}", tnorm[i:i + 4]))):
            picked[rid] = byid[rid]

    out = []
    for n, rid in enumerate(sorted(picked), 1):
        _, title, year, pages, doi = picked[rid]
        lv = overrides.get(str(rid), default_level)
        tt = (title or "").strip()
        if len(tt) > max_title:
            tt = tt[:max_title] + "…"
        out.append((n, rid, tt, str(year) if year else "—",
                    doi or "—", str(pages) if pages else "—", lv))
    return out


if __name__ == "__main__":
    import sys
    txt = open(sys.argv[1], encoding="utf-8").read()
    anchors = load_anchors(txt)
    print(f"识别到 {len(anchors)} 篇：")
    for row in anchors:
        print("  ", row)
