### 多组学常用图 —— 一行调用（依赖 style.R 里的配色和主题）------------------

`%||%` <- function(a, b) if (is.null(a)) b else a

## 1. 多组学注释热图 ---------------------------------------------------------
## mat: 行 = 基因/蛋白/代谢物，列 = 样本
## row_group: 命名向量，名字是特征，值是组学名（如 Transcriptome）
## col_group: 命名向量，名字是样本，值是分组（如 CK/T）
plot_heatmap <- function(mat, row_group = NULL, col_group = NULL,
                         zscore = TRUE, cluster_rows = TRUE, cluster_cols = FALSE,
                         show_row_names = NULL, title = NULL,
                         col = PAL_DIV, ...) {
  mat <- as.matrix(mat)
  if (zscore) mat <- t(scale(t(mat)))
  mat[is.na(mat)] <- 0
  if (is.null(show_row_names)) show_row_names <- nrow(mat) <= 45

  top <- NULL
  if (!is.null(col_group)) {
    cg <- factor(col_group[colnames(mat)])
    pal <- stats::setNames(PAL_GROUP[seq_along(levels(cg))], levels(cg))
    top <- ComplexHeatmap::HeatmapAnnotation(
      Group = cg, col = list(Group = pal), show_annotation_name = FALSE,
      annotation_legend_param = list(title_gp = grid::gpar(fontsize = 7),
                                     labels_gp = grid::gpar(fontsize = 6))
    )
  }

  left <- NULL
  row_split <- NULL
  if (!is.null(row_group)) {
    rg <- factor(row_group[rownames(mat)])
    lv <- levels(rg)
    pal <- stats::setNames(
      ifelse(lv %in% names(PAL_OMICS), PAL_OMICS[lv], PAL_OKABE[seq_along(lv)]), lv
    )
    left <- ComplexHeatmap::rowAnnotation(
      Omics = rg, col = list(Omics = pal), show_annotation_name = FALSE,
      annotation_legend_param = list(title_gp = grid::gpar(fontsize = 7),
                                     labels_gp = grid::gpar(fontsize = 6))
    )
    row_split <- rg
  }

  breaks <- seq(-2.5, 2.5, length.out = length(col))
  ht <- ComplexHeatmap::Heatmap(
    mat, name = if (zscore) "z-score" else "value",
    col = circlize::colorRamp2(breaks, col),
    top_annotation = top, left_annotation = left,
    row_split = row_split,
    column_split = if (!is.null(col_group)) factor(col_group[colnames(mat)]) else NULL,
    cluster_rows = cluster_rows, cluster_columns = cluster_cols,
    show_row_names = show_row_names, show_column_names = TRUE,
    row_names_gp = grid::gpar(fontsize = 5),
    column_names_gp = grid::gpar(fontsize = 5.5),
    column_names_rot = 90,
    row_gap = grid::unit(1, "mm"), column_gap = grid::unit(1, "mm"),
    border = FALSE, column_title = title,
    column_title_gp = grid::gpar(fontsize = 9, fontface = "bold"),
    row_title_gp = grid::gpar(fontsize = 7.5, fontface = "bold"),
    heatmap_legend_param = list(title_gp = grid::gpar(fontsize = 7),
                                labels_gp = grid::gpar(fontsize = 6))
  )
  ht
}

## 2. 火山图 -----------------------------------------------------------------
plot_volcano <- function(df, log2fc = "log2FC", pval = "p_value", label = "gene",
                         fc_cut = 1, p_cut = 0.05, n_label = 8,
                         title = "Volcano", max_overlaps = Inf) {
  d <- df
  d$.y <- -log10(pmax(d[[pval]], 1e-300))
  d$.dir <- ifelse(d[[log2fc]] >= fc_cut & d[[pval]] < p_cut, "Up",
                   ifelse(d[[log2fc]] <= -fc_cut & d[[pval]] < p_cut, "Down", "NS"))
  d$.dir <- factor(d$.dir, levels = c("Up", "Down", "NS"))
  n_up <- sum(d$.dir == "Up"); n_dn <- sum(d$.dir == "Down")

  lab <- d[d$.dir != "NS", ]
  lab <- lab[order(lab[[pval]]), ]
  lab <- utils::head(lab, n_label)

  ggplot2::ggplot(d, ggplot2::aes(x = .data[[log2fc]], y = .data$.y)) +
    ggplot2::geom_point(ggplot2::aes(colour = .data$.dir), size = 0.8,
                        alpha = 0.85, stroke = 0) +
    ggplot2::scale_colour_manual(
      values = c(Up = "#D55E00", Down = "#0072B2", NS = "#BFBFBF"), drop = FALSE
    ) +
    ggplot2::geom_vline(xintercept = c(-fc_cut, fc_cut), linetype = "dashed",
                        linewidth = 0.25, colour = "#999999") +
    ggplot2::geom_hline(yintercept = -log10(p_cut), linetype = "dashed",
                        linewidth = 0.25, colour = "#999999") +
    ggrepel::geom_text_repel(
      data = lab, ggplot2::aes(label = .data[[label]]),
      size = 1.9, min.segment.length = 0, segment.size = 0.2,
      segment.colour = "#999999", max.overlaps = max_overlaps, seed = 1
    ) +
    ggplot2::annotate("text", x = -Inf, y = Inf, hjust = -0.1, vjust = 1.4,
                      label = sprintf("\u2191 %d   \u2193 %d", n_up, n_dn),
                      size = 2.1, colour = "#555555") +
    ggplot2::labs(x = expression(log[2] ~ "fold change"),
                  y = expression(-log[10] ~ italic(P)), title = title) +
    theme_multomics_auto() +
    ggplot2::theme(legend.position = "none")
}

## 3. PCA --------------------------------------------------------------------
## mat: 行 = 样本，列 = 特征
plot_pca <- function(mat, groups, title = "PCA", ellipse = TRUE) {
  mat <- as.matrix(mat)
  mat <- mat[, apply(mat, 2, stats::sd) > 0, drop = FALSE]
  pca <- stats::prcomp(mat, center = TRUE, scale. = TRUE)
  pct <- round(100 * pca$sdev^2 / sum(pca$sdev^2), 1)
  d <- data.frame(pca$x[, 1:2], group = factor(groups[rownames(mat)]))

  p <- ggplot2::ggplot(d, ggplot2::aes(x = PC1, y = PC2, colour = group)) +
    ggplot2::geom_point(size = 2, stroke = 0) +
    ggplot2::scale_colour_manual(values = PAL_GROUP) +
    ggplot2::labs(x = sprintf("PC1 (%.1f%%)", pct[1]),
                  y = sprintf("PC2 (%.1f%%)", pct[2]), title = title) +
    theme_multomics_auto()
  if (ellipse) {
    p <- p + ggplot2::stat_ellipse(level = 0.95, linewidth = 0.35, show.legend = FALSE)
  }
  p
}

## 4. UpSet 交集图 -----------------------------------------------------------
## sets: 命名 list，每个元素是一个字符向量（如四个差异基因名单）
plot_upset <- function(sets, comb_col = unname(PAL_OKABE[1]),
                       pt_size = grid::unit(2.2, "mm"), lwd = 1.2, ...) {
  ## 注：ComplexHeatmap 2.29 直接传 list 会报错，先转成组合矩阵
  cm <- ComplexHeatmap::make_comb_mat(sets)
  ComplexHeatmap::UpSet(
    cm, comb_col = comb_col, pt_size = pt_size, lwd = lwd,
    bg_col = "#F2F2F2",
    row_names_gp = grid::gpar(fontsize = 7.5),
    column_names_gp = grid::gpar(fontsize = 6), ...
  )
}

