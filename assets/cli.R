### 多组学绘图 CLI：Node 写 spec 文件 → 这里出图 → 写 result 文件 -------------
## 用法：Rscript cli.R <spec.txt>
## spec 是 key=value 文本；result 也是 key=value，由调用方读取。

args <- commandArgs(trailingOnly = TRUE)
if (length(args) < 1) stop("usage: Rscript cli.R <spec>")
spec_path <- args[1]

read_spec <- function(path) {
  ln <- readLines(path, warn = FALSE, encoding = "UTF-8")
  out <- list()
  for (x in ln) {
    x <- sub("\r$", "", x)
    if (!nzchar(trimws(x)) || startsWith(trimws(x), "#")) next
    i <- regexpr("=", x, fixed = TRUE)
    if (i < 1) next
    out[[trimws(substr(x, 1, i - 1))]] <- trimws(substr(x, i + 1, nchar(x)))
  }
  out
}

spec <- read_spec(spec_path)

self <- grep("^--file=", commandArgs(FALSE), value = TRUE)
BASE <- if (length(self)) dirname(normalizePath(sub("^--file=", "", self[1]))) else getwd()

write_result <- function(status, message = "", extra = list()) {
  res <- c(list(status = status, message = message), extra)
  vals <- vapply(res, function(x) paste(as.character(x), collapse = ";"), character(1))
  if (!is.null(spec$result)) {
    writeLines(paste0(names(res), "=", vals), spec$result, useBytes = TRUE)
  }
  invisible(NULL)
}

fail <- function(e) {
  write_result("error", conditionMessage(e))
  quit(status = 0)
}

## 加载绘图代码 --------------------------------------------------------------
tryCatch({
  source(file.path(BASE, "style.R"))
  source(file.path(BASE, "plots.R"))
  source(file.path(BASE, "plots_p1.R"))
  source(file.path(BASE, "plots_p2.R"))
}, error = fail)
if (!exists("plot_heatmap")) fail(simpleError("无法加载 style.R / plots.R"))

## 统一取默认值（空串、NA 都当作没填）--------------------------------------
`%||%` <- function(a, b) {
  if (is.null(a) || length(a) == 0) return(b)
  a <- a[[1]]
  if (is.na(a) || !nzchar(as.character(a))) b else a
}

options(multomics.base_size = as.numeric(spec$base_size %||% 7.5))

kind <- tolower(spec$kind %||% "")
if (!nzchar(kind)) fail(simpleError("缺少 kind（heatmap/volcano/pca/cor/box/composition/pcoa/alpha_div/diff_taxa/cor_cross）"))
if (is.null(spec$data) || !file.exists(spec$data)) {
  fail(simpleError(paste0("数据文件不存在：", spec$data)))
}
if (is.null(spec$out)) fail(simpleError("缺少 out（输出路径前缀，不带扩展名）"))

read_table <- function(path, row_names = TRUE) {
  if (row_names) {
    utils::read.csv(path, row.names = 1, check.names = FALSE, fileEncoding = "UTF-8-BOM")
  } else {
    utils::read.csv(path, check.names = FALSE, fileEncoding = "UTF-8-BOM")
  }
}

read_map <- function(path) {
  g <- utils::read.csv(path, check.names = FALSE, fileEncoding = "UTF-8-BOM")
  stats::setNames(as.character(g[[2]]), as.character(g[[1]]))
}

