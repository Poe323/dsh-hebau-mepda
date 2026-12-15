# dsh-lit-layers · 文献分层结构化整理工具包

把一堆 PDF 加工成**每条结论都能回原文页**的结构化知识库。三层各有验收标准，全部本地执行，不消耗 API 积分。

## 三层是什么

| 层 | 内容 | 谁产出 | 怎么验收 |
|---|---|---|---|
| **L1 机器字段** | 定量结果、方法条件、**页码锚点**（`文件#p页码`）| 插件自动抽取 | 抽不到写 skipped 原因，不编造 |
| **L2 判断字段** | 结论强弱 / 局限 / 本组可用性 | 模型读「依据包」后写 | `lit_commit_l2` 校验 id 与三栏非空 |
| **L3 精读产物** | DIGEST 笔记（md + docx）| 模型逐篇精读 | **按你选的门禁验收**，不通过不入库 |

## 门禁由你选，插件不替你定

首次使用先跑 `lit_gate_presets` 看候选，再让用户选：

| 预设 | 说明 |
|---|---|
| `none` | 只记录产物 |
| `structural` | 跑脚本，`未通过 = 0` 才入库（已内置本仓的 DIGEST 20 项检查）|
| `script` | 用你自己的检查脚本 |
| `checklist` | 无脚本时按要素清单检查 |

选定后 `lit_gate_set` 落盘（版本 +1，写审计），之后所有 `lit_commit_l3` 按它执行；`onFail` 可选 `block`（拒收）/`warn`（标红入库）/`record`（仅记录）。

## 工具

```
lit_init          建库与配置（--root 文献根）
lit_index         扫根入库（幂等）
lit_l1            抽机器字段 + 页码锚点
lit_dossier       生成 L2 依据包（n 篇一包，返回路径与 ids）
lit_commit_l2     回写三栏判断（JSON 文件）
lit_gate_presets  列门禁候选（交给用户选）
lit_gate_set      保存门禁策略（带版本与审计）
lit_commit_l3     按策略验收 docx 并入库（幂等）
lit_status        三层覆盖率 + 当前门禁
lit_cost          成本预估 / 累计记账 / 校准
lit_l1_vocab      L1 抽取词表查看、设定、试抽
lit_cite          L2 级关键词定位 + 引文行 + BibTeX
lit_recommend     高价值待读推荐清单（JSON + 交互式 HTML）
```

## 快速开始

```powershell
# 1) 建库（文献根 = PDF 树）
python scripts/lit.py init --root "<文献根>"

# 2) 入库 + 抽 L1
python scripts/lit.py index
python scripts/lit.py l1 --limit 50

# 3) 生成 L2 依据包，模型据此写判断，再回写
python scripts/lit.py dossier --n 8
python scripts/lit.py commit-l2 judgments.json

# 4) 选门禁 → 精读产物入库
python scripts/lit.py gate-presets
python scripts/lit.py gate-set --preset structural --script resources/gate/check_digest.py --on-fail block
python scripts/lit.py commit-l3 4601 4620

# 5) 看进度
python scripts/lit.py status
```

## 配置（`lit.config.json`）

```json
{
  "root": "D:\\文献",
  "db": "kb/kb.sqlite",
  "pylib": "C:\\...\\pylib",
  "reportsDir": "reports",
  "topics": [{"code": "06", "name": "脲酶与抑制剂", "priority": 1, "core": true}],
  "gate": "kb/lit.gate.json"
}
```

`pylib` 指向含 PyMuPDF 的目录；缺失时插件会明确报错，不会静默产出空字段。

## 沿用既有库

已经有别的文献库（lib 表）时，不必重扫：

```powershell
python scripts/lit.py adopt --from <既有 kb.sqlite>
```

保留原 id，旧笔记仍能对上号；插件库会建 `lib` 兼容视图供既有门禁脚本回库核对。

## 设计约束（为什么这样做）

- **锚点优先**：任何数值都必须能回原文页，不写无法核对的结论
- **门禁外部化**：验收标准是项目决策，插件只保证「同一策略严格执行、可追溯」
- **写库幂等**：重复跑不产生重复行；门禁不过不入库
- **模型不碰库**：判断由模型产出为 JSON，写库统一由工具执行



## L1 词表由用户定（不要跳过）

