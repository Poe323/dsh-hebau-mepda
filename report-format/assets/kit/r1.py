# -*- coding: utf-8 -*-
"""Build the report (.docx): reference-document structure + HAU thesis typography."""
import json
import os
from textfmt import cn_fmt  # 中文排版空格规范（见 写作格式规范.md）

import numpy as np
import pandas as pd
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ANA = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(ANA)
FIG = os.path.join(ANA, "figures3")
OMICS = os.environ.get("REPORT_OMICS_DIR", os.path.join(ROOT, "原始数据", "细菌多样性-侯加玉36样本", "分析结果", "表_三组"))
RES = json.load(open(os.path.join(ANA, "results.json"), encoding="utf-8"))

SONG, HEI, TNR, KAI = "宋体", "黑体", "Times New Roman", "楷体"
BODY_PT = 12          # 小四
LINE_PT = 20          # 固定行距 20 磅
CAP_PT = 10.5         # 五号
TAB_PT = 9            # 小五

doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21), Cm(29.7)
sec.top_margin = sec.bottom_margin = Cm(2.54)
sec.left_margin = Cm(3.0)
sec.right_margin = Cm(2.5)
TEXT_W = 15.5         # cm


def set_font(run, cn=SONG, en=TNR, size=BODY_PT, bold=False, color=None):
    run.font.name = en
    run.font.size = Pt(size)
    run.bold = bold
    rpr = run._element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rpr.append(rf)
    rf.set(qn("w:ascii"), en)
    rf.set(qn("w:hAnsi"), en)
    rf.set(qn("w:eastAsia"), cn)
    if color is not None:
        run.font.color.rgb = color


def _load_name_set(fname):
    names = set()
    try:
        for line in open(os.path.join(ANA, fname), encoding="utf-8"):
            t = line.strip()
            if t and not t.startswith("#"):
                names.add(t)
    except OSError:
        pass
    return names


ITALIC_TAXA = _load_name_set("taxa_italic.txt")
ITALIC_GENES = _load_name_set("genes_italic.txt")


def _rich_segments(text):
    """按 «...» 标记与学名/基因名单切分为 [(片段, 是否斜体)]。"""
    import re as _rx
    segs = []
    for i, part in enumerate(_rx.split(r"«([^»]+)»", text)):
        if i % 2 == 1:
            segs.append((part, True))
            continue
        last = 0
        for m in _rx.finditer(r"\[[A-Z][A-Za-z\-]+\]|[A-Za-z][A-Za-z0-9\-]{1,}", part):
            tok = m.group(0)
            if tok.strip("[]") in ITALIC_TAXA or tok in ITALIC_GENES:
                if m.start() > last:
                    segs.append((part[last:m.start()], False))
                segs.append((tok, True))
                last = m.end()
        if last < len(part):
            segs.append((part[last:], False))
    return segs


def add_rich_runs(p, text, cn=SONG, en=TNR, size=BODY_PT, bold=False, superscript=False):
    """把文本按“学名/基因斜体、其余正体”写入多个 run。"""
    for seg, ital in _rich_segments(text):
        if not seg:
            continue
        r = p.add_run(seg)
        set_font(r, cn=cn, en=en, size=size, bold=bold)
        r.italic = bool(ital)
        if superscript:
            r.font.superscript = True
    return p


def body(text, indent=True, size=BODY_PT, align=WD_ALIGN_PARAGRAPH.JUSTIFY,
         before=0, after=0, line=LINE_PT, cn=SONG):
    text = cn_fmt(text)
    p = doc.add_paragraph()
    p.alignment = align
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = Pt(line) if line else None
    if indent:
        pf.first_line_indent = Pt(size * 2)
    if text:
        add_rich_runs(p, text, cn=cn, size=size)
    return p


