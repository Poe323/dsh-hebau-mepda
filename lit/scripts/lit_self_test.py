# -*- coding: utf-8 -*-
"""lit_self_test.py — 插件内核自测（不碰正式库）

用法：python lit_self_test.py [--root <文献根>]
覆盖：init → index → l1 → dossier → commit-l2 → gate-presets → gate-set → status
每步打印 PASS/FAIL，全部通过退出码 0。
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.join(HERE, "lit.py")
PY = sys.executable


def run(cfg, *args, timeout=600):
    cmd = [PY, CORE, "--config", cfg, *args]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace", timeout=timeout)
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    root = None
    if "--root" in sys.argv:
        root = sys.argv[sys.argv.index("--root") + 1]
    if not root:
        root = os.environ.get("LIT_TEST_ROOT") or "."
    tmp = tempfile.mkdtemp(prefix="lit_selftest_")
    cfg = os.path.join(tmp, "lit.config.json")
    ok_all = True

    def check(name, cond, extra=""):
        nonlocal ok_all
        print(("  PASS " if cond else "  FAIL ") + name + ((" | " + extra) if extra and not cond else ""))
        ok_all = ok_all and cond

    rc, out = run(cfg, "init", "--root", root)
    check("init 建库", rc == 0 and "初始化完成" in out, out[-200:])

    rc, out = run(cfg, "index")
    check("index 入库", rc == 0 and "入库" in out, out[-200:])

    rc, out = run(cfg, "l1", "--limit", "2")
    got = 0
    m = __import__("re").search(r"L1 处理 (\d+) 篇", out)
    if m:
        got = int(m.group(1))
    check("l1 抽字段（应处理 >0 篇）", rc == 0 and got > 0, out[-200:])

    rc, out = run(cfg, "dossier", "--n", "2")
    found = rc == 0 and '"ids"' in out and 'dossier' in out
    check("dossier 生成依据包", found, out[-200:])

    # 造一份最小判断结果回写
    ids = []
    try:
        ids = json.loads(out[out.index("{"):]).get("ids", [])
    except Exception:
        pass
    if ids:
        jp = os.path.join(tmp, "l2.json")
        json.dump([{"id": ids[0], "strength": "测试", "limits": "测试", "utility": "测试"}],
                  open(jp, "w", encoding="utf-8"), ensure_ascii=False)
        rc, out2 = run(cfg, "commit-l2", jp)
        check("commit-l2 回写", rc == 0 and "L2 写入 1" in out2, out2[-200:])
    else:
        check("commit-l2 回写（跳过：无依据包）", True)

    rc, out = run(cfg, "gate-presets")
    check("gate-presets 列候选", rc == 0 and "structural" in out, out[-200:])

    rc, out = run(cfg, "gate-set", "--preset", "none", "--on-fail", "record")
    check("gate-set 落盘", rc == 0 and "门禁策略已保存" in out, out[-200:])

    rc, out = run(cfg, "status")
    check("status 输出三层", rc == 0 and "L1" in out and "L2" in out and "L3" in out, out[-200:])
    # 回归（2026-12-14）：覆盖率分母是有效集，分子若仍含排除/冗余件会算出 >100%。
    covs = [float(x) for x in re.findall(r"覆盖率 ([0-9.]+)%", out)]
    check("status 覆盖率 ≤100%（分子分母同口径）", len(covs) == 3 and max(covs) <= 100.0, out[-200:])

    # 回归（2026-12-14）：cite 必须能跑通；空库应回「无命中」而不是报错
    rc, out = run(cfg, "cite", "--q", "脲酶", "--n", "2")
    check("cite 关键词定位可运行", rc == 0 and ("命中" in out or "无命中" in out), out[-200:])

    reco_json = os.path.join(tmp, "reco.json")
    reco_html = os.path.join(tmp, "reco.html")
    rc, out = run(cfg, "recommend", "--topics", "all", "--top", "1",
                  "--out", reco_json, "--html", reco_html)
    check("recommend 生成推荐 JSON + HTML",
          rc == 0 and "推荐" in out and os.path.isfile(reco_json) and os.path.isfile(reco_html),
          out[-200:])

    print(f"\n临时目录 {tmp}")
    print("全部通过" if ok_all else "有失败项")
    return 0 if ok_all else 1


if __name__ == "__main__":
    sys.exit(main())