## 5. 相关性热图 -------------------------------------------------------------
## df: 行 = 特征，列 = 样本（先转置再算相关，得到"特征×特征"矩阵）
plot_cor <- function(df, method = "spearman", title = "Correlation",
                     show_value = TRUE) {
  cm <- stats::cor(t(as.matrix(df)), method = method)
  idx <- which(lower.tri(cm), arr.ind = TRUE)
  d <- data.frame(
    x = rownames(cm)[idx[, 1]], y = colnames(cm)[idx[, 2]], r = cm[idx]
  )
  d$x <- factor(d$x, levels = rownames(cm))
  d$y <- factor(d$y, levels = rev(rownames(cm)))

  p <- ggplot2::ggplot(d, ggplot2::aes(x = x, y = y, fill = r)) +
    ggplot2::geom_tile(colour = "white", linewidth = 0.3) +
    ggplot2::scale_fill_gradientn(colours = PAL_DIV, limits = c(-1, 1),
                                  name = paste0(tools::toTitleCase(method), " r")) +
    ggplot2::coord_fixed() +
    ggplot2::labs(x = NULL, y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.text.x = ggplot2::element_text(angle = 90, hjust = 1, vjust = 0.5),
                   axis.line = ggplot2::element_blank(),
                   axis.ticks = ggplot2::element_blank())
  if (show_value) {
    p <- p + ggplot2::geom_text(ggplot2::aes(label = sprintf("%.2f", r)),
                                size = 1.6, colour = "#222222")
  }
  p
}

## 6. 箱线图 + 显著性 --------------------------------------------------------
plot_box <- function(df, value, group, order = NULL, comparisons = NULL,
                     test = "wilcox.test", title = NULL, ylab = NULL) {
  df[[group]] <- factor(df[[group]], levels = order)
  p <- ggpubr::ggboxplot(df, x = group, y = value, color = group,
                         palette = PAL_GROUP, add = "jitter",
                         add.params = list(size = 0.6, alpha = 0.7),
                         width = 0.5, outlier.shape = NA) +
    ggplot2::labs(x = NULL, y = ylab %||% value, title = title %||% "") +
    theme_multomics_auto() +
    ggplot2::theme(legend.position = "none")
  if (!is.null(comparisons)) {
    p <- p + ggpubr::stat_compare_means(comparisons = comparisons,
                                        method = test, label = "p.signif",
                                        size = 2.4, tip.length = 0.01)
  }
  p
}

## 7. 组成堆叠柱状图 --------------------------------------------------------
## df: 行 = 样本，列 = 分类（物种/通路）
plot_composition <- function(df, top_n = 8, title = "Composition",
                             ylab = "Relative abundance (%)") {
  df <- as.data.frame(df)
  cs <- rowSums(df)
  if (all(cs > 1.5)) df <- df / cs          # 只有计数表才归一化；比例表保持原值
  keep <- names(sort(colMeans(df), decreasing = TRUE))[seq_len(min(top_n, ncol(df)))]
  rest <- setdiff(colnames(df), keep)
  out <- df[, keep, drop = FALSE]
  ## Others = 剩余分类 + 表里没有列出的部分（保证堆叠到 100%）
  if (length(rest) || any(rowSums(out) < 0.999)) {
    out[["Others"]] <- pmax(0, 1 - rowSums(out))
  }
  ## Others 永远放最上面（最后画）
  out <- out[, c(setdiff(colnames(out), "Others"), intersect("Others", colnames(out))),
             drop = FALSE]

  long <- data.frame(sample = rownames(out), out, check.names = FALSE)
  long <- tidyr::pivot_longer(long, cols = -sample, names_to = "taxon", values_to = "abund")
  long$sample <- factor(long$sample, levels = rownames(out))
  long$taxon <- factor(long$taxon, levels = colnames(out))

  base_pal <- if (nlevels(long$taxon) <= length(PAL_OKABE)) PAL_OKABE else PAL_MANY
  pal <- stats::setNames(rep(base_pal, length.out = nlevels(long$taxon)),
                         levels(long$taxon))
  if ("Others" %in% names(pal)) pal[["Others"]] <- "#9E9E9E"

  ggplot2::ggplot(long, ggplot2::aes(x = sample, y = abund * 100, fill = taxon)) +
    ggplot2::geom_col(width = 0.75, colour = "white", linewidth = 0.2) +
    ggplot2::scale_fill_manual(values = pal, name = "Taxon") +
    ggplot2::scale_y_continuous(expand = c(0, 0)) +
    ggplot2::labs(x = NULL, y = ylab, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.text.x = ggplot2::element_text(angle = 90, hjust = 1, vjust = 0.5),
                   legend.key.size = grid::unit(7, "pt"),
                   legend.text = ggplot2::element_text(size = 5))
}

## 8. Circos 圈图 ------------------------------------------------------------
## links: data.frame(source, target, weight)；直接画到当前设备
plot_circos <- function(links, title = NULL) {
  links <- as.data.frame(links)
  cols <- unique(c(links[[1]], links[[2]]))
  grid_col <- stats::setNames(rep(PAL_OKABE, length.out = length(cols)), cols)
  circlize::chordDiagram(
    links[, 1:3],
    grid.col = grid_col,
    transparency = 0.65,
    annotationTrack = c("name", "grid"),
    annotationTrackHeight = c(0.03, 0.02),
    scale = TRUE
  )
  if (!is.null(title)) graphics::title(main = title, cex.main = 0.9)
  invisible(NULL)
}

## 9. 富集分析气泡图 ---------------------------------------------------------
## df: clusterProfiler 的 enrichResult 用 as.data.frame() 转出来的表，
##     至少要有 Description / GeneRatio / p.adjust / Count 四列
plot_enrich <- function(df, description = "Description", ratio = "GeneRatio",
                        pval = "p.adjust", count = "Count",
                        title = "Enrichment", top_n = 15) {
  d <- as.data.frame(df)
  if (is.character(d[[ratio]]) && any(grepl("/", d[[ratio]]))) {
    num <- as.numeric(sub("/.*", "", d[[ratio]]))
    den <- as.numeric(sub(".*/", "", d[[ratio]]))
    d$.ratio <- num / pmax(den, 1)
  } else {
    d$.ratio <- as.numeric(d[[ratio]])
  }
  d <- d[order(d[[pval]]), ]
  d <- utils::head(d, top_n)
  d[[description]] <- factor(d[[description]], levels = rev(unique(d[[description]])))

  ggplot2::ggplot(d, ggplot2::aes(x = .data$.ratio, y = .data[[description]])) +
    ggplot2::geom_point(ggplot2::aes(size = .data[[count]],
                                     colour = -log10(.data[[pval]]))) +
    ggplot2::scale_colour_gradientn(
      colours = c("#0072B2", "#56B4E9", "#FDDBC7", "#B2182B"),
      name = expression(-log[10] ~ italic(P))
    ) +
    ggplot2::scale_size_continuous(range = c(0.6, 3.6), name = "Count") +
    ggplot2::labs(x = "Gene ratio", y = NULL, title = title) +
    theme_multomics_auto()
}

## 10. 韦恩图（2-4 组）------------------------------------------------------
plot_venn <- function(sets, title = NULL) {
  if (!requireNamespace("ggvenn", quietly = TRUE)) {
    stop("需要 ggvenn：install.packages('ggvenn')")
  }
  n <- length(sets)
  if (n < 2 || n > 4) stop("韦恩图只支持 2-4 组；更多组请用 plot_upset")
  p <- ggvenn::ggvenn(
    sets, fill_color = PAL_GROUP[seq_len(n)],
    stroke_size = 0.3, set_name_size = 2.8, text_size = 2.8,
    show_percentage = FALSE
  )
  p + ggplot2::labs(title = title) + theme_multomics_auto() +
    ggplot2::theme(
      axis.line = ggplot2::element_blank(),
      axis.ticks = ggplot2::element_blank(),
      axis.text = ggplot2::element_blank(),
      axis.title = ggplot2::element_blank()
    )
}

