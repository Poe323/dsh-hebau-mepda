# -*- coding: utf-8 -*-
r"""DIGEST 笔记 → docx 生成器（单节、页脚页码、批次信息表自动注入）

用法：
    python _digest2docx.py 输入.md 输出.docx

Markdown 约定（见 DIGEST格式规范.md）：
    --- 前置元数据 ---
    # 标题（可省，优先用 front matter title）
    ## / ###  章节
    **批次**：A-9       ← 五号元信息行
    | 表 |            ← 三线表（前一行 **表N** 或 表N： 作为表题）
    ``` 代码块 ```
    - / · 项目符号
    > 引用
"""
import os
import re
import sys

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from _anchors import load_anchors

SONG, HEI, WEST = "宋体", "黑体", "Times New Roman"


_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def norm_spacing(s):
    if not s:
        return s
    s = _CTRL.sub("", s)   # XML 不允许控制字符
    s = re.sub(r"(?<=[\u4e00-\u9fa5])[ \t]+(?=[A-Za-z0-9])", "", s)
    s = re.sub(r"(?<=[A-Za-z0-9])[ \t]+(?=[\u4e00-\u9fa5])", "", s)
    return s


def set_run(r, size=12, bold=False, cn=SONG, west=WEST):
    # 唯一出口：统一清洗 XML 非法控制字符
    if r.text:
        r.text = _CTRL.sub("", r.text)
    r.font.size = Pt(size)
    r.font.bold = bold
    r.font.name = west
    rpr = r._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:ascii"), west)
    rf.set(qn("w:hAnsi"), west)
    rf.set(qn("w:eastAsia"), cn)
    return r


def fmt(p, indent=True, align="justify", line=20):
    pf = p.paragraph_format
    pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    pf.line_spacing = Pt(line)
    pf.space_before = Pt(0)
    pf.space_after = Pt(0)
    pf.first_line_indent = Pt(24) if indent else Pt(0)
    p.alignment = {"justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
                   "left": WD_ALIGN_PARAGRAPH.LEFT,
                   "center": WD_ALIGN_PARAGRAPH.CENTER}[align]


def emit_rich(p, text, size=12, bold=False):
    """把 **粗体** 与 `代码` 做成 run

    注意：先对【整行】做中西文间距规范化，再切分。
    否则 ``**粗体**`` 的边界会把空格留在前后段之外，规范化漏掉。
    """
    # 先消掉 ** 与 ` 标记两侧紧邻中文/数字的空格（否则空格会落到分段边界外）
    for mk in (chr(42) * 2, chr(96)):
        text = re.sub(r"(?<=[\u4e00-\u9fa5A-Za-z0-9])[ \t]+(?=" + re.escape(mk) + ")", "", text)
        text = re.sub(r"(?<=" + re.escape(mk) + r")[ \t]+(?=[\u4e00-\u9fa5A-Za-z0-9])", "", text)
    text = norm_spacing(text)
    for seg in re.split(r"(\*\*[^*]+\*\*|`[^`]+`)", text):
        if not seg:
            continue
        if seg.startswith("**") and seg.endswith("**") and len(seg) > 4:
            # 粗体内部可能嵌套行内代码，需再切一层
            inner = seg[2:-2]
            for sub in re.split(r"(`[^`]+`)", inner):
                if not sub:
                    continue
                if sub.startswith("`") and sub.endswith("`") and len(sub) > 2:
                    set_run(p.add_run(sub[1:-1]), size=size, bold=True,
                            west="Consolas")
                else:
                    set_run(p.add_run(norm_spacing(sub.replace(chr(96), ""))),
                            size=size, bold=True)
        elif seg.startswith("`") and seg.endswith("`") and len(seg) > 2:
            set_run(p.add_run(seg[1:-1]), size=size, west="Consolas")
        else:
            clean = seg.replace(chr(42) * 2, "").replace(chr(96), "")
            set_run(p.add_run(norm_spacing(clean)), size=size, bold=bold)


