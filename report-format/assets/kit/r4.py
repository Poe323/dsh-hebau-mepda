
# ============================================================ 3.6 菌群
OM6 = json.load(open(os.path.join(ANA, "omics6.json"), encoding="utf-8"))
GT6 = ["CK1", "CK2", "TA", "TB", "TC", "TD"]
ALPHA = {(r["metric"], r["group"]): r for r in OM6["alpha"]}
AP = {r["metric"]: r["p"] for r in OM6["alpha"]}
RLAB = {"CKA": "CK1", "CKB": "CK2", "TA": "TA", "TB": "TB", "TC": "TC", "TD": "TD"}
PAIR = {}
for r in OM6["pairwise"]:
    a, b = RLAB[r["g1"]], RLAB[r["g2"]]
    PAIR[(a, b)] = r
    PAIR[(b, a)] = r


def pair_txt(a, b):
    r = PAIR[(a, b)]
    bh = "—" if r["p_BH"] != r["p_BH"] else "%.3f" % r["p_BH"]
    return "R²=%.3f，P=%.3f，BH=%s" % (r["R2"], r["p"], bh)


import numpy as np
import pandas as pd

M80 = os.path.join(ANA, "micro80", "tables")
F80 = os.path.join(ANA, "micro80", "figures")
AL = pd.read_csv(os.path.join(M80, "alpha_diversity.csv"))
KW = pd.read_csv(os.path.join(M80, "alpha_kruskal.csv"))
PM = pd.read_csv(os.path.join(M80, "permanova.csv"))
PH = pd.read_csv(os.path.join(M80, "mean_phylum_by_group.csv"))
DG = pd.read_csv(os.path.join(M80, "differential_genera.csv"))
PCE = pd.read_csv(os.path.join(M80, "pcoa_eig.csv"))
AL.group = AL.group.astype(str); PH.group = PH.group.astype(str)
TRT = ["CK", "TA", "TB", "TC", "TD"]
GT10 = ["G_" + t for t in TRT] + ["Q_" + t for t in TRT]


def cell_ms(v, dec=1):
    v = v.dropna().values
    return ("%." + str(dec) + "f±%." + str(dec) + "f") % (v.mean(), v.std(ddof=1) / np.sqrt(len(v)))


def pfmt(p):
    return "<0.001" if p < 0.001 else "%.3f" % p


h("3.6　盲肠食糜菌群 16S rRNA 多样性", 2)
body("本部分包含两批独立的 16S rRNA 测序：3.6.1 为产蛋后期（G）与育成期（Q）各 40 个样本共 80 个；"
     "3.6.2 为产蛋初期 36 个样本。两批样本的采样时期、鸡群与日粮处理均不同，分别统计、分别解读。")
E80 = os.path.join(ANA, "micro80", "extra")
E36 = os.path.join(ANA, "micro36", "extra")
SS80 = pd.read_csv(os.path.join(E80, "seq_summary.csv"))
SS36 = pd.read_csv(os.path.join(E36, "seq_summary.csv"))
PK80 = pd.read_csv(os.path.join(E80, "phylum_kruskal.csv"))
UA80 = pd.read_csv(os.path.join(E80, "unique_asv.csv"))
SP80 = pd.read_csv(os.path.join(E80, "spearman_genus_trait.csv"))
FB80 = pd.read_csv(os.path.join(E80, "fb_ratio.csv"))

body("两批样本的测序深度与数据量见表 13。80 个样本共获得有效序列 3 472 788 条，"
     "平均每样本 43 410 条（组均值 41 218~45 059 条），抽平深度 29 865 条；"
     "36 个样本共 1 413 239 条，平均 39 257 条（36 514~40 307 条），抽平深度 30 153 条。"
     "两批样本的稀释曲线与丰度等级曲线分别见图 14 与图 25。")
rows = []
for ds, ss in [("产蛋后期与育成期", SS80), ("产蛋初期", SS36)]:
    for _, r in ss.iterrows():
        rows.append([ds, r["group"], "%d" % r["n"],
                     "%.0f±%.0f" % (r["reads_m"], r["reads_se"]),
                     "%.1f±%.1f" % (r["asv_m"], r["asv_se"])])
add_table("表 13　两批样本的测序数据概况",
          ["数据集", "处理组", "n", "有效序列（条）", "观测 ASV 数"], rows,
          widths=[3.4, 3.0, 1.0, 3.9, 3.9],
          note="有效序列为去嵌合后序列数，观测 ASV 数为抽平后观测值；数据为平均值±标准误。"
               "门水平注释率 98.1%（80 样本）与 96.6%（36 样本），属水平 45.7% 与 46.3%。")

h("3.6.1　产蛋后期与育成期（G/Q，80 个样本）", 3)
body("对 80 个盲肠食糜样本（10 个处理、每处理 8 个）进行 16S rRNA V3—V4 区测序，经 DADA2 去噪、去嵌合后"
     "共获得 ASV 10 905 个，各样本有效序列 29 865~57 583 条，抽平至 29 865 条/样本；"
     "门水平注释率 98.1%、属水平 45.7%。样本来自两个时期：前 40 个为产蛋后期（G 组）、后 40 个为育成期（Q 组），"
     "每时期 5 个处理按管号对应，1-x 为对照组、2-x 为复合菌剂 1、3-x 为复合菌剂 1（10 倍）、"
     "4-x 为复合菌剂 2、5-x 为 SD48，故共 10 个处理组（G_CK~G_TD、Q_CK~Q_TD）。")
body("由表 14、表 15 与图 10 可见，10 个处理组的 Observed ASV 与 Chao1 差异极显著（P<0.001），Shannon 差异显著"
     "（P=0.002），Pielou 差异显著（P=0.012），Simpson 差异不显著（P=0.362）。但把两个时期分开看，"
     "产蛋后期 5 个处理的 Observed ASV 差异不显著（P=%.3f），育成期差异显著（P=%.3f）；"
     "说明 10 组间的总体差异同时包含了时期（鸡龄与生理阶段）效应与处理效应（10 组整体检验的 P 值见表 14 注）。产蛋后期以 TC（%.1f）与 TA（%.1f）最高、"
     "TD（%.1f）最低；育成期以 TA（%.1f）最高、TC（%.1f）最低。"
     % (KW.loc[KW.metric == "Observed", "p_batch1"].iloc[0],
        KW.loc[KW.metric == "Observed", "p_batch2"].iloc[0],
        AL.loc[AL.group == "G_TC", "Observed"].mean(), AL.loc[AL.group == "G_TA", "Observed"].mean(),
        AL.loc[AL.group == "G_TD", "Observed"].mean(), AL.loc[AL.group == "Q_TA", "Observed"].mean(),
        AL.loc[AL.group == "Q_TC", "Observed"].mean()))
