### P1 扩展图型（依赖 plots.R 中的 samples_by_features / PAL_* / theme）-------
## 输入约定：mat 为 特征 × 样本（第一列特征名，其余列样本名）；
## samples_by_features() 返回 样本 × 特征，因此这里 X 的行是样本。

## 24. PLS-DA / OPLS-DA ------------------------------------------------------
plot_plsda <- function(mat, groups, title = "PLS-DA") {
  X <- samples_by_features(mat, groups)
  g <- droplevels(factor(groups[rownames(X)]))
  if (nlevels(g) < 2) stop("PLS-DA 需要至少两组")
  keep <- apply(X, 2, function(v) stats::sd(as.numeric(v), na.rm = TRUE) > 0)
  X <- X[, keep, drop = FALSE]
  if (ncol(X) < 2) stop("方差为 0 的特征太多，无法做 PLS-DA")

  cv <- max(2, min(7, nrow(X) - 1))
  binary <- nlevels(g) == 2
  fit <- try(if (binary) {
    ropls::opls(X, g, predI = 1, orthoI = NA, crossvalI = cv)
  } else {
    ropls::opls(X, g, predI = 2, orthoI = 0, crossvalI = cv)
  }, silent = TRUE)
  if (inherits(fit, "try-error")) {
    stop("ropls 运行失败：", conditionMessage(attr(fit, "condition")))
  }
  r2x <- fit@modelDF[, "R2X"]
  if (binary) {
    sc <- data.frame(t1 = fit@scoreMN[, 1], t2 = fit@orthoScoreMN[, 1], group = g)
    xl <- sprintf("t[1] (%.1f%%)", 100 * r2x[1])
    yl <- sprintf("o[1] (%.1f%%)", 100 * r2x[min(2, length(r2x))])
  } else {
    sc <- data.frame(t1 = fit@scoreMN[, 1], t2 = fit@scoreMN[, 2], group = g)
    xl <- sprintf("t[1] (%.1f%%)", 100 * r2x[1])
    yl <- sprintf("t[2] (%.1f%%)", 100 * r2x[2])
  }

  p <- ggplot2::ggplot(sc, ggplot2::aes(t1, t2, colour = group)) +
    ggplot2::geom_hline(yintercept = 0, linewidth = 0.25, colour = "#CCCCCC") +
    ggplot2::geom_vline(xintercept = 0, linewidth = 0.25, colour = "#CCCCCC") +
    ggplot2::geom_point(size = 2, stroke = 0) +
    ggplot2::scale_colour_manual(values = PAL_GROUP) +
    ggplot2::labs(x = xl, y = yl, title = title,
                  subtitle = sprintf("%s, %d samples, R2X(t1) = %.1f%%",
                                     if (binary) "OPLS-DA" else "PLS-DA", nrow(X), 100 * r2x[1])) +
    theme_multomics_auto()
  if (all(table(g) >= 3)) {
    p <- p + ggplot2::stat_ellipse(level = 0.68, linewidth = 0.3, show.legend = FALSE)
  }
  p
}

## 25. NMDS -----------------------------------------------------------------
plot_nmds <- function(mat, groups, title = "NMDS") {
  X <- samples_by_features(mat, groups)
  g <- droplevels(factor(groups[rownames(X)]))
  d <- vegan::vegdist(X, method = "bray")
  fit <- try(vegan::metaMDS(d, k = 2, trymax = 100, trace = 0,
                            autotransform = FALSE, plot = FALSE), silent = TRUE)
  if (inherits(fit, "try-error") || is.null(fit$points)) {
    pts <- stats::cmdscale(stats::as.dist(d), k = 2)
    stress <- NA_real_
  } else {
    pts <- fit$points
    stress <- fit$stress
  }
  df <- data.frame(x = pts[, 1], y = pts[, 2], group = g)
  p <- ggplot2::ggplot(df, ggplot2::aes(x, y, colour = group)) +
    ggplot2::geom_hline(yintercept = 0, linewidth = 0.2, colour = "#DDDDDD") +
    ggplot2::geom_vline(xintercept = 0, linewidth = 0.2, colour = "#DDDDDD") +
    ggplot2::geom_point(size = 2, stroke = 0) +
    ggplot2::scale_colour_manual(values = PAL_GROUP) +
    ggplot2::labs(x = "NMDS1", y = "NMDS2", title = title,
                  subtitle = if (is.na(stress)) "classical MDS fallback" else
                    sprintf("Bray-Curtis, stress = %.3f", stress)) +
    theme_multomics_auto()
  if (all(table(g) >= 3)) {
    p <- p + ggplot2::stat_ellipse(level = 0.68, linewidth = 0.3, show.legend = FALSE)
  }
  p
}

