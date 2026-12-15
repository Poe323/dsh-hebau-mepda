import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { tmpdir } from 'node:os';
import { randomBytes } from 'node:crypto';
import { findRscript, runR, assertFile } from './r.js';
import { checkSession } from './store.js';

/** R 子进程必须能写自己的临时目录；$DSH_HOME 在沙箱外，R 会报 cannot create R_TempDir。 */
async function makeTemp(base) {
  const dir = join(base, '.omics-tmp');
  await mkdir(dir, { recursive: true });
  return dir;
}

async function pickTemp(preferred) {
  for (const base of preferred) {
    try { return await makeTemp(base); } catch { /* 换下一个 */ }
  }
  return tmpdir();
}

const KINDS = ['heatmap', 'volcano', 'pca', 'cor', 'box', 'composition', 'group_bar',
  'violin', 'letter_bar', 'upset', 'enrich', 'sankey', 'roc',
  'plsda', 'nmds', 'tsne', 'umap', 'trend', 'ecdf', 'radar', 'bubble', 'ternary', 'broken_axis',
  'venn', 'forest', 'circos', 'rarefaction', 'rank_curve', 'vpa', 'ma', 'km', 'mantel',
  'raincloud', 'paired', 'scatter_reg', 'lollipop', 'area', 'dotplot', 'gsea',
  'enrich_circle', 'cnet', 'treemap', 'tree', 'genome_circle',
  'pcoa', 'alpha_div', 'diff_taxa', 'cor_cross', 'cor_network', 'procrustes', 'pathway',
  'sparcc', 'rda', 'cca', 'lefse'];
const LABELS = {
  heatmap: '热图', volcano: '火山图', pca: 'PCA', cor: '相关性热图',
  box: '箱线图', composition: '组成堆叠图', group_bar: '组均值条形图',
  violin: '小提琴图', letter_bar: '字母标记柱形图', upset: 'UpSet 交集图',
  enrich: '富集分析图', sankey: '桑基图', roc: 'ROC 曲线',
  plsda: 'PLS-DA', nmds: 'NMDS', tsne: 't-SNE', umap: 'UMAP',
  trend: '趋势分析', ecdf: '累积分布曲线', radar: '雷达图',
  bubble: '气泡图', ternary: '三元图', broken_axis: '断轴柱状图',
  venn: '韦恩图', forest: '森林图', circos: '和弦图', rarefaction: '稀释曲线',
  rank_curve: 'Rank-abundance', vpa: 'VPA 方差分解', ma: 'MA 图', km: '生存曲线',
  mantel: 'Mantel 检验', raincloud: '雨云图', paired: '配对连线图',
  scatter_reg: '散点回归', lollipop: '棒棒糖图', area: '堆积面积图',
  dotplot: '点图', gsea: 'GSEA 汇总图', enrich_circle: '富集圈图',
  cnet: '富集网络图', treemap: '矩形树图', tree: '系统发育树', genome_circle: '基因组圈图',
  pcoa: 'PCoA/PERMANOVA',
  alpha_div: 'Alpha 多样性', diff_taxa: '差异物种', cor_cross: '物种-代谢物相关',
  cor_network: '关联网络', procrustes: 'Procrustes/Mantel', pathway: '通路差异图',
  sparcc: 'SparCC 网络', rda: 'RDA', cca: 'CCA', lefse: 'LEfSe LDA',
};

/** 输出对象：JSON Schema（register 要求的是 JSON Schema，不再是作者 DSL）。 */
const FIGURE = {
  type: 'object',
  additionalProperties: false,
  properties: {
    id: { type: 'string' },
    kind: { type: 'string' },
    title: { type: 'string' },
    png: { type: 'string' },
    pdf: { type: 'string' },
    width: { type: 'number' },
    height: { type: 'number' },
    createdAt: { type: 'string' },
  },
  required: ['id', 'kind', 'title', 'png', 'pdf', 'width', 'height', 'createdAt'],
};

const OUTPUT = {
  type: 'object',
  additionalProperties: false,
  properties: {
    session_id: { type: 'string' },
    created: { type: 'array', items: FIGURE },
    figures: { type: 'array', items: FIGURE },
    warnings: { type: 'array', items: { type: 'string' } },
  },
  required: ['session_id', 'created', 'figures'],
};