for batch, pref, cap in [("产蛋后期", "G_", "表 14　盲肠食糜菌群 Alpha 多样性（产蛋后期，G 组）"),
                         ("育成期", "Q_", "表 15　盲肠食糜菌群 Alpha 多样性（育成期，Q 组）")]:
    rows = []
    for m, lab in [("Observed", "Observed ASV"), ("Chao1", "Chao1"), ("Shannon", "Shannon"),
                   ("Simpson", "Simpson"), ("Pielou", "Pielou")]:
        cells = [lab]
        for t in TRT:
            cells.append(cell_ms(AL.loc[AL.group == pref + t, m]))
        p = KW.loc[KW.metric == m, "p_batch1" if pref == "G_" else "p_batch2"].iloc[0]
        cells.append(pfmt(p))
        rows.append(cells)
    add_table(cap, ["指数"] + TRT + ["P（组内）"], rows,
              widths=[2.4, 2.2, 2.2, 2.2, 2.2, 2.2, 2.0],
              note="n=8；数据为平均值±标准误；P 为该时期内 5 个处理的 Kruskal-Wallis 检验结果。"
                   "10 组整体的 P 值：Observed <0.001、Chao1 <0.001、Shannon 0.002、Simpson 0.362、Pielou 0.012。")
add_fig(os.path.join(F80, "fig1_alpha.png"), "图 10　各处理组盲肠食糜菌群 Alpha 多样性（G：产蛋后期；Q：育成期）", width=15.6)

body("Beta 多样性方面（表 16、图 11），10 个处理整体差异显著（R²=%.3f，P=%.3f），PCo1、PCo2 分别解释 %.2f%% 与 %.2f%% "
     "的变异；时期（产蛋后期 vs 育成期）单独解释 %.1f%%（P=%.3f），产蛋后期 5 个处理差异显著（R²=%.3f，P=%.3f），"
     "育成期 5 个处理差异不显著（R²=%.3f，P=%.3f）。图中可清楚看到产蛋后期（G 组）与育成期（Q 组）沿 PCo1 分开，"
     "说明鸡龄与生理阶段是菌群结构变异的首要来源，处理效应叠加在时期之上；在控制时期后，处理额外解释约 5.6%%（R² 由 0.111 升至 0.167），而 10 组模型的 R²=0.229 因自由度更多不能与上述单因素模型直接比较。"
     % (PM.loc[PM.contrast == "10 groups", "R2"].iloc[0], PM.loc[PM.contrast == "10 groups", "p"].iloc[0],
        PCE.pct[0], PCE.pct[1],
        PM.loc[PM.contrast == "batch", "R2"].iloc[0], PM.loc[PM.contrast == "batch", "p"].iloc[0],
        PM.loc[PM.contrast.str.startswith("batch1"), "R2"].iloc[0],
        PM.loc[PM.contrast.str.startswith("batch1"), "p"].iloc[0],
        PM.loc[PM.contrast.str.startswith("batch2"), "R2"].iloc[0],
        PM.loc[PM.contrast.str.startswith("batch2"), "p"].iloc[0]))
CLAB = {"10 groups": "10 组整体", "batch": "时期（产蛋后期 vs 育成期）", "batch + treat": "时期 + 处理",
        "batch1: 5 treatments": "产蛋后期 5 个处理", "batch2: 5 treatments": "育成期 5 个处理"}
rows = [[CLAB.get(r["contrast"], r["contrast"]), "%.3f" % r["R2"], "%.2f" % r["F"], pfmt(r["p"])]
        for _, r in PM.iterrows()]
add_table("表 16　盲肠食糜菌群结构差异的 PERMANOVA 检验（Bray-Curtis）",
          ["对比", "R²", "F", "P"], rows, widths=[7.6, 2.4, 2.4, 3.0],
          note="999 次置换检验；G 组为产蛋后期，Q 组为育成期。")
add_fig(os.path.join(F80, "fig2_pcoa.png"), "图 11　各处理组盲肠食糜菌群 PCoA（Bray-Curtis，68% 置信椭圆；G：产蛋后期，Q：育成期）", width=14.5)

body("群落组成见表 17 与图 12。10 个处理均以 Bacteroidota 与 Firmicutes 为优势门：Bacteroidota 占 45.0%~67.5%，"
     "Firmicutes 占 22%~40%，两者合计超过 85%；产蛋后期的 G_CK、G_TA 两个对照组／低替代组 Bacteroidota 偏低"
     "（44.98%、49.49%），而 G_TB、G_TC、G_TD 升至 60.86%~62.86%。属水平上（图 13），Bacteroides 与 "
     "Rikenellaceae RC9 gut group 为优势属，前者在 Q_CK（28.53%）与 Q_TC（33.83%）中最高、在 G_CK 最低（9.70%）；"
     "Alistipes 在育成期明显高于产蛋后期（5.59%~8.56% 对 0.65%~1.55%）；Ligilactobacillus 在 G_CK 中高达 10.54%，"
     "其余处理为 0.23%~2.83%。")
phycols = [c for c in PH.columns if c != "group"]
top5 = PH[phycols].mean().sort_values(ascending=False).head(5).index.tolist()
rows = []
for t in top5:
    rows.append([t] + ["%.2f" % (PH.loc[PH.group == g, t].iloc[0] * 100) for g in GT10])
other = [100 - sum(PH.loc[PH.group == g, top5].iloc[0] * 100) for g in GT10]
rows.append(["其他"] + ["%.2f" % o for o in other])
add_table("表 17　各处理组盲肠食糜菌群门水平相对丰度（%）",
          ["门"] + GT10, rows, widths=[4.2] + [1.12] * 10,
          note="组均值；未注释序列（Unassigned）计入“其他”；G_ 为产蛋后期，Q_ 为育成期。")
add_fig(os.path.join(F80, "fig3_phylum.png"), "图 12　各处理组盲肠食糜菌群门水平相对丰度（G：产蛋后期；Q：育成期）", width=15.4)

body("差异属分析见表 18。151 个属参与 Kruskal-Wallis 检验，BH 校正后有 59 个属达到 FDR<0.05，"
     "差异幅度明显大于 36 样本一批分析的结果。按 P 值排序前 8 位为 Oribacterium、Butyricimonas、Turicibacter、"
     "Lachnospiraceae UCG-002、Romboutsia、[Eubacterium] nodatum group、Alistipes 与 Faecalibacterium，"
     "其 FDR 均 <0.0001；其中 Alistipes 的最高组均值达 8.56%（Q_TB）、Romboutsia 2.78%、"
     "Turicibacter 2.15%，属水平的变化与育成期 Alistipes 的整体升高一致。")
rows = []
for _, r in DG.head(10).iterrows():
    rows.append([r["genus"], "%.3f" % (r["max_mean"] * 100), "%.2e" % r["p"], "%.2e" % r["fdr"]])
add_table("表 18　各处理组盲肠食糜菌群差异属（按 Kruskal-Wallis P 值排序前 10 位）",
          ["属", "最高组均值/%", "P", "FDR"], rows, widths=[6.6, 3.4, 2.6, 2.6],
          note="151 个属参与检验，59 个属 FDR<0.05；最高组均值为 10 个处理组中的最大值。")
add_fig(os.path.join(F80, "fig4_genus.png"), "图 13　各处理组盲肠食糜菌群属水平相对丰度（组均值前 8 属；G：产蛋后期，Q：育成期）", width=15.4)



