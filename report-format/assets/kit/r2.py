
# ============================================================ 摘要
h("摘　要", 1)
ABS = (
    "为评价以 4 种不同菌剂发酵豆粕构建的低蛋白低豆粕日粮在蛋鸡生产中的应用效果及其对肠道菌群的影响，"
    "于 2026 年 5—9 月按《产蛋初期+高峰期饲料配方饲喂蛋鸡试验实施方案》开展了两阶段饲喂试验，"
    "并同步开展盲肠食糜 16S rRNA 测序。试验一于产蛋后期与育成期各设 5 个处理（对照组 12% 豆粕 + 4 种发酵豆粕"
    "日粮组），每处理 8 个重复、每重复 9 只，正试期 43 d；试验二在产蛋初期将鸡群重编为 6 个处理"
    "（增设 16% 豆粕高蛋白对照），考察产蛋性能与蛋重构成。结果表明：①产蛋后期各处理产蛋率、平均蛋重、"
    "日产蛋量、料蛋比与死淘率组间差异均不显著（P>0.05），对照组产蛋率数值最高（63.53%）；"
    "②蛋品质总体稳定，仅个别时间点出现蛋黄颜色、哈氏单位、蛋壳强度的显著差异，且未在不同时间点重复；"
    "③发酵豆粕组血清 GSH-Px 活性显著升高（127.48→142.54~157.15 nmol/min/mL，P<0.001），"
    "菌剂 1（10 倍）与 SD48 组 CAT 活性升高，菌剂 1（10 倍）与菌剂 2 组 MDA 降低（P=0.035）；"
    "但血清总蛋白显著下降（48.70→31.44~38.40 g/L，P<0.001），需复测确认；"
    "④育成期 4 个发酵豆粕组日采食量均显著低于对照组（P<0.001），但各组投料量本身相差 42%，"
    "该差异主要反映投喂强度而非适口性；⑤产蛋初期正式期产蛋率组间差异不显著（63.84%~76.46%，P=0.141），"
    "而平均蛋重与 ≥50 g 蛋占比差异极显著（P<0.001），以菌剂 2+酶组最优（50.30 g、62.98%）；"
    "⑥盲肠食糜菌群（80 个样本、10 个处理）方面，时期（产蛋后期 vs 育成期）是菌群结构变异的首要来源（PERMANOVA R²=0.111，P=0.001），"
    "处理效应叠加其上：产蛋后期 5 个处理差异显著（R²=0.160，P=0.001），育成期不显著（R²=0.112，P=0.195）；"
    "10 组整体 R²=0.229（P=0.001），PCo1、PCo2 分别解释 14.28% 与 7.34%。Observed ASV 与 Chao1 的组间差异"
    "极显著（P<0.001），Shannon、Pielou 亦显著（P=0.002、0.012），Simpson 不显著；门水平以 Bacteroidota"
    "（45.0%~67.5%）与 Firmicutes（22%~40%）为主，151 个属中 59 个达到 FDR<0.05"
    "（Oribacterium、Butyricimonas、Turicibacter 等）；产蛋初期 36 个样本的结果与之一致：发酵豆粕替代"
    "（复合菌剂 1、复合菌剂 1+酶、复合菌剂 2+酶）与两个豆粕对照显著分离（R²=0.126~0.154，P≤0.007），"
    "而 16% 与 12% 豆粕之间无差异（R²=0.086，P=0.649），123 个属经 BH 校正后无一达到 FDR<0.05"
    "（最低 0.065）；⑦LEfSe（LDA>2.0）在产蛋后期、育成期与产蛋初期分别识别出 13、3 与 29 个判别类群，"
    "产蛋后期以 Lactobacillus、Romboutsia 富集于对照组、UCG-005 富集于菌剂2组为代表；"
    "⑧PICRUSt2 功能预测获得 7 860 个 KO、406 条 KEGG 通路，其中丰度 ≥0.1% 的 131 条通路有 49 条组间差异"
    "显著（FDR<0.05），DNA 复制、修复与核糖体通路在对照组最高；⑨按重复配对（n=40）的关联分析共检验 "
    "6 289 对“属—表型”组合，25 对达 FDR<0.05，产蛋后期菌群整体结构与血清指标、蛋品质存在弱显著相关"
    "（Mantel r=0.273、0.176）。"
    "本报告同时给出了宏基因组、非靶代谢组与 48 h 氨挥发量的测定方案与结果框架，这三部分数据尚未产出。"
)
body(ABS, before=6)
p = doc.add_paragraph()
p.paragraph_format.space_before = Pt(6)
p.paragraph_format.line_spacing = Pt(LINE_PT)
r = p.add_run("关键词：")
set_font(r, cn=HEI, size=BODY_PT, bold=True)
r = p.add_run("蛋鸡；发酵豆粕；低蛋白低豆粕日粮；生产性能；蛋品质；肠道菌群；16S rRNA")
set_font(r, size=BODY_PT)

