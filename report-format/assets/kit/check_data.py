#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""原始数据检查（制度化第一道关）。

用法：
    python analysis/check_data.py [--out 结果文件]

检查内容：
  1 RANGE    数值越出生物学/方法学合理范围
  2 NEGATIVE 浓度类指标出现负值
  3 MISSING  缺失率过高
  4 DUP_ID   重复编号
  5 TINY_RESID 同组内异常偏小的剩料/余量（疑笔误）
  6 GRUBBS   组内离群（重复水平，仅提示，不判错）

判错规则：出现未在 data_exceptions.json 中登记的 ERROR 级问题 → 退出码 1。
例外必须登记原因；登记数量少于实际出现数量同样判错（防止"一登记就永久免检"）。
"""
from __future__ import annotations

import io
import json
import os
import re
import sys

import numpy as np
import pandas as pd

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
RAW = os.path.join(ROOT, "原始数据")
EXC = os.path.join(BASE, "data_exceptions.json")

CRIT = {5: 1.715, 6: 1.887, 7: 2.020, 8: 2.126, 9: 2.215, 10: 2.290, 11: 2.355, 12: 2.412}

# 蛋品质指标合理范围
EGG_RANGE = {
    "蛋重（g）": (40, 95), "蛋长cm": (4.5, 7.5), "蛋宽cm": (3.5, 5.2), "蛋形指数": (1.05, 1.6),
    "蛋壳硬度N": (5, 120), "蛋黄颜色": (1, 15), "哈氏单位": (20, 110), "蛋黄重量（g）": (5, 30),
    "蛋黄比例": (0.10, 0.40), "蛋壳重量g": (2, 12), "蛋壳比率": (0.03, 0.20),
    "平均蛋壳厚度cm": (0.20, 0.80),
}
SERUM_RANGE = {
    "CAT(umol/min/mL)": (1, 400, "CAT"), "MDA(nmol/mL)": (0, 30, "MDA"),
    "GPx(nmol/min/mL)": (50, 400, "GPx"), "SOD酶活性U/mL": (5, 2000, "SOD"),
    "胆固醇含量(mmol/L)": (0, 15, "TC"),
}
ORGAN_RANGE = {"肝脏": (5, 90), "肾脏": (3, 40), "脾脏": (0.3, 10), "心脏": (2, 25),
               "卵巢": (5, 90), "卵泡": (0, 20), "十二指肠": (4, 9), "空肠": (4, 9),
               "回肠": (4, 9), "盲肠": (4, 9)}

findings = []   # (level, key, note)


def add(level, key, note):
    findings.append((level, key, note))


def _ids(df, col):
    return df[col].astype(str).str.strip()


def _grubbs(pen_values, key):
    arr = np.asarray([v for v in pen_values if np.isfinite(v)], dtype=float)
    n = len(arr)
    if n < 5:
        return
    m, s = arr.mean(), arr.std(ddof=1)
    if s <= 0:
        return
    crit = CRIT.get(n, 2.4)
    hits = int(((np.abs(arr - m) / s) > crit).sum())
    if hits:
        add("WARN", key + "|GRUBBS", "重复水平离群 %d 个（n=%d）" % (hits, n))


def check_egg(path, sheets, label, idcol):
    xl = pd.ExcelFile(path)
    for sh in (sheets or xl.sheet_names):
        df = xl.parse(sh)
        ids = _ids(df, idcol)
        gid = pd.to_numeric(ids.str.split("-").str[0], errors="coerce")
        vc = ids.value_counts()
        dup = int((vc > 2).sum())
        if dup:
            add("ERROR", "%s|%s|DUP_ID" % (label, sh), "编号出现超 2 次 %d 个" % dup)
        for col, (lo, hi) in EGG_RANGE.items():
            if col not in df.columns:
                continue
            v = pd.to_numeric(df[col], errors="coerce")
            key = "%s|%s|%s" % (label, sh, col)
            bad = int((((v < lo) | (v > hi)) & v.notna()).sum())
            miss = float(v.isna().mean())
            if bad:
                add("ERROR", key + "|RANGE", "越界 %d 个（%g~%g）" % (bad, lo, hi))
            if miss > 0.20:
                add("ERROR", key + "|MISSING", "缺失 %.0f%%" % (miss * 100))
            elif miss > 0:
                add("WARN", key + "|MISSING", "缺失 %.0f%%" % (miss * 100))
            pen = pd.DataFrame({"gid": gid, "v": v}).dropna().groupby("gid")["v"].mean().values
            _grubbs(pen, key)


def check_serum(path, label):
    xl = pd.ExcelFile(path)
    for sh in xl.sheet_names:
        df = xl.parse(sh, header=1)
        df.columns = [str(c).strip() for c in df.columns]
        idcol = "样本编号" if "样本编号" in df.columns else df.columns[3]
        ids = _ids(df, idcol)
        if ids.duplicated().any():
            add("ERROR", "%s|%s|DUP_ID" % (label, sh), "重复编号 %d 个" % int(ids.duplicated().sum()))
        gid = pd.to_numeric(ids.str.split("-").str[0], errors="coerce")
        for col, spec in SERUM_RANGE.items():
            if col not in df.columns:
                continue
            lo, hi = spec[0], spec[1]
            v = pd.to_numeric(df[col], errors="coerce")
            key = "%s|%s|%s" % (label, sh, spec[2])
            neg = int(((v < 0) & v.notna()).sum())
            bad = int((((v < lo) | (v > hi)) & v.notna() & (v >= 0)).sum())
            if neg:
                add("ERROR", key + "|NEGATIVE", "负值 %d 个" % neg)
            if bad:
                add("ERROR", key + "|RANGE", "越界 %d 个（%g~%g）" % (bad, lo, hi))
            pen = pd.DataFrame({"gid": gid, "v": v}).dropna().groupby("gid")["v"].mean().values
            _grubbs(pen, key)


def check_slaughter(path, label):
    raw = pd.read_excel(path, sheet_name="青年鸡后期", header=None)
    df = pd.DataFrame({
        "id": raw.iloc[2:38, 5].astype(str),
        "肝脏": pd.to_numeric(raw.iloc[2:38, 6], errors="coerce"),
        "肾脏": pd.to_numeric(raw.iloc[2:38, 7], errors="coerce"),
        "脾脏": pd.to_numeric(raw.iloc[2:38, 8], errors="coerce"),
        "心脏": pd.to_numeric(raw.iloc[2:38, 9], errors="coerce"),
        "卵巢": pd.to_numeric(raw.iloc[2:38, 10], errors="coerce"),
        "卵泡": pd.to_numeric(raw.iloc[2:38, 11], errors="coerce"),
        "十二指肠": pd.to_numeric(raw.iloc[2:38, 14], errors="coerce"),
        "空肠": pd.to_numeric(raw.iloc[2:38, 15], errors="coerce"),
        "回肠": pd.to_numeric(raw.iloc[2:38, 16], errors="coerce"),
        "盲肠": pd.to_numeric(raw.iloc[2:38, 17], errors="coerce"),
    }).dropna(subset=["id"])
    gid = pd.to_numeric(df["id"].str.split("-").str[0], errors="coerce")
    for col, (lo, hi) in ORGAN_RANGE.items():
        v = df[col]
        key = "%s|%s" % (label, col)
        bad = int((((v < lo) | (v > hi)) & v.notna()).sum())
        if bad:
            add("ERROR", key + "|RANGE", "越界 %d 个（%g~%g）" % (bad, lo, hi))
        if float(v.isna().mean()) > 0.20:
            add("ERROR", key + "|MISSING", "缺失 %.0f%%" % (float(v.isna().mean()) * 100))
        pen = pd.DataFrame({"gid": gid, "v": v}).dropna().groupby("gid")["v"].mean().values
        _grubbs(pen, key)


def check_trough(path, label):
    df = pd.read_excel(path, sheet_name="7.13-8.7")
    df.columns = ["pen", "resid", "batch_kg", "bag_kg"]
    df["pen"] = df["pen"].astype(str).str.replace("\u2011", "-").str.strip()
    df["gid"] = pd.to_numeric(df["pen"].str.split("-").str[0], errors="coerce")
    for c in ["resid", "batch_kg", "bag_kg"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    if df["pen"].duplicated().any():
        add("ERROR", "%s|DUP_ID" % label, "重复编号 %d 个" % int(df["pen"].duplicated().sum()))
    for g, sub in df.dropna(subset=["resid"]).groupby("gid"):
        med = sub["resid"].median()
        tiny = sub[sub["resid"] < med * 0.10]
        for _, r in tiny.iterrows():
            add("WARN", "%s|%s|TINY_RESID" % (label, r["pen"]),
                "剩料 %.0f g 仅为同组中位数 %.0f g 的 %.0f%%" % (r["resid"], med, r["resid"] / med * 100))
    for c in ["batch_kg", "bag_kg"]:
        miss = float(df[c].isna().mean())
        if miss > 0.20:
            add("WARN", "%s|%s|MISSING" % (label, c), "缺失 %.0f%%" % (miss * 100))


def main(argv):
    out_path = None
    if "--out" in argv:
        i = argv.index("--out")
        out_path = argv[i + 1]

    buf = io.StringIO()
    sys_stdout = sys.stdout
    sys.stdout = buf
    try:
        print("=" * 64)
        print("原始数据检查")
        print("=" * 64)

        p = os.path.join(RAW, "2026.6-7产蛋后期蛋品质检测.xlsx")
        if os.path.exists(p):
            check_egg(p, None, "产蛋后期蛋品质", "编号")
        p = os.path.join(RAW, "青年鸡产蛋初期蛋品质（第二次）.xlsx")
        if os.path.exists(p):
            check_egg(p, ["9.6-11.10"], "产蛋初期蛋品质", "编号")
        p = os.path.join(RAW, "产蛋初期蛋鸡 第二次杀鸡采样单+称重+肠道pH.xlsx")
        if os.path.exists(p):
            check_slaughter(p, "产蛋初期屠宰")
        p = os.path.join(RAW, "20260807清槽重量-产蛋初期蛋鸡.xlsx")
        if os.path.exists(p):
            check_trough(p, "产蛋初期清槽")
        p = os.path.join(RAW, "产蛋初期蛋鸡饲喂试验试剂盒测定结果.xlsx")
        if os.path.exists(p):
            check_serum(p, "产蛋初期血清")

        exc = {}
        if os.path.exists(EXC):
            exc = json.load(io.open(EXC, encoding="utf-8"))
        agg = {}
        for level, key, note in findings:
            agg.setdefault((level, key), []).append(note)

        errors = 0
        print("\n--- ERROR 级 ---" if any(l == "ERROR" for l, _, _ in findings) else "\n--- ERROR 级：无 ---")
        for (level, key), notes in sorted(agg.items()):
            m = re.search(r"(\d+)", notes[0])
            observed = int(m.group(1)) if m else 1
            allowed = exc.get(key, {}).get("count", 0)
            if level == "ERROR":
                if observed > allowed:
                    errors += 1
                    print("  [FAIL] %-46s %s（已登记 %d，超出 %d）" % (key, notes[0], allowed, observed - allowed))
                else:
                    print("  [已登记] %-44s %s（登记原因：%s）" % (key, notes[0], exc[key].get("reason", "")))
        print("\n--- WARN 级（仅提示）---")
        nw = 0
        for (level, key), notes in sorted(agg.items()):
            if level == "WARN":
                print("  [WARN] %-46s %s" % (key, notes[0]))
                nw += 1
        print("\n共 %d 项问题：ERROR 未登记 %d，WARN %d" % (len(agg), errors, nw))
        print("结果：%s" % ("通过" if errors == 0 else "未通过"))
    finally:
        text = buf.getvalue()
        sys.stdout = sys_stdout
        if out_path:
            io.open(out_path, "w", encoding="utf-8").write(text)
        print(text)
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
