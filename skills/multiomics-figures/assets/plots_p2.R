### P2 图型（A 组 3 个 + B 组常用图）----------------------------------------
## 约定同前：矩阵输入为 特征 × 样本（第一列特征名）；samples_by_features 返回 样本 × 特征。

## A1. 韦恩图（0/1 矩阵：列为集合，值为是否属于）----------------------------
plot_venn_matrix <- function(mat, title = "Venn diagram") {
  m <- as.matrix(mat)
  sets <- lapply(colnames(m), function(col) rownames(m)[m[, col] > 0])
  names(sets) <- colnames(m)
  sets <- sets[vapply(sets, length, integer(1)) > 0]
  if (length(sets) < 2) stop("韦恩图需要至少两个非空集合")
  plot_venn(sets, title = title)
}

## A2. 森林图（自动识别列名）------------------------------------------------
plot_forest_table <- function(df, title = "Forest plot") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  find <- function(cands) { i <- which(nm %in% cands); if (length(i)) colnames(d)[i[1]] else NA }
  term <- find(c("term", "name", "gene", "id", "label"))
  est <- find(c("hr", "or", "estimate", "beta", "log2fc", "ratio", "rr"))
  low <- find(c("lower", "low", "lci", "ci_low", "ci.low", "lower95"))
  high <- find(c("upper", "high", "uci", "ci_high", "ci.high", "upper95"))
  if (is.na(term) || is.na(est)) {
    stop("森林图需要 term 与 HR/OR/estimate 列（也可直接给 term/HR/lower/upper）")
  }
  d2 <- data.frame(term = as.character(d[[term]]), est = as.numeric(d[[est]]))
  if (!is.na(low)) d2$low <- as.numeric(d[[low]])
  if (!is.na(high)) d2$high <- as.numeric(d[[high]])
  ref <- if (grepl("log|beta", est, ignore.case = TRUE)) 0 else 1
  plot_forest(d2, term = "term", estimate = "est",
              low = if ("low" %in% names(d2)) "low" else "est",
              high = if ("high" %in% names(d2)) "high" else "est",
              title = title, ref = ref, xlab = est)
}

## A3. 和弦图（源-靶-权重三列）----------------------------------------------
plot_circos_table <- function(df, top_n = 12, title = "Chord diagram") {
  d <- as.data.frame(df)
  if (ncol(d) < 3) stop("和弦图需要三列：源、靶、权重")
  links <- data.frame(from = as.character(d[[1]]), to = as.character(d[[2]]),
                      value = as.numeric(d[[3]]), stringsAsFactors = FALSE)
  links <- links[is.finite(links$value) & links$value > 0, ]
  if (!nrow(links)) stop("权重列没有正数")
  links <- utils::head(links[order(-links$value), ], top_n)
  short <- function(x) ifelse(nchar(x) > 24, paste0(substr(x, 1, 22), "..."), x)
  links$from <- short(links$from); links$to <- short(links$to)
  plot_circos(links, title = title)
}

## B1. 稀释曲线（需要计数矩阵）----------------------------------------------
plot_rarefaction <- function(mat, groups = NULL, title = "Rarefaction curves") {
  m <- t(as.matrix(mat))                       # 样本 × 特征
  if (max(m, na.rm = TRUE) < 2) stop("稀释曲线需要计数矩阵（不是比例）")
  step <- max(1, floor(max(rowSums(m, na.rm = TRUE)) / 60))
  rf <- vegan::rarecurve(m, step = step, tidy = TRUE, label = FALSE)
  names(rf)[names(rf) == "Site"] <- "sample"
  names(rf)[names(rf) == "Species"] <- "richness"
  rf$group <- if (!is.null(groups)) as.character(groups[rf$sample]) else "All"
  ggplot2::ggplot(rf, ggplot2::aes(Sample, richness, colour = group)) +
    ggplot2::geom_line(linewidth = 0.45) +
    ggplot2::scale_colour_manual(values = PAL_GROUP, name = NULL) +
    ggplot2::labs(x = "Sequencing depth (reads)", y = "Observed features", title = title) +
    theme_multomics_auto()
}