from docx.enum.text import WD_BREAK  # noqa: E402

# ---- 英文摘要另起一页（与中文摘要之间分页）----
_pb = doc.add_paragraph()
_pb.paragraph_format.space_before = Pt(0)
_pb.paragraph_format.space_after = Pt(0)
_pb.paragraph_format.line_spacing = Pt(1)
_pb.add_run().add_break(WD_BREAK.PAGE)

# ---- 英文标题、摘要与关键词 ----
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.space_before = Pt(10)
p.paragraph_format.line_spacing = Pt(LINE_PT)
r = p.add_run("Effects of low-protein, low-soybean-meal diets containing four fermented soybean meal "
              "products on performance, egg quality, serum antioxidant status and cecal microbiota of laying hens")
set_font(r, cn=TNR, size=12)
r.bold = True

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.space_before = Pt(6)
p.paragraph_format.line_spacing = Pt(LINE_PT)
r = p.add_run("Abstract: ")
set_font(r, cn=TNR, size=BODY_PT)
r.bold = True
r = p.add_run(
    "Two feeding trials were conducted to evaluate low-protein, low-soybean-meal diets formulated with four "
    "fermented soybean meal (FSBM) products. In trial 1, late-laying hens and growing pullets each received five "
    "treatments (a 12% soybean meal control and four FSBM diets) with eight replicates of nine birds for 43 d; "
    "trial 2 re-grouped the flock into six treatments at the early laying stage. Performance, egg quality, serum "
    "indices and cecal microbiota (16S rRNA V3-V4, DADA2) were measured. Laying rate, egg weight, daily egg mass, "
    "feed conversion ratio and mortality did not differ among treatments in late laying, whereas serum GSH-Px "
    "activity increased from 127.48 to 142.54-157.15 nmol/min/mL (P<0.001) and malondialdehyde decreased in two "
    "FSBM groups (P=0.035); serum total protein decreased (P<0.001) and requires confirmation. In growing pullets, "
    "feed intake was lower in all FSBM groups but was confounded by a 42% difference in feed offered. In early "
    "laying, egg weight and the proportion of eggs >=50 g differed significantly, with strain 2 plus enzyme "
    "performing best. Cecal microbiota differed mainly between physiological stages (PERMANOVA R2=0.111, "
    "P=0.001), and treatment effects were detected only in late laying (R2=0.160, P=0.001); 59 genera, 13 LEfSe "
    "markers and 49 KEGG pathways differed significantly at that stage, and pen-level association analysis "
    "(n=40) revealed weak but significant Mantel correlations between community structure and serum indices "
    "(r=0.273) and egg quality (r=0.176). Metagenomic, untargeted metabolomic and ammonia volatilization assays "
    "are proposed as the next step.")
set_font(r, cn=TNR, size=BODY_PT)

p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
p.paragraph_format.space_before = Pt(4)
p.paragraph_format.line_spacing = Pt(LINE_PT)
r = p.add_run("Key words: ")
set_font(r, cn=TNR, size=BODY_PT)
r.bold = True
r = p.add_run("laying hens; fermented soybean meal; low-protein diet; performance; egg quality; "
              "cecal microbiota; 16S rRNA; PICRUSt2")
set_font(r, cn=TNR, size=BODY_PT)

# ---- 目录（域代码，Word 中右键更新域生成页码）----
doc.add_page_break()
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
r = p.add_run("目　　录")
set_font(r, cn=HEI, size=16)
r.bold = True
p = doc.add_paragraph()
p.paragraph_format.line_spacing = Pt(LINE_PT)
add_toc_field(p, 'TOC \\o "1-3" \\h \\z \\u', "（右键“更新域”生成带页码的目录）")
doc.add_page_break()

