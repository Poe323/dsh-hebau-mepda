# dsh-multiomics-figures

把「多组学数据 → 投稿级图」做成 DeepSeek Harness 的**工具插件**：Agent 直接调用
`omics_plot` 出图，不再现场手写 R 代码。当前 **55 种图型**，全部纯本地 R 渲染。

## 工具

| 工具 | 作用 | 计费 |
|---|---|---|
| `omics_check_env` | 检查 Rscript 与绘图包 | 免费 |
| `omics_list` | 列出本会话已出的图 | 免费 |
| `omics_plot` | 出图（55 种 kind，见下） | 纯本地，无 API 费用 |

## 图型（55）

### 基础与分布（10）

| kind | 说明 | 需要 |
|---|---|---|
| `heatmap` | 多组学注释热图（按组学分块） | data；可选 groups / row_group |
| `volcano` | 火山图 | data 含 log2FC、p_value |
| `pca` | PCA + 95% 椭圆 | data + groups |
| `cor` | 特征间相关性热图 | data |
| `box` | 箱线图 + 显著性 | data 含 value、group |
| `composition` | 组成堆叠（样本×分类） | data |
| `group_bar` | 组均值横向条形（±SD） | data + groups |
| `violin` | 分组小提琴 + 内嵌箱线 | data + groups |
| `letter_bar` | 组均值 + 多重比较字母 | data + groups；可选 test |
| `ecdf` | 累积分布曲线 | data + groups |

### 群落与微生物组（10）

| kind | 说明 | 需要 |
|---|---|---|
| `pcoa` | Bray-Curtis PCoA + PERMANOVA | data + groups |
| `alpha_div` | Shannon / 物种数箱线 | data（计数表）+ groups |
| `diff_taxa` | 差异物种 log2FC 条形 | data + groups（两组） |
| `rarefaction` | 稀释曲线 | data（计数矩阵） |
| `rank_curve` | Rank-abundance 曲线 | data |
| `vpa` | 方差分解（varpart） | data + env |
| `mantel` | Mantel 检验条形 | data + env |
| `sparcc` | SparCC 共现网络 | data |
| `radar` | 分组雷达图 | data + groups |
| `ternary` | 三元图 | 3 列数值 |

### 多组学关联（7）

| kind | 说明 | 需要 |
|---|---|---|
| `cor_cross` | 物种-代谢物相关热图 | data + data2 |
| `cor_network` | 关联网络（FDR 筛边） | data + data2；可选 r_cut / p_cut |
| `procrustes` | Procrustes + Mantel | data + data2 + groups |
| `rda` | RDA 排序 | data + env |
| `cca` | CCA 排序 | data + env |
| `bubble` | 通用气泡图 | x/y（可选 size/label） |
| `cnet` | 基因-条目二部网络 | gene/term |

### 差异、降维与统计（11）

| kind | 说明 | 需要 |
|---|---|---|
| `plsda` | PLS-DA / OPLS-DA 得分图 | data + groups |
| `nmds` | NMDS + stress | data + groups |
| `tsne` | t-SNE | data + groups |
| `umap` | UMAP | data + groups |
| `trend` | k-means 趋势分面 | data + groups；可选 k |
| `ma` | MA 图 | log2FC + mean |
| `km` | 生存曲线 | time + status（+ group） |
| `scatter_reg` | 散点 + 回归 + r/p | 两列数值 |
| `paired` | 配对连线图 | id/group/value |
| `forest` | 森林图 | term + HR/OR/log2FC（+ CI） |
| `broken_axis` | 断轴柱状图 | 标签 + 数值 |

### 富集与通路（5）

| kind | 说明 | 需要 |
|---|---|---|
| `enrich` | 富集条形 + 气泡双联 | term + pvalue/padj |
| `pathway` | KEGG 通路差异条形 + 热图 | data + groups |
| `gsea` | GSEA 汇总条形 | pathway + NES |
| `enrich_circle` | 富集圈图 | term + pvalue |
| `dotplot` | 点图 | feature/group/value |

### 组成、层级与关系（7）

| kind | 说明 | 需要 |
|---|---|---|
| `venn` | 韦恩图（2–4 组） | 0/1 矩阵 |
| `upset` | UpSet 交集图 | 0/1 矩阵 |
| `sankey` | 桑基图 | 2–3 列分类（+ 数值） |
| `area` | 堆积面积图 | 样本×分类 |
| `treemap` | 矩形树图 | 分类列 + 数值 |
| `circos` | 和弦图 | 源/靶/权重 |
| `lollipop` | 棒棒糖图 | 标签 + 数值 |

### 基因组与进化（2）

| kind | 说明 | 需要 |
|---|---|---|
| `genome_circle` | 基因组圈图（CDS 双链 + GC + GC skew） | data=FASTA，gff=GFF3；可选 window |
| `tree` | 系统发育树 | data=Newick；可选 groups |

### 签名与差异分析（3）

| kind | 说明 | 需要 |
|---|---|---|
| `roc` | ROC 曲线 + AUC | label + 数值打分列 |
| `lefse` | LEfSe 风格 LDA 条形 | data + groups |
| `dotplot` | 已在富集类列出 | — |

## 数据格式

- 矩阵 CSV：第一列特征名，其余每列一个样本
- 分组表：`sample,group`；环境因子表：`sample` + 数值列
- 组学注释表：`feature,omics`
- 长表类（box / enrich / sankey / roc / bubble / forest / ma / km / paired / scatter_reg / lollipop / dotplot / gsea / cnet / treemap）按各自列名约定
- 基因组圈图：`data` 给 FASTA 路径、`gff` 给 GFF3 路径

## 输出

600 dpi PNG + 矢量 PDF（字体嵌入），默认字号 7.5 pt。
记录写在本会话的 `figures.json`，可用 `omics_list` 查看。

## 配置

| 字段 | 说明 |
|---|---|
| `rscriptPath` | Rscript 绝对路径；留空自动找注册表 / `<cwd>/tools/R` / PATH |
| `dataDirectory` | 记录与元数据根目录，默认 `$DSH_HOME/multiomics-figures` |
| `dpi` | PNG 分辨率，默认 600 |
| `baseSize` | 基础字号，默认 7.5 |

## 依赖

R 3.6+，以及：`ComplexHeatmap`、`ggplot2`、`ggpubr`、`patchwork`、`circlize`、`ggrepel`、
`vegan`、`ropls`、`Rtsne`、`uwot`、`ggalluvial`、`pROC`、`multcompView`、`ggvenn`、
`treemapify`、`ggbreak`、`ggtree`、`survival`、`igraph`。

缺包时 `omics_check_env` 会列出；`Rscript -e "install.packages(...)"` 用 http 镜像安装。

## 安装（本地目录）

```
dsh plugin --profile desktop add <本目录>
```

或在 Plugins → Add plugin 里选择本目录。安装/更新后需重启 DSH 才会加载新的工具枚举。

## 说明

- 图内文字用英文：本机 R 只识别 `sans`/`serif`/`mono`。
- 出图失败先调 `omics_check_env`；不要反复重试。
- `skills/multiomics-figures/SKILL.md` 是同一套能力的文档版，供人或 Agent 阅读。
