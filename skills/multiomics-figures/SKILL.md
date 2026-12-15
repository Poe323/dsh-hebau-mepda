---
name: multiomics-figures
description: 当用户要用组学/多组学数据出发表级图（热图、火山图、PCA、UpSet、相关性热图、箱线图、组成堆叠、Circos、富集气泡、韦恩、森林图），或要求把基因/蛋白/代谢物/微生物组表格画成可投稿的图时使用。用 R（ComplexHeatmap / ggplot2 / clusterProfiler）按期刊规格输出 PNG(600 dpi) + PDF 矢量，并自带一套现成函数与配色。
---

# 多组学绘图（R）

本技能自带可运行的 R 源码（`assets/`）与一套期刊样式。**直接 source 使用，不要重写绘图代码**。

## 1. 先确认环境（30 秒）

按顺序找 R：

1. 项目里的 `tools/R/bin/Rscript.exe`（本机已有）
2. `PATH` 上的 `Rscript` / `Rscript.exe`

```powershell
& "<project>\tools\R\bin\Rscript.exe" --version
```

- 有 R：直接进第 2 步。
- 没 R：让用户确认后运行 `assets/setup_windows.ps1`（静默安装 R 4.6 + 依赖包到项目目录，不需要管理员权限），再用 `assets/install_pkgs.R` 补包。
- 缺包：`Rscript -e "requireNamespace('ComplexHeatmap')"` 返回 FALSE 时，运行 `assets/install_pkgs.R`。

## 2. 数据约定

| 数据 | 格式 |
|---|---|
| 表达/丰度矩阵 | CSV：第一列特征名，其余每列一个样本。`read.csv(f, row.names=1, check.names=FALSE)` |
| 分组 | 命名向量：`groups <- c(CK1="CK", CK2="CK", T1="T", T2="T")` |
| 差异结果 | 至少两列：`log2FC`、`p_value`；有基因名列更好 |
| 富集结果 | `as.data.frame(enrichGO(...))`，含 `Description/GeneRatio/p.adjust/Count` |
| 相关性 | 特征 × 样本矩阵（函数内部转置后算特征间相关） |

## 3. 出图流程

```r
BASE <- "<skill 工具返回的 base directory>"
source(file.path(BASE, "assets", "style.R"))
source(file.path(BASE, "assets", "plots.R"))

out <- file.path(getwd(), "out"); dir.create(out, showWarnings = FALSE, recursive = TRUE)

ht <- plot_heatmap(mat, row_group = omics_of_feature, col_group = groups,
                   title = "Multi-omics landscape")
save_plot(ht, file.path(out, "fig1_heatmap"), width = 150, height = 165)
```

`save_plot()` 一次写 `.png`（600 dpi）和 `.pdf`（矢量、字体嵌入），`width/height` 单位毫米。

## 4. 可用函数（`assets/plots.R`）

| 函数 | 输入 | 说明 |
|---|---|---|
| `plot_heatmap(mat, row_group=, col_group=)` | 特征 × 样本 | 行 z-score、按组学 split、注释条 |
| `plot_volcano(df, log2fc=, pval=, label=)` | 差异表 | 上下调配色 + ggrepel 标注 |
| `plot_pca(mat, groups)` | 样本 × 特征 | 95% 置信椭圆、方差百分比 |
| `plot_upset(sets)` | 命名 list | 集合交集条形图 + 点阵（list 输入） |
| `plot_upset_matrix(mat, top_n=)` | 0/1 特征×样本 | UpSet（矩阵输入，列为集合；`omics_plot(kind="upset")` 用它） |
| `plot_cor(df)` | 特征 × 样本 | 下三角 r 值热图 |
| `plot_box(df, value, group)` | 长表 | 箱线 + 抖动 + 显著性 |
| `plot_composition(df)` | 样本 × 分类 | 相对丰度堆叠，Others 置顶 |
| `plot_circos(links)` | 源/靶/权重 | 直接画到当前设备 |
| `plot_enrich(df)` | enrichResult 转表 | 气泡图（对象输入） |
| `plot_enrich_table(df, top_n=)` | term/pvalue/padj 表 | 条形 + 气泡双联图（`omics_plot(kind="enrich")` 用它） |
| `plot_venn(sets)` | 2–4 组 | 韦恩图 |
| `plot_forest(df)` | term/HR/lower/upper | 森林图 |
| `plot_pcoa(mat, groups)` | 物种×样本 | Bray-Curtis PCoA + PERMANOVA |
| `plot_alpha_div(mat, groups)` | 计数表 | Shannon / 物种数 |
| `plot_diff_taxa(mat, groups)` | 计数表 + 两组 | 差异物种 log2FC 条形 |
| `plot_cor_cross(x, y)` | 两个特征×样本 | 物种-代谢物相关热图 |
| `plot_cor_network(x, y)` | 两个特征×样本 | 关联网络（r/FDR 筛边，自动去孤立点） |
| `plot_procrustes(x, y, groups)` | 两个特征×样本 | Procrustes + Mantel |
| `plot_pathway(mat, groups)` | 通路×样本 | 差异通路条形 + 通路热图 |
| `plot_sparcc(mat)` | 物种×样本 | SparCC 共现网络（SpiecEasi） |
| `plot_rda(mat, env, groups=)` | 特征×样本 + 环境因子 | RDA / CCA 排序 |
| `plot_lefse(mat, groups)` | 物种×样本 | LEfSe 风格 LDA 条形 |
| `plot_group_bar(mat, groups, top_n=)` | 特征×样本 + 分组 | 组均值横向条形（均值 ± SD） |
| `plot_violin(mat, groups, top_n=)` | 特征×样本 + 分组 | 分组小提琴 + 内嵌箱线 |
| `plot_letter_bar(mat, groups, test=)` | 特征×样本 + 分组 | 组均值 + 多重比较字母（wilcox/t.test） |
| `plot_sankey(df, top_n=)` | 2–3 列分类（可带数值流量） | 桑基图（层间流向） |
| `plot_roc(df, title=)` | label 列 + 数值打分列 | 多 marker ROC + AUC |