# ============================================================ 1 材料
h("1　材　料", 1)
PHOTO = os.path.join(ANA, "photos")

h("1.1　试验动物与试验设计", 2)
body("试验在养殖场同一栋鸡舍内完成。产蛋后期鸡群于 2026 年 5 月 12 日开始正式饲喂、6 月 24 日清槽，正试期 43 d，"
     "6 月 26 日采样屠宰；育成期鸡群于 5 月 14 日开始正式饲喂、6 月 26 日清槽，正试期 43 d 并同期采样。"
     "产蛋初期阶段于 7 月 13 日按拌料与分组方案重新编组，7 月 26 日起进入正式期，9 月 5 日结束。")
body("试验一采用单因子随机设计，产蛋后期与育成期各设 5 个处理、每处理 8 个重复、每重复 9 只鸡，共 360 只/群；"
     "试验二于产蛋初期设 6 个处理，其中 16% 豆粕高蛋白对照组 8 个重复、其余 5 个处理各 6 个重复。"
     "原始记录将该产蛋后期鸡群记为“高峰鸡”，方案文本中与之对应的为 68 周龄产蛋后期组；因原始记录未标注品种与日龄，"
     "本报告统称“产蛋后期鸡群”，具体品种与日龄以现场记录为准。试验设计见表 1。")
add_table("表 1　试验设计与分组",
          ["阶段与动物", "处理数", "重复数", "每重复只数", "正试期（2026 年）"],
          [["试验一　产蛋后期", "5", "8", "9", "43 d（5/12—6/24）"],
           ["试验一　育成期", "5", "8", "9", "43 d（5/14—6/26）"],
           ["试验二　产蛋初期", "6", "0 组 8；其余各 6", "9", "42 d（7/26—9/5）"]],
          widths=[5.0, 1.8, 2.8, 2.2, 3.6],
          note="产蛋初期阶段 0 组为 16% 豆粕高蛋白对照；每重复只数按原始记录取 9 只（方案文本为 8 只），"
               "本报告产蛋率统一按 9 只折算。")

body("试验鸡舍与笼位布置见图 1：同一栋鸡舍内按处理区分区排列，每笼挂有编号标签，"
     "与表 1 的分组方案一一对应。")
add_fig(os.path.join(PHOTO, "fig1_flock.jpg"),
        "图 1　试验鸡舍与笼位布置（同栋鸡舍、分区排列、每笼挂牌编号）", width=12.6)

h("1.2　试验日粮", 2)
body("对照组饲喂玉米—豆粕型基础日粮（豆粕 12%）。4 个试验组分别以 SD48 菌剂、复合菌剂 1、"
     "复合菌剂 1（10 倍）与复合菌剂 2 发酵的豆粕成品替代基础日粮中的豆粕，配方及营养水平见方案附表 2~表 5。"
     "产蛋初期阶段增设高蛋白对照组（0 组，豆粕 16%）。日粮粗蛋白与必需氨基酸参照《蛋鸡低蛋白质日粮配制指南》"
     "（T/ESL 22003—2023）控制，豆粕用量上限参照《蛋鸡低蛋白低豆粕多元化日粮生产技术规范》"
     "（T/CFIAS 8004—2023）控制，基础日粮参照《鸡的饲养标准》（NY/T 33—2004）并结合企业标准配制，"
     "通过添加赖氨酸、蛋氨酸、苏氨酸、色氨酸与异亮氨酸平衡必需氨基酸。4 种发酵豆粕产品的用量见表 2。")
add_table("表 2　4 种发酵豆粕产品的豆粕与发酵豆粕用量（%）",
          ["产品", "豆粕\n育成期", "豆粕\n高峰期1", "豆粕\n高峰期2",
           "发酵豆粕\n育成期", "发酵豆粕\n高峰期1", "发酵豆粕\n高峰期2"],
          [["SD48 菌剂发酵豆粕", "3.7", "4.1", "4.1", "7.1", "7.9", "7.9"],
           ["复合菌剂 1 发酵豆粕", "3.4", "3.8", "3.8", "7.4", "8.2", "8.2"],
           ["复合菌剂 1（10 倍）发酵豆粕", "3.3", "3.6", "3.6", "7.5", "8.4", "8.4"],
           ["复合菌剂 2 发酵豆粕", "4.8", "5.3", "5.3", "6.0", "6.7", "6.7"]],
          widths=[4.6, 1.6, 1.6, 1.6, 2.0, 2.0, 2.0],
          note="育成期指 9~17 周龄；高峰期 1 指 18~40 周龄、产蛋率 >85%；高峰期 2 指 41 周龄至淘汰、"
               "产蛋率 65%~80%；对照组基础日粮豆粕 12%，产蛋初期高蛋白对照 16%。")