## 26. t-SNE ----------------------------------------------------------------
plot_tsne <- function(mat, groups, title = "t-SNE") {
  X <- samples_by_features(mat, groups)
  g <- droplevels(factor(groups[rownames(X)]))
  perp <- max(2, min(30, floor((nrow(X) - 1) / 3)))
  fit <- try(Rtsne::Rtsne(X, dims = 2, perplexity = perp,
                          check_duplicates = FALSE, pca = TRUE), silent = TRUE)
  if (inherits(fit, "try-error")) {
    stop("t-SNE 失败：", conditionMessage(attr(fit, "condition")))
  }
  df <- data.frame(x = fit$Y[, 1], y = fit$Y[, 2], group = g)
  ggplot2::ggplot(df, ggplot2::aes(x, y, colour = group)) +
    ggplot2::geom_point(size = 2, stroke = 0) +
    ggplot2::scale_colour_manual(values = PAL_GROUP) +
    ggplot2::labs(x = "t-SNE 1", y = "t-SNE 2", title = title,
                  subtitle = sprintf("perplexity = %d", perp)) +
    theme_multomics_auto()
}

## 27. UMAP -----------------------------------------------------------------
plot_umap <- function(mat, groups, title = "UMAP") {
  X <- samples_by_features(mat, groups)
  g <- droplevels(factor(groups[rownames(X)]))
  nn <- max(2, min(15, nrow(X) - 1))
  fit <- try(uwot::umap(X, n_neighbors = nn, min_dist = 0.3,
                        n_components = 2, verbose = FALSE), silent = TRUE)
  if (inherits(fit, "try-error")) {
    stop("UMAP 失败：", conditionMessage(attr(fit, "condition")))
  }
  df <- data.frame(x = fit[, 1], y = fit[, 2], group = g)
  ggplot2::ggplot(df, ggplot2::aes(x, y, colour = group)) +
    ggplot2::geom_point(size = 2, stroke = 0) +
    ggplot2::scale_colour_manual(values = PAL_GROUP) +
    ggplot2::labs(x = "UMAP1", y = "UMAP2", title = title,
                  subtitle = sprintf("n_neighbors = %d", nn)) +
    theme_multomics_auto()
}

## 28. 趋势分析（k-means 表达模式聚类）--------------------------------------
plot_trend <- function(mat, groups, k = 4, title = "Trend analysis") {
  X <- samples_by_features(mat, groups)
  g <- droplevels(factor(groups[rownames(X)]))
  lv <- levels(g)
  means <- sapply(lv, function(kk) colMeans(X[g == kk, , drop = FALSE], na.rm = TRUE))
  if (is.null(dim(means))) {
    means <- matrix(means, ncol = length(lv), dimnames = list(colnames(X), lv))
  }
  z <- t(scale(t(means)))
  z[!is.finite(z)] <- 0
  kk <- max(1, min(k, nrow(z)))
  km <- stats::kmeans(z, centers = kk, nstart = 10)
  peak <- apply(km$centers, 1, which.max)
  ord <- order(peak)
  remap <- seq_along(ord); names(remap) <- ord

  long <- do.call(rbind, lapply(seq_len(nrow(z)), function(i) {
    data.frame(feature = rownames(z)[i],
               cluster = factor(remap[as.character(km$cluster[i])], levels = seq_along(ord)),
               group = factor(lv, levels = lv),
               value = z[i, ])
  }))
  cen <- do.call(rbind, lapply(seq_along(ord), function(j) {
    data.frame(cluster = factor(j, levels = seq_along(ord)), group = factor(lv, levels = lv),
               value = km$centers[ord[j], ])
  }))

  ggplot2::ggplot(long, ggplot2::aes(group, value)) +
    ggplot2::geom_line(ggplot2::aes(group = feature, colour = cluster),
                       alpha = 0.35, linewidth = 0.35) +
    ggplot2::geom_line(data = cen, ggplot2::aes(group = 1), colour = "white", linewidth = 2.2) +
    ggplot2::geom_line(data = cen, ggplot2::aes(colour = cluster), linewidth = 0.9) +
    ggplot2::geom_point(data = cen, ggplot2::aes(colour = cluster), size = 1.3) +
    ggplot2::facet_wrap(~cluster, scales = "fixed") +
    ggplot2::scale_colour_manual(values = PAL_MANY, guide = "none") +
    ggplot2::labs(x = NULL, y = "Scaled group mean (z-score)", title = title) +
    theme_multomics_auto()
}