def three_line(table):
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)
    bd = OxmlElement("w:tblBorders")
    for edge, val, sz in (("top", "single", "12"), ("bottom", "single", "12"),
                          ("left", "none", "0"), ("right", "none", "0"),
                          ("insideH", "none", "0"), ("insideV", "none", "0")):
        el = OxmlElement("w:" + edge)
        el.set(qn("w:val"), val); el.set(qn("w:sz"), sz)
        el.set(qn("w:space"), "0"); el.set(qn("w:color"), "000000")
        bd.append(el)
    tblPr.append(bd)
    if table.rows:
        for c in table.rows[0].cells:
            tcPr = c._tc.get_or_add_tcPr()
            tb = OxmlElement("w:tcBorders")
            bot = OxmlElement("w:bottom")
            bot.set(qn("w:val"), "single"); bot.set(qn("w:sz"), "8")
            bot.set(qn("w:space"), "0"); bot.set(qn("w:color"), "000000")
            tb.append(bot)
            tcPr.append(tb)
    trs = table.rows
    for ri, row in enumerate(trs):
        trPr = row._tr.get_or_add_trPr()
        if trPr.find(qn("w:cantSplit")) is None:
            trPr.append(OxmlElement("w:cantSplit"))
        if ri < len(trs) - 1:
            for c in row.cells:
                for pp in c.paragraphs:
                    pp.paragraph_format.keep_with_next = True


def parse_front(md):
    fm = {}
    body = md
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", md, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                fm[k.strip()] = v.strip().strip('"').strip("'")
        body = md[m.end():]
    return fm, body


def split_levels(fm):
    """返回 (默认等级, {id: 等级})"""
    default = (fm.get("level") or "A").upper()
    over = {}
    for key, lv in (("level_b_ids", "B"), ("level_c_ids", "C")):
        raw = fm.get(key) or ""
        for tok in re.split(r"[,，;；\s]+", raw):
            tok = tok.strip()
            if tok:
                over[tok] = lv
    return default, over