h("1.3　饲养管理", 2)
body("鸡舍为 2 层阶梯式笼养，每笼 2~3 只。各处理组饲养条件一致，每日定时定量投喂，自由饮水，光照时长固定，"
     "按常规免疫程序接种，其余按常规饲养管理进行。每日以重复为单位记录产蛋数、软蛋数及死淘情况。")

body("各处理组料槽与笼位编号见图 2，按重复单独投料、单独记录产蛋与死淘。")
add_fig(os.path.join(PHOTO, "fig2_trough.jpg"),
        "图 2　各处理组料槽与笼位编号（按重复单独投料）", width=10.4)

h("1.4　样品采集与保存", 2)
body("正试期结束后，蛋鸡禁食 12 h，以重复为单位称重，每重复随机取 1 只与平均体重相近的鸡，"
     "左侧翅静脉采血 8 mL，室温静置 10 min 后 3500×g 离心 15 min，分离血清于 −20 ℃ 保存；"
     "颈椎脱臼法安乐死后打开腹腔，分离肝脏、肾脏、脾脏、心脏、卵巢（育成期另取法氏囊）称重，"
     "取十二指肠、空肠、回肠与盲肠内容物测定 pH；无菌采集盲肠食糜于无菌冻存管，液氮速冻后 −80 ℃ 保存，"
     "用于 16S rRNA 测序及后续宏基因组、代谢组分析。")

body("粪样由清粪带集中收集（图 3），混匀后按重复分装，用于 48 h 氨挥发测定（见 2.8 节）。")
add_fig(os.path.join(PHOTO, "fig3_manure.jpg"),
        "图 3　清粪带收集的新鲜粪样（用于 48 h 氨挥发测定）", width=10.4)

h("1.5　主要试剂与仪器", 2)
body("血清总蛋白、白蛋白、葡萄糖、胆固醇、甘油三酯、尿酸、总抗氧化能力（T-AOC）、超氧化物歧化酶（SOD）、"
     "过氧化氢酶（CAT）、谷胱甘肽过氧化物酶（GSH-Px）、丙二醛（MDA）及免疫球蛋白 IgA、IgG、IgM 测定试剂盒"
     "均购自南京建成生物工程研究所；总酚采用福林酚法测定。蛋品质测定使用游标卡尺、螺旋测微器、"
     "蛋壳强度测定仪与蛋品质分析仪；pH 采用便携式 pH 计测定；测序由上海美吉生物医药科技有限公司完成。")

# ============================================================ 2 方法
h("2　方　法", 1)
h("2.1　生产性能测定", 2)
body("以重复为单位逐日记录产蛋数，按存栏与天数计算产蛋率；以重复为单位测定 43 d 投料量与剩料量，"
     "计算平均日采食量；蛋重采用电子天平称量；日产蛋量＝产蛋率×平均蛋重；料蛋比＝平均日采食量/日产蛋量；"
     "并统计死淘率与软蛋率。产蛋率（%）＝产蛋总数/(存栏只数×天数)×100，存栏只数按死淘日期逐日扣减。")
h("2.2　蛋品质测定", 2)
body("正试期内每周每重复取 2 枚外形完好、大小基本一致的蛋，用游标卡尺测定蛋长、蛋宽，"
     "用螺旋测微器测定蛋壳厚度（取中间与两端 3 点均值），用蛋壳强度测定仪测定蛋壳强度，"
     "用蛋品质分析仪测定哈氏单位与蛋黄颜色，并分离称量蛋黄重与蛋壳重，计算蛋形指数（蛋长/蛋宽）。")
h("2.3　血清指标测定", 2)
body("按试剂盒说明书测定血清 TP、ALB、GLU、TC、TG、UA、T-AOC、SOD、CAT、GSH-Px、MDA 及 IgA、IgG、IgM；"
     "总酚采用福林酚法测定。")