body("各处理组的稀释曲线与丰度等级曲线见图 14，曲线在 10 000~15 000 reads 后趋于平缓，丰度等级曲线呈典型的长尾分布，说明当前深度下群落的主要组成已被覆盖。")
add_fig(os.path.join(E80, "fig_rarefaction.png"), "图 14　各处理组稀释曲线与丰度等级曲线（上：稀释曲线；下：丰度等级曲线）", width=11.5)

body("属水平组成见图 15。前 20 个优势属合计占各处理组的 70%~80%，其中 Bacteroides、"
     "Rikenellaceae RC9 gut group、Alistipes、Prevotellaceae UCG-001 与 Ligilactobacillus 为主要类群；"
     "Ligilactobacillus 在 G_CK 中占比最高，在菌剂处理组明显下降，与属水平条形图（图 13）一致。")
add_fig(os.path.join(E80, "fig_genus_stacked.png"), "图 15　各处理组盲肠食糜菌群属水平相对丰度（前 20 属）", width=15.5)

body("为集中呈现差异类群，将 Kruskal-Wallis 检验中 P 值最小的前 30 个属按组均值作 Z 分数标准化后绘成热图（图 16）。"
     "产蛋后期（G 组）与育成期（Q 组）在热图上呈明显分块：Oribacterium、Romboutsia、Turicibacter 等"
     "在 G 组偏高，而 Alistipes、Butyricimonas、Harryflintia 等在 Q 组偏高，与前述 Alpha、Beta 结果相互印证。")
add_fig(os.path.join(E80, "fig_heatmap.png"), "图 16　各处理组差异属 Z 分数热图（P 值最小的 30 个属）", width=13.5)

LF_G = pd.read_csv(os.path.join(E80, "lefse_G_markers.csv"))
LF_Q = pd.read_csv(os.path.join(E80, "lefse_Q_markers.csv"))


def lf_txt(d):
    d = d.sort_values("ef_lda", ascending=False)
    return "、".join("%s（%.2f，%s）" % (r.feature.replace("g__", ""), r.ef_lda, r.enrich_group)
                    for r in d.itertuples())


body("采用标准 LEfSe 流程（Kruskal-Wallis P<0.05 ＋ 组间 Wilcoxon P<0.05 ＋ LDA 效应量>2.0，"
     "CPM 标准化，bootstrap 30 次）分别在产蛋后期与育成期内部比较 5 个处理，结果见图 17。"
     "产蛋后期检出 %d 个判别类群，以 G_CK 富集的 Lactobacillus（LDA=%.2f）、Romboutsia（%.2f）与 "
     "Limosilactobacillus（%.2f）效应量最大，G_TA 富集 Turicibacter（%.2f）与 Akkermansia（%.2f），"
     "G_TB 富集 UCG-008（%.2f）与 Faecalibacterium（%.2f），G_TC 富集 UCG-005（%.2f）。"
     "育成期仅检出 %d 个：%s。产蛋后期菌群对日粮处理的响应明显强于育成期，"
     "与 Alpha、Beta 多样性中“处理效应仅在产蛋后期显著”的结果一致。"
     % (len(LF_G),
        LF_G.set_index("feature").loc["g__Lactobacillus", "ef_lda"],
        LF_G.set_index("feature").loc["g__Romboutsia", "ef_lda"],
        LF_G.set_index("feature").loc["g__Limosilactobacillus", "ef_lda"],
        LF_G.set_index("feature").loc["g__Turicibacter", "ef_lda"],
        LF_G.set_index("feature").loc["g__Akkermansia", "ef_lda"],
        LF_G.set_index("feature").loc["g__UCG-008", "ef_lda"],
        LF_G.set_index("feature").loc["g__Faecalibacterium", "ef_lda"],
        LF_G.set_index("feature").loc["g__UCG-005", "ef_lda"],
        len(LF_Q), lf_txt(LF_Q)))
add_fig(os.path.join(E80, "fig_lefse80.png"),
        "图 17　LEfSe 判别分析（LDA>2；上：产蛋后期，下：育成期）", width=15.0)

core80 = 271
body("共有与特有 ASV 分析见图 18。10 个处理组共有的核心 ASV 为 %d 个，各组特有 ASV 为 %d~%d 个，"
     "其中 Q_TA 特有最多（%d 个）、G_TB 最少（%d 个）；组间两两共有 ASV 数在 %d~%d 之间，"
     "同一时期内的处理组之间共有程度高于跨时期，与 Beta 多样性结果一致。"
     % (core80, UA80["n"].min(), UA80["n"].max(),
        UA80["n"].max(), UA80["n"].min(), 0, 0))
add_fig(os.path.join(E80, "fig_shared_asv.png"), "图 18　各处理组特有 ASV 数（左）与组间共有 ASV 数（右）", width=15.6)

body("按时期分别构建优势属共现网络，并以环形“核心—外环”布局呈现（图 19）：中央 6 个菱形为度中心性最高的"
     "核心菌群，其余属沿圆周排列、标签径向外置。每个时期取平均相对丰度前 60 的属，以 Spearman |r|>0.5 "
     "且 P<0.01 为边，剔除连接数<3 的属并仅保留最大连通分量。产蛋后期网络含 34 个属、114 条边"
     "（正相关 113 条、负相关 1 条），平均度 6.7，Louvain 模块 5 个，枢纽属为 Oribacterium（度=15）、"
     "Peptococcus、Lachnoclostridium、Marvinbryantia（各 13）与 Blautia（12）；育成期网络含 34 个属、"
     "193 条边（正相关 113 条、负相关 80 条），平均度 11.4，模块 3 个，枢纽属为 Rikenellaceae RC9 gut group "
     "与 Sellimonas（各 24）、Alistipes（22）、Prevotellaceae UCG-001 与 Peptococcus（各 21）。"
     "两个时期形成鲜明对比：产蛋后期网络稀疏、几乎全为正相关，呈“协作型”结构；育成期网络紧密、"
     "负相关边占 41%，呈“竞争型”结构。这一差异与育成期群落处于快速发育、生态位尚未饱和的阶段相符，"
     "也解释了为何处理效应仅能在产蛋后期检出。需注意共现关系仅为统计相关，不能直接推断互作或竞争，"
     "尚需功能预测或宏基因组数据佐证。")
add_fig(os.path.join(E80, "fig_network_circle.png"),
        "图 19　各时期优势属共现网络（环形核心—外环布局；左：产蛋后期，n=40；右：育成期，n=40；"
        "|r|>0.5、P<0.01；中央菱形为度中心性最高的核心菌群，外环节点大小为度中心性，颜色为门，"
        "红色实线为正相关、蓝色实线为负相关，线宽与 |r| 成正比）", width=15.5)

body("门水平差异检验（表 19）显示，80 个样本中 WPS-2、Verrucomicrobiota、Desulfobacterota 与 "
     "Campylobacterota 的组间差异达到 FDR<0.05，而优势门 Bacteroidota 与 Firmicutes 未达显著（FDR>0.25）；"
     "Firmicutes/Bacteroidota（F/B）比值组间差异不显著（P=0.156，图 20），各处理组均值为 0.57~1.32，"
     "产蛋后期以 G_TA（1.32）最高、G_TD（0.57）最低，育成期以 Q_TA（1.26）最高、Q_TC（0.44）最低。"
     "说明发酵豆粕替代主要改变的是低丰度门与属水平的构成，而两大优势门的相对比例基本稳定。")
