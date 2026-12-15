#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""一次跑完全部交付关卡（数据 → 统计 → 格式）。

用法：
    python analysis/run_all.py [--doc 报告.docx] [--out 日志文件]

默认报告为当前项目的正式交付文件；不给 --doc 时按 report.txt 中登记的路径读取，
若不存在则回退到 analysis/_build_fmt.docx。
退出码：三关全部通过为 0，任一失败为 1。
"""
from __future__ import annotations

import os
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(BASE)
DEFAULT_DOC = os.path.join(ROOT, "蛋鸡饲喂试验科技报告（修订稿）.docx")
FALLBACK_DOC = os.path.join(BASE, "_build_fmt.docx")

GATES = [
    ("数据检查", "check_data.py", []),
    ("统计稳健性", "robustness.py", []),
    ("格式检查", "check_format.py", ["{doc}"]),
]


def run_one(script, args, doc=None):
    cmd = [sys.executable, os.path.join(BASE, script)]
    for a in args:
        cmd.append(doc if a == "{doc}" else a)
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    out = (p.stdout or "") + (p.stderr or "")
    return p.returncode, out


def tail_lines(text, n=6):
    lines = [l for l in text.splitlines() if l.strip()]
    return lines[-n:] if len(lines) > n else lines


def main(argv):
    doc = DEFAULT_DOC
    if "--doc" in argv:
        doc = argv[argv.index("--doc") + 1]
    elif not os.path.exists(doc):
        doc = FALLBACK_DOC
    out_path = argv[argv.index("--out") + 1] if "--out" in argv else None

    log = []
    results = []
    log.append("=" * 74)
    log.append("交付关卡汇总（数据 → 统计 → 格式）")
    log.append("报告：%s" % doc)
    log.append("=" * 74)

    for name, script, args in GATES:
        code, out = run_one(script, args, doc)
        results.append((name, script, code))
        log.append("\n#### %s（%s）—— %s" % (name, script, "通过" if code == 0 else "未通过"))
        for line in tail_lines(out, 6):
            log.append("   " + line)

    log.append("\n" + "=" * 74)
    log.append("%-10s %-20s %s" % ("关卡", "脚本", "结果"))
    log.append("-" * 74)
    for name, script, code in results:
        log.append("%-10s %-20s %s" % (name, script, "通过" if code == 0 else "未通过（退出码 %d）" % code))
    ok = all(c == 0 for _, _, c in results)
    log.append("=" * 74)
    log.append("总计：%s" % ("三关全部通过，可交付" if ok else "存在未通过关卡，禁止交付"))

    text = "\n".join(log)
    if out_path:
        io = __import__("io")
        io.open(out_path, "w", encoding="utf-8").write(text)
    print(text)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