h("2.4　器官与肠道 pH 测定", 2)
body("屠宰后分离肝脏、肾脏、脾脏、心脏、卵巢（育成期另取法氏囊），剔除附着脂肪与结缔组织后称重，"
     "记录大卵泡数；取十二指肠、空肠、回肠与盲肠内容物测定 pH。")
h("2.5　盲肠食糜微生物多样性测定（16S rRNA）", 2)
h("2.5.1　测序与群落结构分析", 3)
body("取 −80 ℃ 保存的盲肠食糜，按试剂盒说明提取微生物总 DNA，以 338F/806R 引物扩增 16S rRNA 基因 V3—V4 区，"
     "Illumina PE300 双端测序。下机数据经质控、拼接、去嵌合后，用 DADA2（1.40.0）去噪生成 ASV，"
     "以 SILVA 138.1 NR99 数据库注释分类。菌群样品按重复采样：每重复随机取 1 只鸡，产蛋后期与育成期各 40 只"
     "（共 80 个样本），产蛋初期 36 只；全部样本按 10 个处理分组（G_CK~G_TD、Q_CK~Q_TD，每处理 8 个；"
     "G、Q 分别代表产蛋后期与育成期），产蛋初期按 6 个日粮处理分组（每处理 6 个）。"
     "抽平至 29 865 reads/样本（产蛋初期批为 30 153）后计算 Observed ASV、Chao1、Shannon、Simpson 与 "
     "Pielou 指数；以 Bray-Curtis 距离进行 PCoA 排序，并按 10 组整体、时期、时期内处理分别做 PERMANOVA"
     "（999 次置换），图中以 68% 置信椭圆表示各组离散范围。")
body("同时绘制各处理组的稀释曲线（rarecurve，步长 1000 reads）与丰度等级曲线，用于判断测序深度是否充分；"
     "属水平组成按组均值前 20 属加“其他”绘制堆叠柱状图，并以 Kruskal-Wallis 检验 P 值最小的 30 个属绘制"
     "Z 分数热图；以各处理组 ASV 的出现与否计算共有与特有 ASV。")
body("共现网络按产蛋后期（n=40）、育成期（n=40）与产蛋初期（n=36）分别构建：以平均相对丰度前 60 的属、"
     "Spearman |r|>0.5 且 P<0.01 为阈值连边（igraph），剔除连接数<3 的属并仅保留最大连通分量；"
     "取度中心性最高的 6 个属为核心菌群，采用环形“核心—外环”布局（核心置于中央并以菱形标示，"
     "其余属等距排列于圆周、标签径向外置）；节点大小按度中心性、颜色按门，边宽与 |r| 成正比、"
     "颜色区分正负相关；另以 Louvain 算法识别共现模块，用于文字描述模块构成。")
h("2.5.2　差异与判别分析", 3)
body("属水平差异采用 Kruskal-Wallis 检验并以 Benjamini-Hochberg（BH）法校正；门水平差异同样以 "
     "Kruskal-Wallis＋BH 检验，并计算 Firmicutes/Bacteroidota（F/B）比值。进一步用 LEfSe 识别判别类群"
     "（microbiomeMarker 1.6.0 实现，参数：Kruskal-Wallis P<0.05、组间 Wilcoxon P<0.05、LDA 效应量>2.0，"
     "CPM 标准化，bootstrap 30 次）；因 10 个处理合并分析时时期效应过强、未检出标记，"
     "故分别在产蛋后期 5 个处理、育成期 5 个处理与产蛋初期 6 个处理内部比较。")
h("2.5.3　功能预测（PICRUSt2）", 3)
body("以 PICRUSt2（2.6.4）预测菌群功能潜力：用 HMMER 将 ASV 序列比对至 IMG 参考基因组的 bac_ref 模型，"
     "经 EPA-ng 放置到参考树，按 16S 拷贝数校正后推算 KEGG 同源基因（KO）丰度；比对一致性低于 80% 的序列"
     "不参与定位，NSTI 采用默认阈值。KO 按 KEGG 官方 ko→pathway 映射聚合为三级通路并换算相对丰度，"
     "以 Kruskal-Wallis＋BH 检验组间差异；仅纳入组均值 ≥0.1% 的通路，以剔除低丰度噪声。")
