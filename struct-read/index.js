/**
 * dsh-struct-read — structured reading layer over a local SQLite literature base.
 *
 * Registers three model-facing tools:
 *   struct_status  which structured fields are filled, and how many rows
 *   struct_query   cross-paper filtering (field keyword / ids / raw SQL), unit-aware
 *   struct_fill    machine-prefill numbers + method + original-page anchor
 *
 * Everything runs locally through the project's Python scripts:
 *   _struct_query.py  read-only queries, prints aligned text or JSON
 *   _read_struct.py   the prefill worker (PyMuPDF + regex scoring)
 *
 * No API key and no credits are involved.
 *
 * @module dsh-struct-read
 */
import { execFile } from 'node:child_process'
import { existsSync } from 'node:fs'
import { join } from 'node:path'

/** Cordis plugin name used by loader diagnostics. */
export const name = 'struct-read'

/** Services required before `apply` runs. */
export const inject = ['tools']

/** Read config values with defaults. */
function settingsOf(config) {
  const c = config ?? {}
  const env = {}
  if (c.root) env.DSH_LITERATURE_ROOT = String(c.root)
  if (c.pylib) {
    const sep = process.platform === 'win32' ? ';' : ':'
    env.PYTHONPATH = [String(c.pylib), process.env.PYTHONPATH || ''].filter(Boolean).join(sep)
  }
  structEnv = env
  return {
    structDir: c.structDir || '',
    pythonPath: c.pythonPath || 'python',
    defaultLimit: Number.isFinite(Number(c.defaultLimit))
      ? Number(c.defaultLimit)
      : 8,
  }
}

let structEnv = {}

/** Run a Python script in the project directory; resolve stdout. */
function runPython(py, args, cwd, timeoutMs = 180_000) {
  return new Promise((resolve) => {
    execFile(
      py,
      args,
      {
        cwd,
        timeout: timeoutMs,
        maxBuffer: 32 * 1024 * 1024,
        windowsHide: true,
        env: {
          ...process.env,
          PYTHONIOENCODING: 'utf-8',
          PYTHONUTF8: '1',
          ...structEnv,
        },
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

/** Guard: usable project directory? */
function dirProblem(dir) {
  if (!dir) return 'structDir 未配置（在 cordis.patch.yml 里填项目目录）'
  if (!existsSync(dir)) return `structDir 不存在：${dir}`
  return ''
}

const OUT = { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] }

/* -------------------------------------------------------------------------- */
/* struct_status                                                               */
/* -------------------------------------------------------------------------- */

function structStatusTool(config) {
  const s = settingsOf(config)
  return {
    name: 'struct_status',
    description:
      'Report the coverage of the structured reading table: how many papers have ' +
      'quantitative results, method conditions, original-page anchors, and the ' +
      'human-filled judgment fields. Run this before querying to know what is usable. ' +
      'Free and local.',
    parameters: { type: 'object', additionalProperties: false, properties: {} },
    output: OUT,
    timeoutMs: 120_000,
    isConcurrencySafe: () => true,
    async execute() {
      const bad = dirProblem(s.structDir)
      if (bad) return bad
      const script = join(s.structDir, '_struct_query.py')
      if (!existsSync(script)) return `缺少 _struct_query.py：${script}`
      const r = await runPython(
        s.pythonPath,
        ['_struct_query.py', '--status', '--json'],
        s.structDir,
        110_000,
      )
      const text = (r.stdout || '').trim()
      let row = null
      try {
        const i = text.indexOf('{')
        row = i >= 0 ? JSON.parse(text.slice(i)) : null
      } catch {
        return `读取统计失败。\n${text.slice(0, 300)}\n${r.stderr.slice(0, 200)}`
      }
      if (!row) return '结构化表为空，先运行 struct_fill。'
      const lib = Number(row.lib) || 0
      const rows = Number(row.rows) || 0
      const pct = (a) => (lib ? Math.round((Number(a) / lib) * 100) : 0)
      return [
        `库内 ${lib} 条 · 结构化 ${rows} 条（覆盖 ${pct(rows)}%）`,
        `  定量结果 numbers   ${row.nums} 条（${pct(row.nums)}%）`,
        `  方法条件 method    ${row.meth} 条（${pct(row.meth)}%）`,
        `  原文锚点 anchor    ${row.anc} 条（${pct(row.anc)}%）`,
        `  结论强弱 strength  ${row.str} 条`,
        `  局限 limits        ${row.lim} 条`,
        `  本组可用 utility   ${row.uti} 条`,
        '',
        '字段可靠性（实测）：numbers 70–80% 可用、anchor 可靠、method 噪声较大，',
        '引用前请用 anchor 回原文核对。',
      ].join('\n')
    },
  }
}

/* -------------------------------------------------------------------------- */
/* struct_query                                                                */
/* -------------------------------------------------------------------------- */

function structQueryTool(config) {
  const s = settingsOf(config)
  return {
    name: 'struct_query',
    description:
      'Filter papers in the structured reading table across the whole library. ' +
      'Pass a field keyword such as "U/g", "45℃" or "接种量" to find comparable ' +
      'values in many papers at once; unit matching is guarded so U/g does not match ' +
      'cfu/g. Also accepts specific ids, a raw SELECT, and a limit. Free and local.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        kw: {
          type: 'string',
          description: 'Keyword, e.g. "U/g", "mg/kg", "45℃", "接种量". Unit-aware.',
        },
        field: {
          type: 'string',
          description: 'Restrict to one field (numbers / method / snippet / limits …), or omit for all.',
        },
        ids: {
          type: 'string',
          description: 'Comma-separated knowledge-base ids, e.g. "5036,5126".',
        },
        sql: {
          type: 'string',
          description: 'Raw SELECT against read_struct (advanced). Overrides kw.',
        },
        limit: {
          type: 'integer',
          description: 'How many rows to return (default from config).',
        },
        full: {
          type: 'boolean',
          description: 'Include the human-filled fields (strength / limits / utility).',
        },
      },
    },
    output: OUT,
    timeoutMs: 300_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const bad = dirProblem(s.structDir)
      if (bad) return bad
      const script = join(s.structDir, '_struct_query.py')
      if (!existsSync(script)) return `缺少 _struct_query.py：${script}`
      const limit = Number.isFinite(Number(a.limit)) ? Number(a.limit) : s.defaultLimit
      const args = ['_struct_query.py', '--limit', String(Math.max(1, Math.min(50, limit)))]
      if (a.field) args.push('--field', String(a.field))
      if (a.kw) args.push('--kw', String(a.kw))
      if (a.ids) args.push('--ids', String(a.ids))
      if (a.sql) args.push('--sql', String(a.sql))
      if (a.full) args.push('--full')
      const r = await runPython(s.pythonPath, args, s.structDir, 280_000)
      const out = (r.stdout || '').trim()
      if (!out) {
        return `查询无输出。\n${r.stderr.slice(0, 400)}`
      }
      return out.length > 12_000 ? out.slice(0, 12_000) + '\n…（已截断）' : out
    },
  }
}