## 11. 森林图 ---------------------------------------------------------------
## df: 至少要有 term / estimate / low / high 四列（如 HR 与 95% CI）
plot_forest <- function(df, term = "term", estimate = "HR",
                        low = "lower", high = "upper",
                        title = "Forest plot", xlab = "Hazard ratio", ref = 1) {
  d <- as.data.frame(df)
  d[[term]] <- factor(d[[term]], levels = rev(unique(d[[term]])))
  ggplot2::ggplot(d, ggplot2::aes(y = .data[[term]])) +
    ggplot2::geom_vline(xintercept = ref, linetype = "dashed",
                        colour = "#999999", linewidth = 0.25) +
    ggplot2::geom_errorbar(
      ggplot2::aes(xmin = .data[[low]], xmax = .data[[high]]),
      orientation = "y", width = 0.18, linewidth = 0.4,
      colour = unname(PAL_OKABE[1])
    ) +
    ggplot2::geom_point(ggplot2::aes(x = .data[[estimate]]),
                        size = 1.5, colour = unname(PAL_OKABE[1])) +
    ggplot2::labs(x = xlab, y = NULL, title = title) +
    theme_multomics_auto()
}

## 统一成 样本 × 特征（行 = 样本）：特征×样本也行，自动转置
samples_by_features <- function(mat, groups) {
  m <- as.matrix(mat)
  if (all(rownames(m) %in% names(groups))) return(m)
  if (all(colnames(m) %in% names(groups))) return(t(m))
  stop("样本名与分组表对不上，请检查 CSV 的列名/行名")
}

## 12. PCoA / NMDS（Bray-Curtis + PERMANOVA）--------------------------------
## mat: 特征 × 样本（OTU/物种表）；groups: 命名向量
plot_pcoa <- function(mat, groups, method = "bray", title = "PCoA") {
  m <- samples_by_features(mat, groups)
  if (nrow(m) < 3) stop("样本名与分组表对不上，至少需要 3 个共同样本")
  g <- factor(groups[rownames(m)])
  if (nlevels(g) < 2) stop("PCoA 至少需要两组")

  d <- vegan::vegdist(m, method = method)
  pc <- stats::cmdscale(d, k = 2, eig = TRUE)
  ev <- pc$eig
  pct <- 100 * ev[1:2] / sum(ev[ev > 0])
  df <- data.frame(PC1 = pc$points[, 1], PC2 = pc$points[, 2], group = g)

  ad <- vegan::adonis2(d ~ g, permutations = 999)
  r2 <- ad[["R2"]][1]
  pv <- ad[["Pr(>F)"]][1]

  ggplot2::ggplot(df, ggplot2::aes(PC1, PC2, colour = group)) +
    ggplot2::geom_point(size = 2.2, stroke = 0) +
    ggplot2::stat_ellipse(level = 0.95, linewidth = 0.35, show.legend = FALSE) +
    ggplot2::scale_colour_manual(values = PAL_GROUP) +
    ggplot2::labs(x = sprintf("PCo1 (%.1f%%)", pct[1]),
                  y = sprintf("PCo2 (%.1f%%)", pct[2]),
                  title = title,
                  subtitle = sprintf("PERMANOVA: R2 = %.3f, P = %.3f", r2, pv)) +
    theme_multomics_auto()
}