## B2. Rank-abundance 曲线 ---------------------------------------------------
plot_rank_curve <- function(mat, groups = NULL, title = "Rank-abundance curve") {
  m <- as.matrix(mat)                          # 特征 × 样本
  cs <- colSums(m)
  cs[cs == 0] <- 1
  m <- sweep(m, 2, cs, "/")
  long <- do.call(rbind, lapply(seq_len(ncol(m)), function(j) {
    v <- sort(m[, j], decreasing = TRUE)
    v <- v[v > 0]
    data.frame(sample = colnames(m)[j], rank = seq_along(v), rel = v)
  }))
  long$group <- if (!is.null(groups)) as.character(groups[long$sample]) else "All"
  ggplot2::ggplot(long, ggplot2::aes(rank, rel, colour = group, group = sample)) +
    ggplot2::geom_line(linewidth = 0.3, alpha = 0.8) +
    ggplot2::scale_y_log10() +
    ggplot2::scale_colour_manual(values = PAL_GROUP, name = NULL) +
    ggplot2::labs(x = "Rank", y = "Relative abundance (log10)", title = title) +
    theme_multomics_auto()
}

## B3. VPA 方差分解（环境因子最多 4 个）-------------------------------------
plot_vpa <- function(mat, env, title = "Variance partitioning") {
  comm <- t(as.matrix(mat))                    # 样本 × 特征
  e <- as.data.frame(env)
  e <- e[rownames(comm), , drop = FALSE]
  num <- e[, vapply(e, is.numeric, logical(1)), drop = FALSE]
  num <- num[, apply(num, 2, stats::sd, na.rm = TRUE) > 0, drop = FALSE]
  if (!ncol(num)) stop("环境因子表里没有可用的数值列")
  if (ncol(num) > 4) num <- num[, 1:4]
  num <- as.data.frame(scale(num))
  comm_h <- vegan::decostand(comm, "hellinger")
  tabs <- lapply(seq_len(ncol(num)), function(i) {
    d <- num[, i, drop = FALSE]; colnames(d) <- colnames(num)[i]; d
  })
  vp <- do.call(vegan::varpart, c(list(comm_h), tabs))
  frac <- vp$part$indfract
  labs <- gsub("[\\[\\]]", "", as.character(frac$Goodness.of.fit))
  map <- stats::setNames(colnames(num), letters[seq_along(tabs)])
  for (i in seq_along(map)) labs <- gsub(names(map)[i], map[i], labs, fixed = TRUE)
  labs <- gsub("+", " + ", labs, fixed = TRUE)
  vals <- frac$Adj.R.square * 100
  if (length(labs) != length(vals)) labs <- paste0("Part", seq_along(vals))
  labs[is.na(labs)] <- ""
  df <- data.frame(component = labs, adjR2 = vals, stringsAsFactors = FALSE)
  df <- df[is.finite(df$adjR2) & nzchar(df$component), , drop = FALSE]
  if (!nrow(df)) stop("VPA 没有可用的方差分解结果")
  df$component <- factor(df$component, levels = df$component[order(df$adjR2)])
  ggplot2::ggplot(df, ggplot2::aes(adjR2, component)) +
    ggplot2::geom_col(fill = PAL_GROUP[1], width = 0.65) +
    ggplot2::labs(x = "Adjusted R2 (%)", y = NULL, title = title,
                  subtitle = sprintf("Vegan varpart, %d env variables", ncol(num))) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line.y = ggplot2::element_blank(),
                   axis.ticks.y = ggplot2::element_blank())
}

## B4. MA 图 ------------------------------------------------------------------
plot_ma <- function(df, title = "MA plot") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  find <- function(cands) { i <- which(nm %in% cands); if (length(i)) colnames(d)[i[1]] else NA }
  fc <- find(c("log2fc", "logfc", "log2foldchange"))
  av <- find(c("basemean", "mean", "a", "aveexpr", "base_mean"))
  pv <- find(c("pvalue", "p_value", "padj", "p"))
  if (is.na(fc) || is.na(av)) stop("MA 图需要 log2FC 与 mean/baseMean 两列")
  d$.fc <- as.numeric(d[[fc]]); d$.av <- as.numeric(d[[av]])
  d <- d[is.finite(d$.fc) & is.finite(d$.av), ]
  d$.sig <- if (!is.na(pv)) as.numeric(d[[pv]]) < 0.05 else abs(d$.fc) > 1
  ggplot2::ggplot(d, ggplot2::aes(.av, .fc)) +
    ggplot2::geom_hline(yintercept = 0, linewidth = 0.25, colour = "#888888") +
    ggplot2::geom_point(ggplot2::aes(colour = .sig), size = 0.8, alpha = 0.7) +
    ggplot2::scale_colour_manual(values = c(`FALSE` = "#BBBBBB", `TRUE` = PAL_GROUP[2]),
                                 name = "Significant") +
    ggplot2::labs(x = "Mean abundance", y = expression(log[2] ~ "fold change"), title = title) +
    theme_multomics_auto()
}

