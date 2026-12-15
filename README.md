# 微生态制剂研发与应用课题组科研工作台

作者：姜军坡

Maintained by the Microecological Preparation Development and Application Research Group, Hebei Agricultural University (HEBAU).

公开仓库：<https://github.com/Poe323/dsh-hebau-mepda>

面向微生态制剂研发与应用课题组的本地科研工作台（DeepSeek Harness 插件包）：文献套件、55 种多组学 R 作图、中文报告格式检查与交付物审查。技术包名：`dsh-hebau-mepda`。

> **合并版说明（2026-12-15，v5.1.0）**：本包把四类本地科研工具整合为一个插件：文献套件（`free_*`、`literature_*`、`lit_*`、`struct_*`、`ocr_*`）、55 种多组学 R 作图（`omics_*`）、中文报告格式检查与起步包（`report_format_check` / `report_kit_install`）、交付物审查与独立复核提示（`deliverable_*` / `independent_review_prompt`），共 42 个工具（另含 `literature_doctor`）。首次运行在 `DSH_HOME/literature-workbench` 自动创建空数据目录、项目脚本、空数据库与配置；不携带文献库、PDF 库或 OCR 正文。可选配套的 `dsh-hebau-mepda-portable` 环境包会自动提供 `pylib`、`pylib_gpu` 与 R 运行时。原 `dsh-literature-suite`、`dsh-lit-layers`、`dsh-struct-read`、`dsh-ocr-suite`、`dsh-multiomics-figures`、`@local/dsh-report-format`、`@local/dsh-bundle-deliverable-review` 不再作为独立 bundle 加载，源码保留作备份。分层工具的 Python 内核位于本包 `lit/scripts/lit.py`；项目脚本模板在 `project/`；多组学 R 资产在 `multiomics/assets`；报告与交付审查脚本在 `report-format/`、`deliverable-review/`。

## 工具 / Tools

| 工具 | 作用 | 数据来源 |
|---|---|---|
| `free_search_papers` | 一次查询多个来源，交错排序并去重，返回作者、年份、期刊、DOI/PMID/PMCID/arXiv 编号、被引次数、开放获取链接和摘要 | OpenAlex、Crossref、Europe PMC、arXiv |
| `free_get_paper` | 用 DOI、PMID、PMCID、arXiv 编号、OpenAlex 编号或论文链接取回单篇元数据，并列出所有免费全文链接 | OpenAlex、Crossref、Europe PMC、arXiv |
| `free_read_paper` | 分段读取开放获取全文（PMC JATS XML → 纯文本） | Europe PMC / NCBI PMC |
| `free_find_oa` | 解析一篇文献的**全部合法开放获取副本**（出版社 OA / 机构库 / 预印本），给出宿主类型、版本、许可、PDF 直链 | Unpaywall、OpenAlex、Semantic Scholar、Europe PMC（CORE 需 key） |
| `free_get_fulltext` | 用 DOI 或 ScienceDirect PII 下载**订阅版 Elsevier 全文**并返回提取后的正文 | 学校 WebVPN + 真实 Edge 浏览器 |

除全文工具外均不消耗任何积分、不需要账号或密钥；`free_get_fulltext` 同样不计费，但依赖**学校订阅**和一个真实浏览器窗口。

## `free_get_fulltext` 的工作方式

1. Crossref 把 DOI 换成 Elsevier 的 PII；
2. 用带调试端口的真实 Edge 打开 WebVPN 重写后的文章页，Cloudflare 与 Elsevier 的 CPS 挑战看到的是正常浏览器指纹；
3. PDF 在浏览器里以 `pdf.sciencedirectassets.com` 同源 iframe 呈现，从该 iframe 内部读取字节；
4. pdfjs-dist 提取正文，按 `offset` / `max_chars` 分段返回；PDF 与 `.txt` 存在 `$DSH_HOME/free-literature/pdfs`。

配置项写在 `cordis.patch.yml`：`webvpnBase`、`sdCipher`（门户里 ScienceDirect 条目的那串十六进制）、`edgePath`、`debugPort`、`autoLaunch`、`outputDir`。换学校时只需改 `webvpnBase` 与 `sdCipher`。

浏览器没自动起来时，双击 `start-edge.cmd`（在 workspace 的 `browser-fetch` 目录）即可，之后再调用工具。

## 已知限制 / Limits

- `free_get_fulltext` **只覆盖学校订阅的合集**：未订阅的期刊文章页没有 PDF 令牌，工具会明确报错而不是返回空。
- 知网仍不行：检索与下载有滑块验证码，且需要 JS 会话。
- 首次抓取需要 30–60 秒（PDF 字节经 DevTools 协议回传）；大文件更久。
- 只读开放获取或学校已订阅的内容，请按个人科研阅读使用，不要批量刷，避免机构 IP 被封。

## 实现 / Implementation

`index.js` 直接注册四个原生工具到 `ctx.tools`，不引用宿主包；只有全文工具按需加载 `lib/fulltext.js`，其 `pdfjs-dist` 依赖可缺省（按 profile、cwd 多级回退解析）。
