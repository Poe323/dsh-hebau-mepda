/**
 * dsh-lit-layers — 文献分层结构化整理策略
 *
 * 把「文献库 → 结构化知识」分成三层，每层可验收、可回溯：
 *   L1 机器字段   numbers / method / anchor（页码锚点）
 *   L2 判断字段   strength / limits / utility（模型判断，依据包取证）
 *   L3 精读产物   DIGEST 笔记 + 门禁验收（策略由用户交互选择）
 *
 * 所有重活交给本插件的 Python 内核 scripts/lit.py，本地执行，不消耗 API 积分。
 * 门禁策略不写死：首次使用由 gate_presets 给出候选、用户选定后 gate_set 落盘，
 * commit_l3 一律按该策略验收并留审计。
 *
 * @module dsh-lit-layers
 */
import { execFile } from 'node:child_process'
import { existsSync } from 'node:fs'
import { join } from 'node:path'

/** Cordis plugin name used by loader diagnostics. */
export const name = 'lit-layers'

/** Services required before `apply` runs. */
export const inject = ['tools']

function settingsOf(config) {
  const c = config ?? {}
  return {
    litDir: c.litDir || '',
    pythonPath: c.pythonPath || 'python',
    configPath: c.configPath || '',
  }
}

function runPython(py, args, cwd, timeoutMs = 300_000) {
  return new Promise((resolve) => {
    execFile(
      py,
      args,
      {
        cwd,
        timeout: timeoutMs,
        maxBuffer: 32 * 1024 * 1024,
        windowsHide: true,
        env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1' },
      },
      (error, stdout, stderr) => {
        resolve({
          ok: !error,
          stdout: String(stdout || ''),
          stderr: String(stderr || '') + (error ? `\n${error.message}` : ''),
        })
      },
    )
  })
}

const OUT = { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] }

function corePath(s, script = 'lit.py') {
  if (!s.litDir) return ''
  return join(s.litDir, 'scripts', script)
}

async function call(s, args, timeoutMs) {
  const script = corePath(s)
  if (!script || !existsSync(script)) {
    return { ok: false, stdout: '', stderr: `找不到内核：${script || 'litDir 未配置'}` }
  }
  // --config 是 argparse 的全局参数，必须放在子命令之前
  const full = [script]
  if (s.configPath) full.push('--config', s.configPath)
  full.push(...args)
  return runPython(s.pythonPath, full, s.litDir, timeoutMs)
}

function tail(r, n = 20) {
  const t = (r.stdout || '').trim()
  return t ? t.split('\n').slice(-n).join('\n') : (r.stderr || '').trim().slice(0, 800)
}

/* ------------------------------------------------------------------ tools */

function litInitTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_init',
    description:
      '建立/检查文献分层库（docs / l1 / l2 / l3 / excluded / duplicates / claims / ledger），' +
      '并写默认配置。首次使用或换项目时先跑它；随后用 lit_gate_presets + 用户选择确定门禁策略。' +
      '本地执行，零积分。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        root: { type: 'string', description: '文献根目录（PDF 树）；省略则用已配置的值' },
      },
    },
    output: OUT,
    timeoutMs: 300_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const args = ['init']
      if (a.root) args.push('--root', a.root)
      return tail(await call(s, args))
    },
  }
}

function litIndexTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_index',
    description:
      '扫描文献根（PDF 树）增量入库：rel / 标题 / 年份 / 页数 / 正文字数。幂等，重复跑只补新增。本地执行。',
    parameters: { type: 'object', additionalProperties: false, properties: {} },
    output: OUT,
    timeoutMs: 1_800_000,
    isConcurrencySafe: () => false,
    async execute() {
      return tail(await call(s, ['index'], 1_700_000))
    },
  }
}

function litL1Tool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_l1',
    description:
      '抽取 L1 机器字段：定量结果、方法条件、以及**原文页码锚点**（文件#p页码）。' +
      '抽不到的写 skipped 原因，不编造。只处理尚无 L1 行的文献，可跑 limit 控制批次。本地执行。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        limit: { type: 'integer', description: '本批最多处理多少篇（省略=全部）' },
      },
    },
    output: OUT,
    timeoutMs: 3_300_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const args = ['l1']
      if (Number(a.limit) > 0) args.push('--limit', String(Number(a.limit)))
      return tail(await call(s, args, 3_200_000))
    },
  }
}

function litDossierTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_dossier',
    description:
      '生成 L2 依据包：取 n 篇尚无判断的文献，把标题/主题/锚点/机器提取数值与方法写成一个 md 文件，' +
      '供模型据此写 strength/limits/utility 三栏。返回文件路径与 id 列表。本地执行。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        n: { type: 'integer', description: '本包多少篇（默认 8）' },
      },
    },
    output: OUT,
    timeoutMs: 600_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const args = ['dossier']
      if (Number(a.n) > 0) args.push('--n', String(Number(a.n)))
      return tail(await call(s, args, 550_000))
    },
  }
}

function litCommitL2Tool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_commit_l2',
    description:
      '回写 L2 判断字段。传一个 JSON 文件路径，内容为 [{id,strength,limits,utility}, …]。' +
      '校验 id 存在、三栏非空；不存在的 id 与空条会被跳过并计数。幂等。本地执行。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        json: { type: 'string', description: 'JSON 文件绝对路径' },
      },
      required: ['json'],
    },
    output: OUT,
    timeoutMs: 600_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      if (!a.json) return '需要 json 参数（判断结果文件路径）'
      return tail(await call(s, ['commit-l2', String(a.json)], 550_000))
    },
  }
}

function litGatePresetsTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_gate_presets',
    description:
      '列出可用的门禁候选（none / structural / script / checklist）、当前已选策略、' +
      '以及自动发现的本机检查脚本。**首次使用请把它返回的候选交给用户选择**，' +
      '选定后用 lit_gate_set 保存——门禁标准属项目决策，插件不替用户决定。本地执行。',
    parameters: { type: 'object', additionalProperties: false, properties: {} },
    output: OUT,
    timeoutMs: 120_000,
    isConcurrencySafe: () => true,
    async execute() {
      return tail(await call(s, ['gate-presets'], 110_000), 40)
    },
  }
}

function litGateSetTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_gate_set',
    description:
      '保存用户选定的门禁策略（版本+1，并写审计）。参数：preset、可选 script、onFail（block/warn/record）、' +
      'allowWarn（允许的警告数）。保存后所有 lit_commit_l3 都按该策略验收。本地执行。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        preset: { type: 'string', enum: ['none', 'structural', 'script', 'checklist'] },
        script: { type: 'string', description: 'preset=script 时的检查脚本路径' },
        onFail: { type: 'string', enum: ['block', 'warn', 'record'] },
        allowWarn: { type: 'integer', description: '允许的警告数（默认 0）' },
      },
    },
    output: OUT,
    timeoutMs: 120_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const args = ['gate-set']
      if (a.preset) args.push('--preset', String(a.preset))
      if (a.script) args.push('--script', String(a.script))
      if (a.onFail) args.push('--on-fail', String(a.onFail))
      if (Number.isFinite(Number(a.allowWarn))) args.push('--allow-warn', String(Number(a.allowWarn)))
      return tail(await call(s, args, 110_000))
    },
  }
}

function litCommitL3Tool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_commit_l3',
    description:
      '按已选定门禁策略验收精读产物并入库：检查 reports/formatted/DIGEST_<id>.docx，' +
      '调用策略指定的门禁脚本，通过则写 l3 表 + 台账 + 在 docs 标【已精读】；' +
      '不通过的按 onFail（block 拒收 / warn 入库标红 / record 只记录）。幂等。本地执行。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        ids: {
          type: 'array',
          items: { type: 'integer' },
          description: '要验收的文献 id 列表',
        },
      },
      required: ['ids'],
    },
    output: OUT,
    timeoutMs: 900_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const ids = Array.isArray(a.ids) ? a.ids.filter((x) => Number.isFinite(Number(x))) : []
      if (!ids.length) return '需要 ids（整数数组）'
      return tail(await call(s, ['commit-l3', ...ids.map(String)], 850_000))
    },
  }
}

function litStatusTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_status',
    description:
      '三层进度快照：文献数/排除/冗余、L1 与 L2 覆盖率、L3 精读数、当前门禁策略。' +
      '跑任何加工前先看它，避免重复劳动。本地执行，零积分。',
    parameters: { type: 'object', additionalProperties: false, properties: {} },
    output: OUT,
    timeoutMs: 120_000,
    isConcurrencySafe: () => true,
    async execute() {
      return tail(await call(s, ['status'], 110_000))
    },
  }
}

function litCostTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_cost',
    description:
      '预估 token 与费用（人民币）。三种用法：① --plan "l3:8,l2:0" 估一轮计划；' +
      '② 不传参数看累计记账（每次 commit_l2/lit_commit_l3 会自动记账）；' +
      '③ --actual 30 --l3 60 --l2 448 用实际花费校准系数（写入配置，之后预估按此缩放）。' +
      '估算有量级误差：PDF 页数、返工次数、主会话上下文都会显著影响实际值。本地执行。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        plan: { type: 'string', description: '计划工作量，如 "l3:8,l2:0"' },
        rounds: { type: 'integer', description: '计划跑几轮（默认 1）' },
        actual: { type: 'number', description: '实际花费（元），用于校准' },
        l3: { type: 'integer', description: '校准窗口内 L3 篇数' },
        l2: { type: 'integer', description: '校准窗口内 L2 篇数' },
      },
    },
    output: OUT,
    timeoutMs: 120_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const args = ['cost']
      if (a.plan) args.push('--plan', String(a.plan))
      if (Number(a.rounds) > 0) args.push('--rounds', String(Number(a.rounds)))
      if (Number.isFinite(Number(a.actual))) {
        args.push('--actual', String(Number(a.actual)))
        if (Number.isFinite(Number(a.l3))) args.push('--l3', String(Number(a.l3)))
        if (Number.isFinite(Number(a.l2))) args.push('--l2', String(Number(a.l2)))
      }
      return tail(await call(s, args, 110_000), 30)
    },
  }
}

function litL1VocabTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_l1_vocab',
    description:
      'L1 抽取词表的查看/设定/试抽/恢复默认。**首次使用或换领域时必须与用户确认词表**：' +
      '先 op=show 给当前词表，再 op=try 给随机抽样预览，然后把 resources/guides/L1词表设计指南.md ' +
      '里的四个问题一次问清，用 op=set 保存，最后 op=try 复验。词表不适配时抽出的会是噪声。本地执行。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        op: {
          type: 'string',
          enum: ['show', 'set', 'try', 'reset'],
          description: 'show 查看 / set 设定 / try 试抽 / reset 恢复内置默认',
        },
        num_words: { type: 'string', description: '结果指标词，逗号分隔' },
        num_units: { type: 'string', description: '结果单位，逗号分隔' },
        meth_words: { type: 'string', description: '方法条件词，逗号分隔' },
        meth_units: { type: 'string', description: '方法单位，逗号分隔' },
        limit: { type: 'integer', description: 'try 时抽样篇数（默认 5）' },
      },
    },
    output: OUT,
    timeoutMs: 600_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const args = ['vocab', a.op || 'show']
      if (a.num_words) args.push('--num-words', String(a.num_words))
      if (a.num_units) args.push('--num-units', String(a.num_units))
      if (a.meth_words) args.push('--meth-words', String(a.meth_words))
      if (a.meth_units) args.push('--meth-units', String(a.meth_units))
      if (Number(a.limit) > 0) args.push('--limit', String(Number(a.limit)))
      return tail(await call(s, args, 550_000), 40)
    },
  }
}

function litCiteTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_cite',
    description:
      'L2/L3 级快速定位：按关键词（空格分隔=同时满足）在标题、L2 三栏、L1 数值、L3 引用边界里检索，' +
      '返回可引证条目：库内 id、DOI、页码锚点、强度/局限/可用三栏、L3 证据等级与可用/不可用边界，以及一条参考文献行。' +
      '作者与刊名从 OCR 旁挂文本或 PDF 首页推测，取不到就写「待补」并标注来源。' +
      '可导出 BibTeX。本地执行，零积分。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['q'],
      properties: {
        q: { type: 'string', description: '关键词，空格分隔表示同时满足' },
        topic: { type: 'string', description: '按主题过滤，如 06 或 氨' },
        n: { type: 'integer', description: '返回条数（默认 8）' },
        format: { type: 'string', enum: ['gbt', 'apa'], description: '参考文献格式' },
        bib: { type: 'string', description: 'BibTeX 导出路径' },
        no_meta: { type: 'boolean', description: '不从首页/文件名推测作者刊名' },
        level: { type: 'string', description: '只看 L3 证据等级 A/B/C' },
        usable_for: { type: 'string', description: '按 L3 usable_for 过滤（子串）' },
        not_for: { type: 'string', description: '按 L3 not_for 过滤（子串）' },
      },
    },
    output: OUT,
    timeoutMs: 300_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const args = ['cite', '--q', String(a.q || '')]
      if (a.topic) args.push('--topic', String(a.topic))
      if (Number(a.n) > 0) args.push('--n', String(Number(a.n)))
      if (a.format) args.push('--format', String(a.format))
      if (a.bib) args.push('--bib', String(a.bib))
      if (a.no_meta) args.push('--no-meta')
      if (a.level) args.push('--level', String(a.level))
      if (a.usable_for) args.push('--usable-for', String(a.usable_for))
      if (a.not_for) args.push('--not-for', String(a.not_for))
      return tail(await call(s, args, 290_000), 60)
    },
  }
}

function litRecommendTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_recommend',
    description:
      '生成“高价值待读文献”推荐清单：从 L2 已判断、未 L3 的有效文献中，按价值分' +
      '（L2 utility 信号 + 可选期刊层级/引用数）排序，输出 JSON 与交互式 HTML。' +
      'HTML 可勾选、按建议等级/主题筛选，并复制已选 ID；支持逐 id 传入人工标注' +
      '（level/value/advice/tag）。本地执行，零积分。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        topics: { type: 'string', description: '主题代码或名称，逗号/空格分隔（如 02,03 或 氮循环）；all=全部；省略=配置中的核心主题' },
        top: { type: 'integer', description: '返回篇数（默认 20）' },
        min_score: { type: 'number', description: '最低价值分（默认 0）' },
        annotations: { type: 'string', description: '可选：逐 id 人工标注 JSON 路径（level/value/advice/tag）' },
        journal: { type: 'string', description: '可选：期刊层级/引用数 JSON 路径；默认用配置 journalMeta 或 kb/journal_metrics.json' },
        out: { type: 'string', description: 'JSON 输出路径；省略则写到 reports/recommend_<ts>.json' },
        html: { type: 'string', description: '交互式 HTML 输出路径；省略则写到 reports/recommend_<ts>.html' },
        title: { type: 'string', description: '清单标题' },
        include_l3: { type: 'boolean', description: '包含已 L3 的文献（默认否）' },
        include_weak: { type: 'boolean', description: '包含 L2 标为证据不足的文献（默认否）' },
        include_seen: { type: 'boolean', description: '包含推荐历史中已 seen/selected/dismissed 的条目（默认否）' },
        no_mark: { type: 'boolean', description: '生成清单时不把本轮条目写入推荐历史（默认会写入 seen）' },
      },
    },
    output: OUT,
    timeoutMs: 300_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const args = ['recommend']
      if (a.topics) args.push('--topics', String(a.topics))
      if (Number(a.top) > 0) args.push('--top', String(Number(a.top)))
      if (Number.isFinite(Number(a.min_score))) args.push('--min-score', String(Number(a.min_score)))
      if (a.annotations) args.push('--annotations', String(a.annotations))
      if (a.journal) args.push('--journal', String(a.journal))
      if (a.out) args.push('--out', String(a.out))
      if (a.html) args.push('--html', String(a.html))
      if (a.title) args.push('--title', String(a.title))
      if (a.include_l3) args.push('--include-l3')
      if (a.include_weak) args.push('--include-weak')
      if (a.include_seen) args.push('--include-seen')
      if (a.no_mark) args.push('--no-mark')
      return tail(await call(s, args, 290_000), 40)
    },
  }
}

function litRecommendMarkTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_recommend_mark',
    description:
      '标记推荐历史状态：把指定文献 id 标为 seen / selected / dismissed。' +
      '推荐清单默认会跳过这些状态；本地执行，零积分。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        ids: { type: 'array', items: { type: 'integer' }, description: '文献 id 列表' },
        status: { type: 'string', enum: ['seen', 'selected', 'dismissed'], description: '默认 seen' },
        note: { type: 'string', description: '备注' },
      },
      required: ['ids'],
    },
    output: OUT,
    timeoutMs: 300_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const ids = Array.isArray(a.ids) ? a.ids.filter((x) => Number.isFinite(Number(x))) : []
      if (!ids.length) return '需要 ids（整数数组）'
      const args = ['recommend-mark', ...ids.map(String), '--status', String(a.status || 'seen')]
      if (a.note) args.push('--note', String(a.note))
      return tail(await call(s, args, 290_000), 20)
    },
  }
}

function litBoundarySetTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_boundary_set',
    description:
      '人工覆盖一篇 L3 文献的引用边界字段（evidence_type / usable_for / not_for / level），' +
      '并将 boundary_method 标为 manual。适合复核自动摘录后的边界。本地执行。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['id'],
      properties: {
        id: { type: 'integer', description: '文献 id' },
        evidence_type: { type: 'string', description: '原始研究 / 综述/观点 / 学位论文 / 专利 / 方法/标准 / 计算研究' },
        usable_for: { type: 'string', description: '可用于什么' },
        not_for: { type: 'string', description: '不可用于什么' },
        level: { type: 'string', description: '证据等级 A/B/C' },
      },
    },
    output: OUT,
    timeoutMs: 120_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      if (!Number.isFinite(Number(a.id))) return '需要 id（整数）'
      const args = ['boundary-set', String(Number(a.id))]
      if (a.evidence_type) args.push('--evidence-type', String(a.evidence_type))
      if (a.usable_for) args.push('--usable-for', String(a.usable_for))
      if (a.not_for) args.push('--not-for', String(a.not_for))
      if (a.level) args.push('--level', String(a.level))
      return tail(await call(s, args, 110_000), 20)
    },
  }
}

function litClaimSetTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_claim_set',
    description:
      '写入一条结构化可引结论（claims 表，每篇一条）：claim、证据类型/等级、可用/不可用、来源。' +
      '用于把「这篇到底能引哪一句」落到可查询字段。本地执行。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['id', 'claim'],
      properties: {
        id: { type: 'integer', description: '文献 id' },
        claim: { type: 'string', description: '可引结论（一句）' },
        evidence_type: { type: 'string', description: '原始研究 / 综述/观点 / 学位论文 / 专利 / 方法/标准 / 计算研究' },
        evidence_level: { type: 'string', description: 'A/B/C' },
        usable_for: { type: 'string', description: '可用于什么' },
        not_for: { type: 'string', description: '不可用于什么' },
        source: { type: 'string', description: '出处 / 页码 / DIGEST 路径' },
      },
    },
    output: OUT,
    timeoutMs: 120_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      if (!Number.isFinite(Number(a.id)) || !a.claim) return '需要 id 与 claim'
      const args = ['claim-set', String(Number(a.id)), '--claim', String(a.claim)]
      if (a.evidence_type) args.push('--evidence-type', String(a.evidence_type))
      if (a.evidence_level) args.push('--evidence-level', String(a.evidence_level))
      if (a.usable_for) args.push('--usable-for', String(a.usable_for))
      if (a.not_for) args.push('--not-for', String(a.not_for))
      if (a.source) args.push('--source', String(a.source))
      return tail(await call(s, args, 110_000), 20)
    },
  }
}

function litIngestTool(config) {
  const s = settingsOf(config)
  return {
    name: 'lit_ingest',
    description:
      '检索→整理桥：把搜索插件下载的 PDF（默认 DSH_HOME/free-literature/pdfs）复制到文献根 inbox，' +
      '运行 autoarchive/build_kb，并调用 lit_index 写入 docs；可关闭归档/KB/索引任一环节。' +
      '适合把 free_get_fulltext 或手工下载的 PDF 接入 L1/L2/L3 流程。本地执行。',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        from_dir: { type: 'string', description: '源 PDF 目录（默认 DSH_HOME/free-literature/pdfs）' },
        no_archive: { type: 'boolean', description: '跳过 autoarchive' },
        no_kb: { type: 'boolean', description: '跳过 build_kb' },
        no_index: { type: 'boolean', description: '跳过 lit_index' },
      },
    },
    output: OUT,
    timeoutMs: 900_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const args = ['ingest']
      if (a.from_dir) args.push('--from', String(a.from_dir))
      if (a.no_archive) args.push('--no-archive')
      if (a.no_kb) args.push('--no-kb')
      if (a.no_index) args.push('--no-index')
      return tail(await call(s, args, 880_000), 40)
    },
  }
}

/* ------------------------------------------------------------------ apply */

export function apply(ctx, config) {
  ctx.tools.register(litInitTool(config))
  ctx.tools.register(litIndexTool(config))
  ctx.tools.register(litL1Tool(config))
  ctx.tools.register(litDossierTool(config))
  ctx.tools.register(litCommitL2Tool(config))
  ctx.tools.register(litGatePresetsTool(config))
  ctx.tools.register(litGateSetTool(config))
  ctx.tools.register(litCommitL3Tool(config))
  ctx.tools.register(litStatusTool(config))
  ctx.tools.register(litCostTool(config))
  ctx.tools.register(litL1VocabTool(config))
  ctx.tools.register(litCiteTool(config))
  ctx.tools.register(litRecommendTool(config))
  ctx.tools.register(litRecommendMarkTool(config))
  ctx.tools.register(litBoundarySetTool(config))
  ctx.tools.register(litClaimSetTool(config))
  ctx.tools.register(litIngestTool(config))
}
