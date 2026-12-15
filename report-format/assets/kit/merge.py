# -*- coding: utf-8 -*-
"""把 r1~r5.py 合并为 build_v2.py（一次性重建脚本，替代临时 m2.py）"""
import io, os
B = os.path.dirname(os.path.abspath(__file__))
parts = []
for f in ["r1.py", "r2.py", "r3.py", "r4.py", "r5.py"]:
    s = io.open(os.path.join(B, f), encoding="utf-8-sig").read()
    parts.append(s)
out = "\n\n".join(parts)
dst = os.path.join(B, "build_v2.py")
io.open(dst, "w", encoding="utf-8").write(out)
compile(out, "build_v2", "exec")
print("merged ->", dst, len(out), "chars")