function sessionOf(exec) {
  const id = exec.agent?.id;
  if (typeof id !== 'string') throw new Error('多组学绘图需要在对话中使用。');
  return checkSession(id);
}

function render(value, generated) {
  const line = (f) =>
    `- ${f.title} · ${LABELS[f.kind] ?? f.kind} · ${f.width}×${f.height} mm\n` +
    `  png: [${f.png}](<${f.png}>)\n  pdf: [${f.pdf}](<${f.pdf}>)`;
  const head = generated
    ? [`已生成 ${value.created.length} 张图：`, ...value.created.map(line)]
    : [value.figures.length
      ? `本会话已生成 ${value.figures.length} 张图：`
      : '本会话还没有生成过图。', ...value.figures.map(line)];
  const tail = generated && value.figures.length > value.created.length
    ? [`本会话累计 ${value.figures.length} 张，可用 omics_list 查看。`] : [];
  const warnings = (value.warnings ?? []).map((w) => `注意：${w}`);
  return [{ type: 'text', text: [...head, ...tail, ...warnings].join('\n') }];
}

function parseResult(text) {
  const out = {};
  for (const line of text.split(/\r?\n/)) {
    const i = line.indexOf('=');
    if (i <= 0) continue;
    out[line.slice(0, i).trim()] = line.slice(i + 1).trim();
  }
  return out;
}

function checkArgs(args) {
  if (!args || typeof args !== 'object') throw new Error('参数必须是对象。');
  if (!KINDS.includes(args.kind)) {
    throw new Error(`kind 必须是 ${KINDS.join(' / ')} 之一，收到：${args.kind}`);
  }
  if (typeof args.data !== 'string' || !args.data) throw new Error('data 必须是数据 CSV 的绝对路径。');
  if (args.width !== undefined && (!Number.isFinite(args.width) || args.width <= 0)) {
    throw new Error('width 必须是正数（毫米）。');
  }
  if (args.height !== undefined && (!Number.isFinite(args.height) || args.height <= 0)) {
    throw new Error('height 必须是正数（毫米）。');
  }
}