## B5. 生存曲线 KM -----------------------------------------------------------
plot_km <- function(df, title = "Kaplan-Meier curves") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  find <- function(cands) { i <- which(nm %in% cands); if (length(i)) colnames(d)[i[1]] else NA }
  tcol <- find(c("time", "days", "months", "t"))
  scol <- find(c("status", "event", "censor"))
  gcol <- find(c("group", "arm", "treatment"))
  if (is.na(tcol) || is.na(scol)) stop("KM 曲线需要 time 与 status 两列（status: 1=事件, 0=删失）")
  d$.t <- as.numeric(d[[tcol]]); d$.s <- as.numeric(d[[scol]])
  d$.g <- if (!is.na(gcol)) factor(d[[gcol]]) else factor("All")
  fit <- survival::survfit(survival::Surv(.t, .s) ~ .g, data = d)
  pv <- tryCatch({
    sd <- survival::survdiff(survival::Surv(.t, .s) ~ .g, data = d)
    stats::pchisq(sd$chisq, length(sd$n) - 1, lower.tail = FALSE)
  }, error = function(e) NA_real_)
  df2 <- data.frame(time = fit$time, surv = fit$surv,
                    group = rep(sub("^.*=", "", names(fit$strata)), fit$strata))
  ggplot2::ggplot(df2, ggplot2::aes(time, surv, colour = group)) +
    ggplot2::geom_step(linewidth = 0.6) +
    ggplot2::scale_colour_manual(values = PAL_GROUP, name = NULL) +
    ggplot2::labs(x = "Time", y = "Survival probability", title = title,
                  subtitle = if (is.na(pv)) NULL else sprintf("Log-rank P = %.3g", pv)) +
    theme_multomics_auto()
}

## B6. Mantel 检验（每个环境因子 vs 群落距离）--------------------------------
plot_mantel <- function(mat, env, title = "Mantel test") {
  comm <- t(as.matrix(mat))
  e <- as.data.frame(env)[rownames(comm), , drop = FALSE]
  num <- e[, vapply(e, is.numeric, logical(1)), drop = FALSE]
  if (!ncol(num)) stop("环境因子表里没有数值列")
  dc <- vegan::vegdist(comm, "bray")
  res <- do.call(rbind, lapply(colnames(num), function(v) {
    de <- stats::dist(num[[v]])
    mt <- vegan::mantel(dc, de, permutations = 999)
    data.frame(variable = v, r = mt$statistic, p = mt$signif)
  }))
  res$star <- ifelse(res$p < 0.001, "***", ifelse(res$p < 0.01, "**",
                        ifelse(res$p < 0.05, "*", "")))
  res$variable <- factor(res$variable, levels = res$variable[order(res$r)])
  ggplot2::ggplot(res, ggplot2::aes(r, variable)) +
    ggplot2::geom_col(fill = PAL_GROUP[1], width = 0.62) +
    ggplot2::geom_text(ggplot2::aes(label = star), hjust = -0.3, size = 2.4) +
    ggplot2::labs(x = "Mantel r", y = NULL, title = title,
                  subtitle = "Bray-Curtis vs Euclidean, 999 permutations") +
    theme_multomics_auto() +
    ggplot2::theme(axis.line.y = ggplot2::element_blank(),
                   axis.ticks.y = ggplot2::element_blank())
}

