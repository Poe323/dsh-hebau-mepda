options(repos = c(
  CRAN     = "http://mirrors.tuna.tsinghua.edu.cn/CRAN/",
  BioCsoft = "http://mirrors.tuna.tsinghua.edu.cn/bioconductor/packages/3.24/bioc",
  BioCann  = "http://mirrors.tuna.tsinghua.edu.cn/bioconductor/packages/3.24/data/annotation"
))

install_missing <- function(pkgs, type = "win.binary") {
  need <- setdiff(pkgs, rownames(installed.packages()))
  if (!length(need)) { cat("[skip]", paste(pkgs, collapse = ", "), "\n"); return(invisible()) }
  cat("[install]", paste(need, collapse = ", "), "\n")
  t0 <- Sys.time()
  try(install.packages(need, type = type, Ncpus = 4, update = FALSE), silent = FALSE)
  cat("[done]", round(as.numeric(difftime(Sys.time(), t0, units = "mins")), 1), "min\n")
}

install_missing("SpiecEasi")
install_missing("microbiomeMarker")

for (p in c("SpiecEasi", "microbiomeMarker", "phyloseq", "MASS", "vegan")) {
  cat(sprintf("%-16s %s\n", p, requireNamespace(p, quietly = TRUE)))
}
