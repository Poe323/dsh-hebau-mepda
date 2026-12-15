# -*- coding: utf-8 -*-
r"""DIGEST 门禁回归测试（正反用例）

背景：2026-12-12 整理 32 份笔记时，digest 门禁改了六类判定。
按 AGENTS.md §1.5.5「每类错误必有门禁，并给门禁加正反用例」，
本文件为每一类补一对用例：正常输入必须 PASS，注入故障后必须 FAIL。

覆盖：
  A1 标题层级      ## -> H2（否则「核查与存疑」找不到）
  A2 五类段落白名单 正文/符号/元信息/代码/引用
  A3 粗体与行内代码标记两侧空格
  A4 粗体内嵌套行内代码
  A5 〔DOI〕 不算占位符 / 〔待补〕 才算
  A6 代码块段落豁免 Markdown 残留检查
  A7 XML 控制字符清洗
  A8 篇目锚点识别精度（防误召回）
  A11 通用术语误召回与 exclude_ids 排除

用法： python _test_digest_gate.py
退出码 0 = 全部通过
"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

from docx import Document  # noqa: E402
from docx.enum.text import WD_LINE_SPACING  # noqa: E402
from docx.oxml import OxmlElement  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402
from docx.shared import Pt  # noqa: E402

from _anchors import load_anchors  # noqa: E402
from _digest2docx import build, norm_spacing  # noqa: E402

PY = sys.executable
GATE = os.path.join(HERE, "check_digest.py")
TMP = tempfile.mkdtemp(prefix="dgtest_")
RESULTS = []


def front(papers=1):
    return ("---\n"
            "digest_id: TEST\n"
            "title: 回归测试样本\n"
            "date: 2026-12-12\n"
            f"papers: {papers}\n"
            "pages: 10\n"
            "level: A\n"
            'level_b_ids: ""\n'
            'level_c_ids: ""\n'
            'caveats: none\n'
            "---\n\n")


def make_docx(name, body, papers=1):
    md = os.path.join(TMP, name + ".md")
    with open(md, "w", encoding="utf-8") as fh:
        fh.write(front(papers) + body)
    out = os.path.join(TMP, name + ".docx")
    build(md, out)
    return out


def gate(docx):
    r = subprocess.run([PY, GATE, docx], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    out = (r.stdout or "") + (r.stderr or "")
    items = {}
    for line in out.splitlines():
        m = re.match(r"\[(PASS|FAIL|WARN)\]\s+(.+?)(?:\s{2,}|$)", line.strip())
        if m:
            items[m.group(2).strip()] = m.group(1)
    return items, out


def expect(name, cond, detail=""):
    RESULTS.append((bool(cond), name, detail))
    print(f"[{'PASS' if cond else 'FAIL'}] {name}" + (f"　{detail}" if detail else ""))


def find(items, key):
    for k, v in items.items():
        if key in k:
            return v
    return None


# ============ 注入故障的辅助 ============

def add_body_para(docx, text, size=12, line=20, indent=24):
    d = Document(docx)
    p = d.add_paragraph()
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    p.paragraph_format.line_spacing = Pt(line)
    p.paragraph_format.first_line_indent = Pt(indent)
    r = p.add_run(text)
    r.font.size = Pt(size)
    d.save(docx)
    return docx


def break_first_para_spacing(docx):
    """把第一个正文段改成单倍行距，制造 A2 反例"""
    d = Document(docx)
    for p in d.paragraphs:
        if p.style.name == "Normal" and len(p.text.strip()) >= 20:
            p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.SINGLE
            break
    d.save(docx)
    return docx


# ============================ 用例 ============================

BASE_BODY = """## 一、批次概览

本批共精读若干篇，用于回归测试门禁的各项判定是否稳定可靠，段落长度需要超过二十个字符。

### 1.1 锚点用例（id=5458，A 级）

本研究给出若干定量结果，对本组的直接含义是可用于后续对照；本组若照搬其参数，需先确认菌株差异。综合来看，本组现有条件足以复现该工艺。