## 13. Alpha 多样性（Shannon / 物种数）-------------------------------------
plot_alpha_div <- function(mat, groups, title = "Alpha diversity") {
  m <- samples_by_features(mat, groups)
  if (nrow(m) < 3) stop("样本名与分组表对不上")

  sh <- vegan::diversity(m, index = "shannon")
  ri <- rowSums(m > 0)
  df <- data.frame(sample = rownames(m), Shannon = as.numeric(sh),
                   Richness = as.numeric(ri),
                   group = factor(groups[rownames(m)]))
  long <- tidyr::pivot_longer(df, c("Shannon", "Richness"),
                              names_to = "metric", values_to = "value")
  long$metric <- factor(long$metric, levels = c("Shannon", "Richness"))

  p <- ggplot2::ggplot(long, ggplot2::aes(group, value, fill = group)) +
    ggplot2::geom_boxplot(width = 0.55, outlier.shape = NA, alpha = 0.75,
                          linewidth = 0.35) +
    ggplot2::geom_jitter(width = 0.12, size = 1, alpha = 0.8, height = 0) +
    ggplot2::facet_wrap(~metric, scales = "free_y") +
    ggplot2::scale_fill_manual(values = PAL_GROUP) +
    ggplot2::labs(x = NULL, y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(legend.position = "none")

  if (nlevels(long$group) == 2) {
    p <- p + ggpubr::stat_compare_means(
      comparisons = list(levels(long$group)),
      method = "wilcox.test", label = "p.signif", size = 2.4, tip.length = 0.01
    )
  }
  p
}

## 14. 跨组学相关热图（微生物 × 代谢物）------------------------------------
## x: 特征 × 样本（微生物）；y: 特征 × 样本（代谢物）；按样本对齐后算相关
plot_cor_cross <- function(x, y, method = "spearman", top_n = 20,
                           title = "Microbe-metabolite correlation") {
  x <- as.matrix(x); y <- as.matrix(y)
  common <- intersect(colnames(x), colnames(y))
  if (length(common) < 3) stop("两组数据没有足够的共同样本（至少 3 个）")
  x <- x[, common, drop = FALSE]; y <- y[, common, drop = FALSE]

  pick <- function(m) {
    v <- apply(m, 1, stats::sd, na.rm = TRUE)
    m[order(v, decreasing = TRUE)[seq_len(min(top_n, nrow(m)))], , drop = FALSE]
  }
  x <- pick(x); y <- pick(y)

  cm <- stats::cor(t(x), t(y), method = method)
  if (nrow(cm) > 1) cm <- cm[hclust(stats::as.dist(1 - cm))$order, , drop = FALSE]
  if (ncol(cm) > 1) cm <- cm[, hclust(stats::as.dist(1 - t(cm)))$order, drop = FALSE]

  long <- data.frame(
    taxa = factor(rep(rownames(cm), times = ncol(cm)), levels = rev(rownames(cm))),
    metabolite = factor(rep(colnames(cm), each = nrow(cm)), levels = colnames(cm)),
    r = as.vector(cm)
  )
  ggplot2::ggplot(long, ggplot2::aes(metabolite, taxa, fill = r)) +
    ggplot2::geom_tile(colour = "white", linewidth = 0.2) +
    ggplot2::scale_fill_gradientn(colours = PAL_DIV, limits = c(-1, 1),
                                  name = paste0(tools::toTitleCase(method), " r")) +
    ggplot2::coord_fixed() +
    ggplot2::labs(x = NULL, y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.text.x = ggplot2::element_text(angle = 90, hjust = 1, vjust = 0.5),
                   axis.line = ggplot2::element_blank(),
                   axis.ticks = ggplot2::element_blank())
}

## 15. 差异物种条形图（log2FC + Wilcoxon）-----------------------------------
plot_diff_taxa <- function(mat, groups, top_n = 15, title = "Differential taxa") {
  m <- t(samples_by_features(mat, groups))
  g <- factor(groups[colnames(m)])
  lv <- levels(g)
  if (length(lv) != 2) stop("差异物种图目前只支持两组")

  eps <- 1e-6
  m1 <- rowMeans(m[, g == lv[1], drop = FALSE])
  m2 <- rowMeans(m[, g == lv[2], drop = FALSE])
  fc <- log2((m2 + eps) / (m1 + eps))
  pv <- apply(m, 1, function(v) {
    a <- v[g == lv[1]]; b <- v[g == lv[2]]
    if (length(unique(c(a, b))) < 2) return(1)
    stats::wilcox.test(a, b)$p.value
  })
  d <- data.frame(feature = rownames(m), log2FC = fc, p = stats::p.adjust(pv, "BH"))
  d <- d[order(abs(d$log2FC), decreasing = TRUE), ]
  d <- utils::head(d, top_n)
  d$dir <- ifelse(d$log2FC > 0, lv[2], lv[1])
  d$feature <- factor(d$feature, levels = rev(d$feature))
  d$star <- ifelse(d$p < 0.001, "***", ifelse(d$p < 0.01, "**", ifelse(d$p < 0.05, "*", "")))

  pal <- stats::setNames(c(PAL_GROUP[1], PAL_GROUP[2]), lv)
  ggplot2::ggplot(d, ggplot2::aes(log2FC, feature, fill = dir)) +
    ggplot2::geom_col(width = 0.68) +
    ggplot2::geom_vline(xintercept = 0, linewidth = 0.3, colour = "#666666") +
    ggplot2::geom_text(ggplot2::aes(label = star),
                       hjust = ifelse(d$log2FC > 0, -0.4, 1.4), size = 2.6) +
    ggplot2::scale_fill_manual(values = pal, name = "Enriched in") +
    ggplot2::labs(x = expression(log[2] ~ "fold change"), y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line.y = ggplot2::element_blank(),
                   axis.ticks.y = ggplot2::element_blank())
}

## 15b. 组均值横向条形图（多组，Top N 特征）---------------------------------
## mat: 特征 × 样本；groups: 命名向量（sample → group）
plot_group_bar <- function(mat, groups, top_n = 20,
                           title = "Group means", xlab = "Mean relative abundance (%)") {
  m <- t(samples_by_features(mat, groups))
  g <- factor(groups[colnames(m)])
  g <- droplevels(g)
  cs <- colSums(m)
  if (all(cs > 1.5)) m <- sweep(m, 2, cs, "/")   # 计数表归一化；比例表保持原值
  m <- m * 100

  lv <- levels(g)
  grp_mean <- sapply(lv, function(k) rowMeans(m[, g == k, drop = FALSE]))
  grp_sd <- sapply(lv, function(k) {
    sub <- m[, g == k, drop = FALSE]
    if (ncol(sub) > 1) apply(sub, 1, stats::sd) else rep(0, nrow(sub))
  })

  ord <- order(rowMeans(grp_mean), decreasing = TRUE)
  ord <- utils::head(ord, min(top_n, nrow(grp_mean)))
  feats <- rownames(grp_mean)[ord]

  long <- data.frame(
    feature = factor(rep(feats, times = length(lv)), levels = rev(feats)),
    group = factor(rep(lv, each = length(feats)), levels = lv),
    mean = as.vector(grp_mean[ord, , drop = FALSE]),
    sd = as.vector(grp_sd[ord, , drop = FALSE])
  )

  ggplot2::ggplot(long, ggplot2::aes(x = mean, y = feature, fill = group)) +
    ggplot2::geom_col(position = ggplot2::position_dodge(width = 0.78), width = 0.7) +
    ggplot2::geom_errorbar(
      ggplot2::aes(xmin = pmax(mean - sd, 0), xmax = mean + sd),
      orientation = "y",
      position = ggplot2::position_dodge(width = 0.78),
      width = 0, linewidth = 0.25, colour = "#555555") +
    ggplot2::scale_fill_manual(values = PAL_GROUP, name = NULL) +
    ggplot2::labs(x = xlab, y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(legend.position = "top",
                   axis.line.y = ggplot2::element_blank(),
                   axis.ticks.y = ggplot2::element_blank())
}

## 16. 微生物-代谢物关联网络（相关系数 + FDR 筛边）--------------------------
plot_cor_network <- function(x, y, r_cut = 0.6, p_cut = 0.05, top_n = 20,
                             title = "Microbe-metabolite network") {
  x <- as.matrix(x); y <- as.matrix(y)
  common <- intersect(colnames(x), colnames(y))
  if (length(common) < 5) stop("共同样本不足（至少 5 个）")
  x <- x[, common, drop = FALSE]; y <- y[, common, drop = FALSE]

  pick <- function(m) {
    v <- apply(m, 1, stats::sd, na.rm = TRUE)
    m[order(v, decreasing = TRUE)[seq_len(min(top_n, nrow(m)))], , drop = FALSE]
  }
  x <- pick(x); y <- pick(y)

  ## 按特征标准化后，用"样本 × 特征"两个矩阵求列相关 = 特征之间相关
  xs <- scale(t(x)); ys <- scale(t(y))
  r <- stats::cor(xs, ys)
  n <- nrow(xs)
  tstat <- r * sqrt((n - 2) / pmax(1 - r^2, 1e-12))
  p <- 2 * stats::pt(-abs(tstat), df = n - 2)
  padj <- matrix(stats::p.adjust(as.vector(p), "BH"), nrow = nrow(r))

  edges <- data.frame(
    from = rep(rownames(r), times = ncol(r)),
    to = rep(colnames(r), each = nrow(r)),
    r_value = as.vector(r),
    padj = as.vector(padj)
  )
  edges <- edges[abs(edges$r_value) >= r_cut & edges$padj < p_cut, , drop = FALSE]
  if (nrow(edges) == 0) {
    stop(sprintf("没有边通过阈值（|r| >= %.2f 且 FDR < %.2f）；把 r_cut 调低或换数据", r_cut, p_cut))
  }

  nodes <- data.frame(
    name = c(rownames(r), colnames(r)),
    type = c(rep("Taxon", nrow(r)), rep("Metabolite", ncol(r))),
    stringsAsFactors = FALSE
  )
  g <- igraph::graph_from_data_frame(edges, directed = FALSE, vertices = nodes)
  ## 去掉没有边的孤立节点，图更干净
  iso <- igraph::degree(g) == 0
  if (any(iso)) g <- igraph::induced_subgraph(g, which(!iso))
  igraph::V(g)$degree <- igraph::degree(g)

  ggraph::ggraph(g, layout = "fr") +
    ggraph::geom_edge_link(ggplot2::aes(edge_colour = r_value, edge_width = abs(r_value)),
                           alpha = 0.75) +
    ggraph::scale_edge_colour_gradient2(low = "#0072B2", mid = "grey85",
                                        high = "#D55E00", midpoint = 0,
                                        name = "r", guide = "none") +
    ggraph::scale_edge_width(range = c(0.25, 1.4), guide = "none") +
    ggraph::geom_node_point(ggplot2::aes(colour = type, size = degree)) +
    ggraph::geom_node_text(ggplot2::aes(label = name), repel = TRUE, size = 2.1,
                           max.overlaps = 30) +
    ggplot2::scale_colour_manual(values = c(Taxon = "#0072B2", Metabolite = "#D55E00"),
                                 name = NULL) +
    ggplot2::scale_size_continuous(range = c(1.2, 4), name = "Degree") +
    ggplot2::labs(title = title,
                  subtitle = sprintf("|r| >= %.2f, FDR < %.2f, %d 条边（红=正相关，蓝=负相关）",
                                     r_cut, p_cut, nrow(edges))) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line = ggplot2::element_blank(),
                   axis.text = ggplot2::element_blank(),
                   axis.ticks = ggplot2::element_blank(),
                   axis.title = ggplot2::element_blank())
}

## 17. Procrustes + Mantel（两组学整体一致性）-------------------------------
plot_procrustes <- function(x, y, groups, permutations = 999,
                            title = "Procrustes / Mantel") {
  x <- as.matrix(x); y <- as.matrix(y)
  common <- intersect(colnames(x), colnames(y))
  if (length(common) < 5) stop("共同样本不足（至少 5 个）")
  x <- x[, common, drop = FALSE]; y <- y[, common, drop = FALSE]
  g <- factor(groups[common])
  if (any(is.na(g))) stop("分组表缺少部分样本")

  px <- stats::prcomp(t(x), center = TRUE, scale. = TRUE)$x[, 1:2]
  py <- stats::prcomp(t(y), center = TRUE, scale. = TRUE)$x[, 1:2]
  pr <- vegan::procrustes(px, py, symmetric = FALSE)
  pt <- vegan::protest(px, py, permutations = permutations)
  mt <- vegan::mantel(vegan::vegdist(t(x)), vegan::vegdist(t(y)),
                      method = "spearman", permutations = permutations)

  df <- data.frame(
    x1 = px[, 1], x2 = px[, 2],
    y1 = pr$Yrot[, 1], y2 = pr$Yrot[, 2],
    group = g
  )
  ggplot2::ggplot(df) +
    ggplot2::geom_segment(ggplot2::aes(x = x1, y = x2, xend = y1, yend = y2),
                          colour = "grey65", linewidth = 0.3) +
    ggplot2::geom_point(ggplot2::aes(x1, x2, colour = group), size = 2, shape = 16) +
    ggplot2::geom_point(ggplot2::aes(y1, y2, colour = group), size = 2, shape = 17) +
    ggplot2::scale_colour_manual(values = PAL_GROUP) +
    ggplot2::labs(x = "Dim 1", y = "Dim 2", colour = NULL, title = title,
                  subtitle = sprintf("Procrustes r = %.2f, P = %.3f  |  Mantel r = %.2f, P = %.3f",
                                     pt$t0, pt$signif, unname(mt$statistic), mt$signif)) +
    theme_multomics_auto()
}

## 18. 宏基因组 KEGG 通路：差异条形 + 通路热图 -------------------------------
plot_pathway <- function(mat, groups, top_n = 12, title = "Differential pathways") {
  m <- t(samples_by_features(mat, groups))
  if (ncol(m) < 4) stop("样本名与分组表对不上")
  g <- factor(groups[colnames(m)])
  lv <- levels(g)
  if (length(lv) != 2) stop("通路差异图目前只支持两组")

  eps <- 1e-6
  fc <- log2((rowMeans(m[, g == lv[2], drop = FALSE]) + eps) /
               (rowMeans(m[, g == lv[1], drop = FALSE]) + eps))
  pv <- apply(m, 1, function(v) {
    a <- v[g == lv[1]]; b <- v[g == lv[2]]
    if (length(unique(c(a, b))) < 2) return(1)
    stats::wilcox.test(a, b)$p.value
  })
  d <- data.frame(path = rownames(m), log2FC = fc, padj = stats::p.adjust(pv, "BH"))
  d <- d[order(abs(d$log2FC), decreasing = TRUE), ]
  d <- utils::head(d, top_n)
  d$dir <- ifelse(d$log2FC > 0, lv[2], lv[1])
  d$path <- factor(d$path, levels = rev(d$path))
  d$star <- ifelse(d$padj < 0.001, "***", ifelse(d$padj < 0.01, "**",
                                                 ifelse(d$padj < 0.05, "*", "")))

  p1 <- ggplot2::ggplot(d, ggplot2::aes(log2FC, path, fill = dir)) +
    ggplot2::geom_col(width = 0.68) +
    ggplot2::geom_vline(xintercept = 0, linewidth = 0.3, colour = "#666666") +
    ggplot2::geom_text(ggplot2::aes(label = star),
                       hjust = ifelse(d$log2FC > 0, -0.4, 1.4), size = 2.6) +
    ggplot2::scale_fill_manual(values = stats::setNames(c(PAL_GROUP[1], PAL_GROUP[2]), lv),
                               name = "Enriched in") +
    ggplot2::labs(x = expression(log[2] ~ "fold change"), y = NULL,
                  title = "Differential pathways") +
    theme_multomics_auto()

  z <- t(scale(t(m[as.character(d$path), , drop = FALSE])))
  ord <- order(g)
  z <- z[, ord, drop = FALSE]
  long <- data.frame(
    path = factor(rep(rownames(z), times = ncol(z)), levels = levels(d$path)),
    sample = factor(rep(colnames(z), each = nrow(z)), levels = colnames(z)),
    z = as.vector(z)
  )
  p2 <- ggplot2::ggplot(long, ggplot2::aes(sample, path, fill = z)) +
    ggplot2::geom_tile(colour = "white", linewidth = 0.2) +
    ggplot2::scale_fill_gradientn(colours = PAL_DIV, limits = c(-2.5, 2.5),
                                  name = "z-score") +
    ggplot2::labs(x = NULL, y = NULL, title = "Pathway abundance (row z-score)") +
    theme_multomics_auto() +
    ggplot2::theme(axis.text.x = ggplot2::element_text(angle = 90, hjust = 1, vjust = 0.5),
                   axis.line = ggplot2::element_blank(),
                   axis.ticks = ggplot2::element_blank())

  patchwork::wrap_plots(p1, p2, widths = c(1, 1.25))
}

## 19. SparCC 共现网络（微生物之间）-------------------------------------------
plot_sparcc <- function(mat, r_cut = 0.3, top_n = 40, title = "SparCC network") {
  if (!requireNamespace("SpiecEasi", quietly = TRUE)) {
    stop("缺少 SpiecEasi 包：install.packages('SpiecEasi')")
  }
  m <- as.matrix(mat)
  if (ncol(m) > nrow(m)) m <- t(m)   # 统一成 特征 × 样本
  v <- apply(m, 1, stats::sd, na.rm = TRUE)
  m <- m[order(v, decreasing = TRUE)[seq_len(min(top_n, nrow(m)))], , drop = FALSE]

  sc <- SpiecEasi::sparcc(t(m))
  cm <- sc$Cor
  rownames(cm) <- rownames(m); colnames(cm) <- rownames(m)
  diag(cm) <- 0

  edges <- which(abs(cm) >= r_cut & upper.tri(cm), arr.ind = TRUE)
  if (nrow(edges) == 0) {
    stop(sprintf("没有边通过阈值 |r| >= %.2f；把 r_cut 调低", r_cut))
  }
  ed <- data.frame(
    from = rownames(cm)[edges[, 1]],
    to = colnames(cm)[edges[, 2]],
    r_value = cm[edges]
  )
  nodes <- data.frame(name = rownames(cm), stringsAsFactors = FALSE)
  g <- igraph::graph_from_data_frame(ed, directed = FALSE, vertices = nodes)
  iso <- igraph::degree(g) == 0
  if (any(iso)) g <- igraph::induced_subgraph(g, which(!iso))
  igraph::V(g)$degree <- igraph::degree(g)

  ggraph::ggraph(g, layout = "fr") +
    ggraph::geom_edge_link(ggplot2::aes(edge_colour = r_value, edge_width = abs(r_value)),
                           alpha = 0.7) +
    ggraph::scale_edge_colour_gradient2(low = "#0072B2", mid = "grey85",
                                        high = "#D55E00", midpoint = 0,
                                        name = "r", guide = "none") +
    ggraph::scale_edge_width(range = c(0.2, 1.4), guide = "none") +
    ggraph::geom_node_point(ggplot2::aes(size = degree), colour = "#0072B2") +
    ggraph::geom_node_text(ggplot2::aes(label = name), repel = TRUE, size = 2,
                           max.overlaps = 30) +
    ggplot2::scale_size_continuous(range = c(1.2, 4.5), name = "Degree") +
    ggplot2::labs(title = title,
                  subtitle = sprintf("SparCC |r| >= %.2f，%d 条边（红=正，蓝=负）",
                                     r_cut, nrow(ed))) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line = ggplot2::element_blank(),
                   axis.text = ggplot2::element_blank(),
                   axis.ticks = ggplot2::element_blank(),
                   axis.title = ggplot2::element_blank())
}