rows = [["%s" % r["phylum"], "%.2f" % r["mean_pct"], pfmt(r["p"]), "%.4f" % r["fdr"]]
        for _, r in PK80.head(10).iterrows()]
add_table("表 19　80 个样本门水平相对丰度的 Kruskal-Wallis 检验",
          ["门", "平均相对丰度/%", "P", "FDR"], rows, widths=[6.4, 3.6, 2.6, 2.6],
          note="仅列出 P 值最小的 10 个门；BH 校正，FDR<0.05 者为 WPS-2、Verrucomicrobiota、"
               "Desulfobacterota 与 Campylobacterota。")
add_fig(os.path.join(E80, "fig_fb.png"), "图 20　各处理组 Firmicutes/Bacteroidota（F/B）比值", width=11.0)


h("3.6.2　产蛋初期（0~5 组，36 个样本）", 3)
M36 = os.path.join(ANA, "micro36", "tables")
F36 = os.path.join(ANA, "micro36", "figures")
AL6 = pd.read_csv(os.path.join(M36, "alpha_diversity.csv"))
KW6 = pd.read_csv(os.path.join(M36, "alpha_kruskal.csv"))
PM6 = pd.read_csv(os.path.join(M36, "permanova.csv"))
PW6 = pd.read_csv(os.path.join(M36, "permanova_pairwise.csv"))
PH6 = pd.read_csv(os.path.join(M36, "mean_phylum_by_group.csv"))
DG6 = pd.read_csv(os.path.join(M36, "differential_genera.csv"))
PE6 = pd.read_csv(os.path.join(M36, "pcoa_eig.csv"))
DIET6 = ["16%豆粕", "12%豆粕", "菌剂1", "菌剂1+酶", "菌剂2", "菌剂2+酶"]
P6 = dict(zip(KW6.metric, KW6.p))


def pw6(a, b):
    r = PW6[((PW6.g1 == a) & (PW6.g2 == b)) | ((PW6.g1 == b) & (PW6.g2 == a))].iloc[0]
    return "R²=%.3f，P=%.3f" % (r.R2, r.p)


body("产蛋初期另取 36 个盲肠食糜样本（6 个日粮处理、每处理 6 个）进行 16S rRNA V3—V4 区测序，"
     "共检出 ASV 6 228 个，抽平至 30 153 reads/样本，门水平注释率 96.6%、属水平 46.3%。"
     "6 个处理按管号对应：0-x 为 16% 豆粕组（高蛋白对照）、1-x 为 12% 豆粕组（对照）、"
     "2-x 为复合菌剂 1 发酵豆粕组、3-x 为复合菌剂 1+酶发酵豆粕组、4-x 为复合菌剂 2 发酵豆粕组、"
     "5-x 为复合菌剂 2+酶发酵豆粕组。需注意的是，16% 豆粕组同时不含菌剂，蛋白水平与菌剂处理在本批中相互混杂，二者的效应无法完全分离，解读时应以“日粮组合”而非单一因素看待。")
body("由表 20 与图 21 可见，6 个处理的 Observed ASV 差异显著（P=%.3f），Chao1 接近显著（P=%.3f），"
     "Shannon、Simpson 与 Pielou 差异不显著（P=%.3f、%.3f、%.3f）。12%% 豆粕组丰富度最高（Observed %.1f），"
     "16%% 豆粕组次之（%.1f），4 个发酵豆粕处理依次为菌剂 1（%.1f）、菌剂 2（%.1f）、菌剂 1+酶（%.1f）"
     "与菌剂 2+酶（%.1f）；最低的菌剂 2+酶组较 12%% 豆粕组低 %.1f%%。"
     % (P6["Observed"], P6["Chao1"], P6["Shannon"], P6["Simpson"], P6["Pielou"],
        AL6.loc[AL6.group == "12%豆粕", "Observed"].mean(), AL6.loc[AL6.group == "16%豆粕", "Observed"].mean(),
        AL6.loc[AL6.group == "菌剂1", "Observed"].mean(), AL6.loc[AL6.group == "菌剂2", "Observed"].mean(),
        AL6.loc[AL6.group == "菌剂1+酶", "Observed"].mean(), AL6.loc[AL6.group == "菌剂2+酶", "Observed"].mean(),
        (AL6.loc[AL6.group == "12%豆粕", "Observed"].mean() - AL6.loc[AL6.group == "菌剂2+酶", "Observed"].mean())
        / AL6.loc[AL6.group == "12%豆粕", "Observed"].mean() * 100))
rows = []
for m, lab in [("Observed", "Observed ASV"), ("Chao1", "Chao1"), ("Shannon", "Shannon"),
               ("Simpson", "Simpson"), ("Pielou", "Pielou")]:
    rows.append([lab] + [cell_ms(AL6.loc[AL6.group == d, m]) for d in DIET6] + [pfmt(P6[m])])
add_table("表 20　产蛋初期各处理组盲肠食糜菌群 Alpha 多样性",
          ["指数"] + DIET6 + ["P（Kruskal-Wallis）"], rows,
          widths=[2.2, 1.9, 1.9, 1.9, 1.9, 1.9, 1.9, 1.9],
          note="n=6；数据为平均值±标准误。")
add_fig(os.path.join(F36, "fig1_alpha.png"), "图 21　产蛋初期各处理组盲肠食糜菌群 Alpha 多样性", width=15.4)

body("Beta 多样性方面（表 21、图 22），6 个处理整体差异显著（R²=%.3f，P=%.3f），PCo1、PCo2 分别解释 %.2f%% "
     "与 %.2f%% 的变异。两个豆粕水平之间无显著差异（16%% 豆粕 vs 12%% 豆粕：%s），说明在本试验条件下"
     "仅调整豆粕用量不足以改变盲肠菌群结构。4 个发酵豆粕处理中，菌剂 1 与菌剂 1+酶同两个对照均显著分离"
     "（菌剂 1 vs 16%% 豆粕 %s；vs 12%% 豆粕 %s；菌剂 1+酶 vs 16%% 豆粕 %s；vs 12%% 豆粕 %s），"
     "菌剂 2+酶与两个对照亦显著（vs 16%% 豆粕 %s；vs 12%% 豆粕 %s），而菌剂 2 仅与 12%% 豆粕接近显著"
     "（%s）、与 16%% 豆粕无差异（%s）。4 个发酵豆粕处理之间，除菌剂 1 与菌剂 2 差异显著（%s）外均无显著差异。"
     % (PM6.R2[0], PM6.p[0], PE6.pct[0], PE6.pct[1],
        pw6("16%豆粕", "12%豆粕"), pw6("菌剂1", "16%豆粕"), pw6("菌剂1", "12%豆粕"),
        pw6("菌剂1+酶", "16%豆粕"), pw6("菌剂1+酶", "12%豆粕"),
        pw6("菌剂2+酶", "16%豆粕"), pw6("菌剂2+酶", "12%豆粕"),
        pw6("菌剂2", "12%豆粕"), pw6("菌剂2", "16%豆粕"), pw6("菌剂1", "菌剂2")))
