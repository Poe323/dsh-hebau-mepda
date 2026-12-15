# 本项目强制要求（<填报告名>）

> 本文件是 DSH 的项目级常驻指令，对本目录下**所有会话**生效。
> 用法：改掉 <尖括号> 里的内容即可。

## 1 规范与检查（不可绕过）

- 规范文件：`写作格式规范.md`（团队基线，强制）
- 格式检查器：`analysis/check_format.py`，共 23 项
- **交付前必须**：`python analysis/check_format.py "<报告.docx>"`，退出码 0（23 项全绿）才允许交付
- 检查不通过 → 改 `analysis/r1~r5.py` 或 `build_v2.py` 重建，**禁止**手工改文档后声称合规

## 2 构建与页码流水线

1. `python analysis/merge.py` → `python analysis/build_v2.py`（`OUT_PATH` 可指定输出）→ `analysis/_build_fmt.docx`
2. `powershell -File analysis/collect_pages.ps1`（WPS COM）：更新目录域、取题注页码 → `analysis/_pages.txt`
3. `python analysis/fill_pages.py`：回填页码 + 目录点线格式
4. 跑检查器 → 全绿 → 复制到正式文件名
5. 正式文件：`<报告名>.docx`（如需备份版本，保持同一内容）

## 3 本机环境事实（勿重复踩坑）

- **Word COM 不可用**：`Documents.Open` 报"Word 未能引发事件"；置 `Visible=$true` 会挂起
- **WPS COM 可用**：`KWps.Application` 可打开/保存/`ComputeStatistics(2)` 取页数
- **WPS 的 `TablesOfContents.Update()` 只刷新已有条目、不重建** → 表录/图录必须用静态条目 + 页码回填
- 题注必须套内置"标题 9"（表）/ "标题 8"（图）样式，否则表录/图录为空
- 部分目录 ACL 禁止 rename/delete，覆盖文件一律 `Copy-Item -Force` 或 `shutil.copyfile`

## 4 内容规则（按学科调整）

- **分期/分类术语**：以研究对象的生理或工艺阶段命名，不用俗称（示例：产蛋后期 / 育成期 / 产蛋初期）
- **题注正体、仅拉丁学名与基因斜体**：名单在 `analysis/taxa_italic.txt`、`analysis/genes_italic.txt`
- **品种名不强调**：统一用大类别名（示例：蛋鸡），参考文献题名除外
- **全文斜体合规**、**封面版式**、**表题/图题同格式**、**表图不跨页**、**插图 ≥600 dpi**

## 5 交付话术

给出：文件路径、总页数、表/图/参考文献数量、检查器 23 项结果；并说明占位符已全部回填。