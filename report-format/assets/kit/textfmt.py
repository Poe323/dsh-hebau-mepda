# -*- coding: utf-8 -*-
"""中文科技报告排版：数值-单位、数值-汉字、字母-汉字 的空格规范。

规则来源：GB 3100/3101（量和单位）、GB/T 15835（出版物上数字用法）、GB/T 15834（标点符号），
以及 2026-11-30 与作者确认的团队排版约定。任何新建报告都应 import 本模块并使用 cn_fmt()。
"""
import re

# SI 单位符号（数值与它们之间必须空一个半角空格）
_UNIT = (r"(?:d|h|min|s|mL|L|mg|g|kg|cm|mm|nm|μm|m|℃|Gb|Mb|kb|bp|U|mol|mmol|μmol|μL|nmol|kDa|ppm|"
         r"CFU|IU|dL|kL|mM|μM|r/min|mg/kg|g/kg|U/mL|nmol/mL|nmol/min/mL|mL/min|mg/dL|mL/kg)")

_RE_UNIT_TIGHT = re.compile(r"(\d)\s*(%s)\b" % _UNIT)          # 5d -> 5 d
_RE_UNIT_SP = re.compile(r"(\d)[ \t]{2,}(%s)\b" % _UNIT)       # 5   d -> 5 d
_RE_NUM_CN = re.compile(r"(\d)[ \t]+([\u4e00-\u9fa5])")        # 80 个 -> 80个
_RE_CN_NUM = re.compile(r"([\u4e00-\u9fa5])[ \t]+(\d)")        # 图 7 -> 图7
_RE_LATIN_CN = re.compile(r"([A-Za-z])[ \t]+([\u4e00-\u9fa5])")  # DNA 提取 -> DNA提取
_RE_CN_LATIN = re.compile(r"([\u4e00-\u9fa5])[ \t]+([A-Za-z])")  # 提取 DNA -> 提取DNA
_RE_SYM_CN = re.compile(r"([%°℃])[ \t]+([\u4e00-\u9fa5])")   # 16% 豆粕 -> 16%豆粕
_RE_PUNCT_L = re.compile(r"[ \t]+([，。；：、？！）】》,.;:%)])")
_RE_PUNCT_R = re.compile(r"([（【《(])[ \t]+")


def cn_fmt(s):
    """按团队规范规范化中英混排空格；非字符串原样返回。"""
    if not isinstance(s, str) or not s:
        return s
    out = s
    out = _RE_UNIT_SP.sub(r"\1 \2", out)       # 先压缩多余空格
    out = _RE_UNIT_TIGHT.sub(r"\1 \2", out)    # 数值与单位之间补一个空格
    out = _RE_NUM_CN.sub(r"\1\2", out)         # 数值与汉字紧贴
    out = _RE_CN_NUM.sub(r"\1\2", out)         # 汉字与数值紧贴
    out = _RE_LATIN_CN.sub(r"\1\2", out)       # 字母与汉字紧贴
    out = _RE_CN_LATIN.sub(r"\1\2", out)
    out = _RE_SYM_CN.sub(r"\1\2", out)       # 百分号/度符号与汉字紧贴
    out = _RE_PUNCT_L.sub(r"\1", out)          # 中文标点前不留空格
    out = _RE_PUNCT_R.sub(r"\1", out)          # 左括号后不留空格
    return out


if __name__ == "__main__":
    cases = [
        ("共 80 个样本，分为 6 个处理", "共80个样本，分为6个处理"),
        ("每日采食 112.76 g，饮水 20 mL，温度 25 ℃", "每日采食112.76 g，饮水20 mL，温度25 ℃"),
        ("DNA 提取后 16S rRNA 基因扩增", "DNA提取后16S rRNA基因扩增"),
        ("产蛋率 63.53%，见图 7 与表 13-1", "产蛋率63.53%，见图7与表13-1"),
        ("抽平至 29 865 reads/样本", "抽平至29 865 reads/样本"),
        ("16% 豆粕组与 12% 豆粕组", "16%豆粕组与12%豆粕组"),
        ("5d 与 20mL 应改为 5 d 与 20 mL", "5 d与20 mL应改为5 d与20 mL"),
    ]
    ok = 0
    for src, want in cases:
        got = cn_fmt(src)
        flag = "OK " if got == want else "BAD"
        ok += got == want
        print(f"{flag} {src!r} -> {got!r}" + ("" if got == want else f"  (期望 {want!r})"))
    print(f"\n{ok}/{len(cases)} passed")