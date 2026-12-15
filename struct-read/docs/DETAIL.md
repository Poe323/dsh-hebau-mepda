# 结构化阅读

把文献库从「一篇段笔记」变成「一张可筛选的表」。

## 为什么需要它

段落式笔记只能被关键词撞到，**没法跨文献比较**。想回答"库里哪些实验在 45℃ 做酶解"、"不同论文报的酶活单位谁高谁低"，段落笔记做不到——措辞不同、数值埋在中文里。

字段表可以：

```sql
SELECT lib_id, numbers FROM read_struct
WHERE method LIKE '%45℃%' AND numbers LIKE '%U/%'
```

## 三个工具

| 工具 | 用途 |
|---|---|
| `struct_status` | 覆盖统计：多少篇有定量结果/方法/锚点，多少篇有人工判断字段 |
| `struct_query` | 跨文献筛选（关键词、指定 id、原生 SQL），**单位防误配** |
| `struct_fill` | 机器预填 numbers / method / anchor，幂等可续跑 |

## 表结构

```sql
CREATE TABLE read_struct(
  lib_id    INTEGER PRIMARY KEY,
  question  TEXT,   -- 研究问题      （人工）
  system    TEXT,   -- 体系/菌株     （人工）
  method    TEXT,   -- 方法条件      （机器预填）
  numbers   TEXT,   -- 定量结果      （机器预填）
  strength  TEXT,   -- 结论强弱      （人工）
  limits    TEXT,   -- 局限          （人工）
  utility   TEXT,   -- 本组可用性    （人工）
  anchor    TEXT,   -- 原文锚点 rel#pN-M  （机器）
  snippet   TEXT,   -- 原文原句      （机器）
  level     TEXT,   -- 证据等级 A/B/C
  filled_by TEXT,   -- machine / l2 / l3
  checked_at TEXT
);
```

**`anchor` + `snippet` 是这套设计的关键**：有了页码，任何字段都能一秒钟回原文核对，机器填错了也不会静默传播。

## 单位防误配

首次实测就踩到坑：查 `U/g`（酶活单位）把 `cfu/g`（菌落数）全带出来了。现在的查询器内置冲突表：

```
U/g   ↔ cfu/g    U/mL ↔ cfu/mL    g/L ↔ mg/L    mg/kg ↔ g/kg
```

关键词转成正则时加边界与负向前瞻，单位大小写敏感。

## 字段可靠性（实测）

| 字段 | 可用率 | 说明 |
|---|---|---|
| `anchor` | ~97% | 直接可用，rel + 页码区间 |
| `numbers` | 70–80% | 提取结果句；个别含 OCR 残留或段落截断 |
| `method` | ~50% | 噪声较大：会混入目录条目、参考文献行、章节标题 |
| 人工字段 | 0%（初始）| 由 L2/L3 逐步补 |

**引用前务必用 anchor 回原文核对**，尤其是数值与条件。

## 三层设计

```
L1 机器预填（脚本）   → numbers / method / anchor      全库覆盖，0 模型成本
L2 快速判断（人工）   → strength / limits / utility    每篇 3–5 句
L3 精读（人工）       → question / system / snippet    仅核心方向
```

段落笔记（`lib.key_points`）保留不动，它是 nuance 的来源；字段表负责检索与取数。

## 配置

| 字段 | 含义 |
|---|---|
| `structDir` | 存放 `_struct_query.py` / `_read_struct.py` 的项目目录 |
| `pythonPath` | 装了 pymupdf 的解释器 |
| `defaultLimit` | `struct_query` 默认返回条数 |

## 已知限制

- 只做**抽取**，不判断可信度——`strength` / `limits` 必须人工填。
- 中文全角数字、表格排版会造成断句，个别数值句前后不完整。
- 扫描件依赖已有 OCR 文本；未 OCR 的扫描件无法预填。
- 不做去重合并：同一文献多副本会各自有一行（用 `lib_id` 区分）。
