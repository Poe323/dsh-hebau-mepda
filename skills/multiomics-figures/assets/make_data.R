### 生成一套模拟多组学数据（演示用，真做分析时换成读 CSV）-----------------

make_data <- function(seed = 7) {
  set.seed(seed)
  samples <- c(paste0("CK", 1:6), paste0("T", 1:6))
  isT <- grepl("^T", samples)

  ## 4 个潜在因子：前两个在 T 组升高，这就是"信号"
  latent <- matrix(stats::rnorm(4 * length(samples)), nrow = 4)
  latent[1, isT] <- latent[1, isT] + 1.8
  latent[2, isT] <- latent[2, isT] + 1.1

  mk <- function(prefix, n) {
    nm <- sprintf("%s%03d", prefix, seq_len(n))
    mods <- rep(0:3, length.out = n)
    mat <- matrix(0, n, length(samples), dimnames = list(nm, samples))
    for (i in seq_len(n)) {
      loading <- stats::runif(1, 0.6, 1.2)
      mat[i, ] <- stats::rnorm(length(samples), 9.5, 0.35) +
        loading * latent[mods[i] + 1, ] + stats::rnorm(length(samples), 0, 0.3)
    }
    mat
  }

  genes <- mk("G", 60)
  prots <- mk("P", 40)
  mets <- mk("M", 30)

  ## 微生物组：门水平相对丰度
  phyla <- c("Proteobacteria", "Firmicutes", "Actinobacteriota", "Bacteroidota",
             "Acidobacteriota", "Chloroflexi", "Myxococcota", "Others")
  comp <- matrix(stats::runif(length(samples) * length(phyla), 1, 8), length(samples))
  comp <- comp / rowSums(comp)
  comp[isT, ] <- comp[isT, ] + stats::rnorm(sum(isT) * length(phyla), 0, 0.01)
  comp <- pmax(comp, 0.001)
  comp <- comp / rowSums(comp)
  dimnames(comp) <- list(samples, phyla)

  list(samples = samples, isT = isT, genes = genes, prots = prots,
       mets = mets, comp = comp)
}
