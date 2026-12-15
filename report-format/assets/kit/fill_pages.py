# -*- coding: utf-8 -*-
"""读 _pages.txt 回填页码；随后把目录条目格式统一为与表录/图录相同（含字体）。"""
import os, re, shutil, zipfile

B = os.path.dirname(os.path.abspath(__file__))
doc = os.path.join(B, "_build_fmt.docx")
tmp = os.path.join(B, "_build_fmt_pages.docx")

pages = {}
for line in open(os.path.join(B, "_pages.txt"), encoding="utf-8-sig"):
    line = line.strip()
    if "=" in line:
        k, v = line.split("=", 1)
        pages[k] = v
body_start = pages.pop("bodyStart", "?")

# ---------- 1) 回填页码 ----------
zin = zipfile.ZipFile(doc)
xml = zin.read("word/document.xml").decode("utf-8")
n = 0
for k, v in pages.items():
    tok = "〔%s〕" % k
    c = xml.count(tok)
    if c:
        xml = xml.replace(tok, str(v)); n += c
zout = zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED)
for item in zin.infolist():
    data = zin.read(item.filename)
    if item.filename == "word/document.xml":
        data = xml.encode("utf-8")
    zout.writestr(item, data)
zout.close(); zin.close()
left = re.findall(r"〔[TF]\d+〕", xml)
print("正文起始绝对页 %s | 替换 %d 处 | 残留 %d" % (body_start, n, len(left)))
shutil.copyfile(tmp, doc)

# ---------- 2) 目录条目：与表录/图录完全同格式（含字体） ----------
try:
    from docx import Document
    from docx.shared import Cm, Pt
    from docx.enum.text import WD_TAB_ALIGNMENT, WD_TAB_LEADER, WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    _d = Document(doc)
    _ps = _d.paragraphs
    i_toc = next((i for i, q in enumerate(_ps) if q.text.strip() == "目　　录"), -1)
    i_tab = next((i for i, q in enumerate(_ps) if q.text.strip().replace("\u3000", "") == "表录"), -1)
    if i_toc > 0 and i_tab > i_toc:
        cnt = 0
        for q in _ps[i_toc + 1:i_tab]:
            t = q.text.strip()
            if not t or t == "图表索引":
                continue
            pf = q.paragraph_format
            pf.tab_stops.add_tab_stop(Cm(15.2), WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
            pf.line_spacing = Pt(18)
            pf.space_before = Pt(0)
            pf.space_after = Pt(0)
            pf.left_indent = Pt(0)
            pf.first_line_indent = Pt(0)
            q.alignment = WD_ALIGN_PARAGRAPH.LEFT
            for r in q.runs:
                r.font.size = Pt(10.5)
                r.bold = False
                r.font.name = "Times New Roman"
                rpr = r._element.get_or_add_rPr()
                rf = rpr.find(qn("w:rFonts"))
                if rf is None:
                    rf = OxmlElement("w:rFonts")
                    rpr.append(rf)
                rf.set(qn("w:ascii"), "Times New Roman")
                rf.set(qn("w:hAnsi"), "Times New Roman")
                rf.set(qn("w:eastAsia"), "宋体")
            cnt += 1
        _d.save(doc)
        print("目录条目格式已统一（宋体+TNR 五号、行距18pt、点线引导）：%d 条" % cnt)
except Exception as e:
    print("目录格式设置跳过：", e)