## B7. 雨云图（半小提琴 + 箱线 + 散点）--------------------------------------
plot_raincloud <- function(mat, groups, top_n = 8, title = "Raincloud plot") {
  X <- samples_by_features(mat, groups)        # 样本 × 特征
  g <- droplevels(factor(groups[rownames(X)]))
  lv <- levels(g)
  means <- sapply(lv, function(k) colMeans(X[g == k, , drop = FALSE], na.rm = TRUE))
  ord <- utils::head(order(rowMeans(means), decreasing = TRUE), min(top_n, nrow(means)))
  feats <- rownames(means)[ord]
  if (length(feats) < 2) stop("可用于雨云图的特征太少")

  dens <- do.call(rbind, lapply(feats, function(f) {
    do.call(rbind, lapply(seq_along(lv), function(k) {
      v <- X[g == lv[k], f]
      v <- v[is.finite(v)]
      if (length(v) < 3 || stats::sd(v) == 0) return(NULL)
      dd <- stats::density(v)
      data.frame(feature = f, group = lv[k], x = dd$x,
                 half = dd$y / max(dd$y) * 0.28)
    }))
  }))
  pts <- do.call(rbind, lapply(feats, function(f) {
    do.call(rbind, lapply(seq_along(lv), function(k) {
      v <- X[g == lv[k], f]
      data.frame(feature = f, group = lv[k], value = v[is.finite(v)])
    }))
  }))
  dens$feature <- factor(dens$feature, levels = rev(feats))
  pts$feature <- factor(pts$feature, levels = rev(feats))
  dens$y <- as.numeric(dens$feature)
  pts$y <- as.numeric(pts$feature)

  ggplot2::ggplot() +
    ggplot2::geom_polygon(data = dens, ggplot2::aes(x = x, y = y + half,
                                                    group = interaction(feature, group),
                                                    fill = group), alpha = 0.55) +
    ggplot2::geom_boxplot(data = pts, ggplot2::aes(x = value, y = y, fill = group),
                          orientation = "y", width = 0.16, outlier.shape = NA,
                          alpha = 0.9, linewidth = 0.2) +
    ggplot2::geom_point(data = pts, ggplot2::aes(x = value, y = y, colour = group),
                        size = 0.5, alpha = 0.6,
                        position = ggplot2::position_jitter(width = 0, height = 0.08, seed = 1)) +
    ggplot2::scale_fill_manual(values = PAL_GROUP, name = NULL) +
    ggplot2::scale_colour_manual(values = PAL_GROUP, guide = "none") +
    ggplot2::scale_y_continuous(breaks = rev(seq_along(feats)), labels = feats) +
    ggplot2::labs(x = "Value", y = NULL, title = title) +
    theme_multomics_auto()
}

## B8. 配对连线图 ------------------------------------------------------------
plot_paired <- function(df, title = "Paired comparison") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  find <- function(cands) { i <- which(nm %in% cands); if (length(i)) colnames(d)[i[1]] else NA }
  id <- find(c("id", "sample", "subject", "pair"))
  gp <- find(c("group", "timepoint", "stage", "condition"))
  vl <- find(c("value", "score", "abundance", "expr"))
  if (is.na(gp) || is.na(vl)) stop("配对图需要 group 与 value 两列（可选 id）")
  d$.id <- if (!is.na(id)) as.character(d[[id]]) else seq_len(nrow(d))
  d$.g <- factor(as.character(d[[gp]]))
  d$.v <- as.numeric(d[[vl]])
  d <- d[is.finite(d$.v), ]
  ggplot2::ggplot(d, ggplot2::aes(.g, .v)) +
    ggplot2::geom_line(ggplot2::aes(group = .id), colour = "#BBBBBB", linewidth = 0.3) +
    ggplot2::geom_point(ggplot2::aes(colour = .g), size = 1.1) +
    ggplot2::scale_colour_manual(values = PAL_GROUP, guide = "none") +
    ggplot2::labs(x = NULL, y = "Value", title = title) +
    theme_multomics_auto()
}

## B9. 散点 + 回归（带 r / p）-----------------------------------------------
plot_scatter_reg <- function(df, title = "Scatter with regression") {
  d <- as.data.frame(df)
  num <- d[, vapply(d, is.numeric, logical(1)), drop = FALSE]
  if (ncol(num) < 2) stop("散点回归需要至少两列数值")
  x <- num[[1]]; y <- num[[2]]
  ok <- is.finite(x) & is.finite(y)
  x <- x[ok]; y <- y[ok]
  ct <- stats::cor.test(x, y)
  fit <- stats::lm(y ~ x)
  ggplot2::ggplot(data.frame(x, y), ggplot2::aes(x, y)) +
    ggplot2::geom_point(size = 1.1, alpha = 0.75, colour = PAL_GROUP[1]) +
    ggplot2::geom_smooth(method = "lm", formula = y ~ x, se = TRUE,
                         colour = PAL_GROUP[2], fill = "#F3B6A4", linewidth = 0.5) +
    ggplot2::labs(x = colnames(num)[1], y = colnames(num)[2], title = title,
                  subtitle = sprintf("r = %.2f, P = %.3g", ct$estimate, ct$p.value)) +
    theme_multomics_auto()
}

## B10. 棒棒糖图 -------------------------------------------------------------
plot_lollipop <- function(df, title = "Lollipop chart") {
  d <- as.data.frame(df)
  if (ncol(d) < 2) stop("棒棒糖图需要两列：标签与数值")
  d2 <- data.frame(label = as.character(d[[1]]), value = as.numeric(d[[2]]),
                   stringsAsFactors = FALSE)
  d2 <- d2[is.finite(d2$value), ]
  d2 <- d2[order(d2$value), ]
  d2$label <- factor(d2$label, levels = d2$label)
  ggplot2::ggplot(d2, ggplot2::aes(value, label)) +
    ggplot2::geom_segment(ggplot2::aes(x = 0, xend = value, y = label, yend = label),
                          colour = "#CCCCCC", linewidth = 0.3) +
    ggplot2::geom_point(colour = PAL_GROUP[1], size = 1.6) +
    ggplot2::labs(x = "Value", y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line.y = ggplot2::element_blank(),
                   axis.ticks.y = ggplot2::element_blank())
}

