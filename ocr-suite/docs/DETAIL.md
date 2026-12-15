# OCR 套件

给本地知识库里的**扫描版 PDF** 补上文字层。全程在本机运行（RapidOCR + PyMuPDF），不联网、不耗积分。

## 它解决什么问题

知识库里常有一类记录：文件能打开，但**没有文字层**——是扫描件的图像。这类文件搜不到、读不出、算不了字数。本插件负责：

1. 找出这些份（无文字层，或只有封面目录有字的「半扫描」）
2. 多进程 OCR，结果同时写入 SQLite 与旁挂 `.txt`
3. 把记录从「无正文」升级为「已 OCR·待精读」，并可从会话里分片读回正文

## 五个工具

| 工具 | 用途 |
|---|---|
| `ocr_check` | 环境自检：Python / PyMuPDF / RapidOCR / **GPU** / 数据库 / 归档目录，缺什么报什么 |
| `ocr_status` | 进度：已 OCR 多少条、还剩多少条；给 `list=N` 可列出前 N 条待处理 |
| `ocr_run` | 启动 OCR（后台 detached，可断点续跑），可选 `provider`/`dpi`，等待一段时间后返回进度 |
| `ocr_bench` | CPU 与 DirectML 的**实测对比**：秒/页 + 字数 + 置信度，同一批文件跑两遍 |
| `ocr_read` | 读某篇的 OCR 正文，分片返回（用 `next_offset` 续读）|

## GPU 加速（2026-12-13 加入）

RapidOCR 的检测与识别是 CNN 推理，能搬到显卡上跑。实测（RTX 5080、200 dpi、
3 个真实扫描件、15 页）：

| 后端 | 耗时 | 秒/页 | 输出 |
|---|---|---|---|
| CPU（8 进程）| 209.5 s | 13.97 | 5819 / 5316 / 15215 字，conf 0.982 / 0.974 / 0.982 |
| **DirectML（3 进程）** | **13.5 s** | **0.90** | **完全相同** |

**15.5 倍**，且字数与置信度逐字节一致——不是「快点但差点」。

### 怎么启用

```powershell
# 一次性：把 GPU 版 onnxruntime 装到工作区的独立目录（不动原 CPU 环境）
python -m pip install --target <workspace>\pylib_gpu onnxruntime-directml
# 删掉它自带的 numpy，避免顶掉主 pylib 的版本
Remove-Item <workspace>\pylib_gpu\numpy, <workspace>\pylib_gpu\numpy.libs -Recurse
```

插件配置 `provider`：

| 值 | 行为 |
|---|---|
| `auto`（默认）| `ocr_check` 探测到 `DmlExecutionProvider` 就用 GPU，否则 CPU |
| `dml` | 强制 DirectML；初始化失败时脚本自动回落 CPU，不会把流程跑死 |
| `cpu` | 只用 CPU |

实现要点：`_ocr_scans.py` 在导入 RapidOCR **之前**把 `onnxruntime.InferenceSession`
包一层，强制 `providers=['DmlExecutionProvider','CPUExecutionProvider']`——
因为 RapidOCR 内部写死了默认 provider，只能这样注入。

### 什么时候别用 GPU

- 没有独显或显存 < 2 GB：DirectML 会因显存不足反复重建会话，反而更慢
- 一次只跑 1–2 个文件：模型加载开销盖过收益
- 需要同时跑很多任务：GPU 单卡不适合高并发，3 个 worker 已接近饱和

## 判断「需要 OCR」的规则

```
① 前 6 页文字 < 300 字            → 需要
② 中段与末页抽样 < 100 字的过半    → 需要（学位论文常只有封面目录有字）
③ 全文字数 / 页数 < 60 字/页      → 需要（半扫描件）
```

第 ③ 条是实测补的：只看前几页会把 120 页的扫描学位论文误判成「可读」。

## 产物

```
kb.sqlite
  └─ ocr_text(rel, pages, chars, conf, text, ts)
<文献根>\_OCR文本\<原相对路径>.txt
  └─ 首行 #meta: 页码=… 置信=… 字数=… 来源=OCR(300dpi)
lib.key_points
  └─ 【已OCR·待精读】N 页，识别 M 字，置信 …；开头：… ｜ 高频词：…
```

## 配置

`cordis.patch.yml` 一行配置：

| 字段 | 含义 |
|---|---|
| `ocrDir` | 存放 `_ocr_cli.py` 与 `_ocr_scans.py` 的项目目录 |
| `pythonPath` | 装了 pymupdf 与 rapidocr 的解释器 |
| `dpi` | 渲染分辨率，默认 300 |
| `workers` | 并行进程数，默认 8 |

## 已知限制

- **只处理图像型 PDF**：本来就有文字层的文件不需要也不应该 OCR。
- **不判断内容正确性**：OCR 只保证「有字」，识别错字需要人读时留意；置信度低于 0.9 的文档值得复核。
- **首次启动慢**：每个工作进程都要加载 ONNX 模型，约 5–10 秒；小批量时启动开销占比高。
- **不删除原文件**：OCR 只追加数据，不动 PDF 本身。