def h(text, level=1):
    text = cn_fmt(text)
    cfg = {1: (16, 18, 12, WD_ALIGN_PARAGRAPH.CENTER),
           2: (14, 12, 6, WD_ALIGN_PARAGRAPH.LEFT),
           3: (12, 6, 3, WD_ALIGN_PARAGRAPH.LEFT)}[level]
    size, bef, aft, al = cfg
    p = doc.add_paragraph()
    p.alignment = al
    pf = p.paragraph_format
    pf.space_before = Pt(bef)
    pf.space_after = Pt(aft)
    pf.line_spacing = Pt(LINE_PT)
    pf.keep_with_next = True
    try:
        p.style = doc.styles["Heading %d" % min(level, 3)]
        pf.space_before = Pt(bef)
        pf.space_after = Pt(aft)
        pf.line_spacing = Pt(LINE_PT)
        pf.keep_with_next = True
    except Exception:
        pass
    r = p.add_run(text)
    set_font(r, cn=HEI, size=size, bold=True, color=RGBColor(0, 0, 0))
    return p


def add_toc_field(paragraph, instr, hint):
    """插入目录类域；hint 作为域的占位结果，更新后被真实目录替换。"""
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), instr)
    r = OxmlElement("w:r")
    t = OxmlElement("w:t")
    t.text = hint
    t.set(qn("xml:space"), "preserve")
    r.append(t)
    fld.append(r)
    paragraph._p.append(fld)
    return fld


def _outline_level(style, level):
    """给样式设定大纲级别；表录/图录靠大纲级别抓取题注（比 TOC \t 样式名可靠）。"""
    pPr = style.element.get_or_add_pPr()
    for el in pPr.findall(qn("w:outlineLvl")):
        pPr.remove(el)
    lvl = OxmlElement("w:outlineLvl")
    lvl.set(qn("w:val"), str(level - 1))   # 0 基
    pPr.append(lvl)


# 内置“标题 9”模板自带斜体，题注套用后会变斜体 —— 清除 w:i / w:iCs
def _kill_italic(style):
    rPr = style.element.get_or_add_rPr()
    for tag in ("w:i", "w:iCs"):
        for el in rPr.findall(qn(tag)):
            rPr.remove(el)


def _normalize_caption_style(style, size_pt=10.5):
    el = style.element
    rPr = el.get_or_add_rPr()
    for tag in ("w:i", "w:iCs"):
        for _e in rPr.findall(qn(tag)):
            rPr.remove(_e)
    rf = rPr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rPr.append(rf)
    for _a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf.get(qn(_a)) is not None:
            del rf.attrib[qn(_a)]
    rf.set(qn("w:ascii"), TNR)
    rf.set(qn("w:hAnsi"), TNR)
    rf.set(qn("w:eastAsia"), SONG)
    col = rPr.find(qn("w:color"))
    if col is None:
        col = OxmlElement("w:color")
        rPr.append(col)
    for _a in ("w:themeColor", "w:themeTint", "w:themeShade"):
        if col.get(qn(_a)) is not None:
            del col.attrib[qn(_a)]
    col.set(qn("w:val"), "000000")
    for tag, val in (("w:sz", str(int(size_pt * 2))), ("w:szCs", str(int(size_pt * 2)))):
        e = rPr.find(qn(tag))
        if e is None:
            e = OxmlElement(tag)
            rPr.append(e)
        e.set(qn("w:val"), val)


for _nm in ("Heading 8", "Heading 9"):
    try:
        _normalize_caption_style(doc.styles[_nm])
    except KeyError:
        pass

_st_tab = doc.styles.add_style("表题", WD_STYLE_TYPE.PARAGRAPH)
_st_tab.base_style = doc.styles["Normal"]
_outline_level(_st_tab, 9)
_st_fig = doc.styles.add_style("图题", WD_STYLE_TYPE.PARAGRAPH)
_st_fig.base_style = doc.styles["Normal"]
_outline_level(_st_fig, 8)


_TAXA_FILE = os.path.join(ANA, "taxa_italic.txt")