| `plot_plsda(mat, groups)` | 特征×样本 + 分组 | PLS-DA/OPLS-DA 得分图（ropls） |
| `plot_nmds(mat, groups)` | 特征×样本 + 分组 | Bray-Curtis NMDS + stress |
| `plot_tsne(mat, groups)` | 特征×样本 + 分组 | t-SNE（Rtsne，perplexity 自适应） |
| `plot_umap(mat, groups)` | 特征×样本 + 分组 | UMAP（uwot） |
| `plot_trend(mat, groups, k=4)` | 特征×样本 + 分组 | 组均值 z-score 的 k-means 趋势分面 |
| `plot_bubble(df)` | x/y（可选 size/label） | 通用气泡图 |
| `plot_ternary(df, groups=)` | 3 列数值 | 三元图（重心坐标） |
| `plot_radar(mat, groups, top_n=6)` | 特征×样本 + 分组 | 雷达图（各组多边形） |
| `plot_ecdf(mat, groups)` | 特征×样本 + 分组 | 累积分布曲线 |
| `plot_broken_axis(df)` | 标签 + 数值 | 断轴柱状图（ggbreak，比值 >2.5 时断轴） |

| `plot_venn_matrix(mat)` | 0/1 特征×样本（列为集合） | 韦恩图 2–4 组 |
| `plot_forest_table(df)` | term + HR/OR/log2FC + lower/upper | 森林图（自动识别列名） |
| `plot_circos_table(df)` | 源/靶/权重 | 和弦图（circlize） |
| `plot_rarefaction(mat, groups=)` | 计数矩阵 | 稀释曲线（vegan） |
| `plot_rank_curve(mat, groups=)` | 特征×样本 | Rank-abundance 曲线 |
| `plot_vpa(mat, env)` | 特征×样本 + 环境因子 | 方差分解（varpart） |
| `plot_ma(df)` | log2FC + mean | MA 图 |
| `plot_km(df)` | time + status + group | 生存曲线（log-rank） |
| `plot_mantel(mat, env)` | 特征×样本 + 环境因子 | Mantel 检验条形 |
| `plot_raincloud(mat, groups)` | 特征×样本 + 分组 | 雨云图（半小提琴+箱线+散点） |
| `plot_paired(df)` | id/group/value | 配对连线图 |
| `plot_scatter_reg(df)` | 两列数值 | 散点+回归+r/p |
| `plot_lollipop(df)` | 标签+数值 | 棒棒糖图 |
| `plot_area(df)` | 样本×分类 | 堆积面积图 |
| `plot_dotplot(df)` | feature/group/value | 点图 |
| `plot_gsea(df)` | pathway/NES/padj | GSEA 汇总条形 |
| `plot_enrich_circle(df)` | term + pvalue | 富集圈图 |
| `plot_cnet(df)` | gene/term | 富集二部网络 |
| `plot_treemap(df)` | 分类列 + 数值 | 矩形树图 |
| `plot_tree(newick, groups=)` | Newick 文件 | 系统发育树（ggtree） |
| `plot_genome_circle(fasta, gff, window=)` | FASTA + GFF3 | 基因组圈图（CDS 双链 + GC + GC skew，circlize） |

配色常量：`PAL_OKABE`、`PAL_OMICS`、`PAL_GROUP`、`PAL_MANY`（>8 类时用）、`PAL_DIV`、`PAL_SEQ`；
尺寸：`W_SINGLE = 89`、`W_DOUBLE = 183`（mm）。
ggplot 图统一加 `theme_multomics_auto()`。

## 5. 硬性限制（本机实测，别踩）

1. **R 不能走 HTTPS**：Schannel 拿不到凭证，`https://` 一律 SSL 失败。装包只能用 http 镜像（`assets/install_pkgs.R` 已配好清华源）。
2. **没有 Rtools**（make/gcc）：只能装 Windows 二进制包和纯 R 源码包；带 C/C++ 的源码包装不了。
3. **字体只有 `sans`/`serif`/`mono`**：写 `family="Arial"` 会回退并警告，图内文字保持英文。
4. 中文标注在这台机器上不可靠，如需中文图，先做一次试渲染确认没有方框。

## 6. 质量检查（交付前必做）

- 打开生成的 PNG 逐张看：**标签是否重叠、图例是否压住数据、坐标/标题是否被裁**。
- 数值必须来自用户数据；**不得为了好看编造统计量或显著性**。
- 交付时说明：图路径、尺寸、检验方法（t 检验/Wilcoxon）、阈值（FC、p/FDR）。
- 单张失败不要拖垮整套：用 `try()` 包住，报告哪张失败及原因。

## 7. 常见报错

| 报错 | 处理 |
|---|---|
| `there is no package called 'X'` | 跑 `assets/install_pkgs.R` 补装 |
| `font family not found` | 换成 `sans` |
| ComplexHeatmap `UpSet(list)` 报 class matrix 错 | 用 `plot_upset()`，它内部已转 comb matrix |
| `SSL connect error` | 镜像改 http，别用 https |
| 中文显示方框 | 图内文字改英文 |

## 8. 演示

`assets/run_demo.R` 用模拟数据一次生成 12 张图，可先跑通再换真实数据：

```powershell
& "<project>\tools\R\bin\Rscript.exe" "<BASE>\assets\run_demo.R"
# 图默认写到当前目录的 out/，可用 $env:MULTIOMICS_OUT 指定
```