## 20. RDA / CCA（环境因子驱动）----------------------------------------------
## mat: 特征 × 样本；env: 样本 × 环境因子（第一列样本名）
plot_rda <- function(mat, env, groups = NULL, method = "rda", title = "RDA") {
  m <- as.matrix(mat)
  env <- as.data.frame(env)
  if (!all(colnames(m) %in% rownames(env))) m <- t(m)
  common <- intersect(colnames(m), rownames(env))
  if (length(common) < 5) stop("样本名与环境因子表对不上，至少需要 5 个共同样本")

  comm <- t(m[, common, drop = FALSE])
  e <- env[common, , drop = FALSE]
  e[] <- lapply(e, function(x) if (is.character(x)) factor(x) else x)

  ord <- if (tolower(method) == "cca") vegan::cca(comm, e) else vegan::rda(comm, e)
  an <- vegan::anova.cca(ord, permutations = 999)
  pv <- an[["Pr(>F)"]][1]
  adj <- tryCatch(vegan::RsquareAdj(ord)$adj.r.squared, error = function(x) NA)
  imp <- summary(ord)$cont$importance[2, 1:2] * 100

  sc <- as.data.frame(vegan::scores(ord, display = "sites", choices = 1:2, scaling = 2))
  names(sc)[1:2] <- c("D1", "D2")
  sc$group <- if (!is.null(groups)) factor(groups[rownames(sc)]) else "All"

  bp <- as.data.frame(vegan::scores(ord, display = "bp", choices = 1:2, scaling = 2))
  names(bp)[1:2] <- c("D1", "D2")
  if (nrow(bp)) {
    k <- 0.75 * min(max(abs(sc$D1)) / max(abs(bp$D1), 1e-9),
                    max(abs(sc$D2)) / max(abs(bp$D2), 1e-9))
    bp$D1 <- bp$D1 * k; bp$D2 <- bp$D2 * k
  }

  p <- ggplot2::ggplot(sc, ggplot2::aes(D1, D2, colour = group)) +
    ggplot2::geom_hline(yintercept = 0, linewidth = 0.25, colour = "#DDDDDD") +
    ggplot2::geom_vline(xintercept = 0, linewidth = 0.25, colour = "#DDDDDD") +
    ggplot2::geom_point(size = 2.2, stroke = 0) +
    ggplot2::scale_colour_manual(values = PAL_GROUP) +
    ggplot2::labs(x = sprintf("%s1 (%.1f%%)", toupper(method), imp[1]),
                  y = sprintf("%s2 (%.1f%%)", toupper(method), imp[2]),
                  colour = NULL, title = title,
                  subtitle = sprintf("adj. R2 = %.3f, P = %.3f", adj, pv)) +
    theme_multomics_auto()

  if (nlevels(sc$group) >= 2 && nlevels(sc$group) <= 6) {
    p <- p + ggplot2::stat_ellipse(level = 0.95, linewidth = 0.3, show.legend = FALSE)
  }
  if (nrow(bp)) {
    p <- p +
      ggplot2::geom_segment(data = bp, ggplot2::aes(x = 0, y = 0, xend = D1, yend = D2),
                            inherit.aes = FALSE, arrow = grid::arrow(length = grid::unit(1.5, "mm")),
                            colour = "#555555", linewidth = 0.4) +
      ggplot2::geom_text(data = bp, ggplot2::aes(x = D1 * 1.12, y = D2 * 1.12, label = rownames(bp)),
                         inherit.aes = FALSE, size = 2.2, colour = "#333333")
  }
  p
}