抽取「哪些数字算结果」取决于领域，**必须与用户确认**。插件提供三步：

`powershell
python scripts/lit.py vocab show          # 当前词表（默认是生物/农学口径）
python scripts/lit.py vocab try --limit 5 # 随机抽 5 篇试抽，把结果给用户看
python scripts/lit.py vocab set --num-words 产率,酶活 --num-units %,U/mL \
       --meth-words 温度,pH --meth-units ℃,h
`

**判定标准**：5–10 篇抽样里 ≥7 篇能抽出像样的结果；不过关不要批量跑 lit_l1。
完整交互流程与各领域参考词表见 
esources/guides/L1词表设计指南.md。

## 成本预估（lit_cost）

每次 lit_commit_l2 / lit_commit_l3 都会自动记一行估算账；lit_cost 三种用法：

`powershell
# 估一轮
python scripts/lit.py cost --plan l3:6,l2:0

# 看累计
python scripts/lit.py cost

# 用实际花费校准（已知某窗口花了多少）
python scripts/lit.py cost --actual 30 --l3 60 --l2 448
`

默认单价可按 lit.config.json 的 cost 覆盖：

`json
{cost: {price_in_cny_per_m: 2.0, price_out_cny_per_m: 8.0,
          cache_hit_ratio: 0.4, l3_in: 150000, l3_out: 12000,
          l2_in: 18000, l2_out: 1200, scale: 0.671}}
`

**校准后的实测量级**（本机，一次真实夜班）：一轮 6 篇约 ￥1.4；核心剩余 274 篇约 ￥64。
估算只到量级——PDF 页数、返工次数、以及**主会话上下文大小**都会显著改变实际花费。

## 引用定位（cite，2026-12-14 新增）

L2 用来"判断能不能引"，但真正写稿时要的是"哪一条 + 怎么引"。`cite` 把这件事做成一条命令：

```powershell
python scripts/lit.py cite --q "脲酶抑制剂 氨挥发" --n 8 --format gbt --bib out.bib
```

- 检索范围：标题 + L2 三栏 + L1 数值；空格分隔的多个词按"同时满足"处理
- 输出：库内 id、DOI、页码锚点、强度/局限/可用三栏、一条参考文献行
- 排序：有 DOI 加分、有实质判断加分、"无关"与"证据不足"减分
- 作者与刊名：从 OCR 旁挂文本或 PDF 首页推测；取不到写「待补」并标注来源（首页推测 / 文件名推测）
- `--format apa` 切换格式；`--bib` 导出 BibTeX（仅含有 DOI 的条目）
- `--no-meta` 跳过作者推测，只出题目与 DOI

工具层同名 `lit_cite`（需重启会话让插件重新加载）。

## 推荐清单（recommend，2026-12-15 新增）

从 **L2 已判断、未 L3、有效正文**的文献中，按价值分排序生成待读清单：

```powershell
# 只看氮/磷循环，取前 20 篇；生成 JSON + 交互式 HTML
python scripts/lit.py recommend --topics "02,03" --top 20
```

- 价值分：L2 utility 的强信号（高价值/可直接/直接可用）+4、直接可用 +3、可用/可借/参考 +1；否定片段不重复加分；有期刊层级（`journalMeta`）时 高 +3 / 中上 +2 / 中 +1，引用数最多 +2
- 默认排除：`excluded`、重复冗余、L2 证据不足、已 L3、无正文字数；可用 `--include-l3` / `--include-weak` / `--include-empty` 放宽
- 推荐等级自动分为 强推 / 推荐 / 可选；每篇给出 `value`（主要价值点）与 `advice`（推荐建议）
- `--annotations <json>` 可按 id 覆盖 `level` / `value` / `advice` / `tag`（用于人工复核后的精确措辞）
- 输出 JSON 与交互式 HTML；HTML 支持检查勾选、按建议等级/主题筛选、搜索、复制已选 ID / 题目、下载 JSON
- 期刊指标默认读配置 `journalMeta`（相对插件根目录），没有则只按 L2 信号排序；`--journal <json>` 可指定

工具层同名 `lit_recommend`（需重启会话让插件重新加载）。

## 自测

```powershell
python scripts/lit_self_test.py --root "<文献根>\<小样本目录>"
```

覆盖 init → index → l1 → dossier → commit-l2 → gate-presets → gate-set → status → cite → recommend。