h("2.5.4　菌群与宿主表型的关联分析", 3)
body("菌群样本与饲养重复一一对应（G_CK_1~8 对应高峰鸡 1-1~1-8，其余类推），因此在重复水平（n=40）"
     "而非组均值水平做关联：属丰度与血清 12 项、蛋品质 4 项、生产性能 3 项及肠道 pH／器官指数逐对计算 "
     "Spearman 相关，每个表型内以 BH 校正；以 Mantel 检验（999 次置换）与 Procrustes 分析评价菌群整体结构"
     "（Bray-Curtis）与各表型块（欧氏距离）的一致性；Alpha 多样性与生产性能的关系亦用 Spearman 检验。")

h("2.6　宏基因组测序与分析（方案，数据待补）", 2)
body("取同一批盲肠食糜提取总 DNA，构建 PE150 文库，Illumina NovaSeq 平台测序，每样本目标数据量 ≥6 Gb。"
     "原始数据经 fastp 质控后，用 MEGAHIT 组装 contig，MetaGeneMark 预测开放阅读框，"
     "以 CD-HIT 构建非冗余基因集，并用 Bowtie2 回贴计算基因丰度；序列分别比对 eggNOG、KEGG、CAZy 与 CARD 数据库，"
     "获得功能注释与丰度谱。组间差异采用 LEfSe（LDA>2.0）与 edgeR/Wilcoxon 检验，"
     "重点比较 KEGG 代谢通路、碳水化合物活性酶（CAZy）与抗生素抗性基因（ARG）的差异。")
h("2.7　非靶代谢组测定与分析（方案，数据待补）", 2)
body("取盲肠食糜（或血清）100 mg，加入预冷甲醇—水（4∶1）溶液匀浆，超声提取后 12 000×g 离心，"
     "上清经 0.22 μm 滤膜过滤后上机。采用超高效液相色谱—四极杆飞行时间质谱（UHPLC-Q-TOF MS），"
     "正、负离子模式全扫描，质量范围 m/z 50~1 500。数据经 XCMS 峰提取、对齐与归一化后，"
     "以 HMDB、KEGG 与自建数据库注释；采用 PCA 与 OPLS-DA 判别组间差异，"
     "以 VIP>1 且 |log2FC|>1 筛选差异代谢物，并进行 KEGG 通路富集分析。")
h("2.8　48 h 氨挥发量测定（新增试验，待测）", 2)
body("于正试期结束前 3 d，每重复采集新鲜粪样（去除羽毛与饲料残渣）200 g，混合均匀后取 100 g 置于"
     "500 mL 密闭采样瓶中，瓶内放置盛有 20 mL 2% 硼酸吸收液的培养皿，25 ℃ 恒温静置 48 h。"
     "同时设置不加粪样的空白瓶。48 h 后以 0.01 mol/L 硫酸标准溶液滴定吸收液，"
     "按每重复 3 个平行测定，结果以 mg NH3-N/(kg 粪·48 h) 表示，并计算各处理组相对对照组的氨减排率。")
h("2.9　数据处理与统计分析", 2)
body("数据以“平均值±标准误”表示，以重复为统计单元。生产性能、蛋品质与血清指标以单因素方差分析检验处理效应，"
     "方差齐性条件下用 LSD 法进行多重比较，以 P<0.05 为差异显著并以不同小写字母标注；"
     "器官重量与血清指标先用 Grubbs 检验（α=0.05）剔除组内极端值。菌群多样性与组成采用 Kruskal-Wallis 检验"
     "并以 BH 法校正多重比较，群落结构用 PERMANOVA（Bray-Curtis，999 次置换）与 PCoA 评价，"
     "判别类群用 LEfSe（LDA>2.0），菌群功能用 PICRUSt2 预测，菌群与表型的关联用 Spearman、Mantel 与 "
     "Procrustes 分析。上述方差分析与多重比较由 Python 3.12 脚本独立实现（F 与 t 分布概率由不完全贝塔函数"
     "直接计算，结果与 SPSS 单因素方差分析及 LSD 多重比较一致）；群落分析在 R 4.6.2 中完成"
     "（vegan 2.7.8、phyloseq 1.57.0、microbiomeMarker 1.6.0、igraph 2.3.4、ggplot2 4.0.4），"
     "LEfSe 与 PICRUSt2 运行于 WSL2（Ubuntu 24.04）。")