## 核查与存疑

本批无存疑项。
"""


def t_a1_heading_level():
    """A1：## 必须是 H2，否则存疑小节检测不到"""
    docx = make_docx("a1", BASE_BODY)
    d = Document(docx)
    h2 = [p.text.strip() for p in d.paragraphs if p.style.name == "Heading 2"]
    ok = any("核查与存疑" in h for h in h2)
    items, _ = gate(docx)
    expect("A1 标题层级：## 生成 Heading 2，且存疑小节能被识别",
           ok and find(items, "存疑") == "PASS",
           f"H2={h2[:3]} 门禁={find(items, '存疑')}")


def t_a2_paragraph_kinds():
    """A2：五类段落都合规；人为破坏正文行距后必须 FAIL"""
    body = BASE_BODY + """
- 项目符号段落，长度同样需要超过二十个字符以便门禁纳入检查范围，测试用。
> 引用段落写法，长度超过二十个字符，用于验证引用类白名单是否生效，测试用。

```text
code line 1
code line 2
```
"""
    docx = make_docx("a2", body)
    items, _ = gate(docx)
    pos = find(items, "段落格式") == "PASS"

    bad = make_docx("a2bad", BASE_BODY)
    break_first_para_spacing(bad)
    items2, _ = gate(bad)
    neg = find(items2, "段落格式") == "FAIL"
    expect("A2 段落白名单：正常 PASS / 破坏行距后 FAIL", pos and neg,
           f"正常={find(items, '段落格式')} 注入={find(items2, '段落格式')}")


def t_a3_bold_spacing():
    """A3：粗体含数字时两侧空格须消掉；直接写违规文本必须 FAIL"""
    body = ("## 一、概览\n\n"
            "本行验证粗体边界：本表列 **30** 篇，另有 81 篇待归入清单之中，长度足够。\n\n"
            "## 核查与存疑\n\n本批无存疑项。\n")
    docx = make_docx("a3", body)
    d = Document(docx)
    hit = [p.text for p in d.paragraphs if "30" in p.text and "篇" in p.text]
    clean = bool(hit) and ("列30篇" in hit[0]) and (" 30 " not in hit[0])
    items, _ = gate(docx)
    pos = find(items, "中西文与数字间距") == "PASS"

    bad = add_body_para(docx, "这是 30 篇的违规写法，汉字与数字之间留了空格，用于反例。")
    items2, _ = gate(bad)
    neg = find(items2, "中西文与数字间距") == "FAIL"
    expect("A3 粗体边界空格：正常 PASS / 注入空格后 FAIL", clean and pos and neg,
           f"文本={hit[0][:22] if hit else None} 门禁={find(items2, '中西文与数字间距')}")


def t_a4_nested_code():
    """A4：粗体内嵌行内代码，反引号不得残留"""
    body = ("## 一、概览\n\n"
            "**结论：现有 `urease-db` 已完整包含数据，无须再拉，说明见后。**\n\n"
            "## 核查与存疑\n\n本批无存疑项。\n")
    docx = make_docx("a4", body)
    d = Document(docx)
    txt = "\n".join(p.text for p in d.paragraphs)
    no_tick = "`" not in txt
    items, _ = gate(docx)
    expect("A4 粗体内嵌套行内代码：反引号不残留、无 Markdown 残留项 PASS",
           no_tick and find(items, "Markdown 残留") == "PASS",
           f"含反引号={not no_tick} 门禁={find(items, 'Markdown 残留')}")