## B11. 堆积面积图 -----------------------------------------------------------
plot_area <- function(df, title = "Stacked area") {
  d <- as.data.frame(df)                       # 样本 × 分类
  cs <- rowSums(d)
  if (all(cs > 1.5)) d <- d / cs
  keep <- names(sort(colMeans(d), decreasing = TRUE))[seq_len(min(8, ncol(d)))]
  rest <- setdiff(colnames(d), keep)
  out <- d[, keep, drop = FALSE]
  if (length(rest) || any(rowSums(out) < 0.999)) out[["Others"]] <- pmax(0, 1 - rowSums(out))
  long <- do.call(rbind, lapply(seq_len(nrow(out)), function(i) {
    data.frame(sample = factor(seq_len(nrow(out))[i], levels = seq_len(nrow(out))),
               taxon = colnames(out), value = as.numeric(out[i, ]) * 100)
  }))
  long <- long[long$value > 0, ]
  ggplot2::ggplot(long, ggplot2::aes(sample, value, fill = taxon, group = taxon)) +
    ggplot2::geom_area(colour = NA, alpha = 0.95) +
    ggplot2::scale_fill_manual(values = c(rep(PAL_MANY, length.out = length(unique(long$taxon)) - 1), "#9E9E9E"),
                               name = NULL) +
    ggplot2::labs(x = "Sample", y = "Relative abundance (%)", title = title) +
    theme_multomics_auto()
}

## B12. 点图（long: feature, group, value）----------------------------------
plot_dotplot <- function(df, title = "Dot plot") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  find <- function(cands) { i <- which(nm %in% cands); if (length(i)) colnames(d)[i[1]] else NA }
  fcol <- find(c("feature", "gene", "term", "pathway", "name"))
  gcol <- find(c("group", "sample", "cluster", "condition"))
  vcol <- find(c("value", "abundance", "score", "expr", "pct"))
  if (is.na(fcol) || is.na(gcol) || is.na(vcol)) stop("点图需要 feature/group/value 三列")
  d$.f <- as.character(d[[fcol]]); d$.g <- as.character(d[[gcol]]); d$.v <- as.numeric(d[[vcol]])
  d <- d[is.finite(d$.v), ]
  ggplot2::ggplot(d, ggplot2::aes(.g, .f)) +
    ggplot2::geom_point(ggplot2::aes(size = .v, colour = .v)) +
    ggplot2::scale_size_continuous(name = vcol, range = c(0.5, 4.5)) +
    ggplot2::scale_colour_gradient(low = "#BFD3E6", high = PAL_GROUP[2], name = vcol) +
    ggplot2::labs(x = NULL, y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.text.x = ggplot2::element_text(angle = 45, hjust = 1))
}

## B13. GSEA 汇总图（预计算表：pathway, NES, pvalue）------------------------
plot_gsea <- function(df, top_n = 15, title = "GSEA summary") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  find <- function(cands) { i <- which(nm %in% cands); if (length(i)) colnames(d)[i[1]] else NA }
  pcol <- find(c("pathway", "term", "name", "description"))
  ncol_ <- find(c("nes", "es", "enrichmentscore"))
  qcol <- find(c("padj", "pvalue", "p.adjust", "p"))
  if (is.na(pcol) || is.na(ncol_)) stop("GSEA 图需要 pathway 与 NES 列")
  d$.p <- as.character(d[[pcol]]); d$.nes <- as.numeric(d[[ncol_]])
  d$.q <- if (!is.na(qcol)) as.numeric(d[[qcol]]) else 0.05
  d <- d[is.finite(d$.nes), ]
  d <- utils::head(d[order(-abs(d$.nes)), ], top_n)
  d$.p <- factor(d$.p, levels = d$.p[order(d$.nes)])
  d$.dir <- ifelse(d$.nes > 0, "Activated", "Suppressed")
  ggplot2::ggplot(d, ggplot2::aes(.nes, .p, fill = .dir)) +
    ggplot2::geom_col(width = 0.65) +
    ggplot2::geom_vline(xintercept = 0, linewidth = 0.25, colour = "#666666") +
    ggplot2::scale_fill_manual(values = c(Activated = PAL_GROUP[2], Suppressed = PAL_GROUP[1]), name = NULL) +
    ggplot2::labs(x = "Normalized enrichment score (NES)", y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line.y = ggplot2::element_blank(),
                   axis.ticks.y = ggplot2::element_blank())
}

