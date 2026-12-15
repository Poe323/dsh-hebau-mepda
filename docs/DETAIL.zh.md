# 微生态制剂研发与应用课题组科研工作台

作者：姜军坡

一个插件包整合四类本地科研工具：

- 文献套件：免费检索与开放获取、看板/归档/本地 KB、L1/L2/L3 分层、引用边界、推荐、结构化阅读、本地 OCR。
- 多组学作图：`omics_plot` 55 种图型，本机 R 渲染；`omics_check_env` 检查 R 环境。
- 报告格式：`report_format_check` 23 项中文科技报告格式检查；`report_kit_install` 写入写作规范与脚本。
- 交付审查：`deliverable_check`、`deliverable_review_brief`、`independent_review_prompt`。

## 运行条件

- 文献分层与结构化阅读/OCR 的 Python 脚本位于 `info-assistant` 项目目录；主库为 `info-assistant/kb/kb.sqlite`。
- 多组学需要本机 Rscript 与 ComplexHeatmap/ggplot2/ggpubr/patchwork/circlize/ggrepel；可在配置中指定 `rscriptPath`。
- 报告格式与交付审查需要带 python-docx、Pillow 的 Python。

## 边界

- 文献工具的外部检索、开放获取和 WebVPN 全文取决于相应公共服务与学校订阅；本地分析与记分不产生 AI4Scholar 积分。
- 多组学图只能使用用户提供的 CSV 数据，不编造统计量或显著性。
- 报告格式/交付审查均为本机检查；交付前仍应完成独立复核。