## 21. LEfSe 风格 LDA 条形图（KW + Wilcoxon 筛选 + LDA 判别系数）------------
## 说明：这是 LEfSe 的核心三步（KW 筛选、组间 Wilcoxon、LDA 效应量），
##       但效应量用 LD1 判别系数表示，不等同于官方 LEfSe 的 LDA score。
plot_lefse <- function(mat, groups, top_n = 15, title = "LEfSe-style LDA") {
  m <- t(samples_by_features(mat, groups))   # 特征 × 样本
  g <- factor(groups[colnames(m)])
  lv <- levels(g)
  if (length(lv) < 2) stop("至少需要两组")

  rel <- sweep(m, 2, pmax(colSums(m), 1), "/")
  kw <- apply(rel, 1, function(v) {
    if (length(unique(v)) < 2) return(1)
    stats::kruskal.test(v ~ g)$p.value
  })
  sel <- names(kw)[which(kw < 0.05)]
  if (length(sel) < 2) stop("没有通过 Kruskal-Wallis 筛选（p < 0.05）的特征")

  X <- log10(rel[sel, , drop = FALSE] + 1e-6)
  fit <- tryCatch(MASS::lda(t(X), grouping = g), error = function(e) NULL)
  if (is.null(fit)) stop("LDA 拟合失败（样本或特征太少）")
  coef <- fit$scaling[, 1]

  d <- data.frame(feature = names(coef), score = as.numeric(coef))
  ## 用组均值差确定 LD1 正方向对应哪一组，保证颜色和条形方向一致
  diff <- rowMeans(X[g == lv[2], , drop = FALSE]) - rowMeans(X[g == lv[1], , drop = FALSE])
  flip <- sum(sign(diff) * sign(coef)) < 0
  d$dir <- if (flip) ifelse(d$score > 0, lv[1], lv[2]) else ifelse(d$score > 0, lv[2], lv[1])
  d <- d[order(abs(d$score), decreasing = TRUE), ]
  d <- utils::head(d, top_n)
  d$feature <- factor(d$feature, levels = rev(d$feature))

  pal <- stats::setNames(c(PAL_GROUP[1], PAL_GROUP[2]), lv)
  ggplot2::ggplot(d, ggplot2::aes(score, feature, fill = dir)) +
    ggplot2::geom_col(width = 0.68) +
    ggplot2::geom_vline(xintercept = 0, linewidth = 0.3, colour = "#666666") +
    ggplot2::scale_fill_manual(values = pal, name = "Enriched in") +
    ggplot2::labs(x = "LDA coefficient (LD1)", y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line.y = ggplot2::element_blank(),
                   axis.ticks.y = ggplot2::element_blank())
}