def t_a5_placeholder():
    """A5：〔DOI〕算正文；〔待补〕才算占位符"""
    body_ok = ("## 一、概览\n\n"
               "该结论引自另一篇文献〔10.1002/cmdc.202500423〕，长度超过二十字符以满足取样。\n\n"
               "## 核查与存疑\n\n本批无存疑项。\n")
    docx = make_docx("a5", body_ok)
    items, _ = gate(docx)
    pos = find(items, "占位符") == "PASS"

    bad = add_body_para(docx, "此处有一个真正的中文方括号占位符〔待补〕，应被判失败。")
    items2, _ = gate(bad)
    neg = find(items2, "占位符") == "FAIL"
    expect("A5 〔DOI〕不算占位符 / 〔待补〕算", pos and neg,
           f"DOI例={find(items, '占位符')} 待补例={find(items2, '占位符')}")


def t_a6_code_fence_exempt():
    """A6：代码块内的 ** 与反引号不参与残留检查"""
    body = ("## 一、概览\n\n正文段落长度需要超过二十个字符，用于满足检查器的取样门槛要求。\n\n"
            "```text\n"
            "**not bold** and `not code` inside fence\n"
            "| a | b |\n"
            "```\n\n"
            "## 核查与存疑\n\n本批无存疑项。\n")
    docx = make_docx("a6", body)
    items, _ = gate(docx)
    expect("A6 代码块豁免：围栏内符号不触发残留检查",
           find(items, "Markdown 残留") == "PASS",
           f"门禁={find(items, 'Markdown 残留')}")


def t_a7_ctrl_chars():
    """A7：控制字符必须被清洗，不得让文档生成崩溃"""
    raw = "标题含\x00控制字符\x07的样本"
    cleaned = norm_spacing(raw)
    ok_clean = ("\x00" not in cleaned) and ("\x07" not in cleaned)
    body = ("## 一、概览\n\n本段用于验证控制字符清洗是否生效，长度超过二十个字符。\n\n"
            "## 核查与存疑\n\n本批无存疑项。\n")
    docx = make_docx("a7", body)
    # 直接把真实库中含控制字符的标题情形模拟到 run 上
    d = Document(docx)
    p = d.add_paragraph()
    p.paragraph_format.line_spacing_rule = WD_LINE_SPACING.EXACTLY
    p.paragraph_format.line_spacing = Pt(20)
    p.paragraph_format.first_line_indent = Pt(24)
    r = p.add_run(norm_spacing(raw))
    r.font.size = Pt(12)
    d.save(docx)
    items, _ = gate(docx)
    expect("A7 XML 控制字符清洗：生成不崩溃且无异常字符",
           ok_clean and find(items, "中西文与数字间距") in ("PASS", "FAIL"),
           f"清洗后={cleaned!r}")


def t_a8_anchor_precision():
    """A8：锚点识别精度——只提菌名不得误召回；显式 id 必命中"""
    noise = ("本文讨论 Bacillus subtilis 与 Bacillus amyloliquefaciens 的一般特性，"
             "并提及一些芽孢杆菌属的常见现象，用于检验误召回防护是否有效。")
    a_noise = load_anchors(noise)
    ok_noise = len(a_noise) <= 2

    signal = "### 1.1 菜粕氮源的脂肽发酵研究（id=5458，A 级）"
    a_sig = load_anchors(signal)
    ok_sig = any(r[1] == 5458 for r in a_sig)
    expect("A8 锚点识别：纯菌名不误召回 / id=5458 精确命中",
           ok_noise and ok_sig,
           f"噪声命中={len(a_noise)} 显式命中={[r[1] for r in a_sig]}")


def t_a9_pipe_false_positive():
    """A9：正文讲正则含 | 不得误判；行首表格行必须判残留"""
    body = ("## 一、概览\n\n"
            "规则里写 GB/T|GB\\s?\\d{4,}|国家标准 会误杀引用标准的真论文，本段长度足够。\n\n"
            "## 核查与存疑\n\n本批无存疑项。\n")
    docx = make_docx("a9", body)
    items, _ = gate(docx)
    pos = find(items, "Markdown 残留") == "PASS"

    bad = add_body_para(docx, "| 列一 | 列二 | 列三 | 列四 | 列五 |")   # 需 >=20 字符才进门禁取样
    items2, _ = gate(bad)
    neg = find(items2, "Markdown 残留") == "FAIL"
    expect("A9 竖线判定：正则不误判 / 表格行判残留", pos and neg,
           f"正则例={find(items, 'Markdown 残留')} 表格行例={find(items2, 'Markdown 残留')}")