tryCatch({
  ## 箱线图/富集/桑基/ROC 是长表，没有特征名首列，不能把第一列当行名
  long_kinds <- c("box", "enrich", "sankey", "roc", "bubble", "broken_axis",
                  "forest", "circos", "ma", "km", "paired", "scatter_reg", "lollipop",
                  "dotplot", "gsea", "enrich_circle", "cnet", "treemap")
  dat <- if (kind %in% c("tree", "genome_circle")) NULL else
    read_table(spec$data, row_names = !(kind %in% long_kinds))

  run_ord <- function(method) {
    if (is.null(spec$env) || !file.exists(spec$env)) {
      stop("RDA/CCA 需要环境因子表（env，第一列样本名）")
    }
    env <- as.data.frame(read_table(spec$env))
    g <- if (!is.null(spec$groups)) read_map(spec$groups) else NULL
    plot_rda(as.matrix(dat), env, groups = g, method = method, title = spec$title)
  }

  obj <- switch(
    kind,
    heatmap = {
      col_group <- if (!is.null(spec$groups)) read_map(spec$groups) else NULL
      row_group <- if (!is.null(spec$row_group)) read_map(spec$row_group) else NULL
      plot_heatmap(as.matrix(dat), row_group = row_group, col_group = col_group,
                   title = spec$title)
    },
    volcano = {
      d <- as.data.frame(dat)
      fc <- spec$log2fc %||% "log2FC"
      pv <- spec$pvalue %||% "p_value"
      if (!all(c(fc, pv) %in% colnames(d))) {
        stop(sprintf("火山图需要列 '%s' 和 '%s'；当前列为：%s", fc, pv,
                     paste(colnames(d), collapse = ", ")))
      }
      lab <- spec$label %||% ""
      if (!nzchar(lab) || !lab %in% colnames(d)) {
        d$.label <- rownames(d)
        lab <- ".label"
      }
      plot_volcano(d, log2fc = fc, pval = pv, label = lab,
                   fc_cut = as.numeric(spec$fc_cut %||% 1),
                   p_cut = as.numeric(spec$p_cut %||% 0.05),
                   title = spec$title)
    },
    pca = {
      if (is.null(spec$groups)) stop("PCA 需要 groups（样本,分组 两列 CSV）")
      plot_pca(t(as.matrix(dat)), read_map(spec$groups), title = spec$title)
    },
    cor = {
      plot_cor(as.matrix(dat), method = spec$method %||% "spearman",
               title = spec$title)
    },
    box = {
      vcol <- spec$value %||% "value"
      gcol <- spec$group %||% "group"
      if (!all(c(vcol, gcol) %in% colnames(dat))) {
        stop(sprintf("箱线图需要列 '%s' 和 '%s'；当前列为：%s", vcol, gcol,
                     paste(colnames(dat), collapse = ", ")))
      }
      d <- data.frame(value = as.numeric(dat[[vcol]]),
                      group = as.character(dat[[gcol]]))
      ord <- unique(d$group)
      plot_box(d, "value", "group", order = ord,
               comparisons = if (length(ord) == 2) list(ord) else NULL,
               test = spec$test %||% "t.test", title = spec$title,
               ylab = spec$ylabel %||% vcol)
    },
    composition = {
      plot_composition(as.data.frame(dat),
                       top_n = as.integer(spec$top_n %||% 8), title = spec$title)
    },
    pcoa = {
      if (is.null(spec$groups)) stop("PCoA 需要 groups（样本,分组 两列 CSV）")
      plot_pcoa(as.matrix(dat), read_map(spec$groups), title = spec$title)
    },
    alpha_div = {
      if (is.null(spec$groups)) stop("Alpha 多样性需要 groups")
      plot_alpha_div(as.matrix(dat), read_map(spec$groups), title = spec$title)
    },
    diff_taxa = {
      if (is.null(spec$groups)) stop("差异物种图需要 groups")
      plot_diff_taxa(as.matrix(dat), read_map(spec$groups),
                     top_n = as.integer(spec$top_n %||% 15), title = spec$title)
    },
    group_bar = {
      if (is.null(spec$groups)) stop("组均值条形图需要 groups")
      plot_group_bar(as.matrix(dat), read_map(spec$groups),
                     top_n = as.integer(spec$top_n %||% 20), title = spec$title)
    },
    violin = {
      if (is.null(spec$groups)) stop("小提琴图需要 groups")
      plot_violin(as.matrix(dat), read_map(spec$groups),
                  top_n = as.integer(spec$top_n %||% 10), title = spec$title)
    },
    letter_bar = {
      if (is.null(spec$groups)) stop("字母标记柱形图需要 groups")
      plot_letter_bar(as.matrix(dat), read_map(spec$groups),
                      top_n = as.integer(spec$top_n %||% 15),
                      test = spec$test %||% "wilcox.test", title = spec$title)
    },
    upset = {
      plot_upset_matrix(as.matrix(dat), top_n = as.integer(spec$top_n %||% 20),
                 title = spec$title)
    },
    enrich = {
      plot_enrich_table(as.data.frame(dat), top_n = as.integer(spec$top_n %||% 20),
                  title = spec$title)
    },
    sankey = {
      plot_sankey(as.data.frame(dat), top_n = as.integer(spec$top_n %||% 15),
                  title = spec$title)
    },
    roc = {
      plot_roc(as.data.frame(dat), title = spec$title)
    },
    plsda = {
      if (is.null(spec$groups)) stop("PLS-DA 需要 groups")
      plot_plsda(as.matrix(dat), read_map(spec$groups), title = spec$title)
    },
    nmds = {
      if (is.null(spec$groups)) stop("NMDS 需要 groups")
      plot_nmds(as.matrix(dat), read_map(spec$groups), title = spec$title)
    },
    tsne = {
      if (is.null(spec$groups)) stop("t-SNE 需要 groups")
      plot_tsne(as.matrix(dat), read_map(spec$groups), title = spec$title)
    },
    umap = {
      if (is.null(spec$groups)) stop("UMAP 需要 groups")
      plot_umap(as.matrix(dat), read_map(spec$groups), title = spec$title)
    },
    trend = {
      if (is.null(spec$groups)) stop("趋势分析需要 groups")
      plot_trend(as.matrix(dat), read_map(spec$groups),
                 k = as.integer(spec$k %||% 4), title = spec$title)
    },
    ecdf = {
      if (is.null(spec$groups)) stop("累积分布图需要 groups")
      plot_ecdf(as.matrix(dat), read_map(spec$groups), title = spec$title)
    },
    radar = {
      if (is.null(spec$groups)) stop("雷达图需要 groups")
      plot_radar(as.matrix(dat), read_map(spec$groups),
                 top_n = as.integer(spec$top_n %||% 6), title = spec$title)
    },
    bubble = {
      plot_bubble(as.data.frame(dat), title = spec$title)
    },
    ternary = {
      g <- if (!is.null(spec$groups)) read_map(spec$groups) else NULL
      plot_ternary(as.data.frame(dat), groups = g, title = spec$title)
    },
    broken_axis = {
      plot_broken_axis(as.data.frame(dat),
                       top_n = as.integer(spec$top_n %||% 15), title = spec$title)
    },
    venn = {
      plot_venn_matrix(as.matrix(dat), title = spec$title)
    },
    forest = {
      plot_forest_table(as.data.frame(dat), title = spec$title)
    },
    circos = {
      d <- as.data.frame(dat)
      function() plot_circos_table(d, top_n = as.integer(spec$top_n %||% 12), title = spec$title)
    },
    rarefaction = {
      g <- if (!is.null(spec$groups)) read_map(spec$groups) else NULL
      plot_rarefaction(as.matrix(dat), g, title = spec$title)
    },
    rank_curve = {
      g <- if (!is.null(spec$groups)) read_map(spec$groups) else NULL
      plot_rank_curve(as.matrix(dat), g, title = spec$title)
    },
    vpa = {
      if (is.null(spec$env) || !file.exists(spec$env)) stop("VPA 需要环境因子表（env）")
      plot_vpa(as.matrix(dat), read_table(spec$env), title = spec$title)
    },
    ma = {
      plot_ma(as.data.frame(dat), title = spec$title)
    },
    km = {
      plot_km(as.data.frame(dat), title = spec$title)
    },
    mantel = {
      if (is.null(spec$env) || !file.exists(spec$env)) stop("Mantel 需要环境因子表（env）")
      plot_mantel(as.matrix(dat), read_table(spec$env), title = spec$title)
    },
    raincloud = {
      if (is.null(spec$groups)) stop("雨云图需要 groups")
      plot_raincloud(as.matrix(dat), read_map(spec$groups),
                     top_n = as.integer(spec$top_n %||% 8), title = spec$title)
    },
    paired = {
      plot_paired(as.data.frame(dat), title = spec$title)
    },
    scatter_reg = {
      plot_scatter_reg(as.data.frame(dat), title = spec$title)
    },
    lollipop = {
      plot_lollipop(as.data.frame(dat), title = spec$title)
    },
    area = {
      plot_area(as.data.frame(dat), title = spec$title)
    },
    dotplot = {
      plot_dotplot(as.data.frame(dat), title = spec$title)
    },
    gsea = {
      plot_gsea(as.data.frame(dat), top_n = as.integer(spec$top_n %||% 15),
                title = spec$title)
    },
    enrich_circle = {
      plot_enrich_circle(as.data.frame(dat), top_n = as.integer(spec$top_n %||% 15),
                         title = spec$title)
    },
    cnet = {
      plot_cnet(as.data.frame(dat), top_n = as.integer(spec$top_n %||% 25),
                title = spec$title)
    },
    treemap = {
      plot_treemap(as.data.frame(dat), title = spec$title)
    },
    tree = {
      g <- if (!is.null(spec$groups)) read_map(spec$groups) else NULL
      plot_tree(spec$data, groups = g, title = spec$title)
    },
    genome_circle = {
      if (is.null(spec$gff) || !file.exists(spec$gff)) {
        stop("基因组圈图需要 gff 参数（GFF3 文件绝对路径）")
      }
      fa <- spec$data; gf <- spec$gff
      win <- as.integer(spec$window %||% 10000); ttl <- spec$title
      function() plot_genome_circle(fa, gf, title = ttl, window = win)
    },
    cor_cross = {
      if (is.null(spec$data2) || !file.exists(spec$data2)) {
        stop("跨组学相关需要第二份数据（data2）")
      }
      dat2 <- read_table(spec$data2)
      plot_cor_cross(as.matrix(dat), as.matrix(dat2),
                     top_n = as.integer(spec$top_n %||% 20), title = spec$title)
    },
    cor_network = {
      if (is.null(spec$data2) || !file.exists(spec$data2)) {
        stop("关联网络需要第二份数据（data2）")
      }
      dat2 <- read_table(spec$data2)
      plot_cor_network(as.matrix(dat), as.matrix(dat2),
                       r_cut = as.numeric(spec$r_cut %||% 0.6),
                       p_cut = as.numeric(spec$p_cut %||% 0.05),
                       top_n = as.integer(spec$top_n %||% 20), title = spec$title)
    },
    procrustes = {
      if (is.null(spec$groups)) stop("Procrustes 需要 groups")
      if (is.null(spec$data2) || !file.exists(spec$data2)) {
        stop("Procrustes 需要第二份数据（data2）")
      }
      dat2 <- read_table(spec$data2)
      plot_procrustes(as.matrix(dat), as.matrix(dat2), read_map(spec$groups),
                      title = spec$title)
    },
    pathway = {
      if (is.null(spec$groups)) stop("通路图需要 groups")
      plot_pathway(as.matrix(dat), read_map(spec$groups),
                   top_n = as.integer(spec$top_n %||% 12), title = spec$title)
    },
    sparcc = {
      plot_sparcc(as.matrix(dat), r_cut = as.numeric(spec$r_cut %||% 0.3),
                  top_n = as.integer(spec$top_n %||% 40), title = spec$title)
    },
    rda = run_ord("rda"),
    cca = run_ord("cca"),
    lefse = {
      if (is.null(spec$groups)) stop("LEfSe 需要 groups")
      plot_lefse(as.matrix(dat), read_map(spec$groups),
                 top_n = as.integer(spec$top_n %||% 15), title = spec$title)
    },
    stop(sprintf("不支持的 kind：%s", kind))
  )

  dims <- switch(kind,
                 heatmap = c(150, 165), volcano = c(85, 85), pca = c(85, 85),
                 cor = c(95, 90), box = c(55, 70), composition = c(130, 80),
                 group_bar = c(120, 130),
                 violin = c(140, 110), letter_bar = c(120, 130),
                 upset = c(140, 110), enrich = c(165, 105),
                 sankey = c(140, 120), roc = c(90, 90),
                 plsda = c(95, 95), nmds = c(95, 95), tsne = c(95, 95), umap = c(95, 95),
                 trend = c(150, 105), bubble = c(120, 110), ternary = c(100, 100),
                 radar = c(100, 105), ecdf = c(100, 85), broken_axis = c(120, 100),
                 venn = c(100, 100), forest = c(110, 120), circos = c(120, 120),
                 rarefaction = c(110, 90), rank_curve = c(100, 90), vpa = c(110, 90),
                 ma = c(100, 90), km = c(100, 90), mantel = c(110, 90),
                 raincloud = c(140, 110), paired = c(80, 90), scatter_reg = c(90, 90),
                 lollipop = c(110, 100), area = c(130, 90), dotplot = c(130, 100),
                 gsea = c(130, 100), enrich_circle = c(120, 120), cnet = c(120, 120),
                 treemap = c(120, 110), tree = c(120, 120), genome_circle = c(170, 170),
                 pcoa = c(95, 90), alpha_div = c(120, 80), diff_taxa = c(90, 110),
                 cor_cross = c(140, 120), cor_network = c(130, 115),
                 procrustes = c(95, 90), pathway = c(180, 100),
                 sparcc = c(130, 115), rda = c(95, 95), cca = c(95, 95),
                 lefse = c(90, 110),
                 c(100, 100))
  w <- as.numeric(spec$width %||% dims[1])
  h <- as.numeric(spec$height %||% dims[2])
  dpi <- as.numeric(spec$dpi %||% 600)

  if (is.function(obj)) {
    ## 基础图形类（circlize 等）：自己开设备画，不能走 save_plot
    base <- sub("\\.(png|pdf)$", "", spec$out)
    dir.create(dirname(base), showWarnings = FALSE, recursive = TRUE)
    grDevices::cairo_pdf(paste0(base, ".pdf"), width = w / 25.4, height = h / 25.4, bg = "white")
    obj(); grDevices::dev.off()
    grDevices::png(paste0(base, ".png"), width = w / 25.4, height = h / 25.4,
                   units = "in", res = dpi, type = "cairo", bg = "white")
    obj(); grDevices::dev.off()
  } else {
    base <- save_plot(obj, spec$out, width = w, height = h, dpi = dpi)
  }

  write_result("ok", "", list(
    png = paste0(base, ".png"),
    pdf = paste0(base, ".pdf"),
    width = w, height = h,
    rows = if (is.null(dat)) 0 else nrow(dat),
    cols = if (is.null(dat)) 0 else ncol(dat),
    kind = kind
  ))
}, error = fail)
