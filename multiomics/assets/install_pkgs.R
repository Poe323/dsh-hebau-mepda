### 安装本技能依赖的 R 包（CRAN + Bioconductor）--------------------------------
## 用法：Rscript install_pkgs.R
## 自动在 https / http 镜像间选择（部分环境 R 的 https 不可用）。

pick_repo <- function(https, http) {
  ok <- function(u) {
    r <- try(utils::available.packages(contriburl = utils::contrib.url(u, "source")),
             silent = TRUE)
    !inherits(r, "try-error") && nrow(r) > 0
  }
  if (ok(https)) https else http
}

CRAN <- pick_repo("https://mirrors.tuna.tsinghua.edu.cn/CRAN/",
                  "http://mirrors.tuna.tsinghua.edu.cn/CRAN/")
BIOC <- pick_repo("https://mirrors.tuna.tsinghua.edu.cn/bioconductor",
                  "http://mirrors.tuna.tsinghua.edu.cn/bioconductor")
BIOC_VER <- "3.24"

options(repos = c(
  CRAN     = CRAN,
  BioCsoft = paste0(BIOC, "/packages/", BIOC_VER, "/bioc"),
  BioCann  = paste0(BIOC, "/packages/", BIOC_VER, "/data/annotation"),
  BioCexp  = paste0(BIOC, "/packages/", BIOC_VER, "/data/experiment")
))

cat("R:", R.version.string, "\nCRAN:", CRAN, "\nBioc:", BIOC, "\n\n")

cran_pkgs <- c(
  "dplyr", "tidyr", "readr", "tibble", "purrr", "stringr",
  "ggpubr", "ggsci", "ggrepel", "patchwork", "cowplot", "scales",
  "pheatmap", "UpSetR", "ggvenn", "ggalluvial", "VennDiagram",
  "igraph", "ggraph", "openxlsx", "circlize",
  "corrplot", "ggcorrplot", "ggbeeswarm", "ggridges", "ggExtra",
  "survminer", "forestplot"
)
bioc_pkgs <- c("ComplexHeatmap", "mixOmics", "EnhancedVolcano", "limma",
               "clusterProfiler", "enrichplot", "GOSemSim", "fgsea")

install_missing <- function(pkgs, type = "win.binary") {
  need <- setdiff(pkgs, rownames(installed.packages()))
  if (!length(need)) return(invisible())
  cat("[install]", paste(need, collapse = ", "), "\n")
  try(install.packages(need, type = type, Ncpus = 4, update = FALSE), silent = TRUE)
}

install_missing(cran_pkgs)
install_missing(bioc_pkgs)

## 注释库与 DOSE 只有源码包：用 R CMD INSTALL 逐个装（不需要编译器）
Rbin <- file.path(R.home("bin"), "R")
install_src <- function(url) {
  f <- file.path(tempdir(), basename(url))
  ok <- tryCatch({ utils::download.file(url, f, quiet = TRUE, mode = "wb"); TRUE },
                 error = function(e) FALSE)
  if (!ok) { cat("[skip]", basename(url), "\n"); return(invisible(FALSE)) }
  out <- tryCatch(system2(Rbin, c("CMD", "INSTALL", shQuote(f)),
                          stdout = TRUE, stderr = TRUE), error = function(e) "")
  hit <- any(grepl("DONE", out))
  cat(if (hit) "[OK]" else "[FAIL]", basename(url), "\n")
  invisible(hit)
}

ann <- paste0(BIOC, "/packages/", BIOC_VER, "/data/annotation/src/contrib")
idx <- try(read.dcf(url(paste0(ann, "/PACKAGES"))), silent = TRUE)
if (!inherits(idx, "try-error")) {
  for (p in c("GO.db", "org.Hs.eg.db", "org.Mm.eg.db")) {
    if (p %in% rownames(installed.packages())) next
    i <- which(idx[, "Package"] == p)
    if (length(i)) install_src(paste0(ann, "/", p, "_", idx[i[1], "Version"], ".tar.gz"))
  }
}
if (!"DOSE" %in% rownames(installed.packages())) {
  install_missing("DOSE")   # 可编译环境直接二进制；装不上再考虑 3.23 的二进制
}

## 自检
check <- c(cran_pkgs, bioc_pkgs, "GO.db", "org.Hs.eg.db")
ok <- vapply(check, function(p) requireNamespace(p, quietly = TRUE), logical(1))
cat("\n缺失:", paste(check[!ok], collapse = ", "), "\n")