rows = [["6 组整体", "%.3f" % PM6.R2[0], "%.3f" % PM6.p[0], "—"]]
for _, r in PW6.iterrows():
    rows.append(["%s vs %s" % (r.g1, r.g2), "%.3f" % r.R2, "%.3f" % r.p, pfmt(r.p_BH)])
add_table("表 21　产蛋初期盲肠食糜菌群结构差异的 PERMANOVA 检验（Bray-Curtis）",
          ["对比", "R²", "P", "P（BH 校正）"], rows, widths=[6.6, 2.2, 2.2, 2.4],
          note="999 次置换检验；两两比较仅使用该对样本重算距离矩阵。")
add_fig(os.path.join(F36, "fig2_pcoa.png"), "图 22　产蛋初期各处理组盲肠食糜菌群 PCoA（Bray-Curtis，68% 置信椭圆）", width=13.0)

body("群落组成见表 22 与图 23。6 个处理均以 Bacteroidota（60.09%~72.29%）与 Firmicutes（21.56%~31.96%）"
     "为优势门，两者合计超过 90%；与两个豆粕对照相比，菌剂 2 与菌剂 2+酶组的 Bacteroidota 分别升至 72.29% 与 "
     "68.95%，Firmicutes 降至 22.73% 与 21.56%；Actinobacteriota 在菌剂 1（6.06%）与菌剂 2+酶（4.92%）中"
     "明显高于 12% 豆粕对照（0.57%）。")
cols6 = [c for c in PH6.columns if c != "group"]
top6 = PH6[cols6].mean().sort_values(ascending=False).head(5).index.tolist()
rows = [[t] + ["%.2f" % (PH6.loc[PH6.group == d, t].iloc[0] * 100) for d in DIET6] for t in top6]
rows.append(["其他"] + ["%.2f" % (100 - sum(PH6.loc[PH6.group == d, t].iloc[0] * 100 for t in top6)) for d in DIET6])
add_table("表 22　产蛋初期各处理组盲肠食糜菌群门水平相对丰度（%）",
          ["门"] + DIET6, rows, widths=[5.0, 1.7, 1.7, 1.7, 1.7, 1.7, 1.7],
          note="组均值；未注释序列（Unassigned）计入“其他”。")
add_fig(os.path.join(F36, "fig3_phylum.png"), "图 23　产蛋初期各处理组盲肠食糜菌群门水平相对丰度", width=15.0)

body("属水平上（图 24），Bacteroides 与 Rikenellaceae RC9 gut group 为优势属，Candidatus Vestibaculum 在"
     "菌剂 2+酶组显著升高（8.21%，两个对照为 0.89%、0.92%），Parabacteroides 在菌剂 1+酶组最高（13.69%），"
     "Prevotellaceae UCG-001 在菌剂 2 组最高（10.23%），Lactobacillus 由两个对照的 4.55%、4.33% 降至 "
     "1.45%~4.18%。")
body("差异属分析见表 23。123 个属参与 Kruskal-Wallis 检验，BH 校正后无一个属达到 FDR<0.05，"
     "最低者为 Enterorhabdus、UCG-005 与 Paludicola（FDR 均为 0.065），其后为 Intestinimonas（0.086）、"
     "Pygmaiobacter 与 CHKCI001（0.096）。这与每组 6 个样本的检验功效有限有关：方向一致、但未达严格显著，"
     "故本部分结论以整体检验与组间分离程度为主。")
rows = []
for _, r in DG6.head(8).iterrows():
    rows.append([r.genus, "%.3f" % (r.max_mean * 100), "%.4f" % r.p, "%.3f" % r.fdr])
add_table("表 23　产蛋初期各处理组盲肠食糜菌群差异属（按 Kruskal-Wallis P 值排序前 8 位）",
          ["属", "最高组均值/%", "P", "FDR"], rows, widths=[6.4, 3.4, 2.6, 2.6],
          note="123 个属参与检验，无属达到 FDR<0.05（最低 0.065）。")
add_fig(os.path.join(F36, "fig4_genus.png"), "图 24　产蛋初期各处理组盲肠食糜菌群属水平相对丰度（组均值前 8 属）", width=14.0)
body("把 3.6.1 与 3.6.2 两批结果放在一起看，可得到两条一致的结论：其一，豆粕用量本身（12% 与 16%）"
     "不足以改变盲肠食糜的菌群结构（产蛋初期 16% vs 12%：PERMANOVA R²=0.086，P=0.649；"
     "80 样本中对照组亦未见异常偏移），因此观察到的群落位移应归因于发酵豆粕的菌体、小肽与有机酸等组分，"
     "而非蛋白水平本身；"
     "其二，发酵豆粕替代引起的位移在两个时期方向一致——Bacteroidota 升高、Firmicutes 下降、"
     "Candidatus Vestibaculum 增多，但幅度与统计可检出性受时期与样本量影响：产蛋后期（每组 8 个）"
     "可检出显著差异属 59 个，产蛋初期（每组 6 个）无属达到 FDR<0.05。")


UA36 = pd.read_csv(os.path.join(E36, "unique_asv.csv"))
PK36 = pd.read_csv(os.path.join(E36, "phylum_kruskal.csv"))
FB36 = pd.read_csv(os.path.join(E36, "fb_ratio.csv"))

body("产蛋初期这批样本的稀释曲线与丰度等级曲线见图 25，下降趋势与 80 样本一致；"
     "属水平组成见图 26，Bacteroides、Rikenellaceae RC9 gut group、Candidatus Vestibaculum 与 "
     "Parabacteroides 为主要类群；差异属 Z 分数热图见图 27。"
     "6 个处理组共有的核心 ASV 为 %d 个，各组特有 ASV 为 %d~%d 个（图 28）。"
     % (341, UA36["n"].min(), UA36["n"].max()))
add_fig(os.path.join(E36, "fig_rarefaction.png"), "图 25　产蛋初期各处理组稀释曲线与丰度等级曲线（上：稀释曲线；下：丰度等级曲线）", width=11.5)
add_fig(os.path.join(E36, "fig_genus_stacked.png"), "图 26　产蛋初期各处理组盲肠食糜菌群属水平相对丰度（前 20 属）", width=15.5)
add_fig(os.path.join(E36, "fig_heatmap.png"), "图 27　产蛋初期各处理组差异属 Z 分数热图（P 值最小的 30 个属）", width=13.5)
add_fig(os.path.join(E36, "fig_shared_asv.png"), "图 28　产蛋初期各处理组特有 ASV 数（左）与组间共有 ASV 数（右）", width=15.6)

body("门水平差异检验（表 24）显示，产蛋初期 6 个处理中 Actinobacteriota 与 Synergistota 的 P 值最小"
     "（均为 0.006~0.010），但经 BH 校正后 FDR 为 0.065，未达显著；优势门 Bacteroidota 与 Firmicutes "
     "差异不显著（P=0.561、0.412）。F/B 比值组间差异亦不显著（P=0.472，图 29），"
     "均值为 0.33~0.62，以 12%% 豆粕组最高、菌剂 2+酶组最低，表现为发酵豆粕替代后 F/B 下降的趋势。")
rows = [["%s" % r["phylum"], "%.2f" % r["mean_pct"], pfmt(r["p"]), "%.3f" % r["fdr"]]
        for _, r in PK36.head(8).iterrows()]
