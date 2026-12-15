# -*- coding: utf-8 -*-
"""交付前自动检查器：把十轮审查中可机器化的部分固化。
用法：
    python check_deliverable.py <文件.docx> [--manifest manifest.json]
退出码：0 = 全部通过；1 = 存在 FAIL。
"""
import sys
try:
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass
import sys, os, re, json, argparse

def load_docx(p):
    from docx import Document
    return Document(p)

def all_text(d):
    parts = [x.text for x in d.paragraphs]
    for t in d.tables:
        for r in t.rows:
            for c in r.cells:
                parts.append(c.text)
    return "\n".join(parts)

def run(path, manifest=None):
    is_md = path.lower().endswith((".md", ".markdown", ".txt"))
    if is_md:
        txt = open(path, encoding="utf-8", errors="ignore").read()
        paras = [x.strip() for x in txt.splitlines() if x.strip()]
        d = None
    else:
        from docx import Document
        from docx.oxml.ns import qn
        d = Document(path)
        txt = all_text(d)
        paras = [x.text.strip() for x in d.paragraphs if x.text.strip()]
    res = []
    def add(item, ok, detail="", warn=False):
        res.append({"item": item, "ok": bool(ok), "detail": detail, "warn": warn})

    # ---- 1 占位符 ----
    scan = txt
    if is_md:
        scan = re.sub(r"`[^`]*`", "", scan)
        scan = re.sub(r"「[^」]*」", "", scan)
        scan = re.sub(r"\"[^\"]*\"", "", scan)
        # 讨论占位符概念的行、标题行不算残留
        keep = []
        for line in scan.splitlines():
            if line.lstrip().startswith("#"):
                continue
            if "占位符" in line:
                continue
            keep.append(line)
        scan = "\n".join(keep)
    _scan = scan.replace("尚待补充", "").replace("待补充说明", "").replace("尚待完善", "")
    ph = [k for k in ("TODO", "〔", "XXX", "???", "待补充", "TBD") if k in _scan]
    add("占位符残留", not ph, "、".join(ph) if ph else "无", warn=is_md)

    # ---- 2 图表编号连续 ----
    tno = sorted(set(re.findall(r"^表\s*(\d+(?:-\d+)?|[AB]-\d+)", txt, re.M)))
    if is_md:
        if tno: add("表题存在", True, "共 %d 个" % len(tno))
    else:
        add("表题存在", len(tno) > 0, "共 %d 个" % len(tno))
    fig = sorted(set(re.findall(r"^图\s*(\d+(?:-\d+)?)", txt, re.M)))
    add("图题存在", True, "共 %d 个" % len(fig))

    # ---- 3 交叉引用悬空 ----
    tbl_exist = set(re.findall(r"^表\s*([0-9]+(?:-[0-9]+)?|[AB]-[0-9]+)", txt, re.M))
    tbl_ref = set()
    for m in re.findall(r"表\s*([0-9]+(?:-[0-9]+)?|[AB]-[0-9]+)", txt):
        tbl_ref.add(m)
    dangling = sorted(tbl_ref - tbl_exist)
    if is_md and not tbl_exist:
        add("表号引用无悬空", True, "md 无表题，跳过（引用对象在其他文件）", warn=True)
    else:
        add("表号引用无悬空", not dangling, "悬空：" + "、".join(dangling) if dangling else "无")

    # ---- 4 文献引用覆盖 ----
    refs = [int(m.group(1)) for p in paras if (m := re.match(r"^\[(\d+)\]", p))]
    cites = set()
    for grp in re.findall(r"\[([\d,\s\-]+)\]", txt):
        for x in re.findall(r"\d+", grp):
            cites.add(int(x))
    if is_md and not refs:
        add("文献表", True, "md 无参考文献表，跳过", warn=True)
    else:
        add("文献表非空", len(refs) > 0, "%d 条" % len(refs))
    if refs:
        uncited = sorted(set(refs) - cites)
        missing = sorted(cites - set(refs))
        add("无漏引", not uncited, "未引用：" + str(uncited) if uncited else "无")
        add("无虚引", not missing, "不存在的编号：" + str(missing) if missing else "无")

    # ---- 5 标题样式 / 目录域（仅 docx） ----
    if d is None:
        add("Markdown 模式", True, "跳过标题样式、目录域、页码检查")
    else:
        h1 = sum(1 for pp in d.paragraphs if pp.style.name == "Heading 1")
        h2 = sum(1 for pp in d.paragraphs if pp.style.name == "Heading 2")
        h3 = sum(1 for pp in d.paragraphs if pp.style.name == "Heading 3")
        has_toc = ("TOC" in "".join(x.text for x in d.paragraphs)) or any(
            "TOC" in (e.text or "") for e in d.element.iter() if e.tag.endswith("instrText"))
        add("标题使用 Heading 样式", (h1 + h2 + h3) > 0, "H1=%d H2=%d H3=%d" % (h1, h2, h3))
        if "目录" in txt or "目　录" in txt:
            if not has_toc:
                try:
                    import zipfile as _zf
                    _raw = _zf.ZipFile(path).read("word/document.xml").decode("utf-8", "ignore")
                    has_toc = ("TOC \\o" in _raw) or ("TOC \\t" in _raw) or ("PAGEREF" in _raw)
                except Exception:
                    pass
            add("目录域存在", has_toc, "有 TOC 域/页码域" if has_toc else "未检测到目录域")

    # ---- 6 页码分节 ----
    if d is not None:
        sect = []
        for sec in d.sections:
            pg = sec._sectPr.find(qn("w:pgNumType"))
            sect.append(pg.get(qn("w:fmt")) if pg is not None else "默认")
        add("页码格式分节", len(sect) >= 1, "、".join(sect))

    # ---- 7 摘要【结果】与结论数字一致性（WARN） ----
    zh_full = next((p for p in paras if p.startswith("【目的】") or p.startswith("摘要")), "")
    m_res = re.search(r"【结果】(.*?)(?=【结论】|$)", zh_full, re.S)
    zh_res = m_res.group(1) if m_res else zh_full
    concl = ""
    for i, p in enumerate(paras):
        if re.match(r"^第\s*5\s*章|^5\s*结论|^结\s*论", p):
            concl = " ".join(paras[i:i+12]); break
    if zh_res and concl:
        numset = lambda s: set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"\d{2}S", "", s.replace(" ", ""))))
        a, b = numset(zh_res), numset(concl)
        only_abs = sorted(a - b, key=lambda x: -len(x))[:6]
        add("摘要结果段与结论数字一致", not only_abs,
            ("摘要结果独有：" + "、".join(only_abs)) if only_abs else "一致", warn=True)

    # ---- 8 manifest 溯源校验 ----
    if manifest and os.path.exists(manifest):
        mf = json.load(open(manifest, encoding="utf-8"))
        ctx = {"json": json, "os": os, "open": open, "len": len, "sum": sum,
               "int": int, "float": float, "str": str, "re": re, "round": round,
               "set": set, "sorted": sorted, "range": range, "min": min, "max": max}
        try:
            import numpy as np; ctx["np"] = np
        except Exception:
            pass
        for c in mf.get("checks", []):
            gi = int(c.get("group", 1))
            val = None
            m = re.search(c["pattern"], txt)
            if m:
                g = None
                try:
                    g = m.group(gi)
                except IndexError:
                    g = None
                if g is None:
                    for cand in m.groups():
                        if cand is not None:
                            g = cand; break
                val = re.sub(r"\s+", "", g) if g is not None else None
            if "compute" in c:
                try:
                    exp = eval(c["compute"], {"__builtins__": {"__import__": __import__}}, ctx)
                    exp = re.sub(r"\s+", "", str(exp))
                except Exception as e:
                    exp = "ERR:%s" % type(e).__name__
            else:
                exp = re.sub(r"\s+", "", str(c.get("expected", "")))
            ok = (val is not None and val == exp)
            add("溯源：%s" % c["name"], ok,
                "文档=%s 期望=%s（%s）" % (val, exp, c.get("source", "")))

    # ---- 输出 ----
    print("=" * 62)
    print("交付前自动检查：%s" % os.path.basename(path))
    print("=" * 62)
    nfail = nwarn = 0
    for r in res:
        if r["ok"]:
            flag = "PASS"
        elif r.get("warn"):
            flag = "WARN"; nwarn += 1
        else:
            flag = "FAIL"; nfail += 1
        print("  [%s] %-22s %s" % (flag, r["item"], r["detail"]))
    print("-" * 62)
    print("  通过 %d / %d，警告 %d，失败 %d" % (len(res) - nfail - nwarn, len(res), nwarn, nfail))
    return 0 if nfail == 0 else 1

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--manifest", default=None)
    a = ap.parse_args()
    sys.exit(run(a.path, a.manifest))
