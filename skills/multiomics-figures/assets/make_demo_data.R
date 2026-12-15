### 生成演示用 CSV（真做分析时换成你自己的数据）------------------------------
## 用法：Rscript make_demo_data.R <输出目录>

args <- commandArgs(trailingOnly = TRUE)
self <- grep("^--file=", commandArgs(FALSE), value = TRUE)
BASE <- if (length(self)) dirname(normalizePath(sub("^--file=", "", self[1]))) else getwd()

out <- if (length(args)) args[1] else file.path(getwd(), "demo-data")
dir.create(out, showWarnings = FALSE, recursive = TRUE)

source(file.path(BASE, "make_data.R"))
d <- make_data()

write.csv(d$genes, file.path(out, "transcriptome.csv"))
write.csv(d$prots, file.path(out, "proteome.csv"))
write.csv(d$mets, file.path(out, "metabolome.csv"))

groups <- data.frame(sample = d$samples,
                     group = ifelse(d$isT, "T", "CK"))
write.csv(groups, file.path(out, "groups.csv"), row.names = FALSE)

omics <- data.frame(
  feature = c(rownames(d$genes), rownames(d$prots), rownames(d$mets)),
  omics = c(rep("Transcriptome", nrow(d$genes)),
            rep("Proteome", nrow(d$prots)),
            rep("Metabolome", nrow(d$mets)))
)
write.csv(omics, file.path(out, "row_groups.csv"), row.names = FALSE)

## 火山图输入（差异分析结果）
fc <- rowMeans(d$genes[, d$isT]) - rowMeans(d$genes[, !d$isT])
pv <- apply(d$genes, 1, function(x) stats::t.test(x[d$isT], x[!d$isT])$p.value)
write.csv(data.frame(gene = names(fc), log2FC = fc, p_value = pv),
          file.path(out, "differential.csv"), row.names = FALSE)

## 箱线图输入（长表）
write.csv(data.frame(value = as.numeric(d$mets[1, ]),
                     group = ifelse(d$isT, "T", "CK")),
          file.path(out, "box.csv"), row.names = FALSE)

## 组成图输入（样本 × 分类）
write.csv(as.data.frame(d$comp), file.path(out, "composition.csv"))

## OTU 表（物种 × 样本，计数）——给 PCoA / Alpha 多样性 / 差异物种用
set.seed(5)
n_taxa <- 60
taxa <- sprintf("Taxon%02d", seq_len(n_taxa))
counts <- matrix(
  stats::rpois(n_taxa * length(d$samples), lambda = stats::runif(n_taxa, 30, 300)),
  nrow = n_taxa
)
up <- 1:10; dn <- 11:20
counts[up, d$isT] <- round(counts[up, d$isT] * 2.5)
counts[dn, d$isT] <- round(counts[dn, d$isT] * 0.4)
## 零膨胀：模拟低丰度物种漏检，让丰富度/多样性有真实波动
drop <- matrix(stats::runif(length(counts)) < 0.18, nrow = nrow(counts))
counts[drop] <- 0
counts[counts < 8] <- 0
dimnames(counts) <- list(taxa, d$samples)
write.csv(counts, file.path(out, "otu.csv"))

## 与部分物种相关的代谢物（演示关联网络 / Procrustes）
linked <- d$mets
for (i in seq_len(5)) {
  linked[i, ] <- linked[i, ] + 2.2 * as.numeric(scale(counts[i, ]))
}
write.csv(linked, file.path(out, "metabolome_linked.csv"))

## 宏基因组功能表（样本 × KEGG 通路）
ko <- matrix(stats::runif(length(d$samples) * 20, 10, 500),
             nrow = length(d$samples),
             dimnames = list(d$samples, sprintf("ko%05d", 1:20)))
ko[d$isT, 1:5] <- ko[d$isT, 1:5] * 1.8
write.csv(as.data.frame(ko), file.path(out, "ko.csv"))

## 环境因子表（样本 × pH/TN/SOC/水分），与分组相关
set.seed(9)
env <- data.frame(
  pH = round(stats::rnorm(length(d$samples), 6.8, 0.25) - 0.25 * d$isT, 2),
  TN = round(stats::rnorm(length(d$samples), 2.1, 0.3) + 0.4 * d$isT, 2),
  SOC = round(stats::rnorm(length(d$samples), 18, 2) + 2.5 * d$isT, 1),
  moisture = round(stats::rnorm(length(d$samples), 32, 4) + 5 * d$isT, 1),
  row.names = d$samples
)
write.csv(env, file.path(out, "env.csv"))

cat("演示数据已写入：", out, "\n")
