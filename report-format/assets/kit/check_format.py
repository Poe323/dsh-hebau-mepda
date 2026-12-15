# -*- coding: utf-8 -*-
"""写作格式规范自动检查器：把《写作格式规范.md》的每条要求变成断言。
用法: python check_format.py <报告.docx> [--strict]
退出码 0 = 全部通过；1 = 有不合规项。
"""
import io
import sys, re, zipfile, collections
from docx import Document
from docx.oxml.ns import qn
from docx.shared import Cm

PASS, FAIL = "PASS", "FAIL"
rows = []
def check(name, ok, detail=""):
    rows.append((PASS if ok else FAIL, name, detail))
    return ok

def cm(v):
    return None if v is None else round(v / 360000, 2)

def main(path):
    d = Document(path)
    z = zipfile.ZipFile(path)
    xml = z.read("word/document.xml").decode("utf-8")
    par = d.paragraphs
    texts = [p.text.strip() for p in par]
    def _norm(t):
        return t.replace("\u3000", "").replace(" ", "").replace("\t", "")
    i_body = next((i for i, t in enumerate(texts) if _norm(t).startswith("1材料") or _norm(t).startswith("1绪论")), -1)
    if i_body < 0:
        i_body = 0
    body_par = par[i_body:]
    body_text = "\n".join(texts[i_body:])

    # ---------- 1 页面与页边距 ----------
    s0 = d.sections[0]
    ok = (abs(s0.page_width.cm - 21.0) < 0.06 and abs(s0.page_height.cm - 29.7) < 0.06
          and abs(s0.top_margin.cm - 2.54) < 0.06 and abs(s0.bottom_margin.cm - 2.54) < 0.06
          and abs(s0.left_margin.cm - 3.0) < 0.06 and abs(s0.right_margin.cm - 2.5) < 0.06)
    check("A4 页面与页边距（上下2.54/左3.0/右2.5）", ok,
          "%.1f×%.1f cm, 边距 %.2f/%.2f/%.2f/%.2f" % (s0.page_width.cm, s0.page_height.cm,
          s0.top_margin.cm, s0.bottom_margin.cm, s0.left_margin.cm, s0.right_margin.cm))

    # ---------- 2 三节页码 ----------
    secs = list(d.sections)
    fmts, starts, footers = [], [], []
    for sc in secs:
        pn = sc._sectPr.find(qn("w:pgNumType"))
        fmts.append(pn.get(qn("w:fmt")) if pn is not None else None)
        starts.append(pn.get(qn("w:start")) if pn is not None else None)
        footers.append("PAGE" in sc.footer._element.xml)
    ok = (len(secs) == 3 and fmts == ["decimal", "upperRoman", "decimal"]
          and starts == ["1", "1", "1"] and footers == [False, True, True])
    check("三节页码：封面不显示 / 前置罗马Ⅰ / 正文阿拉伯1", ok,
          "节=%d 格式=%s 起始=%s 页脚=%s" % (len(secs), fmts, starts, footers))

    # ---------- 3 正文字体字号行距 ----------
    bodies, bad = 0, []
    for p in body_par:
        t = p.text.strip()
        if not t or len(t) < 30:
            continue
        if p.style.name not in ("Normal",):
            continue
        if re.match(r"^(表|图|注|摘|关键词|Abstract|Key words|\[)", t):
            continue
        if p._p.getparent().tag == qn("w:tc"):   # 表格内
            continue
        bodies += 1
        pf = p.paragraph_format
        ls = pf.line_spacing
        ind = pf.first_line_indent
        okp = (ls is not None and abs(ls.pt - 20) < 0.3
               and ind is not None and abs(ind.pt - 24) < 0.6)
        r = p.runs[0] if p.runs else None
        if r is not None:
            okp = okp and r.font.size is not None and abs(r.font.size.pt - 12) < 0.3
        if not okp:
            bad.append((p.text[:24], ls.pt if ls else None, ind.pt if ind else None))
    check("正文：小四12pt / 固定行距20pt / 首行缩进2字符", len(bad) == 0,
          "检查 %d 段，不合规 %d 段 %s" % (bodies, len(bad), bad[:3]))

    # ---------- 4 标题字号 ----------
    hbad = []
    for p in par:
        st = p.style.name
        if st not in ("Heading 1", "Heading 2", "Heading 3"):
            continue
        want = {"Heading 1": 16, "Heading 2": 14, "Heading 3": 12}[st]
        r = p.runs[0] if p.runs else None
        if r is None or r.font.size is None or abs(r.font.size.pt - want) > 0.3:
            hbad.append((st, p.text[:20]))
    check("标题：一级16pt / 二级14pt / 三级12pt", len(hbad) == 0, "不合规 %d 处 %s" % (len(hbad), hbad[:3]))

    # ---------- 5 题注样式与位置 ----------
    caps_t = [p for p in body_par if re.match(r"^表\d+\u3000", p.text.strip())]
    caps_f = [p for p in body_par if re.match(r"^图\d+\u3000", p.text.strip())]
    st_bad = [p.text[:18] for p in caps_t if not p.style.name.startswith(("Heading 9", "标题 9"))]
    st_bad += [p.text[:18] for p in caps_f if not p.style.name.startswith(("Heading 8", "标题 8"))]
    def _bold(pp):
        if pp.runs and any(r.bold for r in pp.runs):
            return True
        return bool(pp.style.font.bold)
    bold_bad = [p.text[:18] for p in (caps_t + caps_f) if not _bold(p)]
    check("题注：表题=标题9 / 图题=标题8，且加粗", not st_bad and not bold_bad,
          "样式不符 %d、未加粗 %d" % (len(st_bad), len(bold_bad)))

    # ---------- 6 三线表 ----------
    tbad = []
    for i, t in enumerate(d.tables, 1):
        tblPr = t._tbl.tblPr
        borders = tblPr.find(qn("w:tblBorders"))
        if borders is None:
            tbad.append(i); continue
        sides = {b.tag.split("}")[1]: b.get(qn("w:val")) for b in borders}
        if sides.get("left", "none") != "none" or sides.get("right", "none") != "none" \
           or sides.get("insideV", "none") != "none" or sides.get("insideH", "none") != "none":
            tbad.append(i)
    check("表格：三线表（无竖线、无内部横线）", not tbad, "违规表号 %s" % tbad[:6])

    # ---------- 7 图宽 ----------
    wide = [(i, round(s.width.cm, 1)) for i, s in enumerate(d.inline_shapes, 1) if s.width.cm > 15.6]
    check("插图宽度 ≤ 15.6 cm（版心 15.5）", not wide, "超宽 %s" % wide[:5])

    # ---------- 8 图表编号连续 + 正文引用 ----------
    tn = [int(re.match(r"^表(\d+)", p.text.strip()).group(1)) for p in caps_t]
    fn = [int(re.match(r"^图(\d+)", p.text.strip()).group(1)) for p in caps_f]
    cont = tn == list(range(1, len(tn) + 1)) and fn == list(range(1, len(fn) + 1))
    no_cap = "\n".join(t for t in texts if not re.match(r"^[表图]\d+\u3000", t))
    def _cited(n, kind):
        if re.search(r"%s\s?%d(?!\d)" % (kind, n), no_cap):
            return True
        # 区间写法：表 5~表 8 / 图 3-7
        for m in re.finditer(r"%s\s?(\d+)\s*[~～\-]\s*%s?\s?(\d+)" % (kind, kind), no_cap):
            lo, hi = int(m.group(1)), int(m.group(2))
            if lo <= n <= hi:
                return True
        return False

    uncited = [n for n in tn if not _cited(n, "表")]
    uncited += [n for n in fn if not _cited(n, "图")]
    check("图表编号连续且全部被正文引用", cont and not uncited,
          "表%d 图%d；未引用 %s" % (len(tn), len(fn), uncited[:6]))

    # ---------- 9 目录 / 表录 / 图录 ----------
    def idx(name):
        for i, t in enumerate(texts):
            if t.replace(" ", "") == name:
                return i
        return -1
    iT, iF, iB = idx("表　　录") if idx("表　　录") >= 0 else idx("表录"), idx("图　　录"), i_body
    ok9 = iT > 0 and iF > iT and iB > iF
    n_t = sum(1 for t in texts[iT + 1:iF] if re.match(r"^表\d+\u3000", t)) if ok9 else 0
    n_f = sum(1 for t in texts[iF + 1:iB] if re.match(r"^图\d+\u3000", t)) if ok9 else 0
    placeholder = any("〔" in t for t in texts)
    ok9 = ok9 and n_t == len(tn) and n_f == len(fn) and not placeholder
    check("表录/图录条目齐全且页码已回填", ok9,
          "表录 %d/%d，图录 %d/%d，残留占位=%s" % (n_t, len(tn), n_f, len(fn), placeholder))

    # ---------- 10 中西文间距（排除参考文献/英文段） ----------
    refs = {i for i, t in enumerate(texts) if re.match(r"^\[\d+\]", t)}
    bad_sp = collections.Counter()
    samples = []
    for i, t in enumerate(texts):
        if i < i_body or i in refs or not t or re.match(r"^(Abstract|Key words)", t):
            continue
        for nm, pat in [("数值+空格+汉字", r"\d[ \t]+[\u4e00-\u9fa5]"),
                        ("汉字+空格+数值", r"[\u4e00-\u9fa5][ \t]+\d"),
                        ("字母+空格+汉字", r"[A-Za-z][ \t]+[\u4e00-\u9fa5]"),
                        ("汉字+空格+字母", r"[\u4e00-\u9fa5][ \t]+[A-Za-z]")]:
            m = re.search(pat, t)
            if m:
                bad_sp[nm] += 1
                if len(samples) < 3:
                    samples.append((nm, t[max(0, m.start() - 8):m.start() + 8]))
    check("中西文与数字间距（四类应为 0）", sum(bad_sp.values()) == 0,
          "违规 %s %s" % (dict(bad_sp), samples))

    # ---------- 11 必备要素 ----------
    need = ["摘　要", "关键词", "Abstract", "Key words", "数据可用性声明", "参 考 文 献"]
    missing = [k for k in need if not any(t.replace(" ", "") == k.replace(" ", "") or t.startswith(k) for t in texts)]
    n_ref = sum(1 for t in texts if re.match(r"^\[\d+\]", t))
    check("必备要素（摘要/关键词/英文摘要/数据可用性/参考文献）", not missing and n_ref >= 10,
          "缺失 %s；参考文献 %d 条" % (missing, n_ref))

    # ---------- 12 题注正体，仅学名可斜体 ----------
    import os as _os
    def _load_list(fname, env_name):
        import os as _os2
        cands = []
        if _os2.environ.get(env_name):
            cands.append(_os2.environ[env_name])
        _here = _os2.path.dirname(_os2.path.abspath(__file__))
        _docdir = _os2.path.dirname(_os2.path.abspath(path))
        cands += [_os2.path.join(_here, fname),
                  _os2.path.join(_docdir, "analysis", fname),
                  _os2.path.join(_docdir, fname)]
        for _c in cands:
            if _os2.path.exists(_c):
                out = set()
                for _line in open(_c, encoding="utf-8"):
                    _t = _line.strip()
                    if _t and not _t.startswith("#"):
                        out.add(_t)
                if out:
                    return out
        return set()

    _taxa = _load_list("taxa_italic.txt", "DSH_REPORT_TAXA")

    def _is_taxon(run_text):
        t = run_text.strip().strip("[]")
        return t in _taxa

    # 全文范围：正文段落 + 表格单元格
    _genes = _load_list("genes_italic.txt", "DSH_REPORT_GENES")

    def _ok_italic(txt):
        t = txt.strip().strip("[]")
        return (t in _taxa) or (t in _genes)

    it_bad = []
    _runs = []
    for pp in par:
        _runs += [(pp.text, r) for r in pp.runs]
    for tb in d.tables:
        for row in tb.rows:
            for cc in row.cells:
                for pp in cc.paragraphs:
                    _runs += [(pp.text, r) for r in pp.runs]
    for host, r in _runs:
        if r.italic and not _ok_italic(r.text):
            it_bad.append((host[:14], r.text[:14]))
    it_bad = it_bad[:5]
    stxml = z.read("word/styles.xml").decode("utf-8")
    style_italic = []
    for nm in ("heading 8", "heading 9", "标题 8", "标题 9"):
        for m in re.finditer(r'<w:style [^>]*>(?:(?!</w:style>).)*?<w:name w:val="%s"(?:(?!</w:style>).)*?</w:style>' % re.escape(nm), stxml, re.S):
            if "<w:i/>" in m.group(0):
                style_italic.append(nm)
    check("全文斜体合规（仅学名/基因可斜体；题注样式不得带 w:i）",
          not it_bad and not style_italic,
          "非学名/基因斜体 %d 处 %s；样式斜体 %s；学名 %d、基因 %d 条" %
          (len(it_bad), it_bad[:3], style_italic, len(_taxa), len(_genes)))

    # ---------- 13 品种名统一为“蛋鸡” ----------
    BREEDS = ["京粉", "海兰", "罗曼", "新杨", "京红", "农大三号", "伊莎", "海赛", "尼克", "宝万斯", "海兰褐", "海兰灰"]
    breed_hits = []
    for i, t in enumerate(texts):
        if re.match(r"^\[\d+\]", t):
            continue          # 参考文献题名不改写
        for b in BREEDS:
            if b in t:
                breed_hits.append((b, t[:20]))
                break
    for tb in d.tables:
        for row in tb.rows:
            for cc in row.cells:
                for b in BREEDS:
                    if b in cc.text:
                        breed_hits.append((b, cc.text[:20]))
    check("品种名统一（仅蛋鸡题材：不出现京粉/海兰等品系名；非蛋鸡题材不受此限）",
          not breed_hits, "命中 %d 处 %s" % (len(breed_hits), breed_hits[:3]))

    # ---------- 14 英文摘要两端对齐 ----------
    from docx.enum.text import WD_ALIGN_PARAGRAPH as _AL
    en_ps = [q for q in par if q.text.strip().startswith(("Effects of ", "Abstract:", "Key words:"))]
    en_bad = [q.text[:20] for q in en_ps if q.alignment != _AL.JUSTIFY]
    check("英文标题/摘要/关键词两端对齐", len(en_ps) >= 3 and not en_bad,
          "找到 %d 段，未两端对齐 %s" % (len(en_ps), en_bad))

    # ---------- 15 表录与图录之间换页 ----------
    def _idx(name):
        return next((i for i, t in enumerate(texts) if t.replace("\u3000", "").replace(" ", "") == name), -1)
    i_tab, i_fig = _idx("表录"), _idx("图录")
    pb_ok = False
    if i_tab > 0 and i_fig > i_tab:
        prev = par[i_fig - 1]._p
        brs = [b.get(qn("w:type")) for b in prev.findall(".//" + qn("w:br"))]
        pb_ok = "page" in brs
    check("表录与图录之间换页", pb_ok, "图录前一段换页符=%s" % pb_ok)

    # ---------- 16 目录条目点线引导（与表录同格式） ----------
    from docx.enum.text import WD_TAB_ALIGNMENT as _TA, WD_TAB_LEADER as _TL
    toc_bad = 0
    if i_tab > 0:
        for q in par[_idx("目录") + 1:i_tab]:
            _t = q.text.strip()
            if not _t or _t in ("图表索引", "目　　录"):
                continue
            stops = list(q.paragraph_format.tab_stops)
            if not any(s.alignment == _TA.RIGHT and s.leader == _TL.DOTS for s in stops):
                toc_bad += 1
    # 目录条目还须与表录同字体字号行距
    fmt_bad = []
    if i_tab > 0:
        for q in par[_idx("目录") + 1:i_tab]:
            _t = q.text.strip()
            if not _t or _t in ("图表索引", "目　　录"):
                continue
            r = next((x for x in q.runs if x.text.strip()), None)
            if r is None:
                continue
            rpr = r._element.find(qn("w:rPr"))
            rf = rpr.find(qn("w:rFonts")) if rpr is not None else None
            cn_ok = rf is not None and rf.get(qn("w:eastAsia")) == "宋体"
            sz = r.font.size.pt if r.font.size else None
            ls = q.paragraph_format.line_spacing
            ls_ok = ls is not None and abs((ls.pt if hasattr(ls, "pt") else ls) - 18) < 0.3
            ind_ok = (q.paragraph_format.first_line_indent is None or
                      abs(q.paragraph_format.first_line_indent.pt) < 0.3)
            if not (cn_ok and sz and abs(sz - 10.5) < 0.2 and not r.bold and ls_ok and ind_ok):
                fmt_bad.append((_t[:14], sz, r.bold, cn_ok, ls_ok, ind_ok))
    check("目录条目与表录同格式（点线+宋体五号+行距18pt+无缩进）",
          i_tab > 0 and toc_bad == 0 and not fmt_bad,
          "点线未设 %d 条；格式不符 %d 条 %s" % (toc_bad, len(fmt_bad), fmt_bad[:2]))

    # ---------- 17 表格不跨页 ----------
    tbl_bad = []
    for ti, tb in enumerate(d.tables, 1):
        _trs = tb.rows
        # 长表（>15 行）允许跨页：正文短表仍须整表不拆
        if len(_trs) > 15:
            continue
        for ri, _row in enumerate(_trs):
            _trPr = _row._tr.find(qn("w:trPr"))
            if _trPr is None or _trPr.find(qn("w:cantSplit")) is None:
                tbl_bad.append((ti, "cantSplit")); break
            if ri < len(_trs) - 1:
                if not all(pp.paragraph_format.keep_with_next for _c in _row.cells for pp in _c.paragraphs):
                    tbl_bad.append((ti, "keepNext")); break
    check("表格（含表题）不跨页（长表 >15 行除外）", not tbl_bad, "违规 %s" % tbl_bad[:3])

    # ---------- 18 图与图题不跨页 ----------
    fig_bad = []
    for q in body_par:
        if q._p.findall(".//" + qn("w:drawing")):
            if not (q.paragraph_format.keep_together and q.paragraph_format.keep_with_next):
                fig_bad.append(("图", q.text[:12] or "(图)"))
    for q in body_par:
        if re.match(r"^图\d+\u3000", q.text.strip()):
            if not q.paragraph_format.keep_together:
                fig_bad.append(("图题", q.text[:12]))
    check("图（含图题）不跨页", not fig_bad, "违规 %s" % fig_bad[:3])

    # ---------- 19 表题与图题格式一致 ----------
    def _cap_sig(q):
        r = next((x for x in q.runs if x.text.strip()), None)
        if r is None:
            return None
        rpr = r._element.find(qn("w:rPr"))
        col = rpr.find(qn("w:color")) if rpr is not None else None
        rf = rpr.find(qn("w:rFonts")) if rpr is not None else None
        pf = q.paragraph_format
        def _pt(v):
            return round(v.pt, 1) if hasattr(v, "pt") else v
        return (round(r.font.size.pt, 1) if r.font.size else None, bool(r.bold),
                col.get(qn("w:val")) if col is not None else None,
                rf.get(qn("w:ascii")) if rf is not None else None,
                rf.get(qn("w:eastAsia")) if rf is not None else None,
                str(q.alignment), _pt(pf.space_before), _pt(pf.space_after),
                _pt(pf.line_spacing))
    _sig_t = _cap_sig(caps_t[0]) if caps_t else None
    _sig_f = _cap_sig(caps_f[0]) if caps_f else None
    check("表题与图题格式一致（字体/字号/加粗/颜色/段前段后/行距）",
          _sig_t is not None and _sig_t == _sig_f,
          "表题=%s\n        图题=%s" % (_sig_t, _sig_f))

    # ---------- 20 分期术语 ----------
    TERM_BAD = ["产蛋鸡", "育成鸡", "青年鸡", "初产鸡", "蛋鸡后期鸡群"]
    term_hits = []
    for i, t in enumerate(texts):
        if i < i_body or re.match(r"^\[\d+\]", t):
            continue
        for b in TERM_BAD:
            if b in t:
                term_hits.append((b, t[:18]))
                break
    check("分期术语统一（产蛋后期/育成期/产蛋初期）", not term_hits,
          "命中 %d 处 %s" % (len(term_hits), term_hits[:3]))

    # ---------- 21 封面版式 ----------
    cover = [q.text.strip() for q in par[:i_body] if q.text.strip()]
    is_thesis = any("学位论文" in x for x in cover)
    is_report = any("科技报告" in x for x in cover)
    need_cover = ["——", "编 制 人", "编制单位", "年"]
    if is_thesis:
        need_cover += ["大学"]
    miss = [k for k in need_cover if not any(k in x for x in cover)]
    banned = [k for k in ("完成时间", "依据《", "数据来源") if any(k in x for x in cover)]
    ok_cover = (is_thesis or is_report) and not miss and not banned
    kind = "学位论文版" if is_thesis else ("科技报告版" if is_report else "未识别版本")
    check("封面固定版式（%s；要素齐全、无多余行，不限定题材与品种）" % kind, ok_cover,
          "缺 %s；多余 %s" % (miss, banned))

    # ---------- 22 插图有效分辨率 ----------
    try:
        import io as _io
        from PIL import Image as _Im
        px = {}
        for n in z.namelist():
            if n.startswith("word/media/"):
                try:
                    px[n.split("/")[-1]] = _Im.open(_io.BytesIO(z.read(n))).size
                except Exception:
                    pass
        low = []
        for idx, sh in enumerate(d.inline_shapes, 1):
            blip = sh._inline.graphic.graphicData.pic.blipFill.blip
            rid = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
            part = d.part.related_parts[rid]
            size = px.get(part.partname.split("/")[-1])
            if not size:
                continue
            dpi = size[0] / (sh.width.cm / 2.54)
            if dpi < 590:
                low.append((idx, round(dpi)))
        check("插图有效分辨率 ≥ 600 dpi", not low, "低于 600 dpi：%s" % low[:5])
    except Exception as e:
        check("插图有效分辨率 ≥ 600 dpi", False, "检查失败：%s" % e)

    # ---------- 23 封面上两行首行缩进 10 字符 ----------
    _cover_lines = [q for q in par[:i_body] if q.text.strip().startswith(("编 制 人", "编制单位"))]
    _ind_bad = []
    for q in _cover_lines:
        fi = q.paragraph_format.first_line_indent
        _pPr = q._p.find(qn("w:pPr"))
        _ind = _pPr.find(qn("w:ind")) if _pPr is not None else None
        chars = _ind.get(qn("w:firstLineChars")) if _ind is not None else None
        ok = (fi is not None and abs(fi.pt - 140) < 1) or (chars == "1000")
        if not ok:
            _ind_bad.append((q.text[:14], fi.pt if fi else None, chars))
    check("封面编制人/单位两行首行缩进 10 字符", len(_cover_lines) >= 2 and not _ind_bad,
          "检查 %d 行，不合规 %s" % (len(_cover_lines), _ind_bad))

    # ---------- 输出 ----------
    nfail = sum(1 for r in rows if r[0] == FAIL)
    print("=" * 68)
    print("格式检查：%s" % path)
    print("=" * 68)
    for st, nm, det in rows:
        print("[%s] %s" % (st, nm))
        if det:
            print("        %s" % det)
    print("-" * 68)
    print("共 %d 项：通过 %d，未通过 %d" % (len(rows), len(rows) - nfail, nfail))
    return 0 if nfail == 0 else 1

def _run(argv):
    out_path = None
    args = []
    i = 0
    while i < len(argv):
        if argv[i] == "--out" and i + 1 < len(argv):
            out_path = argv[i + 1]
            i += 2
            continue
        args.append(argv[i])
        i += 1
    if not args:
        print("用法: python check_format.py <报告.docx> [--out 结果文件]")
        return 2
    if out_path:
        import contextlib
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(args[0])
        text = buf.getvalue()
        with io.open(out_path, "w", encoding="utf-8") as fh:
            fh.write(text)
        sys.stdout.write(text)
        return code
    return main(args[0])


if __name__ == "__main__":
    sys.exit(_run(sys.argv[1:]))