## B14. 富集圈图（环状条形）--------------------------------------------------
plot_enrich_circle <- function(df, top_n = 15, title = "Enrichment circle") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  find <- function(cands) { i <- which(nm %in% cands); if (length(i)) colnames(d)[i[1]] else NA }
  tcol <- find(c("term", "pathway", "name", "description"))
  pcol <- find(c("padj", "pvalue", "p.adjust", "p"))
  ccol <- find(c("count", "gene_count", "number"))
  if (is.na(tcol) || is.na(pcol)) stop("富集圈图需要 term 与 pvalue/padj 列")
  d$.t <- as.character(d[[tcol]]); d$.p <- as.numeric(d[[pcol]])
  d$.n <- if (!is.na(ccol)) as.numeric(d[[ccol]]) else 1
  d <- d[is.finite(d$.p) & d$.p > 0, ]
  d <- utils::head(d[order(d$.p), ], top_n)
  d$.logp <- -log10(d$.p)
  d$.t <- factor(d$.t, levels = d$.t[order(d$.logp)])
  ggplot2::ggplot(d, ggplot2::aes(.t, .logp, fill = .logp)) +
    ggplot2::geom_col(width = 0.85) +
    ggplot2::coord_polar(theta = "x", start = 0) +
    ggplot2::scale_fill_gradient(low = "#BFD3E6", high = PAL_GROUP[2], name = "-log10 P") +
    ggplot2::labs(x = NULL, y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.text.x = ggplot2::element_text(size = 4.5),
                   axis.line = ggplot2::element_blank(),
                   axis.ticks = ggplot2::element_blank())
}

## B15. 富集网络（gene-term 二部图）------------------------------------------
plot_cnet <- function(df, top_n = 25, title = "Gene-term network") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  find <- function(cands) { i <- which(nm %in% cands); if (length(i)) colnames(d)[i[1]] else NA }
  gcol <- find(c("gene", "feature", "cds", "id"))
  tcol <- find(c("term", "pathway", "go", "category"))
  if (is.na(gcol) || is.na(tcol)) stop("富集网络需要 gene 与 term 两列")
  d <- data.frame(gene = as.character(d[[gcol]]), term = as.character(d[[tcol]]),
                  stringsAsFactors = FALSE)
  d <- unique(d)
  terms <- names(sort(table(d$term), decreasing = TRUE))
  terms <- utils::head(terms, top_n)
  d <- d[d$term %in% terms, ]
  g <- igraph::graph_from_data_frame(d, directed = FALSE)
  set.seed(1)
  lay <- igraph::layout_with_fr(g)
  nodes <- data.frame(name = igraph::V(g)$name, x = lay[, 1], y = lay[, 2],
                      type = ifelse(igraph::V(g)$name %in% terms, "term", "gene"),
                      stringsAsFactors = FALSE)
  edges <- igraph::as_data_frame(g, what = "edges")
  edges <- merge(edges, nodes[, c("name", "x", "y")], by.x = "from", by.y = "name")
  edges <- merge(edges, nodes[, c("name", "x", "y")], by.x = "to", by.y = "name",
                 suffixes = c("", ".to"))
  ggplot2::ggplot() +
    ggplot2::geom_segment(data = edges, ggplot2::aes(x = x, y = y, xend = x.to, yend = y.to),
                          colour = "#CCCCCC", linewidth = 0.25) +
    ggplot2::geom_point(data = nodes, ggplot2::aes(x, y, colour = type),
                        size = ifelse(nodes$type == "term", 2.2, 1.1)) +
    ggplot2::geom_text(data = subset(nodes, type == "term"),
                       ggplot2::aes(x, y, label = name), size = 1.7, vjust = -0.8) +
    ggplot2::scale_colour_manual(values = c(gene = "#999999", term = PAL_GROUP[1]), name = NULL) +
    ggplot2::labs(title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line = ggplot2::element_blank(),
                   axis.text = ggplot2::element_blank(),
                   axis.ticks = ggplot2::element_blank(),
                   axis.title = ggplot2::element_blank())
}

