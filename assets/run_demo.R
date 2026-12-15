### 技能自带演示：模拟多组学数据 → 12 张投稿级图 ----------------------------
## 用法：Rscript run_demo.R
## 输出目录：Sys.getenv("MULTIOMICS_OUT")，默认当前目录下 out/

args <- commandArgs(trailingOnly = FALSE)
f <- sub("^--file=", "", args[grep("^--file=", args)])
BASE <- if (length(f)) normalizePath(dirname(f)) else getwd()

source(file.path(BASE, "style.R"))
source(file.path(BASE, "plots.R"))
source(file.path(BASE, "make_data.R"))

OUT <- Sys.getenv("MULTIOMICS_OUT", unset = file.path(getwd(), "out"))
dir.create(OUT, showWarnings = FALSE, recursive = TRUE)

d <- make_data()
groups <- stats::setNames(ifelse(d$isT, "T", "CK"), d$samples)

## 1 热图 ------------------------------------------------------------------
try({
  mat <- rbind(d$genes, d$prots, d$mets)
  rg <- stats::setNames(
    c(rep("Transcriptome", nrow(d$genes)), rep("Proteome", nrow(d$prots)),
      rep("Metabolome", nrow(d$mets))), rownames(mat)
  )
  ht <- plot_heatmap(mat, row_group = rg, col_group = groups,
                     title = "Multi-omics landscape")
  save_plot(ht, file.path(OUT, "r1_heatmap"), width = 150, height = 165)
  cat("[OK] 多组学热图\n")
})

## 2 火山图 ----------------------------------------------------------------
try({
  fc <- rowMeans(d$genes[, d$isT]) - rowMeans(d$genes[, !d$isT])
  pv <- apply(d$genes, 1, function(x) stats::t.test(x[d$isT], x[!d$isT])$p.value)
  vdf <- data.frame(gene = names(fc), log2FC = fc, p_value = pv)
  p <- plot_volcano(vdf, label = "gene", fc_cut = 0.6, n_label = 6,
                    title = "Transcriptome")
  save_plot(p, file.path(OUT, "r2_volcano"), width = 85, height = 85)
  cat("[OK] 火山图\n")
})

## 3 PCA -------------------------------------------------------------------
try({
  mat <- t(rbind(d$genes, d$prots, d$mets))
  p <- plot_pca(mat, groups, title = "PCA (all omics)")
  save_plot(p, file.path(OUT, "r3_pca"), width = 85, height = 85)
  cat("[OK] PCA\n")
})

## 4 UpSet -----------------------------------------------------------------
try({
  set.seed(3)
  universe <- sprintf("GENE%04d", 1:400)
  sets <- list(
    "RNA-seq DEG"        = sample(universe, 140),
    "Proteome DEP"       = sample(universe, 110),
    "WGCNA module"       = sample(universe, 90),
    "Metabolome-related" = sample(universe, 70)
  )
  ht <- plot_upset(sets)
  save_plot(ht, file.path(OUT, "r4_upset"), width = 140, height = 80)
  cat("[OK] UpSet 交集图\n")
})

## 5 相关性 ----------------------------------------------------------------
try({
  sel <- rbind(d$genes[1:4, ], d$prots[1:4, ], d$mets[1:4, ])
  p <- plot_cor(sel, method = "spearman", title = "Cross-omics correlation")
  save_plot(p, file.path(OUT, "r5_correlation"), width = 95, height = 90)
  cat("[OK] 相关性热图\n")
})

## 6 箱线图 ----------------------------------------------------------------
try({
  pv_met <- apply(d$mets, 1, function(x) stats::t.test(x[d$isT], x[!d$isT])$p.value)
  pick <- names(which.min(pv_met))
  bdf <- data.frame(group = groups, value = as.numeric(d$mets[pick, ]))
  p <- plot_box(bdf, "value", "group", order = c("CK", "T"),
                comparisons = list(c("CK", "T")), test = "t.test",
                title = pick, ylab = "Abundance")
  save_plot(p, file.path(OUT, "r6_box"), width = 55, height = 70)
  cat("[OK] 箱线图+显著性\n")
})

