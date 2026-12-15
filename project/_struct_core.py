# -*- coding: utf-8 -*-
r"""pick_nums 的改进版：按"定量强度"给句子打分，跳过前序页

评分规则（越大越像结果句）：
  +4  含 IC50/Ki/MIC/EC50/抑菌圈
  +3  含 抑制率/降解率/产率/得率/水解度/酶活/比活/存活率/回收率/脱色率
  +2  含 提高/降低/增加/减少 + 数字+%
  +2  含 显著/极显著 + 数字
  +1  仅含数字+单位
  -2  含 参考文献/年，/等人/专利/申请号/公布号/权利要求/说明书（前序特征）
  -1  含 http/www/doi
只保留 score>=2 的句子。
"""
import re
from collections import Counter

STOP = set("的 了 在 与 和 及 对 中 为 是 以 等 有 其 这 从 到 由 而 上 下 也 不 之 或 并 "
           "通过 进行 研究 结果 方法 表明 显著 提高 增加 降低 影响 分析 试验 处理 组 "
           "中图分类号 文献标志码 文章编号 收稿日期 基金项目 作者简介 第 卷 期".split())

NUMUNIT = re.compile(
    r"\d+(?:\.\d+)?\s*(?:%|‰|mg/L|g/L|mg/kg|U/mL|U/g|U/mg|μg/mL|μmol|mmol|"
    r"mg|g|kg|mL|L|℃|h|min|d|倍|株|个|CFU)", re.I)

STRONG_A = re.compile(r"IC\s*50|IC50|EC\s*50|Ki\b|Km\b|MIC\b|抑菌圈", re.I)
STRONG_B = re.compile(r"抑制率|降解率|脱色率|产率|得率|水解度|酶活|比活|存活率|"
                      r"回收率|清除率|转化率|减排率|降低率")
CHANGE = re.compile(r"(提高|降低|增加|减少|下降|上升|增幅|降幅)")
SIGNIF = re.compile(r"显著|极显著|P\s*[<≤]")
BAD = re.compile(r"参考文献|权利要求|申请号|公布号|授权公告|说明书|"
                 r"http|www\.|doi|\(19|\(20|等人|\[0\d{3}\]")


def score_sentence(s):
    """返回定量强度评分"""
    if not NUMUNIT.search(s) and not STRONG_A.search(s):
        return -99
    sc = 0
    if STRONG_A.search(s):
        sc += 4
    if STRONG_B.search(s):
        sc += 3
    if CHANGE.search(s) and re.search(r"\d+(?:\.\d+)?\s*%", s):
        sc += 2
    if SIGNIF.search(s):
        sc += 2
    if NUMUNIT.search(s):
        sc += 1
    if BAD.search(s):
        sc -= 2
    # 过长过短的句子降权
    if len(s) < 16:
        sc -= 1
    if len(s) > 180:
        sc -= 1
    return sc


def pick_nums_best(txt, n=5, skip_head=1200):
    """跳过前序页后，按评分取前 n 条（保持原文顺序）"""
    body = txt[skip_head:] if len(txt) > skip_head * 2 else txt
    sents = re.split(r"(?<=[。；.!?])\s*|\n", body)
    scored = []
    seen = set()
    for idx, s in enumerate(sents):
        s = s.strip()
        if len(s) < 14:
            continue
        k = s[:34]
        if k in seen:
            continue
        seen.add(k)
        sc = score_sentence(s)
        if sc >= 2:
            scored.append((sc, idx, s))
    scored.sort(key=lambda x: (-x[0], x[1]))
    top = sorted(scored[:n], key=lambda x: x[1])
    return [s for _, _, s in top]


def pick_concl(txt):
    for pat in (r"(结\s*论|CONCLUSION|Conclusion)[：:]?(.{40,600})",
                r"(结果与讨论|结果分析)[：:]?(.{40,600})"):
        m = re.search(pat, txt)
        if m:
            return re.sub(r"\s+", " ", m.group(2))[:400]
    return ""


def kw(txt, n=8):
    cjk = re.findall(r"[\u4e00-\u9fa5]{2,6}", txt[:20000])
    c = Counter(w for w in cjk if w not in STOP)
    return [w for w, _ in c.most_common(n)]