## 18. 小提琴图（分组，Top N 特征）------------------------------------------
plot_violin <- function(mat, groups, top_n = 10, title = "Grouped violin") {
  m <- t(samples_by_features(mat, groups))
  g <- droplevels(factor(groups[colnames(m)]))
  cs <- colSums(m)
  if (all(cs > 1.5)) m <- sweep(m, 2, cs, "/")
  m <- m * 100
  ord <- utils::head(order(apply(m, 1, max, na.rm = TRUE), decreasing = TRUE),
                     min(top_n, nrow(m)))
  feats <- rownames(m)[ord]
  sub <- m[ord, , drop = FALSE]
  long <- data.frame(
    feature = factor(rep(feats, times = ncol(sub)), levels = rev(feats)),
    group = factor(rep(as.character(g), each = length(feats)), levels = levels(g)),
    value = as.vector(sub)
  )
  ggplot2::ggplot(long, ggplot2::aes(value, feature, fill = group)) +
    ggplot2::geom_violin(scale = "width", position = ggplot2::position_dodge(0.78),
                         linewidth = 0.2, colour = "#555555") +
    ggplot2::geom_boxplot(width = 0.1, position = ggplot2::position_dodge(0.78),
                          outlier.shape = NA, linewidth = 0.2, fill = "white") +
    ggplot2::scale_fill_manual(values = PAL_GROUP, name = NULL) +
    ggplot2::labs(x = "Relative abundance (%)", y = NULL, title = title) +
    theme_multomics_auto() + ggplot2::theme(legend.position = "top")
}

## 19. UpSet（自定义 ggplot：交集条形 + 点阵）--------------------------------
plot_upset_matrix <- function(mat, top_n = 20, title = "UpSet plot") {
  m <- as.matrix(mat)
  bin <- m > 0
  sets <- colnames(bin)
  if (length(sets) < 2) stop("UpSet 需要至少两列（每一列当作一个集合）")
  combo <- apply(bin, 1, function(v) paste(sets[v], collapse = "&"))
  tab <- sort(table(combo), decreasing = TRUE)
  tab <- utils::head(tab[tab > 0], top_n)
  if (!length(tab)) stop("没有非空交集，请检查输入是否为丰度/0-1 矩阵")

  combos <- names(tab)
  ## 组合名太长时截断，避免横轴标签挤成一团
  short <- vapply(combos, function(s) {
    parts <- strsplit(s, "&", fixed = TRUE)[[1]]
    if (nchar(s) <= 28) s else paste0(paste(parts[1:2], collapse = "&"), "&+", length(parts) - 2)
  }, character(1))
  if (anyDuplicated(short)) short <- paste0(short, "_", seq_along(short))

  seg <- do.call(rbind, lapply(seq_along(combos), function(i) {
    members <- strsplit(combos[i], "&", fixed = TRUE)[[1]]
    data.frame(combo = short[i], set = sets, n = as.integer(tab[i]),
               filled = sets %in% members, stringsAsFactors = FALSE)
  }))
  seg$combo <- factor(seg$combo, levels = short)
  seg$set <- factor(seg$set, levels = rev(sets))
  bars <- data.frame(combo = factor(short, levels = short), n = as.integer(tab))

  p1 <- ggplot2::ggplot(bars, ggplot2::aes(combo, n)) +
    ggplot2::geom_col(fill = PAL_GROUP[1], width = 0.62) +
    ggplot2::labs(x = NULL, y = "Intersection size", title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.text.x = ggplot2::element_blank(),
                   axis.ticks.x = ggplot2::element_blank(),
                   axis.line.x = ggplot2::element_blank(),
                   panel.grid.major.x = ggplot2::element_blank())

  p2 <- ggplot2::ggplot(seg, ggplot2::aes(combo, set)) +
    ggplot2::geom_line(data = subset(seg, filled), ggplot2::aes(group = combo),
                       colour = "#666666", linewidth = 0.3) +
    ggplot2::geom_point(ggplot2::aes(colour = filled), size = 1.7) +
    ggplot2::scale_colour_manual(values = c(`TRUE` = PAL_GROUP[1], `FALSE` = "#D9D9D9"),
                                 guide = "none") +
    ggplot2::labs(x = NULL, y = NULL) +
    theme_multomics_auto() +
    ggplot2::theme(axis.text.x = ggplot2::element_text(angle = 45, hjust = 1, vjust = 1),
                   axis.line.x = ggplot2::element_blank(),
                   axis.ticks.x = ggplot2::element_blank())

  patchwork::wrap_plots(p1, p2, ncol = 1, heights = c(1, 1.6))
}

## 20. 富集分析（条形 + 气泡双联图）-----------------------------------------
plot_enrich_table <- function(df, top_n = 20, title = "Enrichment analysis") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  pick <- function(cands) { i <- which(nm %in% cands); if (length(i)) colnames(d)[i[1]] else NA }
  term <- pick(c("term", "description", "pathway", "name", "id"))
  pcol <- pick(c("padj", "p.adjust", "pvalue", "p.value", "pval", "p"))
  cnt  <- pick(c("count", "gene_count", "number"))
  rat  <- pick(c("generatio", "gene_ratio", "ratio", "richfactor", "fold_enrichment"))
  if (is.na(term) || is.na(pcol)) {
    stop("富集表需要 term 与 pvalue/padj 两列（常见列名 Description/P.Value/p.adjust 均可）")
  }
  d$score_label <- as.character(d[[term]])
  d$score_p <- suppressWarnings(as.numeric(d[[pcol]]))
  d <- d[!is.na(d$score_p) & is.finite(d$score_p) & d$score_p > 0, ]
  if (!nrow(d)) stop("没有可用的 p 值（需为正数）")
  d$score_logp <- -log10(d$score_p)
  d$score_count <- if (!is.na(cnt)) suppressWarnings(as.numeric(d[[cnt]])) else 1
  d$score_count[is.na(d$score_count)] <- 1
  d$score_ratio <- if (!is.na(rat)) suppressWarnings(as.numeric(d[[rat]])) else d$score_count
  d <- utils::head(d[order(d$score_p), ], top_n)
  ## 词条太长会挤占绘图区，截断到 55 字符
  labs_short <- ifelse(nchar(d$score_label) > 55,
                       paste0(substr(d$score_label, 1, 52), "..."), d$score_label)
  d$score_label <- factor(labs_short, levels = rev(labs_short))

  p1 <- ggplot2::ggplot(d, ggplot2::aes(score_logp, score_label, fill = score_logp)) +
    ggplot2::geom_col(width = 0.66) +
    ggplot2::scale_fill_gradient(low = "#BFD3E6", high = PAL_GROUP[2], name = "-log10 P") +
    ggplot2::labs(x = expression(-log[10] ~ italic(P)), y = NULL, title = title) +
    theme_multomics_auto() + ggplot2::theme(legend.position = "none")

  p2 <- ggplot2::ggplot(d, ggplot2::aes(score_ratio, score_label)) +
    ggplot2::geom_point(ggplot2::aes(size = score_count, colour = score_logp)) +
    ggplot2::scale_colour_gradient(low = "#BFD3E6", high = PAL_GROUP[2], name = "-log10 P") +
    ggplot2::scale_size_continuous(name = "Count", range = c(1, 4.5)) +
    ggplot2::labs(x = "Gene ratio / count", y = NULL) +
    theme_multomics_auto() +
    ggplot2::theme(axis.text.y = ggplot2::element_blank(),
                   axis.ticks.y = ggplot2::element_blank(),
                   axis.line.y = ggplot2::element_blank())

  patchwork::wrap_plots(p1, p2, nrow = 1, widths = c(1.25, 0.85))
}

