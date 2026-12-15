# 报告格式工具包（dsh-report-format）

给 DeepSeek Harness 用的中文科技报告格式工具。装好后提供两个工具：

## `report_format_check`

对任意 .docx 跑 23 项格式检查（页面、分节页码、正文字号行距、标题层级、题注样式与一致性、三线表、插图分辨率、图表编号与引用、表录/图录页码、中西文间距、学名斜体、品种名、封面版式等），返回每项通过情况与未通过清单。

参数：`path`（必填，.docx 绝对路径）、`python`（可选，默认 `python`）。
依赖：目标机器需装 Python 3 以及 `python-docx`、`Pillow`。

## `report_kit_install`

把写作规范、`AGENTS.md` 模板与 docx 构建脚本拷进一个项目目录：

```
<target>\写作格式规范.md
<target>\AGENTS.md
<target>\analysis\{textfmt.py, check_format.py, r1..r5.py, merge.py,
                   collect_pages.ps1, fill_pages.py, taxa_italic.txt, ...}
```

参数：`target`（必填）、`overwrite`（可选，默认 false，只补缺不覆盖）。

## 典型用法

1. 新项目目录先 `report_kit_install`，得到规范 + 构建骨架 + 检查器。
2. 按项目改 `analysis\r1.py` 的路径、`r2.py` 的封面文字与各章内容。
3. 构建出 .docx 后 `report_format_check` 验合规，未通过就改脚本重建。

## 限制

- 检查器只读文档、不修改文档；修复要改构建脚本。
- 页码回填（表录/图录）依赖 WPS COM，本工具包不含该步骤，需项目内脚本完成。
- 图件"标签不重叠、图例不压数据"等视觉项不在自动检查范围，需人工目检。