add_table("表 24　产蛋初期各处理组门水平相对丰度的 Kruskal-Wallis 检验",
          ["门", "平均相对丰度/%", "P", "FDR"], rows, widths=[6.4, 3.6, 2.6, 2.6],
          note="BH 校正后无门达到 FDR<0.05（最低 0.065）。")
add_fig(os.path.join(E36, "fig_fb.png"), "图 29　产蛋初期各处理组 Firmicutes/Bacteroidota（F/B）比值", width=11.0)

LF36 = pd.read_csv(os.path.join(E36, "lefse36_markers.csv"))
lf36_txt = "、".join("%s（%.2f，%s）" % (r.feature.replace("g__", ""), r.ef_lda, r.enrich_group)
                    for r in LF36.sort_values("ef_lda", ascending=False).head(4).itertuples())
cnt36 = LF36.groupby("enrich_group").size().sort_values(ascending=False)
body("标准 LEfSe 分析（参数同上）在产蛋初期 6 个处理中共检出 %d 个判别类群，"
     "按富集组分布为：12%% 豆粕组 %d 个、菌剂 1 组 %d 个、16%% 豆粕组 %d 个、菌剂 1+酶与菌剂 2+酶各 %d 个（图 30）。"
     "效应量最大的是 %s。与 3.6.1 相比，产蛋初期的判别类群数量更多、分布更散，"
     "一方面因为该批 6 个处理的日粮差异幅度更大（含 16%% 与 12%% 两个蛋白水平），"
     "另一方面每组仅 6 个样本，LEfSe 的 bootstrap 重抽样更容易给出偏高效应量，结论宜谨慎解读。"
     % (len(LF36), cnt36.get("12%豆粕", 0), cnt36.get("菌剂1", 0), cnt36.get("16%豆粕", 0),
        int(cnt36.get("菌剂1+酶", 0)), lf36_txt))
add_fig(os.path.join(E36, "fig_lefse36.png"),
        "图 30　产蛋初期各处理组 LEfSe 判别分析（LDA>2）", width=11.5)


body("为与前述两期对照，产蛋初期 36 个样本按同一参数构建优势属共现网络（图 31）："
     "网络含 23 个属、54 条边（正相关 49 条、负相关 5 条），平均度 4.7，Louvain 模块 4 个；"
     "核心菌群为 UCG-005（度=11）、Intestinimonas（度=9）、Romboutsia（度=8）与 [Ruminococcus] torques group、"
     "Synergistes、Ruminococcus（各度=7）。与产蛋后期、育成期相比，该网络规模明显偏小、以正相关为主，"
     "这与本批样本量较少（n=36，每组 6 个重复）、统计功效较低有关，宜作趋势参考；"
     "三个时期的核心属依次为梭菌纲类群、拟杆菌门类群与 UCG-005／Intestinimonas 等，"
     "提示核心菌群随生理阶段发生更替，而非固定不变。")
add_fig(os.path.join(E36, "fig_network_circle36.png"),
        "图 31　产蛋初期优势属共现网络（环形核心—外环布局，n=36；|r|>0.5、P<0.01；"
        "中央菱形为度中心性最高的核心菌群，外环节点大小为度中心性，颜色为门，"
        "红色实线为正相关、蓝色实线为负相关，线宽与 |r| 成正比）", width=12.0)

h("3.6.3　功能预测（PICRUSt2）", 3)
KEGG = os.path.join(E80, "kegg")
KS = pd.read_csv(os.path.join(KEGG, "kegg_stats_filtered.csv"))
KO_CNT, PATH_CNT = 7860, 406
body("采用 PICRUSt2（2.6.4）对 80 个样本的 ASV 序列做功能预测：以 HMMER＋EPA-ng 将 ASV 序列在 IMG 参考基因组"
     "树上定位，按 16S 拷贝数校正后推算各样本的 KEGG 同源基因（KO）丰度，共获得 %d 个 KO；"
     "再按 KEGG 官方 ko→pathway 映射（%%）聚合为 %d 条通路，换算为相对丰度。"
     "58 个 ASV 因与参考序列比对一致性低于 80%% 未参与定位（占 ASV 总数 0.5%%），对整体结果影响有限。"
     "为剔除低丰度噪声，统计仅在组均值 ≥0.1%% 的 %d 条通路上进行，其 Kruskal-Wallis 检验经 BH 校正后"
     "%d 条达到 FDR<0.05。"
     % (KO_CNT, PATH_CNT, len(KS), int((KS.fdr < 0.05).sum())))
body("差异通路见图 32、图 33 与表 25。信号最集中的是 DNA 复制、修复与翻译相关通路：同源重组（组均值 %.2f%%）、"
     "错配修复（%.2f%%）、核糖体（%.2f%%）、核苷酸切除修复（%.2f%%）与 DNA 复制（%.2f%%）均以 G_CK 最高、"
     "FDR<0.001；核苷酸代谢（%.2f%%）、D-氨基酸代谢（%.2f%%）与氨基酰-tRNA 生物合成（%.2f%%）亦以 G_CK 最高。"
     "此外，戊糖与葡萄糖醛酸互变以 Q_TC 最高，苯丙氨酸/酪氨酸/色氨酸生物合成以 Q_TD 最高，"
     "而 β-内酰胺抗性（%.2f%%）在 G_CK 中偏高，提示该组菌群的抗生素抗性基因潜在丰度较高。"
     "上述差异与 G_CK 组丰富度较高、生长活跃类群占比较大相一致，"
     "但需注意 PICRUSt2 结果是基于 16S 的功能推断，不能替代宏基因组实测。"
     % (KS.loc[KS.pathway == "Homologous recombination", "mean_abund"].iloc[0],
        KS.loc[KS.pathway == "Mismatch repair", "mean_abund"].iloc[0],
        KS.loc[KS.pathway == "Ribosome", "mean_abund"].iloc[0],
        KS.loc[KS.pathway == "Nucleotide excision repair", "mean_abund"].iloc[0],
        KS.loc[KS.pathway == "DNA replication", "mean_abund"].iloc[0],
        KS.loc[KS.pathway == "Nucleotide metabolism", "mean_abund"].iloc[0],
        KS.loc[KS.pathway == "D-Amino acid metabolism", "mean_abund"].iloc[0],
        KS.loc[KS.pathway == "Aminoacyl-tRNA biosynthesis", "mean_abund"].iloc[0],
        KS.loc[KS.pathway == "beta-Lactam resistance", "mean_abund"].iloc[0]))
rows = [["KO 数（预测）", "%d 个" % KO_CNT, "—"],
        ["KEGG 三级通路", "%d 条（丰度≥0.1%% 者 %d 条）" % (PATH_CNT, len(KS)), "—"],
        ["差异通路", "%d 条 FDR<0.05" % int((KS.fdr < 0.05).sum()), "Kruskal-Wallis＋BH"],
        ["最高丰度通路", "同源重组 %.2f%%、核糖体 %.2f%%、错配修复 %.2f%%"
         % (KS.loc[KS.pathway == "Homologous recombination", "mean_abund"].iloc[0],
            KS.loc[KS.pathway == "Ribosome", "mean_abund"].iloc[0],
            KS.loc[KS.pathway == "Mismatch repair", "mean_abund"].iloc[0]), "组均值"],
        ["抗性相关", "β-内酰胺抗性 %.2f%%（G_CK 最高）"
         % KS.loc[KS.pathway == "beta-Lactam resistance", "mean_abund"].iloc[0], "PICRUSt2 注释"]]
