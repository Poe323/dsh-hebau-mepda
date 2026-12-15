#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""统计稳健性复核（制度化第三道关）。

对报告中每一个做了组间比较的指标，同时计算：
    1 等方差单因素方差分析（报告表内所用）
    2 Welch 方差分析（方差不齐时）
    3 Kruskal-Wallis 秩检验（非正态时）
    4 同一张表内跨指标 BH 校正（多重检验）
并判定：稳健 / 不稳健 / 不显著。

判错规则：
  - ANOVA 显著但未通过三重检验（Welch<0.05 且 q<0.05）→ 记为「不稳健」，
    必须在 robustness_registry.json 中登记报告如何处理（如“降级为趋势”“不采信”）。
  - 未登记的不稳健指标 → 退出码 1，提示回到正文修改表述。

用法：
    python analysis/robustness.py [--out 结果文件]
"""
from __future__ import annotations

import io
import json
import math
import os
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
RAW = os.path.join(ROOT, "原始数据")
REG = os.path.join(BASE, "robustness_registry.json")
OUT_CSV = os.path.join(BASE, "_robustness.csv")

sys.path.insert(0, BASE)
import statslib as S  # noqa: E402

CRIT = {5: 1.715, 6: 1.887, 7: 2.020, 8: 2.126, 9: 2.215, 10: 2.290, 11: 2.355, 12: 2.412}


# ---------- 统计工具 ----------
def gammaincc(a, x):
    if x <= 0:
        return 1.0
    if x < a + 1:
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(500):
            ap += 1
            d *= x / ap
            s += d
            if abs(d) < abs(s) * 1e-12:
                break
        return 1.0 - s * math.exp(-x + a * math.log(x) - math.lgamma(a))
    b, c, d = x + 1 - a, 1e300, 1.0 / (x + 1 - a)
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        c = b + an / c
        d = 1.0 / d if abs(d) > 1e-300 else 1e-300
        h *= d * c
        if abs(d * c - 1) < 1e-12:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi2_sf(x, k):
    return gammaincc(k / 2.0, x / 2.0)


def kw_test(groups):
    allv = np.concatenate(groups)
    order = allv.argsort()
    r = np.empty(len(allv), float)
    r[order] = np.arange(1, len(allv) + 1)
    df = pd.DataFrame({"v": allv, "r": r})
    df["r"] = df.groupby("v")["r"].transform("mean")
    idx, H, n = 0, 0.0, len(allv)
    for g in groups:
        rg = df["r"].iloc[idx:idx + len(g)]
        H += rg.sum() ** 2 / len(g)
        idx += len(g)
    H = 12.0 / (n * (n + 1)) * H - 3 * (n + 1)
    tie = df["v"].value_counts()
    T = sum(t ** 3 - t for t in tie if t > 1)
    if n ** 3 - n:
        H /= (1 - T / (n ** 3 - n))
    return chi2_sf(H, len(groups) - 1)


def welch_test(groups):
    k = len(groups)
    n = np.array([len(g) for g in groups], float)
    m = np.array([g.mean() for g in groups])
    v = np.array([g.var(ddof=1) for g in groups])
    if not np.all(v > 0):
        return float("nan")
    w = n / v
    mw = (w * m).sum() / w.sum()
    A = (w * (m - mw) ** 2).sum() / (k - 1)
    lam = ((1 - w / w.sum()) ** 2 / (n - 1)).sum()
    F = A / (1 + 2 * (k - 2) / (k ** 2 - 1) * lam)
    df2 = 1 / (3 / (k ** 2 - 1) * lam)
    return S.f_pvalue(F, k - 1, df2)


def bh(ps):
    ps = np.asarray(ps, float)
    m = len(ps)
    order = ps.argsort()
    q = np.empty(m)
    prev = 1.0
    for i in range(m - 1, -1, -1):
        idx = order[i]
        val = min(prev, ps[idx] * m / (i + 1))
        q[idx] = val
        prev = val
    return q


def trim(arr):
    a = np.asarray(arr, float)
    if len(a) < 5:
        return a
    crit = CRIT.get(len(a), 2.4)
    out = [x for x in a if abs(x - a.mean()) / (a.std(ddof=1) or 1) <= crit]
    return np.array(out) if len(out) >= 3 else a


# ---------- 数据装配 ----------
EGG_RANGE = {"蛋重（g）": (40, 95), "蛋长cm": (4.5, 7.5), "蛋宽cm": (3.5, 5.2), "蛋形指数": (1.05, 1.6),
             "蛋壳硬度N": (5, 120), "蛋黄颜色": (1, 15), "哈氏单位": (20, 110), "蛋黄重量（g）": (5, 30),
             "蛋黄比例": (0.10, 0.40), "蛋壳重量g": (2, 12), "蛋壳比率": (0.03, 0.20),
             "平均蛋壳厚度cm": (0.20, 0.80)}
EGG_NAME = {"蛋重（g）": "蛋重", "蛋长cm": "蛋长", "蛋宽cm": "蛋宽", "蛋形指数": "蛋形指数",
            "蛋壳硬度N": "蛋壳强度", "蛋黄颜色": "蛋黄颜色", "哈氏单位": "哈氏单位",
            "蛋黄重量（g）": "蛋黄重", "蛋黄比例": "蛋黄比例", "蛋壳重量g": "蛋壳重",
            "蛋壳比率": "蛋壳比率", "平均蛋壳厚度cm": "蛋壳厚度"}


def egg_groups(df, idcol, n, start):
    ids = df[idcol].astype(str).str.strip()
    gid = pd.to_numeric(ids.str.split("-").str[0], errors="coerce")
    for col, (lo, hi) in EGG_RANGE.items():
        if col not in df.columns:
            continue
        v = pd.to_numeric(df[col], errors="coerce")
        d = pd.DataFrame({"gid": gid, "rep": ids, "v": v.where((v >= lo) & (v <= hi))}).dropna()
        if d.empty:
            continue
        pen = d.groupby(["gid", "rep"])["v"].mean().reset_index()
        gs = []
        for g in range(start, start + n):
            arr = pen.loc[pen.gid == g, "v"].values
            if len(arr) >= 3:
                gs.append(arr)
        if len(gs) == n:
            yield EGG_NAME[col], gs


SERUM_LAB = [("考马斯亮蓝", "总蛋白 TP"), ("白蛋白", "白蛋白 ALB"), ("葡萄糖", "葡萄糖 GLU"),
             ("胆固醇", "胆固醇 TC"), ("甘油三酯", "甘油三酯 TG"), ("尿酸", "尿酸 UA"),
             ("总酚", "总酚"), ("T-AOC", "T-AOC"), ("SOD", "SOD"), ("CAT", "CAT"),
             ("GSH", "GSH-Px"), ("MDA", "MDA")]
ORGAN_COLS = [("liver", "肝脏"), ("kidney", "肾脏"), ("spleen", "脾脏"), ("heart", "心脏"),
              ("ovary", "卵巢"), ("follicle", "大卵泡数"), ("ph_duodenum", "十二指肠pH"),
              ("ph_jejunum", "空肠pH"), ("ph_ileum", "回肠pH"), ("ph_cecum", "盲肠pH")]


def serum_groups(flock, do_trim=True):
    df = pd.read_csv(os.path.join(BASE, "data", "serum.csv"))
    sub0 = df[df.flock == flock]
    for sheet, label in SERUM_LAB:
        s = sub0[sub0.sheet == sheet]
        raw = [s.loc[s.group == i, "value"].values.astype(float) for i in range(1, 6)]
        gs = [trim(g) if do_trim else g for g in raw]
        if any(len(g) < 3 for g in gs):
            continue
        yield label, gs


def organ_groups(flock=None, do_trim=True):
    df = pd.read_csv(os.path.join(BASE, "data", "slaughter.csv"))
    if flock is not None:
        df = df[df.flock == flock]
    for col, label in ORGAN_COLS:
        raw = [df.loc[df.group == i, col].dropna().values.astype(float) for i in range(1, 6)]
        gs = [trim(g) if do_trim else g for g in raw]
        if any(len(g) < 3 for g in gs):
            continue
        yield label, gs


def organ_groups_early(path):
    raw = pd.read_excel(path, header=None)
    d = pd.DataFrame({
        "id": raw.iloc[2:38, 5].astype(str),
        "肝脏": pd.to_numeric(raw.iloc[2:38, 6], errors="coerce"),
        "肾脏": pd.to_numeric(raw.iloc[2:38, 7], errors="coerce"),
        "脾脏": pd.to_numeric(raw.iloc[2:38, 8], errors="coerce"),
        "心脏": pd.to_numeric(raw.iloc[2:38, 9], errors="coerce"),
        "卵巢": pd.to_numeric(raw.iloc[2:38, 10], errors="coerce"),
        "大卵泡数": pd.to_numeric(raw.iloc[2:38, 11], errors="coerce"),
        "十二指肠pH": pd.to_numeric(raw.iloc[2:38, 14], errors="coerce"),
        "空肠pH": pd.to_numeric(raw.iloc[2:38, 15], errors="coerce"),
        "回肠pH": pd.to_numeric(raw.iloc[2:38, 16], errors="coerce"),
        "盲肠pH": pd.to_numeric(raw.iloc[2:38, 17], errors="coerce"),
    }).dropna(subset=["id"])
    d["gid"] = pd.to_numeric(d["id"].str.split("-").str[0], errors="coerce")
    for col in ["肝脏", "肾脏", "脾脏", "心脏", "卵巢", "大卵泡数", "十二指肠pH", "空肠pH", "回肠pH", "盲肠pH"]:
        gs = [d.loc[d.gid == g, col].dropna().values.astype(float) for g in range(6)]
        gs = [g for g in gs if len(g) >= 3]
        if len(gs) == 6:
            yield col, gs


def serum_early(path):
    SPEC = [("CAT", "CAT(umol/min/mL)", "CAT", 1, 400), ("MDA", "MDA(nmol/mL)", "MDA", 0, 30),
            ("谷胱甘肽", "GPx(nmol/min/mL)", "GPx", 50, 400)]
    for sh, col, item, lo, hi in SPEC:
        df = pd.read_excel(path, sheet_name=sh, header=1)
        df.columns = [str(c).strip() for c in df.columns]
        d = pd.DataFrame({"gid": pd.to_numeric(df["样本编号"].astype(str).str.split("-").str[0], errors="coerce"),
                          "v": pd.to_numeric(df[col], errors="coerce")}).dropna()
        d = d[(d.v > lo) & (d.v <= hi)]
        gs = [d.loc[d.gid == g, "v"].values for g in range(6)]
        gs = [g for g in gs if len(g) >= 3]
        if len(gs) == 6:
            yield item, gs


# ---------- 主流程 ----------
def evaluate(tables):
    rows = []
    for tname, gen in tables:
        items = list(gen)
        stats = []
        for label, gs in items:
            an = S.anova({i: g for i, g in enumerate(gs)})
            allv = np.concatenate(gs)
            sst = ((allv - allv.mean()) ** 2).sum()
            ssb = sum(len(g) * (g.mean() - allv.mean()) ** 2 for g in gs)
            stats.append(dict(table=tname, ind=label, p=an["p"],
                              wp=welch_test(gs), kp=kw_test(gs),
                              eta2=ssb / sst if sst else float("nan"),
                              means=[round(float(g.mean()), 2) for g in gs],
                              ns=[len(g) for g in gs]))
        if not stats:
            continue
        qs = bh([s["p"] for s in stats])
        for s, q in zip(stats, qs):
            s["q"] = q
            if s["p"] < 0.05:
                s["status"] = "稳健" if (s["wp"] < 0.05 and s["q"] < 0.05) else "不稳健"
            else:
                s["status"] = "不显著"
        rows.extend(stats)
    return rows


def main(argv):
    out_path = None
    if "--out" in argv:
        out_path = argv[argv.index("--out") + 1]

    tables = [("血清·产蛋后期", serum_groups("高峰鸡")),
              ("血清·育成期", serum_groups("青年鸡")),
              ("器官与pH·产蛋后期", organ_groups("高峰鸡")),
              ("器官与pH·育成期", organ_groups("青年鸡"))]

    xl_p = os.path.join(RAW, "2026.6-7产蛋后期蛋品质检测.xlsx")
    if os.path.exists(xl_p):
        xl = pd.ExcelFile(xl_p)
        for i, sh in enumerate(xl.sheet_names, 1):
            df = xl.parse(sh)
            tables.append(("蛋品质·第%d周" % (i + 1), list(egg_groups(df, df.columns[0], 5, 1))))

    egg36 = os.path.join(RAW, "青年鸡产蛋初期蛋品质（第二次）.xlsx")
    if os.path.exists(egg36):
        d = pd.read_excel(egg36, sheet_name="9.6-11.10")
        tables.append(("蛋品质·产蛋初期", list(egg_groups(d, d.columns[0], 6, 0))))

    sl36 = os.path.join(RAW, "产蛋初期蛋鸡 第二次杀鸡采样单+称重+肠道pH.xlsx")
    if os.path.exists(sl36):
        tables.append(("器官与pH·产蛋初期", list(organ_groups_early(sl36))))

    amm = os.path.join(RAW, "氨气48h释放量.xlsx")
    if os.path.exists(amm):
        df = pd.read_excel(amm, header=None)
        gs = []
        for r in range(1, 6):
            v = pd.to_numeric(df.iloc[r, 2:8], errors="coerce").dropna().values
            if len(v) >= 3:
                gs.append(v)
        if len(gs) == 5:
            tables.append(("氨挥发·粪样48h", [("48 h 氨气释放量", gs)]))

    kit = os.path.join(RAW, "产蛋初期蛋鸡饲喂试验试剂盒测定结果.xlsx")
    if os.path.exists(kit):
        tables.append(("血清·产蛋初期", list(serum_early(kit))))

    rows = evaluate([(n, g) for n, g in tables])
    df = pd.DataFrame(rows)
    df.to_csv(OUT_CSV, index=False, encoding="utf-8")

    reg = {}
    if os.path.exists(REG):
        reg = json.load(io.open(REG, encoding="utf-8"))

    buf = io.StringIO()
    sys_stdout = sys.stdout
    sys.stdout = buf
    try:
        print("=" * 78)
        print("统计稳健性复核（ANOVA / Welch / Kruskal-Wallis / BH 校正）")
        print("=" * 78)
        missing = []
        for tname, grp in df.groupby("table", sort=False):
            print("\n### %s" % tname)
            print("  %-12s %8s %8s %8s %7s %6s  %-6s" % ("指标", "ANOVA", "Welch", "KW", "BH q", "eta2", "判定"))
            for _, r in grp.iterrows():
                print("  %-12s %8.4f %8.4f %8.4f %7.3f %6.3f  %-6s" % (
                    r["ind"], r["p"], r["wp"], r["kp"], r["q"], r["eta2"], r["status"]))
                if r["status"] == "不稳健":
                    key = "%s|%s" % (tname, r["ind"])
                    if key not in reg:
                        missing.append((key, r["p"], r["wp"], r["q"]))
        unstable = int((df["status"] == "不稳健").sum())
        robust = int((df["status"] == "稳健").sum())
        sig = int((df["status"] != "不显著").sum())
        print("\n合计 %d 项指标：显著 %d 项，其中稳健 %d、不稳健 %d；其余 %d 项不显著"
              % (len(df), sig, robust, unstable, len(df) - sig))
        if missing:
            print("\n未登记的不稳健指标（需在 robustness_registry.json 说明处理方式）：")
            for key, p, wp, q in missing:
                print("  [FAIL] %-40s ANOVA=%.4f Welch=%.4f q=%.4f" % (key, p, wp, q))
        else:
            print("\n全部不稳健指标均已在 robustness_registry.json 登记。")
        print("\n结果：%s" % ("通过" if not missing else "未通过"))
    finally:
        text = buf.getvalue()
        sys.stdout = sys_stdout
        if out_path:
            io.open(out_path, "w", encoding="utf-8").write(text)
        print(text)
    return 0 if not missing else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