## 29. 通用气泡图 ------------------------------------------------------------
plot_bubble <- function(df, title = "Bubble plot") {
  d <- as.data.frame(df)
  nm <- tolower(colnames(d))
  find <- function(cands) { i <- which(nm %in% cands); if (length(i)) colnames(d)[i[1]] else NA }
  xcol <- find(c("x", "logp", "score", "value", "log10p"))
  ycol <- find(c("y", "ratio", "generatio", "gene_ratio"))
  scol <- find(c("size", "count", "n"))
  lcol <- find(c("label", "term", "description", "name"))
  if (is.na(xcol) || is.na(ycol)) {
    stop("气泡图需要 x 与 y 两列（列名 x/y，或 logp/ratio 等常见写法）")
  }
  d$.x <- suppressWarnings(as.numeric(d[[xcol]]))
  d$.y <- suppressWarnings(as.numeric(d[[ycol]]))
  d$.size <- if (!is.na(scol)) suppressWarnings(as.numeric(d[[scol]])) else 1
  d$.size[is.na(d$.size)] <- 1
  d <- d[!is.na(d$.x) & !is.na(d$.y), ]
  if (!nrow(d)) stop("x/y 列没有可用数值")
  ## 标签列必须在建 ggplot 之前加好：ggplot 存的是当时这份数据，之后再改 d 不会反映进去
  if (!is.na(lcol)) d$.label <- as.character(d[[lcol]])

  p <- ggplot2::ggplot(d, ggplot2::aes(.x, .y)) +
    ggplot2::geom_point(ggplot2::aes(size = .size, colour = .x), alpha = 0.85) +
    ggplot2::scale_size_continuous(name = if (is.na(scol)) NULL else scol,
                                   range = c(0.8, 4.8)) +
    ggplot2::scale_colour_gradient(low = "#BFD3E6", high = PAL_GROUP[2], name = xcol) +
    ggplot2::labs(x = xcol, y = ycol, title = title) +
    theme_multomics_auto()
  if (!is.na(lcol)) {
    p <- p + ggplot2::geom_text(ggplot2::aes(label = .label), size = 1.8,
                                vjust = -1.2, check_overlap = TRUE)
  }
  p
}

## 30. 三元图 ----------------------------------------------------------------
plot_ternary <- function(df, groups = NULL, title = "Ternary plot") {
  d <- as.data.frame(df)
  if (ncol(d) < 3) stop("三元图需要 3 列数值（第一列为样本名时会被当作行名）")
  m <- as.matrix(d[, 1:3])
  m[is.na(m)] <- 0
  s <- rowSums(m); s[s == 0] <- 1
  m <- m / s
  x <- 0.5 * (2 * m[, 2] + m[, 3])
  y <- (sqrt(3) / 2) * m[, 3]
  grp <- if (!is.null(groups)) droplevels(factor(groups[rownames(d)])) else factor("All")
  pts <- data.frame(x = x, y = y, group = grp)
  tri <- data.frame(x = c(0, 1, 0.5, 0), y = c(0, 0, sqrt(3) / 2, 0))
  ggplot2::ggplot() +
    ggplot2::geom_polygon(data = tri, ggplot2::aes(x, y), fill = NA, colour = "#555555") +
    ggplot2::geom_point(data = pts, ggplot2::aes(x, y, colour = group), size = 2, stroke = 0) +
    ggplot2::scale_colour_manual(values = PAL_GROUP, name = NULL) +
    ggplot2::annotate("text", x = -0.04, y = -0.05, label = colnames(m)[1], size = 2.2, hjust = 1) +
    ggplot2::annotate("text", x = 1.04, y = -0.05, label = colnames(m)[2], size = 2.2, hjust = 0) +
    ggplot2::annotate("text", x = 0.5, y = sqrt(3) / 2 + 0.05, label = colnames(m)[3], size = 2.2) +
    ggplot2::coord_equal(xlim = c(-0.18, 1.18), ylim = c(-0.12, 1.0), clip = "off") +
    ggplot2::labs(title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line = ggplot2::element_blank(),
                   axis.text = ggplot2::element_blank(),
                   axis.ticks = ggplot2::element_blank(),
                   axis.title = ggplot2::element_blank())
}