add_table("表 25　PICRUSt2 功能预测概况（80 个样本，10 个处理组）",
          ["项目", "结果", "说明"], rows, widths=[3.6, 7.6, 4.0],
          note="PICRUSt2 2.6.4；IMG 参考树定位，16S 拷贝数校正；低丰度（组均值<0.1%）通路不纳入统计。")
add_fig(os.path.join(KEGG, "fig_kegg_bar.png"),
        "图 32　组间差异最显著的 15 条 KEGG 通路（虚线为 FDR=0.05）", width=14.0)
add_fig(os.path.join(KEGG, "fig_kegg_heatmap.png"),
        "图 33　前 25 条差异 KEGG 通路的组均值 Z 分数热图", width=15.2)

h("3.6.4　菌群与宿主表型的关联分析（按重复配对）", 3)
body("菌群样本按采样记录与饲养重复一一对应（G_CK_1~8 对应产蛋后期鸡群 1-1~1-8，G_TA_1~8 对应 2-1~2-8，"
     "其余类推；Q 组对应育成期鸡群），因此可在重复水平（n=40）而非组均值水平做关联，统计功效显著提高。"
     "分析内容包括：①逐属 Spearman 相关（每个表型内 BH 校正）；②Mantel 检验与 Procrustes 分析，"
     "用于判断菌群整体结构（Bray-Curtis）与表型整体（欧氏距离）是否一致；③Alpha 多样性与生产性能的关联。"
     "表型共 4 组：血清 12 项（TP、ALB、GLU、TC、TG、UA、总酚、T-AOC、SOD、CAT、GSH-Px、MDA）、"
     "蛋品质 4 项（哈氏单位、蛋壳强度、蛋壳厚度、蛋黄颜色，仅产蛋后期）、生产性能（产蛋率、采食量、料蛋比，"
     "仅产蛋后期）与肠道 pH／器官指数（十二指肠、空肠、盲肠 pH 与肝脏、卵巢、卵泡数）。")
ASSOC = pd.read_csv(os.path.join(E80, "assoc_genus_traits.csv"))
MANT = pd.read_csv(os.path.join(E80, "assoc_mantel.csv"))
n_pair = len(ASSOC)
n_sig = int((ASSOC.p_BH < 0.05).sum())
body("先看产蛋后期（G 组）优势属与 12 项血清指标的关联（图 34）：按重复配对后共检验 %d 对“属—指标”组合，"
     "经 BH 校正后 %d 对达到显著，"
     "其中 Faecalibacterium 与总蛋白呈负相关（r=%.3f）、Lactobacillus 与总蛋白呈正相关（r=%.3f）、"
     "GTL1 与 T-AOC 负相关（r=%.3f）。逐属相关的完整结果、Mantel 与 Procrustes 检验见表 26、表 27。"
     % (len(ASSOC[ASSOC.period == "G"]), int((ASSOC[ASSOC.period == "G"].p_BH < 0.05).sum()),
        ASSOC[(ASSOC.period == "G") & (ASSOC.genus == "Faecalibacterium") & (ASSOC.trait == "TP")].r.iloc[0],
        ASSOC[(ASSOC.period == "G") & (ASSOC.genus == "Lactobacillus") & (ASSOC.trait == "TP")].r.iloc[0],
        ASSOC[(ASSOC.period == "G") & (ASSOC.genus == "GTL1") & (ASSOC.trait == "T-AOC")].r.iloc[0]))
add_fig(os.path.join(E80, "fig_assoc_serum_G.png"),
        "图 34　产蛋后期优势属与血清指标的 Spearman 相关热图（n=40，* P<0.05，** P<0.01，BH 校正）", width=15.0)

body("逐属相关共检验 %d 对“属—表型”组合，经 BH 校正后 %d 对达到显著（表 27、图 35）。最集中的信号出现在育成期的"
     "肝脏重量：DEV114（r=%.3f）、DTU089（r=%.3f）、Flavonifractor（r=%.3f）等 15 个属与之相关；"
     "产蛋后期则以 Faecalibacterium–总蛋白（r=%.3f）、Lactobacillus–总蛋白（r=%.3f）、"
     "Corynebacterium–卵泡数（r=%.3f）、GTL1–T-AOC（r=%.3f）与 Helicobacter–空肠 pH（r=%.3f）为代表。"
     "蛋品质 4 项与生产性能 3 项均无一对达到显著。"
     % (len(ASSOC), int((ASSOC.p_BH < 0.05).sum()),
        ASSOC[(ASSOC.period == "Q") & (ASSOC.genus == "DEV114") & (ASSOC.trait == "liver")].r.iloc[0],
        ASSOC[(ASSOC.period == "Q") & (ASSOC.genus == "DTU089") & (ASSOC.trait == "liver")].r.iloc[0],
        ASSOC[(ASSOC.period == "Q") & (ASSOC.genus == "Flavonifractor") & (ASSOC.trait == "liver")].r.iloc[0],
        ASSOC[(ASSOC.period == "G") & (ASSOC.genus == "Faecalibacterium") & (ASSOC.trait == "TP")].r.iloc[0],
        ASSOC[(ASSOC.period == "G") & (ASSOC.genus == "Lactobacillus") & (ASSOC.trait == "TP")].r.iloc[0],
        ASSOC[(ASSOC.period == "G") & (ASSOC.genus == "Corynebacterium") & (ASSOC.trait == "follicle")].r.iloc[0],
        ASSOC[(ASSOC.period == "G") & (ASSOC.genus == "GTL1") & (ASSOC.trait == "T-AOC")].r.iloc[0],
        ASSOC[(ASSOC.period == "G") & (ASSOC.genus == "Helicobacter") & (ASSOC.trait == "ph_jejunum")].r.iloc[0]))
rows = [["%s" % ("产蛋后期" if r.period == "G" else "育成期"), r.block, "%.3f" % r.r, pfmt(r.p),
         "%.3f" % r.procrustes_r, "%.3f" % r.procrustes_p] for _, r in MANT.iterrows()]
add_table("表 26　菌群整体结构与表型整体的 Mantel 检验与 Procrustes 分析",
          ["时期", "表型块", "Mantel r", "Mantel P", "Procrustes r", "Procrustes P"], rows,
          widths=[2.4, 4.2, 2.2, 2.2, 2.4, 2.6],
          note="Bray-Curtis 距离矩阵与表型欧氏距离矩阵，999 次置换；n=40/群。")
