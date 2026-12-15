import { homedir, tmpdir } from 'node:os';
import { join, dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { mkdirSync } from 'node:fs';
import { FigureStore } from './store.js';
import { applyTools } from './tools.js';

export const name = 'multiomics-figures';
export const inject = ['tools', 'systemPrompt'];

const HERE = dirname(fileURLToPath(import.meta.url));

/** 数据目录不可写时退到系统临时目录，避免整个插件加载失败。 */
function ensureDir(path) {
  try {
    mkdirSync(path, { recursive: true });
    return path;
  } catch {
    const fallback = join(tmpdir(), 'multiomics-figures');
    mkdirSync(fallback, { recursive: true });
    return fallback;
  }
}

export function apply(ctx, config = {}) {
  const preferred = config.dataDirectory
    ? resolve(config.dataDirectory)
    : join(process.env.DSH_HOME ?? join(homedir(), '.dsh'), 'multiomics-figures');
  const root = ensureDir(preferred);

  const store = new FigureStore(root);
  applyTools(ctx, store, {
    assetsDir: join(HERE, '..', 'assets'),
    config: {
      rscriptPath: config.rscriptPath,
      tempDirectory: config.tempDirectory,
      dpi: Number(config.dpi) || 600,
      baseSize: Number(config.baseSize) || 7.5,
    },
    root,
  });

  ctx.systemPrompt.section({
    name: 'multiomics:workflow',
    order: 160,
    text: [
      '多组学/组学成图一律用 omics_plot（本机 R 渲染），不要自己手写 R/Python 绘图代码。',
      '出图前先 omics_list 看本会话已有哪些图，同数据同图型不要重复生成。',
      '数据格式：CSV，第一列特征名，其余每列一个样本；火山图需 log2FC 与 p_value；箱线图需 value 与 group；组成图是样本×分类。分组表两列 sample,group，组学注释表两列 feature,omics。',
      '图内文字用英文：本机 R 只识别 sans/serif/mono 三个字体族。',
      '出图后用 read_image 打开 PNG 检查标签是否重叠、图例是否压点、坐标是否被裁，再把 png/pdf 路径、尺寸和统计口径告诉用户。',
      '失败先调 omics_check_env 定位（Rscript 或缺失包），不要静默换方法或反复重试。',
      '图中数值必须来自用户数据，不得编造统计量或显著性。',
      '该插件纯本地计算，不产生 API 费用。',
    ].join('\n'),
  });
}
