import { pathToFileURL } from 'node:url';

const mod = await import(pathToFileURL('C:/Users/PC/Documents/deepseek-harness/default-workspace/multiomics-bundle/lib/index.js').href);

const registered = [];
const ctx = {
  tools: { register: (definition) => { registered.push(definition); return () => {}; } },
  systemPrompt: { section: () => {} },
};

mod.apply(ctx, {
  rscriptPath: 'C:/Users/PC/Documents/deepseek-harness/default-workspace/multomics-plot/tools/R/bin/Rscript.exe',
  dataDirectory: 'C:/Users/PC/Documents/deepseek-harness/default-workspace/multiomics-bundle/test-data',
});

console.log('registered:', registered.map((t) => t.name).join(', '));
const exec = { agent: { id: 'smoke-session' } };

const env = await registered.find((t) => t.name === 'omics_check_env').execute({}, exec);
console.log('check_env:', JSON.stringify(env));

const plot = registered.find((t) => t.name === 'omics_plot');
const out = await plot.execute({
  kind: 'heatmap',
  data: 'C:/Users/PC/Documents/deepseek-harness/default-workspace/multiomics-bundle/demo/transcriptome.csv',
  groups: 'C:/Users/PC/Documents/deepseek-harness/default-workspace/multiomics-bundle/demo/groups.csv',
  title: 'Smoke test heatmap',
  out_dir: 'C:/Users/PC/Documents/deepseek-harness/default-workspace/multiomics-bundle/test-data/out',
}, exec);
console.log('plot:', JSON.stringify(out.created[0], null, 2));

const list = await registered.find((t) => t.name === 'omics_list').execute({}, exec);
console.log('list count:', list.figures.length);

// 渲染结果长什么样（Agent 实际看到的内容）
const rendered = plot.output.render({ kind: 'heatmap' }, out);
console.log('--- render ---');
console.log(rendered[0].text);