export function applyTools(ctx, store, options) {
  const { assetsDir, config } = options;
  const cli = join(assetsDir, 'cli.R');

  ctx.tools.register({
    name: 'omics_check_env',
    description: '检查本机 R 与绘图包是否可用（免费）。出图失败时先调用它，确认 Rscript 路径和缺失的包，而不是猜。',
    parameters: { type: 'object', additionalProperties: false, properties: {} },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        properties: {
          ok: { type: 'boolean' },
          rscript: { type: 'string' },
          version: { type: 'string' },
          missing: { type: 'array', items: { type: 'string' } },
          error: { type: 'string' },
        },
        required: ['ok'],
      },
      render: (_a, v) => [{
        type: 'text',
        text: v.ok
          ? `R 环境正常：${v.rscript}\n${v.version ?? ''}`.trim()
          : `R 不可用${v.rscript ? `（${v.rscript}）` : ''}。缺失：${(v.missing ?? []).join(', ') || 'Rscript 本身'}${v.error ? `\n错误：${v.error}` : ''}\n需要先装 R：运行技能 assets/setup_windows.ps1，或手动安装后重试。`,
      }],
    },
    isConcurrencySafe: () => true,
    async execute(_args, exec) {
      const found = findRscript(config.rscriptPath, process.cwd());
      if (!found) return { ok: false, missing: [] };
      const pkgs = ['ComplexHeatmap', 'ggplot2', 'ggpubr', 'patchwork', 'circlize', 'ggrepel'];
      const expr = `pkgs <- c(${pkgs.map((p) => `'${p}'`).join(',')}); ` +
        `ok <- vapply(pkgs, function(p) requireNamespace(p, quietly=TRUE), logical(1)); ` +
        `cat(paste(pkgs[!ok], collapse=','))`;
      // Prefer the session workspace (the original plugin found that R needs a
      // temp dir inside the writable project/workspace). DSH_HOME may be outside
      // the host sandbox on some setups.
      const tmp = await pickTemp([
        exec?.agent?.session?.header?.cwd,
        config.tempDirectory,
        exec?.cwd,
        process.cwd(),
      ]);
      const r = await runR(found.command, '-e', [expr], {
        timeoutMs: 60000,
        env: { ...process.env, TMP: tmp, TEMP: tmp, TMPDIR: tmp },
      });
      const missing = (r.stdout ?? '').trim().split(',').filter(Boolean);
      const error = r.code === 0 ? undefined : (r.stderr || r.stdout || '').trim().slice(-300);
      const result = { ok: r.code === 0 && missing.length === 0, rscript: found.command, version: found.version, missing };
      if (error) result.error = error;
      return result;
    },
  });

  ctx.tools.register({
    name: 'omics_list',
    description: '列出本会话已经生成的多组学图（免费）。修改或复用图片前先看这里，不要重复出图。',
    parameters: { type: 'object', additionalProperties: false, properties: {} },
    output: { schema: OUTPUT, render: (_a, v) => render(v, false) },
    isConcurrencySafe: () => true,
    async execute(_args, exec) {
      const sessionId = sessionOf(exec);
      const doc = await store.list(sessionId);
      return { session_id: sessionId, created: [], figures: doc.figures };
    },
  });

  ctx.tools.register({
    name: 'omics_plot',
    description: '用本机 R 生成一张投稿级组学图：多组学热图、火山图、PCA、相关性热图、箱线图、组成堆叠图；微生物组常用的 PCoA（含 PERMANOVA）、Alpha 多样性、差异物种条形、物种-代谢物相关热图、SparCC 共现网络；以及微生物-代谢物关联网络、Procrustes/Mantel 一致性检验、RDA/CCA 环境因子排序、LEfSe 风格 LDA 条形图、宏基因组 KEGG 通路差异图。输出 600 dpi PNG 与矢量 PDF，记录到本会话。数据是 CSV。失败时不要反复重试，先用 omics_check_env 定位原因。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        kind: { type: 'string', enum: KINDS, description: '图型：heatmap / volcano / pca / cor / box / composition / group_bar / violin / letter_bar / upset / enrich / sankey / roc / plsda / nmds / tsne / umap / trend / ecdf / radar / bubble / ternary / broken_axis / pcoa / alpha_div / diff_taxa / cor_cross / cor_network / procrustes / pathway / sparcc / rda / cca / lefse。' },
        data: { type: 'string', description: '主数据 CSV 的绝对路径。热图/PCA/相关/PCoA/Alpha/差异/group_bar/violin/letter_bar/upset/plsda/nmds/tsne/umap/trend/ecdf/radar 为特征×样本（第一列特征名）；composition 为样本×分类；volcano 需 log2FC 与 p_value；box 需 value 与 group；enrich 需 term + pvalue/padj；sankey 为 2–3 列分类（可加数值流量）；roc 需 label + 数值打分列；bubble 需 x/y（可选 size/label）；ternary 为 3 列数值；broken_axis 为两列（标签、数值）。' },
        env: { type: 'string', description: '环境因子表 CSV（第一列样本名，其余为数值或分组变量）。rda / cca 必填。' },
        data2: { type: 'string', description: '第二组学 CSV（特征×样本），cor_cross / cor_network / procrustes 需要；与 data 的样本名自动对齐。' },
        groups: { type: 'string', description: '样本分组 CSV（两列：sample,group）。pca、pcoa、alpha_div、diff_taxa、procrustes、pathway 必填，heatmap 用作列注释。' },
        row_group: { type: 'string', description: '可选。特征所属组学 CSV（两列：feature,omics），heatmap 左侧注释与分块用。' },
        title: { type: 'string', description: '图标题，建议英文。' },
        out_dir: { type: 'string', description: '输出目录绝对路径；省略时写到插件数据目录的当前会话文件夹。' },
        r_cut: { type: 'number', description: '仅 cor_network：相关系数阈值，默认 0.6。' },
        p_cut: { type: 'number', description: '仅 cor_network：FDR 阈值，默认 0.05。' },
        top_n: { type: 'number', description: '仅有 top-N 的图（cor_cross / cor_network / diff_taxa / pathway / violin / letter_bar / upset / enrich / sankey）：保留的特征数，默认 20/20/15/12/10/15/20/20/15。' },
        test: { type: 'string', enum: ['wilcox.test', 't.test'], description: 'letter_bar 的多重比较方法，默认 wilcox.test；样本量小（n=3）时 Wilcoxon 很难达到显著，可改用 t.test。' },
        k: { type: 'number', description: '仅 trend：表达模式聚类的簇数，默认 4。' },
        gff: { type: 'string', description: '仅 genome_circle：GFF3 注释文件绝对路径（提供 CDS 轨道）。' },
        window: { type: 'number', description: '仅 genome_circle：GC 含量/GC skew 的窗口大小（bp），默认 10000。' },
        width: { type: 'number', description: '宽度（毫米）。默认：热图 150、火山/PCA 85、相关 95、箱线 55、组成 130、PCoA 95、Alpha 多样性 120、差异物种 90、物种-代谢物 140。' },
        height: { type: 'number', description: '高度（毫米）。默认：热图 165、火山/PCA 85、相关 90、箱线 70、组成 80、PCoA 90、Alpha 多样性 80、差异物种 110、物种-代谢物 120。' },
      },
      required: ['kind', 'data'],
    },
    output: { schema: OUTPUT, render: (_a, v) => render(v, true) },
    timeoutMs: 300000,
    isConcurrencySafe: () => false,
    presentCall: (a) => ({ card: 'generic', title: `多组学绘图 · ${LABELS[a?.kind] ?? a?.kind ?? ''}`, kind: 'other' }),
    async execute(args, exec) {
      checkArgs(args);
      const sessionId = sessionOf(exec);
      const found = findRscript(config.rscriptPath, process.cwd());
      if (!found) throw new Error('找不到 Rscript。请先在本机安装 R，或设置 rscriptPath 配置。');
      assertFile(cli, '绘图脚本 cli.R');
      assertFile(args.data, '数据文件');
      if (args.groups) assertFile(args.groups, '分组文件');
      if (args.row_group) assertFile(args.row_group, '组学注释文件');

      const stamp = new Date().toISOString().replace(/[-:T]/g, '').slice(0, 14);
      // 默认写到数据文件旁边的 workspace 目录：R 子进程只被允许写工作区
      const outDir = args.out_dir || join(dirname(args.data), 'omics-figures');
      await mkdir(outDir, { recursive: true });
      const base = join(outDir, `${args.kind}-${stamp}-${randomBytes(2).toString('hex')}`);

      const workDir = join(outDir, '.work');
      await mkdir(workDir, { recursive: true });
      const tmp = join(outDir, '.rtmp');
      await mkdir(tmp, { recursive: true });
      const specPath = join(workDir, `${stamp}-${args.kind}.spec`);
      const resultPath = join(workDir, `${stamp}-${args.kind}.result`);

      const spec = {
        kind: args.kind, data: args.data, data2: args.data2, env: args.env,
        out: base, result: resultPath,
        groups: args.groups, row_group: args.row_group, title: args.title,
        width: args.width, height: args.height,
        r_cut: args.r_cut, p_cut: args.p_cut, top_n: args.top_n,
        test: args.test, k: args.k, gff: args.gff, window: args.window,
        dpi: config.dpi, base_size: config.baseSize,
      };
      const lines = Object.entries(spec)
        .filter(([, v]) => v !== undefined && v !== null && v !== '')
        .map(([k, v]) => `${k}=${String(v).replace(/[\r\n]/g, ' ')}`);
      await writeFile(specPath, lines.join('\n') + '\n', 'utf8');

      const r = await runR(found.command, cli, [specPath], {
        cwd: outDir,
        env: { ...process.env, TMP: tmp, TEMP: tmp, TMPDIR: tmp },
        timeoutMs: 240000,
        signal: exec.signal,
      });

      let result;
      try {
        result = parseResult(await readFile(resultPath, 'utf8'));
      } catch {
        result = {};
      }
      if (result.status !== 'ok') {
        const detail = result.message || (r.stderr || r.stdout || '').trim().slice(-600) || `R 退出码 ${r.code}`;
        throw new Error(`出图失败：${detail}`);
      }

      const figure = {
        id: randomBytes(5).toString('hex'),
        kind: args.kind,
        title: args.title || result.kind || args.kind,
        png: result.png,
        pdf: result.pdf,
        width: Number(result.width) || args.width || 0,
        height: Number(result.height) || args.height || 0,
        createdAt: new Date().toISOString(),
      };
      const doc = await store.add(sessionId, [figure]);
      const warnings = [];
      if (result.rows && result.cols) warnings.push(`数据 ${result.rows} 行 × ${result.cols} 列。`);
      return { session_id: sessionId, created: [figure], figures: doc.figures, warnings };
    },
  });
}