## B16. 矩形树图 -------------------------------------------------------------
plot_treemap <- function(df, title = "Treemap") {
  d <- as.data.frame(df)
  num_i <- which(vapply(d, is.numeric, logical(1)))
  if (!length(num_i) || ncol(d) < 2) stop("树图需要至少一列分类 + 一列数值")
  val <- num_i[length(num_i)]
  cats <- setdiff(seq_along(d), val)
  cats <- utils::head(cats, 2)
  d2 <- data.frame(d[cats], value = as.numeric(d[[val]]), stringsAsFactors = FALSE)
  names(d2)[seq_along(cats)] <- if (length(cats) == 1) "grp" else c("grp", "sub")
  if (!"sub" %in% names(d2)) d2$sub <- d2$grp
  d2 <- d2[is.finite(d2$value) & d2$value > 0, ]
  ggplot2::ggplot(d2, ggplot2::aes(area = value, fill = grp, label = sub)) +
    treemapify::geom_treemap() +
    treemapify::geom_treemap_text(colour = "white", place = "centre", size = 6) +
    ggplot2::scale_fill_manual(values = PAL_MANY, name = NULL) +
    ggplot2::labs(title = title) +
    theme_multomics_auto() +
    ggplot2::theme(legend.position = "none")
}

## B17. 系统发育树 -----------------------------------------------------------
plot_tree <- function(newick, groups = NULL, title = "Phylogenetic tree") {
  if (!requireNamespace("ggtree", quietly = TRUE)) stop("需要 ggtree")
  tr <- ape::read.tree(newick)
  p <- ggtree::ggtree(tr, linewidth = 0.35) + ggtree::geom_tiplab(size = 1.8)
  if (!is.null(groups)) {
    tip <- data.frame(label = tr$tip.label,
                      grp = as.character(groups[tr$tip.label]),
                      stringsAsFactors = FALSE)
    tip$grp[is.na(tip$grp)] <- "Other"
    d <- merge(p$data, tip, by = "label", all.x = TRUE)
    d$grp[is.na(d$grp)] <- "Other"
    p$data <- d
    p <- p + ggtree::geom_tiplab(ggplot2::aes(colour = grp), size = 1.8) +
      ggplot2::scale_colour_manual(values = PAL_GROUP, name = NULL)
  }
  p + ggplot2::labs(title = title) + theme_multomics_auto()
}