/* -------------------------------------------------------------------------- */
/* struct_fill                                                                 */
/* -------------------------------------------------------------------------- */

function structFillTool(config) {
  const s = settingsOf(config)
  return {
    name: 'struct_fill',
    description:
      'Machine-prefill the structured table for papers that have no rows yet: extracts ' +
      'quantitative result sentences, method conditions and the original page range, then ' +
      'writes them to read_struct. Idempotent and resumable; only fills machine fields, ' +
      'never the judgment fields. Free and local.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        limit: { type: 'integer', description: 'Process at most this many papers (omit for all).' },
        refresh: { type: 'boolean', description: 'Recompute rows that are already filled.' },
        dry: { type: 'boolean', description: 'Report what would be filled without writing.' },
      },
    },
    output: OUT,
    timeoutMs: 3_300_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const a = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const bad = dirProblem(s.structDir)
      if (bad) return bad
      const script = join(s.structDir, '_read_struct.py')
      if (!existsSync(script)) return `缺少 _read_struct.py：${script}`
      const args = ['_read_struct.py']
      args.push(a.dry ? '--dry' : '--apply')
      if (Number(a.limit) > 0) args.push('--limit', String(Number(a.limit)))
      if (a.refresh) args.push('--refresh')
      const r = await runPython(s.pythonPath, args, s.structDir, 3_200_000)
      const tail = (r.stdout || '').split('\n').slice(-14).join('\n')
      return tail || r.stderr.slice(0, 600)
    },
  }
}

/* -------------------------------------------------------------------------- */

export function apply(ctx, config) {
  ctx.tools.register(structStatusTool(config))
  ctx.tools.register(structQueryTool(config))
  ctx.tools.register(structFillTool(config))
}