## 31. 雷达图 ----------------------------------------------------------------
plot_radar <- function(mat, groups, top_n = 6, title = "Radar chart") {
  X <- samples_by_features(mat, groups)
  g <- droplevels(factor(groups[rownames(X)]))
  lv <- levels(g)
  means <- sapply(lv, function(kk) colMeans(X[g == kk, , drop = FALSE], na.rm = TRUE))
  if (is.null(dim(means))) {
    means <- matrix(means, ncol = length(lv), dimnames = list(colnames(X), lv))
  }
  ord <- utils::head(order(rowMeans(means), decreasing = TRUE), min(top_n, nrow(means)))
  m <- means[ord, , drop = FALSE]
  mn <- apply(m, 1, min); mx <- apply(m, 1, max)
  scaled <- (m - mn) / pmax(mx - mn, 1e-9)
  axes <- rownames(m)
  n <- length(axes)
  theta <- pi / 2 - seq(0, 2 * pi, length.out = n + 1)[seq_len(n)]

  df <- do.call(rbind, lapply(lv, function(kk) {
    v <- scaled[, kk]
    xs <- v * cos(theta); ys <- v * sin(theta)
    data.frame(axis = c(axes, axes[1]), value = c(v, v[1]), group = kk, x = c(xs, xs[1]), y = c(ys, ys[1]))
  }))
  grid <- do.call(rbind, lapply(c(0.5, 1), function(r) {
    xs <- r * cos(theta); ys <- r * sin(theta)
    data.frame(level = r, x = c(xs, xs[1]), y = c(ys, ys[1]))
  }))
  labs_df <- data.frame(axis = axes, x = 1.08 * cos(theta), y = 1.08 * sin(theta))

  ggplot2::ggplot() +
    ggplot2::geom_path(data = grid, ggplot2::aes(x, y, group = level),
                       colour = "#DDDDDD", linewidth = 0.25) +
    ggplot2::geom_segment(data = labs_df, ggplot2::aes(x = 0, y = 0, xend = x, yend = y),
                          colour = "#EEEEEE", linewidth = 0.25) +
    ggplot2::geom_polygon(data = df, ggplot2::aes(x, y, fill = group),
                          alpha = 0.15, colour = NA) +
    ggplot2::geom_path(data = df, ggplot2::aes(x, y, colour = group), linewidth = 0.55) +
    ggplot2::geom_point(data = df, ggplot2::aes(x, y, colour = group), size = 0.9) +
    ggplot2::geom_text(data = labs_df, ggplot2::aes(x, y, label = axis), size = 1.9) +
    ggplot2::scale_colour_manual(values = PAL_GROUP, name = NULL) +
    ggplot2::scale_fill_manual(values = PAL_GROUP, guide = "none") +
    ggplot2::coord_equal(xlim = c(-1.4, 1.4), ylim = c(-1.4, 1.4), clip = "off") +
    ggplot2::labs(title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line = ggplot2::element_blank(),
                   axis.text = ggplot2::element_blank(),
                   axis.ticks = ggplot2::element_blank(),
                   axis.title = ggplot2::element_blank())
}

## 32. 累积分布曲线（ECDF）---------------------------------------------------
plot_ecdf <- function(mat, groups, title = "Cumulative distribution") {
  X <- samples_by_features(mat, groups)
  g <- droplevels(factor(groups[rownames(X)]))
  long <- data.frame(value = as.vector(X),
                     group = factor(rep(as.character(g), times = ncol(X)),
                                    levels = levels(g)))
  long <- long[is.finite(long$value), ]
  ggplot2::ggplot(long, ggplot2::aes(value, colour = group)) +
    ggplot2::stat_ecdf(linewidth = 0.55) +
    ggplot2::scale_colour_manual(values = PAL_GROUP, name = NULL) +
    ggplot2::labs(x = "Value", y = "Cumulative proportion", title = title) +
    theme_multomics_auto() +
    ggplot2::theme(legend.position = c(0.98, 0.03),
                   legend.justification = c(1, 0))
}

## 33. 断轴柱状图 ------------------------------------------------------------
plot_broken_axis <- function(df, top_n = 15, title = "Bar chart (broken axis)") {
  d <- as.data.frame(df)
  if (ncol(d) < 2) stop("断轴柱状图需要两列：标签与数值")
  lab <- as.character(d[[1]])
  val <- suppressWarnings(as.numeric(d[[2]]))
  ok <- is.finite(val)
  d2 <- data.frame(label = lab[ok], value = val[ok], stringsAsFactors = FALSE)
  d2 <- d2[order(-d2$value), ]
  d2 <- utils::head(d2, top_n)
  d2$label <- factor(d2$label, levels = rev(d2$label))

  brk <- NULL
  if (nrow(d2) > 1) {
    top <- d2$value[1]; rest <- d2$value[-1]
    if (max(rest) > 0 && top / max(rest) > 2.5) {
      brk <- c(max(rest) * 1.15, top * 0.9)
    }
  }
  p <- ggplot2::ggplot(d2, ggplot2::aes(value, label)) +
    ggplot2::geom_col(fill = PAL_GROUP[1], width = 0.65) +
    ggplot2::labs(x = "Value", y = NULL, title = title) +
    theme_multomics_auto() +
    ggplot2::theme(axis.line.y = ggplot2::element_blank(),
                   axis.ticks.y = ggplot2::element_blank())
  if (!is.null(brk)) {
    p <- p + ggbreak::scale_x_break(brk, scales = 0.5)
  }
  p
}