## B18. 基因组圈图（fasta + GFF，circlize 直接画设备）-----------------------
plot_genome_circle <- function(fasta, gff, title = "Genome overview", window = 10000) {
  if (!requireNamespace("circlize", quietly = TRUE)) stop("需要 circlize")
  suppressMessages(library(circlize))
  ## --- 读 fasta ---
  fa_lines <- readLines(fasta, warn = FALSE)
  idx <- grep("^>", fa_lines)
  if (!length(idx)) stop("FASTA 里没有序列")
  starts <- idx + 1
  ends <- c(idx[-1] - 1, length(fa_lines))
  seqs <- lapply(seq_along(idx), function(i) toupper(paste(fa_lines[starts[i]:ends[i]], collapse = "")))
  names(seqs) <- sub("^>([^ ]+).*", "\\1", fa_lines[idx])
  lens <- vapply(seqs, nchar, integer(1))
  seqs <- seqs[lens > 0]; lens <- lens[lens > 0]
  if (!length(seqs)) stop("FASTA 序列为空")
  contigs <- names(seqs)

  ## --- 读 GFF（只看 CDS）---
  gff_lines <- readLines(gff, warn = FALSE)
  gff_lines <- gff_lines[!grepl("^#", gff_lines) & nzchar(gff_lines)]
  cds <- NULL
  if (length(gff_lines)) {
    f <- do.call(rbind, strsplit(gff_lines, "\t", fixed = TRUE))
    f <- f[f[, 3] %in% c("CDS", "gene"), , drop = FALSE]
    f <- f[f[, 1] %in% contigs, , drop = FALSE]
    if (nrow(f)) {
      cds <- data.frame(seqid = f[, 1], start = as.numeric(f[, 4]),
                        end = as.numeric(f[, 5]), strand = f[, 7],
                        stringsAsFactors = FALSE)
      cds <- cds[is.finite(cds$start) & is.finite(cds$end), ]
    }
  }

  ## --- GC 含量 / GC skew ---
  gc_tab <- do.call(rbind, lapply(contigs, function(cn) {
    s <- seqs[[cn]]; n <- nchar(s)
    st <- seq(1, n, by = window)
    v <- strsplit(s, "")[[1]]
    data.frame(contig = cn,
               pos = pmin(st + window / 2, n),
               gc = vapply(st, function(i) {
                 sub <- v[i:min(i + window - 1, n)]
                 g <- sum(sub == "G"); cc <- sum(sub == "C")
                 a <- sum(sub == "A"); t <- sum(sub == "T")
                 if ((g + cc + a + t) > 0) 100 * (g + cc) / (g + cc + a + t) else NA_real_
               }, numeric(1)),
               skew = vapply(st, function(i) {
                 sub <- v[i:min(i + window - 1, n)]
                 g <- sum(sub == "G"); cc <- sum(sub == "C")
                 if ((g + cc) > 0) (g - cc) / (g + cc) else 0
               }, numeric(1)))
  }))
  gc_mean <- mean(gc_tab$gc, na.rm = TRUE)

  ## --- 画 ---
  circos.clear()
  n <- length(contigs)
  pre <- if (n > 1) c(rep(2, n - 1), 6) else c(6)
  circos.par(start.degree = 90, gap.after = pre, cell.padding = c(0, 0, 0, 0))
  circos.initialize(factors = contigs, xlim = cbind(0, lens))

  ## 1) 染色体示意 + 刻度
  circos.track(ylim = c(0, 1), track.height = 0.05, bg.border = NA, track.margin = c(0.004, 0.004),
               panel.fun = function(x, y) {
                 circos.rect(CELL_META$xlim[1], 0, CELL_META$xlim[2], 1, col = "#D9D9D9", border = NA)
                 if (CELL_META$xlim[2] > 2e5) {
                   brk <- seq(0, CELL_META$xlim[2], by = 5e5)
                   brk <- brk[brk > 3e5 & brk < CELL_META$xlim[2] - 3e5]
                   if (length(brk)) {
                     circos.segments(brk, 1, brk, 1.07, lwd = 0.3, col = "#666666")
                     circos.text(brk, 1.16, paste0(brk / 1e6, " Mb"), cex = 0.32,
                                 facing = "clockwise", niceFacing = TRUE, adj = c(0.5, 0))
                   }
                 }
               })

  ## 2) CDS 正链 / 3) 负链
  for (st in c("+", "-")) {
    circos.track(ylim = c(0, 1), track.height = 0.06, bg.border = NA, track.margin = c(0.0015, 0.0015),
                 panel.fun = function(x, y) {
                   cn <- CELL_META$sector.index
                   sub <- if (is.null(cds)) NULL else cds[cds$seqid == cn & cds$strand == st, , drop = FALSE]
                   if (is.null(sub) || !nrow(sub)) return(invisible(NULL))
                   for (i in seq_len(nrow(sub))) {
                     circos.rect(sub$start[i], 0.05, sub$end[i], 0.95,
                                 col = if (st == "+") PAL_OKABE[1] else PAL_OKABE[2], border = NA)
                   }
                 })
  }

  ## 4) GC 含量
  circos.track(ylim = c(20, 80), track.height = 0.075, bg.border = "#EDEDED",
               track.margin = c(0.0015, 0.0015), panel.fun = function(x, y) {
                 cn <- CELL_META$sector.index
                 d <- gc_tab[gc_tab$contig == cn, ]
                 if (!nrow(d)) return(invisible(NULL))
                 circos.lines(d$pos, d$gc, col = "#333333", lwd = 0.35)
                 circos.axis(labels.cex = 0.3, major.at = c(30, 50, 70), minor.ticks = 0,
                             major.tick.length = 0.006, labels = c("30", "50", "70"))
               })

  ## 5) GC skew
  circos.track(ylim = c(-0.4, 0.4), track.height = 0.065, bg.border = "#EDEDED",
               track.margin = c(0.0015, 0.0015), panel.fun = function(x, y) {
                 cn <- CELL_META$sector.index
                 d <- gc_tab[gc_tab$contig == cn, ]
                 if (!nrow(d)) return(invisible(NULL))
                 pos <- which(d$skew >= 0); neg <- which(d$skew < 0)
                 for (i in pos) circos.rect(d$pos[i] - window / 2, 0, d$pos[i] + window / 2,
                                            d$skew[i], col = "#0072B266", border = NA)
                 for (i in neg) circos.rect(d$pos[i] - window / 2, 0, d$pos[i] + window / 2,
                                            d$skew[i], col = "#D55E0066", border = NA)
                 circos.lines(d$pos, d$skew, col = "#333333", lwd = 0.3)
               })

  grid::grid.text(title, x = 0.5, y = 0.97,
                  gp = grid::gpar(fontsize = 11, fontface = "bold"))
  grid::grid.text(sprintf("%.2f Mb | GC %.2f%%", sum(lens) / 1e6, gc_mean),
                  x = 0.5, y = 0.02, gp = grid::gpar(fontsize = 7, col = "#444444"))
  invisible(NULL)
}
