# -*- coding: utf-8 -*-
r"""DIGEST 笔记门禁（16 项）

用法： python check_digest.py 文件.docx
退出码 0 = 全部通过

设计依据：digest/DIGEST格式规范.md
核心不是查格式，而是查「证据等级有没有虚标」：
    C 级（只读题录）的篇目，其所在段落不得出现定量表述。
"""
import re
import sys
import zipfile

from docx import Document
from docx.oxml.ns import qn

ROWS = []
PASS, FAIL, WARN = "PASS", "FAIL", "WARN"


def check(name, ok, detail=""):
    ROWS.append((PASS if ok else FAIL, name, detail))


def warn(name, ok, detail=""):
    ROWS.append((PASS if ok else WARN, name, detail))


# 定量表述：数字 + 单位 / 百分比
QUANT = re.compile(r"\d+(?:\.\d+)?\s*(?:%|‰|mg/L|g/L|mg/kg|U/mL|U/g|U/mg|μg/mL|"
                   r"μmol|mmol|μM|mM|mg|g|kg|mL|L|℃|h|min|d|倍|株|个|页|nm|"
                   r"埃|摩|毫摩|微摩|克|毫克|升)", re.I)


def main(path):
    d = Document(path)
    z = zipfile.ZipFile(path)
    par = d.paragraphs
    texts = [p.text.strip() for p in par]
    full = "\n".join(texts)

    # ---------- 1 页面 ----------
    s0 = d.sections[0]
    ok = (abs(s0.page_width.cm - 21.0) < 0.06 and abs(s0.page_height.cm - 29.7) < 0.06
          and abs(s0.top_margin.cm - 2.54) < 0.06 and abs(s0.bottom_margin.cm - 2.54) < 0.06
          and abs(s0.left_margin.cm - 3.0) < 0.06 and abs(s0.right_margin.cm - 2.5) < 0.06)
    check("A4 页面与页边距（上下2.54/左3.0/右2.5）", ok,
          "%.1f×%.1f cm, %.2f/%.2f/%.2f/%.2f" % (s0.page_width.cm, s0.page_height.cm,
                                                 s0.top_margin.cm, s0.bottom_margin.cm,
                                                 s0.left_margin.cm, s0.right_margin.cm))

    # ---------- 2 单节 + 页脚页码 ----------
    secs = list(d.sections)
    fp = secs[0].footer
    has_page = "PAGE" in fp._element.xml
    centered = bool(fp.paragraphs) and fp.paragraphs[0].alignment is not None and \
        int(fp.paragraphs[0].alignment) == 1
    check("单节 + 页脚居中阿拉伯页码", len(secs) == 1 and has_page and centered,
          "节数=%d 页码域=%s 居中=%s" % (len(secs), has_page, centered))

    # ---------- 3 段落格式：允许四类段落（正文/项目符号/元信息/代码） ----------
    BODY, BULLET, META, CODE, QUOTE = "body", "bullet", "meta", "code", "quote"
    bad, nb = [], 0
    kinds = {BODY: 0, BULLET: 0, META: 0, CODE: 0, QUOTE: 0}
    for p in par:
        t = p.text.strip()
        if not t or len(t) < 20 or p.style.name != "Normal":
            continue
        if p._p.getparent().tag == qn("w:tc"):
            continue
        nb += 1
        pf = p.paragraph_format
        ls = pf.line_spacing
        ind = pf.first_line_indent
        left = pf.left_indent
        ls_pt = ls.pt if hasattr(ls, "pt") else None
        single = (ls_pt is None)
        ind_pt = ind.pt if hasattr(ind, "pt") else 0.0
        left_pt = left.pt if hasattr(left, "pt") else 0.0
        r = p.runs[0] if p.runs else None
        sz = r.font.size.pt if (r is not None and r.font.size is not None) else None

        kind = None
        if (ls_pt is not None and abs(ls_pt - 20) < 0.3 and abs(ind_pt - 24) < 0.6
                and sz is not None and abs(sz - 12) < 0.3):
            kind = BODY
        elif (ls_pt is not None and abs(ls_pt - 20) < 0.3 and ind_pt < 0
              and abs(left_pt - 24) < 1 and sz is not None and abs(sz - 12) < 0.3):
            kind = BULLET
        elif (ls_pt is not None and abs(ls_pt - 16) < 0.3 and abs(ind_pt) < 0.3
              and sz is not None and abs(sz - 10.5) < 0.3):
            kind = META
        elif single and abs(ind_pt) < 0.3 and sz is not None and abs(sz - 10.5) < 0.3:
            kind = CODE
        elif (ls_pt is not None and abs(ls_pt - 20) < 0.3 and abs(ind_pt) < 0.3
              and abs(left_pt - 24) < 1 and sz is not None and abs(sz - 11) < 0.3):
            kind = QUOTE
        if kind:
            kinds[kind] += 1
        else:
            bad.append((t[:20], ls_pt, ind_pt, sz))
    check("段落格式：正文/项目符号/元信息/代码 四类均合规", not bad,
          "检查 %d 段（正文%d 符号%d 元信息%d 代码%d 引用%d），不合规 %d 例 %s"
          % (nb, kinds[BODY], kinds[BULLET], kinds[META], kinds[CODE], kinds[QUOTE],
             len(bad), bad[:2]))

    # ---------- 4 标题字号 ----------
    hb = []
    for p in par:
        if p.style.name not in ("Heading 1", "Heading 2", "Heading 3"):
            continue
        want = {"Heading 1": 16, "Heading 2": 14, "Heading 3": 12}[p.style.name]
        r = p.runs[0] if p.runs else None
        if r is None or r.font.size is None or abs(r.font.size.pt - want) > 0.3:
            hb.append((p.style.name, p.text[:16]))
    check("标题：一级16pt / 二级14pt / 三级12pt", not hb, "不合规 %d %s" % (len(hb), hb[:2]))

    # ---------- 5 批次信息表 ----------
    info = {}
    ok5 = False
    if d.tables:
        t0 = d.tables[0]
        for row in t0.rows:
            cells = [c.text.strip() for c in row.cells]
            if len(cells) >= 2:
                info[cells[0]] = cells[1]
        ok5 = ("批次" in info) and ("篇数" in info)
    check("批次信息表存在（由前置元数据注入）", ok5,
          "字段=%s" % list(info.keys())[:6])

    # ---------- 6 篇数为正整数 ----------
    n_papers = 0
    try:
        n_papers = int(re.sub(r"[^\d]", "", info.get("篇数", "0")) or 0)
    except Exception:
        n_papers = 0
    check("篇数为正整数", n_papers > 0, "篇数=%s" % info.get("篇数", "缺失"))

    # 往期笔记标记：决定下列若干项是判失败还是降为警告
    legacy = str(info.get("来源", "")).find("往期笔记") >= 0

    # ---------- 6.5~6.7 篇目清单回库核对 ----------
    import os as _os
    import sqlite3 as _sql
    _db = _os.environ.get("LIT_KB_DB") or _os.path.join(
        _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))), "kb", "kb.sqlite")
    anchors = []
    if len(d.tables) >= 2:
        t2 = d.tables[1]
        hdr = [c.text.strip() for c in t2.rows[0].cells] if t2.rows else []
        if "库内 id" in hdr:
            i_id = hdr.index("库内 id")
            i_tt = hdr.index("标题") if "标题" in hdr else 2
            for row in t2.rows[1:]:
                cells = [c.text.strip() for c in row.cells]
                if len(cells) <= max(i_id, i_tt):
                    continue
                if not cells[i_id].isdigit():
                    continue
                anchors.append((int(cells[i_id]), cells[i_tt]))

    if legacy and not anchors:
        warn("篇目清单存在（往期笔记无锚点，降为警告）", False,
             "未从正文回查到库内篇目，需人工补 id=")
    else:
        check("篇目清单存在（表2，含库内 id 与 DOI）", len(anchors) > 0,
              "识别 %d 篇" % len(anchors))
    if anchors:
        lib = {}
        try:
            conn = _sql.connect(_db)
            for rid, title in conn.execute("SELECT id, title FROM lib"):
                lib[rid] = title or ""
            conn.close()
            db_ok = True
        except Exception as e:
            db_ok = False
            check("知识库可读（回库核对前提）", False, str(e)[:60])

        if db_ok:
            miss = [rid for rid, _ in anchors if rid not in lib]
            check("篇目清单每行 id 均可在库中查到", not miss,
                  "%d 行，缺失 %s" % (len(anchors), miss[:4]))

            def _norm(s):
                return re.sub(r"\s+", "", s or "")

            bad_tt = []
            for rid, shown in anchors:
                if rid not in lib:
                    continue
                a = _norm(shown)
                b = _norm(lib[rid])
                # 显示标题可能是库内标题的截断，取较短者按 4 字窗口比对
                short, long_ = (a, b) if len(a) <= len(b) else (b, a)
                hit = any(short[i:i + 4] in long_
                          for i in range(max(0, len(short) - 3)))
                if not hit and len(short) >= 4:
                    bad_tt.append((rid, shown[:24]))
            check("篇目清单标题与库内标题一致（≥4 字重合）", not bad_tt,
                  "不一致 %s" % bad_tt[:3])

            if len(anchors) < n_papers:
                warn("篇目清单篇数与声明一致", False,
                     "清单 %d 篇 < 声明 %d 篇，请给未锚定的篇目补 id=" % (len(anchors), n_papers))
            else:
                check("篇目清单篇数与声明一致", True,
                      "清单 %d 篇，声明 %d 篇" % (len(anchors), n_papers))


    # ---------- 7 含「本组」判断（往期笔记降为警告） ----------
    legacy = str(info.get("来源", "")).find("往期笔记") >= 0
    n_bz = full.count("本组")
    if legacy:
        warn("含「本组」判断（往期笔记降为警告）", n_bz >= 3, "出现 %d 次" % n_bz)
    else:
        check("含「本组」判断（≥3 处）", n_bz >= 3, "出现 %d 次" % n_bz)

    # ---------- 8 存疑小节 ----------
    h2 = [p.text.strip() for p in par if p.style.name == "Heading 2"]
    ok8 = any(re.search(r"存疑|核查|备注|说明", h) for h in h2)
    check("含存疑/核查/备注小节", ok8, "H2=%s" % [h[:12] for h in h2][:8])

    # ---------- 9 无占位符 ----------
    # 〔…〕 只有内容像占位词时才算占位符；〔10.1002/…〕 是中文括号里的 DOI，属正文
    ph = []
    for k in ("TODO", "XXX", "待补", "FIXME"):
        if k in full:
            ph.append(k)
    for m in re.finditer(r"〔([^〕]{0,12})〕", full):
        if re.fullmatch(r"[\s\dA-Za-z_./\-]*", m.group(1)) and not re.search(r"[A-Za-z]{4,}", m.group(1)):
            ph.append("〔%s〕" % m.group(1))
        elif re.search(r"待补|页码|日期|数值|占位|N|XX", m.group(1)):
            ph.append("〔%s〕" % m.group(1))
    check("无占位符残留", not ph, "命中 %s" % ph[:3])

    # ---------- 10 三线表 ----------
    tb_bad = []
    for i, t in enumerate(d.tables, 1):
        bd = t._tbl.tblPr.find(qn("w:tblBorders"))
        if bd is None:
            tb_bad.append(i); continue
        sd = {b.tag.split("}")[1]: b.get(qn("w:val")) for b in bd}
        if any(sd.get(k, "none") != "none" for k in ("left", "right", "insideV", "insideH")):
            tb_bad.append(i)
    check("表格为三线表（无竖线、无内部横线）", not tb_bad, "违规表号 %s" % tb_bad[:5])

    # ---------- 11 表题 ----------
    caps = [p for p in par if re.match(r"^表\d+\u3000", p.text.strip())]
    check("每个表有题注（表N　…）", len(caps) >= len(d.tables),
          "表 %d 个，题注 %d 个" % (len(d.tables), len(caps)))

    # ---------- 12 中西文间距 ----------
    refs = {i for i, t in enumerate(texts) if re.match(r"^\[\d+\]", t)}
    bad_sp = []
    for i, t in enumerate(texts):
        if i in refs or not t:
            continue
        for nm, pat in [("数值+空格+汉字", r"\d[ \t]+[\u4e00-\u9fa5]"),
                        ("汉字+空格+数值", r"[\u4e00-\u9fa5][ \t]+\d"),
                        ("字母+空格+汉字", r"[A-Za-z][ \t]+[\u4e00-\u9fa5]"),
                        ("汉字+空格+字母", r"[\u4e00-\u9fa5][ \t]+[A-Za-z]")]:
            if re.search(pat, t):
                bad_sp.append((nm, t[:24]))
                break
    check("中西文与数字间距（应为 0）", not bad_sp, "违规 %d 处 %s" % (len(bad_sp), bad_sp[:2]))

    # ---------- 13 ★★★ 分级未失效 ----------
    n3 = full.count("★★★")
    thr = max(3, int(n_papers * 1.5))
    warn("★★★ 分级未失效（≤ 篇数×1.5）", n3 <= thr,
         "★★★ %d 处，阈值 %d（篇数 %d）" % (n3, thr, n_papers))

    # ---------- 14 Markdown 残留 ----------
    # 代码块段落按设计保留原文，不参与残留检查
    code_texts = set()
    for p in par:
        if p.style.name != "Normal" or p._p.getparent().tag == qn("w:tc"):
            continue
        ls = p.paragraph_format.line_spacing
        sz = p.runs[0].font.size.pt if (p.runs and p.runs[0].font.size) else None
        if (not hasattr(ls, "pt")) and sz is not None and abs(sz - 10.5) < 0.3:
            code_texts.add(p.text.strip())
    left = []
    for t in texts:
        if len(t) < 20 or t in code_texts:
            continue
        # 「|」只在表格行特征时才算残留：行首为 | 且至少两个 |
        # 否则会误判正文里讲正则的句子（如 EXCLUDE 里的 GB/T|GB\d{4,}）
        pipe_row = t.lstrip().startswith("|") and t.count("|") >= 2
        if "**" in t or re.search(r"`[^`]+`", t) or pipe_row:
            left.append(t[:26])
    check("无 Markdown 残留（**、`、|）", not left, "%d 处 %s" % (len(left), left[:2]))

    # ---------- 15 C 级 id 出现在正文 ----------
    c_raw = info.get("仅读题录", "")
    c_ids = [x for x in re.split(r"[,，;；、\s]+", c_raw) if x.strip()]
    missing = [x for x in c_ids if x not in full]
    check("声明的 C 级篇目在正文出现", not missing,
          "声明 %d 个，缺失 %s" % (len(c_ids), missing[:3]))

    # ---------- 16 ★ C 级所在段不得含定量表述 ----------
    viol = []
    paras = [t for t in texts if t]
    for cid in c_ids:
        for t in paras:
            if cid in t and QUANT.search(t):
                viol.append((cid, t[:34]))
                break
    check("C 级篇目所在段不含定量表述（防只读题录却写数据）", not viol,
          "违规 %s" % viol[:3])

    # ---------- 输出 ----------
    nf = sum(1 for r in ROWS if r[0] == FAIL)
    nw = sum(1 for r in ROWS if r[0] == WARN)
    print("=" * 68)
    print("DIGEST 笔记门禁：%s" % path)
    print("=" * 68)
    for st, nm, det in ROWS:
        print("[%s] %s" % (st, nm))
        if det:
            print("        %s" % det)
    print("-" * 68)
    print("共 %d 项：通过 %d，警告 %d，未通过 %d" %
          (len(ROWS), len(ROWS) - nf - nw, nw, nf))
    return 0 if nf == 0 else 1


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python check_digest.py 文件.docx")
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