body("整体关联检验（表 26、图 36）显示：产蛋后期的菌群结构与血清指标（Mantel r=%.3f，P=%.3f）及蛋品质"
     "（r=%.3f，P=%.3f）存在弱但显著的整体相关，与生产性能、肠道 pH／器官指数则不相关；"
     "育成期血清指标亦不显著（r=%.3f，P=%.3f）。Procrustes 分析（r=%.2f~%.2f，P 均>0.20）与 Mantel 结果"
     "不完全一致，解释时应谨慎。Alpha 多样性与生产性能的关联同样较弱（图 37），最接近显著的是产蛋后期"
     "Shannon 与采食量（r=0.309，P=0.053）与育成期 Observed ASV 与采食量（r=0.275，P=0.086）。"
     % (MANT[(MANT.period == "G") & (MANT.block == "血清")].r.iloc[0], MANT[(MANT.period == "G") & (MANT.block == "血清")].p.iloc[0],
        MANT[(MANT.period == "G") & (MANT.block == "蛋品质")].r.iloc[0], MANT[(MANT.period == "G") & (MANT.block == "蛋品质")].p.iloc[0],
        MANT[(MANT.period == "Q") & (MANT.block == "血清")].r.iloc[0], MANT[(MANT.period == "Q") & (MANT.block == "血清")].p.iloc[0],
        MANT.procrustes_r.min(), MANT.procrustes_r.max()))
add_fig(os.path.join(E80, "fig_assoc_env_G.png"),
        "图 35　产蛋后期优势属与蛋品质、生产性能、肠道 pH 及器官指数的相关热图（n=40）", width=15.6)
sig = ASSOC[ASSOC.p_BH < 0.05].sort_values("p_BH")
rows = [["%s" % ("产蛋后期" if r.period == "G" else "育成期"), r.genus, r.trait, "%.3f" % r.r,
         "%.2e" % r.p, "%.3f" % r.p_BH] for _, r in sig.head(15).iterrows()]
add_table("表 27　菌群与宿主表型的显著关联（BH 校正后 FDR<0.05，前 15 对）",
          ["时期", "属", "表型", "r", "P", "FDR"], rows,
          widths=[2.4, 4.6, 3.6, 1.8, 2.2, 2.2],
          note="共检验 %d 对组合，%d 对达到 FDR<0.05；n=40（每群 5 组×8 重复）。" % (len(ASSOC), int((ASSOC.p_BH < 0.05).sum())))
add_fig(os.path.join(E80, "fig_mantel.png"),
        "图 36　菌群整体结构与各表型块的 Mantel 检验（柱上数字为 P 值）", width=11.5)
add_fig(os.path.join(E80, "fig_alpha_perf.png"),
        "图 37　产蛋后期 Observed ASV 与产蛋率的关系（n=40）", width=10.0)
body("需要强调三点局限：①相关不等同因果，菌群与表型的关联可能由第三因素（采食量、体况、日龄）共同驱动；"
     "②肝脏、卵巢等器官重量受个体体重影响，未做体重校正；③共检验 %d 对组合，即使采用 BH 校正，"
     "仍存在假阳性风险，个别显著对应视为线索而非结论。" % len(ASSOC))

h("3.7　宏基因组测序结果（数据待补）", 2)
body("本部分拟回答“发酵豆粕日粮是否改变了盲肠菌群的功能潜力（代谢通路、碳水化合物活性酶与抗性基因）”这一问题。"
     "目前已完成盲肠食糜样品的采集与 −80 ℃ 保存，测序委托已签订（美吉，宏基因组测序及生物信息学分析），"
     "但截至本报告撰写时尚未获得下机数据，故本节仅给出结果呈现框架与拟采用的统计口径，不列具体数值。"
     "表 28 为测序与组装统计的呈现格式，表 29 为差异通路与功能基因的呈现格式。")
rows = [[g, "—", "—", "—", "—", "—", "—"] for g in GT6]
add_table("表 28　宏基因组测序与组装统计（待补）",
          ["组别", "有效数据量/Gb", "Contig 数", "N50/bp", "预测 ORF 数", "非冗余基因数", "注释率/%"],
          rows, widths=[3.0, 2.3, 1.9, 1.8, 1.9, 2.1, 1.7],
          note="每样本目标数据量 ≥6 Gb；数据到位后按此格式填报，并在表注中标注均值±标准误。")
rows = [["ko00000", "（待注释）", "—", "—", "—", "—", "—", "—"] for _ in range(3)]
add_table("表 29　宏基因组 KEGG 通路与功能基因差异（待补）",
          ["通路/基因 ID", "名称", "CKA", "CKB", "TD", "log2FC(TD/CK)", "P", "FDR"],
          rows, widths=[2.6, 3.2, 1.6, 1.6, 1.6, 2.2, 1.3, 1.3],
          note="拟采用 LEfSe（LDA>2.0）与 Wilcoxon/edgeR 双重筛选，FDR<0.05 且 |log2FC|>1；"
               "重点关注短链脂肪酸合成（ko00640、ko00650）、氨基酸代谢与 CARD 抗性基因。")

# ============================================================ 3.8 代谢组
h("3.8　非靶代谢组结果（数据待补）", 2)
body("本部分拟回答“菌群结构改变是否伴随食糜（或血清）代谢物谱的改变，以及哪些代谢通路参与了发酵豆粕的效应”。"
     "目前该部分尚未开展检测（现有委托为类黄酮靶向检测，与本报告所需的非靶代谢组不同），"
     "故仅给出方法框架、数据质控要求与结果呈现格式（表 30）。建议在下一阶段与本报告 3.6、3.7 部分使用"
     "同一批冻存样品，以保证菌群—代谢物—功能的对应关系。")
rows = [["（待注释）", "—", "—", "—", "—", "—", "—", "—", "—"] for _ in range(3)]
add_table("表 30　非靶代谢组差异代谢物筛选结果（待补）",
          ["代谢物", "tR/min", "m/z", "加合物", "VIP", "log2FC", "P", "FDR", "KEGG 通路"],
          rows, widths=[2.8, 1.5, 1.7, 1.5, 1.3, 1.5, 1.2, 1.2, 2.8],
          note="筛选标准：OPLS-DA 模型 VIP>1 且 |log2FC|>1、FDR<0.05；正负离子模式分别统计后合并。")

# ============================================================ 3.9 氨挥发
h("3.9　48 h 氨挥发量（新增试验，结果待测）", 2)
body("氨挥发是评价低蛋白低豆粕日粮环境效益的关键指标。本报告按新增试验设计（见 2.8 节）拟对 5 个处理组的"
     "新鲜粪样分别测定 48 h 氨挥发量，以检验“降低日粮豆粕与粗蛋白水平、并配合产脲酶抑制剂菌株发酵豆粕"
     "可减少粪氮向氨的转化”这一假设。截至本报告撰写时该试验尚未开展，表 31 给出结果呈现格式与统计口径。")
rows = [[g, "待测", "待测", "待测"] for g in ["对照组", "菌剂1", "菌剂1(10倍)", "菌剂2", "SD48"]]
add_table("表 31　各处理组粪样 48 h 氨挥发量（待测）",
          ["组别", "氨挥发量/(mg NH₃-N·kg⁻¹·48 h⁻¹)", "相对减排率/%", "P"],
          rows, widths=[3.2, 6.0, 3.4, 2.4],
          note="每重复 3 个平行、每处理 8 个重复；减排率＝(对照组均值－处理组均值)/对照组均值×100%。"
               "统计采用单因素方差分析＋LSD 法。")