def _load_taxa():
    names = set()
    try:
        for line in open(_TAXA_FILE, encoding="utf-8"):
            t = line.strip()
            if t and not t.startswith("#"):
                names.add(t)
    except OSError:
        pass
    return names


ITALIC_TAXA = _load_taxa()


def _add_caption_runs(p, text, bold=True, size=CAP_PT):
    """题注：整体正体，仅学名/基因斜体；统一黑色。"""
    add_rich_runs(p, text, cn=SONG, size=size, bold=bold)
    for _r in p.runs:
        _r.font.color.rgb = RGBColor(0, 0, 0)
    return p


def caption(text, before=True, kind="表"):
    p = doc.add_paragraph()
    # 用内置“标题 9/标题 8”承载题注：Word 与 WPS 的表录/图录都靠内置大纲级别取数
    p.style = doc.styles["Heading 9"] if kind == "表" else doc.styles["Heading 8"]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    # 表题与图题格式完全一致：段前 8 pt、段后 3 pt、行距 16 pt
    pf.space_before = Pt(8)
    pf.space_after = Pt(3)
    pf.line_spacing = Pt(16)
    pf.keep_together = True
    pf.keep_with_next = before     # 表题与其下表格同页；图题在图下方，不与其后正文绑定
    _add_caption_runs(p, text)
    return p


def _tc_border(tc, edge, sz=8):
    tcpr = tc.get_or_add_tcPr()
    b = tcpr.find(qn("w:tcBorders"))
    if b is None:
        b = OxmlElement("w:tcBorders")
        tcpr.append(b)
    e = b.find(qn("w:%s" % edge))
    if e is None:
        e = OxmlElement("w:%s" % edge)
        b.append(e)
    e.set(qn("w:val"), "single")
    e.set(qn("w:sz"), str(sz))
    e.set(qn("w:space"), "0")
    e.set(qn("w:color"), "000000")


def three_line(table):
    tblPr = table._tbl.tblPr
    for old in tblPr.findall(qn("w:tblBorders")):
        tblPr.remove(old)
    b = OxmlElement("w:tblBorders")
    for edge, sz in (("top", 12), ("bottom", 12)):
        e = OxmlElement("w:%s" % edge)
        e.set(qn("w:val"), "single")
        e.set(qn("w:sz"), str(sz))
        e.set(qn("w:space"), "0")
        e.set(qn("w:color"), "000000")
        b.append(e)
    for edge in ("left", "right", "insideH", "insideV"):
        e = OxmlElement("w:%s" % edge)
        e.set(qn("w:val"), "none")
        e.set(qn("w:sz"), "0")
        e.set(qn("w:space"), "0")
        b.append(e)
    tblPr.append(b)
    for c in table.rows[0].cells:
        _tc_border(c._tc, "bottom", 6)


def cell(c, text, size=TAB_PT, bold=False, left=False):
    c.text = ""
    p = c.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT if left else WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_before = Pt(1)
    pf.space_after = Pt(1)
    pf.line_spacing = 1.0
    parts = str(text).split("|")
    add_rich_runs(p, parts[0], size=size, bold=bold)
    if len(parts) > 1 and parts[1]:
        add_rich_runs(p, parts[1], size=size, bold=bold, superscript=True)


def add_table(cap, header, rows, widths=None, note="", size=TAB_PT, first_left=True):
    cap = cn_fmt(cap)
    header = [cn_fmt(x) for x in header]
    rows = [[cn_fmt(v) for v in r] for r in rows]
    note = cn_fmt(note)
    if cap:
        caption(cap, before=True, kind="表")
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    if widths:
        for i, w in enumerate(widths):
            for row in t.rows:
                row.cells[i].width = Cm(w)
    for i, hh in enumerate(header):
        cell(t.rows[0].cells[i], hh, size=size, bold=True)
    for ri, row in enumerate(rows, start=1):
        for ci, v in enumerate(row):
            cell(t.rows[ri].cells[ci], v, size=size, left=(first_left and ci == 0))
    three_line(t)
    # 整表不跨页：行内禁止拆分 + 除末行外与下一行保持同页
    _rows = t.rows
    for _ri, _row in enumerate(_rows):
        _trPr = _row._tr.get_or_add_trPr()
        if _trPr.find(qn("w:cantSplit")) is None:
            _cs = OxmlElement("w:cantSplit")
            _trPr.append(_cs)
        if _ri < len(_rows) - 1:
            for _c in _row.cells:
                for _pp in _c.paragraphs:
                    _pp.paragraph_format.keep_with_next = True
    if note:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(10)
        p.paragraph_format.line_spacing = Pt(14)
        r = p.add_run("注：" + note)
        set_font(r, size=9)
    return t