def build(md_path, out_path):
    md = open(md_path, encoding="utf-8").read()
    fm, body = parse_front(md)
    default_lv, over = split_levels(fm)
    c_ids = [k for k, v in over.items() if v == "C"]
    b_ids = [k for k, v in over.items() if v == "B"]

    doc = Document()
    s = doc.sections[0]
    s.page_width, s.page_height = Cm(21.0), Cm(29.7)
    s.top_margin = s.bottom_margin = Cm(2.54)
    s.left_margin, s.right_margin = Cm(3.0), Cm(2.5)

    st = doc.styles["Normal"]
    st.font.name = WEST
    st.font.size = Pt(12)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), SONG)
    for name, size in (("Heading 1", 16), ("Heading 2", 14), ("Heading 3", 12)):
        h = doc.styles[name]
        h.font.name = HEI
        h.font.size = Pt(size)
        h.font.bold = True
        h.font.italic = False
        rpr = h.element.get_or_add_rPr()
        rf = rpr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts"); rpr.append(rf)
        for a in ("w:ascii", "w:hAnsi", "w:eastAsia"):
            rf.set(qn(a), HEI)
    for name in ("Heading 8", "Heading 9"):
        c = doc.styles[name]
        c.font.size = Pt(10.5); c.font.bold = True; c.font.italic = False
        c.font.name = SONG

    # 页脚页码（单节）
    s.footer.is_linked_to_previous = False
    fp = s.footer.paragraphs[0] if s.footer.paragraphs else s.footer.add_paragraph()
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run()
    f1 = OxmlElement("w:fldChar"); f1.set(qn("w:fldCharType"), "begin")
    it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = " PAGE "
    f2 = OxmlElement("w:fldChar"); f2.set(qn("w:fldCharType"), "end")
    r._r.append(f1); r._r.append(it); r._r.append(f2)
    set_run(r, size=10.5)

    # 标题
    title = fm.get("title") or re.sub(r"^#+\s*", "", body.splitlines()[0] if body else "")
    tp = doc.add_paragraph(style="Heading 1")
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp.paragraph_format.first_line_indent = Pt(0)
    tp.paragraph_format.space_before = Pt(0)
    tp.paragraph_format.space_after = Pt(6)
    tp.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    emit_rich(tp, title, size=16, bold=True)   # 标题也走富文本，避免 ** 残留

    # 批次信息表（前置元数据 → 表）
    rows = [["批次", fm.get("digest_id", "-")],
            ["日期", fm.get("date", "-")],
            ["篇数", fm.get("papers", "-")],
            ["总页数", fm.get("pages", "-")],
            ["默认证据等级", default_lv]]
    if b_ids:
        rows.append(["仅读摘要", "、".join(b_ids)])
    if c_ids:
        rows.append(["仅读题录", "、".join(c_ids)])
    if str(fm.get("legacy", "")).lower() in ("true", "1", "yes"):
        rows.append(["来源", "往期笔记（只做版式转换，未补内容）"])
    cav = fm.get("caveats", "")
    if cav and cav.lower() != "none":
        rows.append(["本批最大不确定", cav])

    cap = doc.add_paragraph(style="Heading 9")
    cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap.paragraph_format.first_line_indent = Pt(0)
    cap.paragraph_format.space_before = Pt(4)
    cap.paragraph_format.space_after = Pt(3)
    cap.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    set_run(cap.add_run(f"表1　批次信息（由前置元数据自动生成）"), size=10.5, bold=True)

    t = doc.add_table(rows=0, cols=2)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for k, v in rows:
        cells = t.add_row().cells
        for j, val in enumerate((k, str(v))):
            cp = cells[j].paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.LEFT
            cp.paragraph_format.first_line_indent = Pt(0)
            cp.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            set_run(cp.add_run(norm_spacing(str(val))), size=10.5, bold=(j == 0))
    three_line(t)
    sp = doc.add_paragraph(); fmt(sp, indent=False, align="left")

    # ---------- 表2 篇目清单（由 kb.sqlite 核对，提供可验证的文献关联） ----------
    excl = {t for t in re.split(r"[,，;；\s]+", fm.get("exclude_ids") or "")
            if t.strip().isdigit()}
    anchors = load_anchors(body, over, default_lv, exclude=excl)
    cap2 = doc.add_paragraph(style="Heading 9")
    cap2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cap2.paragraph_format.first_line_indent = Pt(0)
    cap2.paragraph_format.space_before = Pt(4)
    cap2.paragraph_format.space_after = Pt(3)
    cap2.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
    set_run(cap2.add_run("表2　篇目清单（库内id与DOI已回库核对）"),
            size=10.5, bold=True)

    hdr = ["序号", "库内 id", "标题", "年", "DOI", "页", "级别"]
    t2 = doc.add_table(rows=1, cols=len(hdr))
    t2.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, hh in enumerate(hdr):
        cp = t2.rows[0].cells[j].paragraphs[0]
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cp.paragraph_format.first_line_indent = Pt(0)
        cp.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
        set_run(cp.add_run(hh), size=9, bold=True)
    if anchors:
        for row in anchors:
            cells = t2.add_row().cells
            for j, v in enumerate(row):
                cp = cells[j].paragraphs[0]
                cp.alignment = (WD_ALIGN_PARAGRAPH.LEFT if j == 2
                                else WD_ALIGN_PARAGRAPH.CENTER)
                cp.paragraph_format.first_line_indent = Pt(0)
                cp.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
                set_run(cp.add_run(norm_spacing(str(v))), size=8.5)
    else:
        cells = t2.add_row().cells
        for j in range(len(hdr)):
            cp = cells[j].paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cp.paragraph_format.first_line_indent = Pt(0)
            cp.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            set_run(cp.add_run("本批未能从正文回查到库内篇目（需人工补 id）" if j == 2 else "—"),
                    size=8.5)
    three_line(t2)
    sp2 = doc.add_paragraph(); fmt(sp2, indent=False, align="left")

    # 正文
    _capno = [3]   # 表1=批次信息，表2=篇目清单，正文从表3 起
    lines = body.splitlines()
    i = 0
    in_code = False
    table_buf = []

    def flush_table():
        nonlocal table_buf
        if len(table_buf) < 2:
            table_buf = []
            return
        header = [c.strip() for c in table_buf[0].strip().strip("|").split("|")]
        body_rows = []
        for ln in table_buf[1:]:
            if re.match(r"^\|[\s:\-|]+\|?$", ln.strip()):
                continue
            body_rows.append([c.strip() for c in ln.strip().strip("|").split("|")])
        # 无题注时自动补一个（诚实标注：原表未给题名）
        prev = doc.paragraphs[-1].text.strip() if doc.paragraphs else ""
        if not re.match(r"^表\d+[\u3000\s]", prev):
            nonlocal_cap = doc.add_paragraph(style="Heading 9")
            nonlocal_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            nonlocal_cap.paragraph_format.first_line_indent = Pt(0)
            nonlocal_cap.paragraph_format.space_before = Pt(4)
            nonlocal_cap.paragraph_format.space_after = Pt(3)
            nonlocal_cap.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            set_run(nonlocal_cap.add_run("表%s　（原表，原文未给题名）" % _capno[0]),
                    size=10.5, bold=True)
            _capno[0] += 1
        tb = doc.add_table(rows=1, cols=len(header))
        tb.alignment = WD_TABLE_ALIGNMENT.CENTER
        for j, h in enumerate(header):
            cp = tb.rows[0].cells[j].paragraphs[0]
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cp.paragraph_format.first_line_indent = Pt(0)
            cp.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            emit_rich(cp, h, size=10.5, bold=True)
        for row in body_rows:
            cells = tb.add_row().cells
            for j, v in enumerate(row[:len(header)]):
                cp = cells[j].paragraphs[0]
                cp.alignment = (WD_ALIGN_PARAGRAPH.LEFT if j == 0
                                else WD_ALIGN_PARAGRAPH.CENTER)
                cp.paragraph_format.first_line_indent = Pt(0)
                cp.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
                emit_rich(cp, v, size=10.5)
        three_line(tb)
        sp2 = doc.add_paragraph(); fmt(sp2, indent=False, align="left")
        table_buf = []

    while i < len(lines):
        ln = lines[i].rstrip()
        # 代码块
        if ln.strip().startswith("```"):
            flush_table()
            if not in_code:
                in_code = True
                i += 1
                continue
            in_code = False
            i += 1
            continue
        if in_code:
            p = doc.add_paragraph()
            pf = p.paragraph_format
            pf.line_spacing_rule = WD_LINE_SPACING.SINGLE
            pf.first_line_indent = Pt(0)
            pf.space_before = Pt(0); pf.space_after = Pt(0)
            set_run(p.add_run(norm_spacing(ln) if ln.strip() else " "), size=10.5, west="Consolas")
            i += 1
            continue

        # 表格行
        if ln.strip().startswith("|"):
            table_buf.append(ln)
            i += 1
            continue
        else:
            flush_table()

        if not ln.strip():
            i += 1
            continue
        if re.match(r"^-{3,}$", ln.strip()):
            i += 1
            continue

        # 标题
        m = re.match(r"^(#{2,4})\s+(.*)$", ln)
        if m:
            lv = min(len(m.group(1)), 3)   # ## -> H2, ### -> H3
            hp = doc.add_paragraph(style=f"Heading {lv}")
            hp.alignment = WD_ALIGN_PARAGRAPH.LEFT
            hp.paragraph_format.first_line_indent = Pt(0)
            hp.paragraph_format.space_before = Pt(10 if lv == 1 else 6)
            hp.paragraph_format.space_after = Pt(4)
            hp.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            emit_rich(hp, m.group(2).strip(), size={1: 16, 2: 14, 3: 12}[lv], bold=True)
            # 标题里的中文用黑体
            for rr in hp.runs:
                rpr = rr._element.get_or_add_rPr()
                rf = rpr.find(qn("w:rFonts"))
                if rf is not None:
                    rf.set(qn("w:eastAsia"), HEI)
            i += 1
            continue

        # 一级标题（# ）跳过，已用 front matter title
        if re.match(r"^#\s+", ln):
            i += 1
            continue

        # 元信息行：**批次**：A-9
        # 批次/日期 已在信息表中，跳过以免重复
        _mm = re.match(r"^\*\*([^*]{1,12})\*\*\s*[：:]", ln.strip())
        if _mm and _mm.group(1).strip() in ("批次", "日期", "digest_id"):
            i += 1
            continue
        if _mm:
            p = doc.add_paragraph()
            fmt(p, indent=False, align="left", line=16)
            emit_rich(p, ln.strip(), size=10.5)
            i += 1
            continue

        # 引用
        if ln.strip().startswith(">"):
            p = doc.add_paragraph()
            pf = p.paragraph_format
            pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            pf.line_spacing = Pt(20)
            pf.first_line_indent = Pt(0)
            pf.left_indent = Pt(24)
            pf.space_before = Pt(0); pf.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            emit_rich(p, ln.strip().lstrip("> ").strip(), size=11)
            i += 1
            continue

        # 项目符号
        if re.match(r"^[-*·]\s+", ln.strip()) or re.match(r"^\d+\.\s+", ln.strip()):
            p = doc.add_paragraph()
            fmt(p, indent=False, align="justify", line=20)
            p.paragraph_format.left_indent = Pt(24)
            p.paragraph_format.first_line_indent = Pt(-12)
            emit_rich(p, "· " + re.sub(r"^([-*·]|\d+\.)\s+", "", ln.strip()), size=12)
            i += 1
            continue

        # 普通段落
        p = doc.add_paragraph()
        fmt(p, indent=True, align="justify", line=20)
        emit_rich(p, ln.strip(), size=12)
        i += 1

    flush_table()

    settings = doc.settings.element
    uf = OxmlElement("w:updateFields"); uf.set(qn("w:val"), "true")
    settings.append(uf)
    doc.save(out_path)
    print(f"OK {out_path}")
    return fm


def main():
    if len(sys.argv) < 3:
        print("用法: python _digest2docx.py 输入.md 输出.docx")
        sys.exit(1)
    build(sys.argv[1], sys.argv[2])


if __name__ == "__main__":
    main()