## 21. 桑基图（2-3 层流向）---------------------------------------------------
plot_sankey <- function(df, top_n = 15, title = "Sankey diagram") {
  d <- as.data.frame(df)
  numcols <- which(vapply(d, is.numeric, logical(1)))
  val_col <- if (length(numcols)) utils::tail(numcols, 1) else NA
  cat_cols <- setdiff(seq_along(d), val_col)
  if (length(cat_cols) < 2) stop("桑基图需要至少两列分类列（可再带一列数值作为流量）")
  cat_cols <- utils::head(cat_cols, 3)
  d2 <- data.frame(lapply(d[cat_cols], as.character), stringsAsFactors = FALSE)
  names(d2) <- paste0("L", seq_along(cat_cols))
  d2$value <- if (!is.na(val_col)) suppressWarnings(as.numeric(d[[val_col]])) else 1
  d2 <- d2[stats::complete.cases(d2), ]
  d2$value[is.na(d2$value) | d2$value <= 0] <- 1

  ## 每层只保留出现最多的 top_n 个类别，其余归 Other
  for (cn in names(d2)[seq_along(cat_cols)]) {
    tb <- sort(table(d2[[cn]]), decreasing = TRUE)
    keep <- names(tb)[seq_len(min(top_n, length(tb)))]
    d2[[cn]][!d2[[cn]] %in% keep] <- "Other"
  }
  agg <- stats::aggregate(value ~ ., data = d2, FUN = sum)
  agg <- agg[order(-agg$value), ]
  agg <- utils::head(agg, max(top_n, 20))

  suppressWarnings(library(ggalluvial))
  aes_args <- list(y = quote(value), fill = quote(L1))
  for (i in seq_along(cat_cols)) {
    aes_args[[paste0("axis", i)]] <- as.name(paste0("L", i))
  }
  p <- do.call(ggplot2::ggplot, list(data = agg, mapping = do.call(ggplot2::aes, aes_args))) +
    ggalluvial::geom_alluvium(width = 0.28, alpha = 0.75) +
    ggalluvial::geom_stratum(width = 0.28, fill = "white", colour = "#777777", linewidth = 0.2) +
    ggplot2::geom_text(stat = ggalluvial::StatStratum,
                       ggplot2::aes(label = ggplot2::after_stat(stratum)),
                       size = 1.9) +
    ggplot2::scale_x_continuous(breaks = seq_along(cat_cols),
                                labels = colnames(d)[cat_cols]) +
    ggplot2::scale_fill_manual(values = rep(c(PAL_GROUP, PAL_OKABE), length.out = 20),
                               guide = "none") +
    ggplot2::labs(x = NULL, y = "Flow", title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line.x = ggplot2::element_blank(),
                   axis.ticks.x = ggplot2::element_blank(),
                   panel.grid.major.x = ggplot2::element_blank())
  p
}

## 22. 组均值 + 多重比较字母标记 ---------------------------------------------
plot_letter_bar <- function(mat, groups, top_n = 15, title = "Group means with letters",
                            test = "wilcox.test") {
  m <- t(samples_by_features(mat, groups))
  g <- droplevels(factor(groups[colnames(m)]))
  cs <- colSums(m)
  if (all(cs > 1.5)) m <- sweep(m, 2, cs, "/")
  m <- m * 100
  ord <- utils::head(order(apply(m, 1, max, na.rm = TRUE), decreasing = TRUE),
                     min(top_n, nrow(m)))
  feats <- rownames(m)[ord]
  lv <- levels(g)
  means <- sapply(lv, function(k) rowMeans(m[feats, g == k, drop = FALSE]))

  letters <- t(vapply(feats, function(f) {
    vals <- m[f, ]
    if (length(unique(vals)) < 2) return(rep(NA_character_, length(lv)))
    pv <- try(
      if (identical(test, "t.test")) {
        stats::pairwise.t.test(vals, g, p.adjust.method = "BH")$p.value
      } else {
        stats::pairwise.wilcox.test(vals, g, p.adjust.method = "BH")$p.value
      },
      silent = TRUE)
    if (inherits(pv, "try-error")) return(rep(NA_character_, length(lv)))
    full <- matrix(1, length(lv), length(lv), dimnames = list(lv, lv))
    for (i in seq_len(length(lv) - 1)) for (j in (i + 1):length(lv)) {
      ## pairwise 表的行是 lv[2..n]、列是 lv[1..n-1]，直接按名字索引会越界
      p <- tryCatch(pv[lv[j], lv[i]], error = function(e) NA_real_)
      if (is.na(p)) p <- 1
      full[i, j] <- p; full[j, i] <- p
    }
    res <- try(multcompView::multcompLetters(full, threshold = 0.05)$Letters, silent = TRUE)
    if (inherits(res, "try-error")) return(rep(NA_character_, length(lv)))
    unname(res[lv])
  }, character(length(lv))))

  long <- do.call(rbind, lapply(seq_along(lv), function(ki) {
    data.frame(
      feature = feats,
      group = lv[ki],
      mean = means[, ki],
      letter = ifelse(is.na(letters[, ki]), "", letters[, ki]),
      stringsAsFactors = FALSE
    )
  }))
  long$feature <- factor(long$feature, levels = rev(feats))
  long$group <- factor(long$group, levels = lv)
  ggplot2::ggplot(long, ggplot2::aes(mean, feature, fill = group)) +
    ggplot2::geom_col(position = ggplot2::position_dodge(0.78), width = 0.7) +
    ggplot2::geom_text(ggplot2::aes(label = letter),
                       position = ggplot2::position_dodge(0.78),
                       hjust = -0.25, size = 2.0) +
    ggplot2::scale_fill_manual(values = PAL_GROUP, name = NULL) +
    ggplot2::scale_x_continuous(expand = ggplot2::expansion(mult = c(0, 0.09))) +
    ggplot2::labs(x = "Mean relative abundance (%)", y = NULL, title = title) +
    theme_multomics_auto() + ggplot2::theme(legend.position = "top")
}

## 23. ROC 曲线（多 marker）--------------------------------------------------
plot_roc <- function(df, title = "ROC curves") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  lab_i <- which(nm %in% c("label", "group", "class", "response", "status"))
  if (!length(lab_i)) stop("ROC 需要 label 列（0/1 或两组名称）")
  lab_col <- colnames(d)[lab_i[1]]
  id_col <- colnames(d)[1]
  markers <- setdiff(colnames(d), c(lab_col, id_col))
  markers <- markers[vapply(d[markers], is.numeric, logical(1))]
  if (!length(markers)) stop("ROC 需要至少一列数值型打分列（marker/score）")

  y <- d[[lab_col]]
  if (all(as.character(y) %in% c("0", "1"))) {
    y <- as.numeric(as.character(y))
  } else {
    lv <- sort(unique(as.character(y)))
    if (length(lv) != 2) stop("label 需为 0/1 或恰好两个类别")
    y <- as.numeric(as.character(y) == lv[2])
  }

  curves <- do.call(rbind, lapply(markers, function(mk) {
    r <- pROC::roc(response = y, predictor = d[[mk]], quiet = TRUE)
    dd <- data.frame(fpr = 1 - r$specificities, tpr = r$sensitivities)
    dd <- dd[order(dd$fpr, dd$tpr), ]
    dd$tpr <- cummax(dd$tpr)
    dd$marker <- sprintf("%s (AUC = %.2f)", mk, as.numeric(pROC::auc(r)))
    dd
  }))

  ggplot2::ggplot(curves, ggplot2::aes(fpr, tpr, colour = marker)) +
    ggplot2::geom_abline(slope = 1, intercept = 0, linetype = "dashed",
                         linewidth = 0.3, colour = "#999999") +
    ggplot2::geom_line(linewidth = 0.55) +
    ggplot2::scale_colour_manual(values = rep(c(PAL_GROUP, PAL_OKABE), length.out = 20),
                                 name = NULL) +
    ggplot2::coord_equal() +
    ggplot2::scale_x_continuous(expand = c(0.01, 0.01)) +
    ggplot2::scale_y_continuous(expand = c(0.01, 0.01)) +
    ggplot2::labs(x = "False positive rate", y = "True positive rate", title = title) +
    theme_multomics_auto() +
    ggplot2::theme(legend.position = c(0.98, 0.02),
                   legend.justification = c(1, 0))
}