## 7 组成 ------------------------------------------------------------------
try({
  p <- plot_composition(d$comp, title = "Phylum composition")
  save_plot(p, file.path(OUT, "r7_composition"), width = 130, height = 80)
  cat("[OK] 组成堆叠图\n")
})

## 8 四联组合 --------------------------------------------------------------
try({
  p1 <- plot_volcano(vdf, label = "gene", fc_cut = 0.6, n_label = 3, title = "Transcriptome")
  p2 <- plot_pca(mat, groups, title = "PCA")
  p3 <- plot_box(bdf, "value", "group", order = c("CK", "T"),
                 comparisons = list(c("CK", "T")), test = "t.test",
                 title = pick, ylab = "Abundance")
  p4 <- plot_cor(sel, title = "Cross-omics", show_value = FALSE)
  suppressPackageStartupMessages(library(patchwork))
  panel <- (p1 | p2) / (p3 | p4) +
    patchwork::plot_annotation(tag_levels = "A") &
    ggplot2::theme(plot.tag = ggplot2::element_text(face = "bold", size = 9))
  save_plot(panel, file.path(OUT, "r8_panel"), width = 183, height = 150)
  cat("[OK] 四联组合图\n")
})

## 9 Circos ----------------------------------------------------------------
try({
  links <- data.frame(gene = sprintf("G%03d", 1:15),
                      metabolite = sprintf("M%03d", 1:15),
                      r = seq(0.5, 0.95, length.out = 15))
  grDevices::cairo_pdf(file.path(OUT, "r9_circos.pdf"), width = 4.6, height = 4.6)
  circlize::circos.clear(); plot_circos(links, title = "Gene-Metabolite links")
  grDevices::dev.off()
  grDevices::png(file.path(OUT, "r9_circos.png"), width = 4.6, height = 4.6,
                 units = "in", res = 600, type = "cairo")
  circlize::circos.clear(); plot_circos(links, title = "Gene-Metabolite links")
  grDevices::dev.off()
  cat("[OK] Circos 圈图\n")
})

## 10 富集 -----------------------------------------------------------------
try({
  set.seed(11)
  edf <- data.frame(
    Description = c("Tryptophan metabolism", "Phenylalanine metabolism",
                    "Biosynthesis of amino acids", "Carbon metabolism",
                    "ABC transporters", "Two-component system",
                    "Nitrogen metabolism", "Oxidative phosphorylation",
                    "Ribosome", "Purine metabolism"),
    GeneRatio = paste0(sample(8:30, 10), "/", sample(120:180, 10)),
    p.adjust = 10^-(runif(10, 1, 6)),
    Count = sample(8:30, 10)
  )
  p <- plot_enrich(edf, title = "KEGG enrichment (demo)")
  save_plot(p, file.path(OUT, "r10_enrich"), width = 95, height = 80)
  cat("[OK] 富集气泡图\n")
})

## 11 韦恩 -----------------------------------------------------------------
try({
  set.seed(12)
  universe <- sprintf("GENE%04d", 1:500)
  p <- plot_venn(list(Transcriptome = sample(universe, 180),
                      Proteome = sample(universe, 150),
                      Metabolome = sample(universe, 120)),
                 title = "Overlap (demo)")
  save_plot(p, file.path(OUT, "r11_venn"), width = 85, height = 75)
  cat("[OK] 韦恩图\n")
})

## 12 森林图 ---------------------------------------------------------------
try({
  fdf <- data.frame(
    term = c("Age > 60", "Male", "BMI >= 25", "Smoking", "Diabetes",
             "Treatment A", "Treatment B"),
    HR = c(1.42, 1.18, 1.65, 1.33, 1.87, 0.72, 0.91),
    lower = c(1.05, 0.86, 1.20, 0.98, 1.35, 0.55, 0.70),
    upper = c(1.92, 1.62, 2.27, 1.81, 2.58, 0.94, 1.18)
  )
  p <- plot_forest(fdf, title = "Cox regression (demo)", xlab = "Hazard ratio (95% CI)")
  save_plot(p, file.path(OUT, "r12_forest"), width = 90, height = 70)
  cat("[OK] 森林图\n")
})

cat("\n全部完成，图片在：", OUT, "\n")
