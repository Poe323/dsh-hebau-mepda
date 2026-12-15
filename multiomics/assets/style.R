### 期刊风格样式 —— 一行 theme_multomics() 全局生效 -------------------------

## 配色（Okabe-Ito 色盲友好）
PAL_OKABE <- c("#0072B2", "#D55E00", "#009E73", "#CC79A7",
               "#E69F00", "#56B4E9", "#F0E442", "#000000")

## 分类多（>8，如 TOP30 属/通路）时的扩展配色：Tableau10 + 20 个区分度较高的颜色
PAL_MANY <- c(
  "#4E79A7", "#F28E2B", "#E15759", "#76B7B2", "#59A14F",
  "#EDC948", "#B07AA1", "#FF9DA7", "#9C755F", "#BAB0AC",
  "#1F77B4", "#FFD627", "#2CA02C", "#D62728", "#9467BD",
  "#8C564B", "#E377C2", "#7F7F7F", "#BCBD22", "#17BECF",
  "#AEC7E8", "#FFBB78", "#98DF8A", "#FFC7C0", "#C5B0D5",
  "#C49C94", "#F7B6D2", "#DBD823", "#9EDAE5", "#7B4173"
)

## 各组学固定配色：全文一致
PAL_OMICS <- c(
  Transcriptome = "#0072B2", Proteome = "#D55E00", Metabolome = "#009E73",
  Microbiome = "#CC79A7", Genome = "#E69F00",
  转录组 = "#0072B2", 蛋白组 = "#D55E00", 代谢组 = "#009E73", 微生物组 = "#CC79A7"
)

## 分组配色
PAL_GROUP <- c("#0072B2", "#D55E00", "#009E73", "#CC79A7", "#E69F00", "#56B4E9")

## 发散 / 顺序色条
PAL_DIV <- c("#2166AC", "#67A9CF", "#F7F7F7", "#FDDBC7", "#B2182B")
PAL_SEQ <- c("#F7FBFF", "#C6DBEF", "#6BAED6", "#2171B5", "#08306B")

## 单栏 / 双栏（mm）
W_SINGLE <- 89
W_DOUBLE <- 183

theme_multomics <- function(base_size = 7.5, base_family = "sans") {
  ggplot2::theme_classic(base_size = base_size, base_family = base_family) +
    ggplot2::theme(
      axis.line        = ggplot2::element_line(linewidth = 0.35, colour = "#333333"),
      axis.ticks       = ggplot2::element_line(linewidth = 0.35, colour = "#333333"),
      axis.text        = ggplot2::element_text(colour = "#333333", size = base_size - 0.5),
      axis.title       = ggplot2::element_text(colour = "#222222"),
      plot.title       = ggplot2::element_text(face = "bold", size = base_size + 1, hjust = 0),
      plot.subtitle    = ggplot2::element_text(size = base_size - 0.5, colour = "#555555"),
      legend.title     = ggplot2::element_text(size = base_size - 0.5),
      legend.text      = ggplot2::element_text(size = base_size - 1),
      legend.key.size  = grid::unit(9, "pt"),
      legend.background = ggplot2::element_blank(),
      strip.background = ggplot2::element_blank(),
      strip.text       = ggplot2::element_text(face = "bold", size = base_size - 0.5),
      plot.margin      = ggplot2::margin(4, 4, 4, 4)
    )
}

## 字体：本机沙箱下 R 只能识别 sans/serif/mono 三个通用族，
## 需要换字体时改 options(multomics.font = "...")
theme_multomics_auto <- function(base_size = getOption("multomics.base_size", 7.5)) {
  fam <- getOption("multomics.font", "sans")
  theme_multomics(base_size = base_size, base_family = fam)
}

### 保存：ggplot 和 ComplexHeatmap 都能存 ------------------------------------
save_plot <- function(p, file, width = W_SINGLE, height = 80, dpi = 600) {
  base <- sub("\\.(png|pdf)$", "", file)
  dir.create(dirname(base), showWarnings = FALSE, recursive = TRUE)
  w_in <- width / 25.4
  h_in <- height / 25.4

  if (inherits(p, "ggplot") || inherits(p, "patchwork")) {
    ggplot2::ggsave(paste0(base, ".pdf"), p, width = w_in, height = h_in,
                    device = grDevices::cairo_pdf, bg = "white")
    ggplot2::ggsave(paste0(base, ".png"), p, width = w_in, height = h_in,
                    dpi = dpi, bg = "white")
  } else {
    grDevices::cairo_pdf(paste0(base, ".pdf"), width = w_in, height = h_in, bg = "white")
    ComplexHeatmap::draw(p)
    grDevices::dev.off()
    grDevices::png(paste0(base, ".png"), width = w_in, height = h_in,
                   units = "in", res = dpi, type = "cairo", bg = "white")
    ComplexHeatmap::draw(p)
    grDevices::dev.off()
  }
  invisible(base)
}