def add_fig(path, cap, width=14.5):
    cap = cn_fmt(cap)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(6)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.keep_together = True
    p.add_run().add_picture(path, width=Cm(width))
    caption(cap, before=False, kind="图")


def page_number():
    f = sec.footer.paragraphs[0]
    f.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = f.add_run()
    set_font(run, size=9)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    run._element.addnext(fld)


style = doc.styles["Normal"]
style.font.name = TNR
style.font.size = Pt(BODY_PT)
style.element.rPr.rFonts.set(qn("w:eastAsia"), SONG)

# ============================================================ 封面
def _centered(text, size=12, cn=HEI, bold=False, before=0, after=0, line=24):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pf = p.paragraph_format
    pf.space_before = Pt(before)
    pf.space_after = Pt(after)
    pf.line_spacing = Pt(line)
    r = p.add_run(text)
    set_font(r, cn=cn, size=size, bold=bold)
    return p


_centered("蛋肉鸡体系资源化利用团队", size=14, before=18)
_centered("", size=12, before=30)
_centered("蛋鸡低蛋白低豆粕日粮饲喂试验", size=26, bold=True, line=40)
_centered("科技报告", size=26, bold=True, line=40)
_centered("", size=12, before=10)
_centered("——发酵豆粕替代对蛋鸡生产性能、蛋品质、血清抗氧化状态与盲肠菌群的影响",
          size=14, cn=SONG, line=26)
_centered("", size=12, before=54)
_centered("", size=12, before=20)
for label, value in [("编 制 人", "姜军坡"),
                     ("编制单位", "蛋肉鸡体系资源化利用团队")]:
    pp = doc.add_paragraph()
    pp.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pp.paragraph_format.space_before = Pt(10)
    pp.paragraph_format.line_spacing = Pt(26)
    # 首行缩进 10 字符（四号 14 pt → 140 pt；同时写 firstLineChars 供 Word 按字符计）
    pp.paragraph_format.first_line_indent = Pt(140)
    _pPr = pp._p.get_or_add_pPr()
    _ind = _pPr.find(qn("w:ind"))
    if _ind is None:
        _ind = OxmlElement("w:ind")
        _pPr.append(_ind)
    _ind.set(qn("w:firstLine"), "2800")
    _ind.set(qn("w:firstLineChars"), "1000")
    rr = pp.add_run(label + "：")
    set_font(rr, cn=SONG, size=14)
    rr = pp.add_run(value)
    set_font(rr, cn=SONG, size=14)
_centered("", size=12, before=60)
_centered("河北农业大学", size=14, cn=SONG)
_centered("2026 年 12 月", size=14, cn=SONG)

# 封面单独成节（不显示页码）
import copy as _copy
_holder = doc.add_paragraph()
_holder.paragraph_format.space_before = Pt(0)
_holder.paragraph_format.line_spacing = Pt(1)
_holder_pPr = _holder._p.get_or_add_pPr()
_cover_sect = _copy.deepcopy(doc.element.body.find(qn("w:sectPr")))
for _tag in ("w:footerReference", "w:headerReference"):
    for _el in _cover_sect.findall(qn(_tag)):
        _cover_sect.remove(_el)
_holder_pPr.append(_cover_sect)