def t_a10_title_bold():
    """A10：标题内的 ** 必须被处理为加粗而非残留（含控制字符清洗）"""
    md = os.path.join(TMP, "a10.md")
    with open(md, "w", encoding="utf-8") as fh:
        fh.write(front(1).replace("title: 回归测试样本",
                                  "title: 精读批次：**Nature Reviews 2026** 全文精读")
                 + "## 一、概览\n\n本段用于验证标题中的粗体标记是否被正确处理，长度足够。\n\n"
                   "## 核查与存疑\n\n本批无存疑项。\n")
    out = os.path.join(TMP, "a10.docx")
    build(md, out)
    d = Document(out)
    head = d.paragraphs[0].text
    bold_ok = any(r.bold for r in d.paragraphs[0].runs)
    items, _ = gate(out)
    expect("A10 标题粗体：** 转加粗、无残留",
           head and ("**" not in head) and bold_ok and find(items, "Markdown 残留") == "PASS",
           f"标题={head[:26]!r} 加粗={bold_ok}")


def t_a11_term_collision_exclude():
    """A11：通用术语误召回须能用 exclude_ids 排除（正例排除、反例不排除）"""
    text = ("本文反复出现脲酶抑制剂与酶抑制剂这两个通用术语，用于检验标题四字重合"
            "是否会误召回无关文献（id=4110 不在本批精读范围内）。")
    raw = load_anchors(text)
    has_noise = any(r[1] == 4110 for r in raw)

    excl = load_anchors(text, exclude={"4110"})
    ok_excl = not any(r[1] == 4110 for r in excl)
    expect("A11 术语重合误召回：可复现 / exclude_ids 可排除",
           has_noise and ok_excl,
           f"未排除={[r[1] for r in raw]} 排除后={[r[1] for r in excl]}")

    md = os.path.join(TMP, "a11.md")
    with open(md, "w", encoding="utf-8") as fh:
        fh.write(front(1).replace("level: A\n", "level: A\nexclude_ids: 4110\n")
                 + "## 一、概览\n\n" + text + "\n\n"
                   "## 核查与存疑\n\n"
                   "本批未读该文献，仅因术语重合被匹配，故在前置元数据中排除。\n")
    out = os.path.join(TMP, "a11.docx")
    build(md, out)
    d = Document(out)
    ids = [r.cells[1].text for r in d.tables[1].rows[1:]]
    expect("A11 前置元数据 exclude_ids 生效：清单不含 4110",
           "4110" not in ids, f"清单={ids}")


def t_full_pass():
    """综合：正常样本应全部通过（除 WARN）"""
    docx = make_docx("full", BASE_BODY)
    items, out = gate(docx)
    nf = sum(1 for v in items.values() if v == "FAIL")
    expect("综合：正常样本 FAIL = 0", nf == 0, f"FAIL 项 {nf}")


def main():
    print("=" * 70)
    print("DIGEST 门禁回归测试")
    print("=" * 70)
    for fn in (t_a1_heading_level, t_a2_paragraph_kinds, t_a3_bold_spacing,
               t_a4_nested_code, t_a5_placeholder, t_a6_code_fence_exempt,
               t_a7_ctrl_chars, t_a8_anchor_precision,
               t_a9_pipe_false_positive, t_a10_title_bold,
               t_a11_term_collision_exclude, t_full_pass):
        try:
            fn()
        except Exception as e:
            expect(fn.__name__, False, f"异常 {type(e).__name__}: {e}")
    ok = sum(1 for r in RESULTS if r[0])
    print("=" * 70)
    print(f"共 {len(RESULTS)} 项：通过 {ok}，失败 {len(RESULTS) - ok}")
    return 0 if ok == len(RESULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
