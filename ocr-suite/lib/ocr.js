/**
 * Tool implementations for dsh-ocr-suite.
 *
 * Everything wraps the local Python toolchain that lives in the configured
 * `ocrDir`:
 *   _ocr_cli.py    read-only queries (check / status / list / read), JSON out
 *   _ocr_scans.py  the OCR worker (parallel, resumable, writes DB + sidecar)
 *
 * The tools never re-implement OCR in JavaScript.
 *
 * @module dsh-ocr-suite/lib/ocr
 */
import { execFile, spawn } from 'node:child_process'
import { existsSync, statSync } from 'node:fs'
import { join } from 'node:path'

let ocrEnv = {}

/** Read config values with defaults. */
function settingsOf(config) {
  const c = config ?? {}
  const env = {}
  if (c.root) env.DSH_LITERATURE_ROOT = String(c.root)
  if (c.pylib) {
    const sep = process.platform === 'win32' ? ';' : ':'
    env.PYTHONPATH = [String(c.pylib), process.env.PYTHONPATH || ''].filter(Boolean).join(sep)
  }
  ocrEnv = env
  return {
    ocrDir: c.ocrDir || '',
    pythonPath: c.pythonPath || 'python',
    dpi: Number.isFinite(Number(c.dpi)) ? Number(c.dpi) : 300,
    workers: Number.isFinite(Number(c.workers)) ? Number(c.workers) : 8,
    // 'auto' | 'dml' | 'cpu'；auto = 探测到 DirectML 就用 GPU，否则 CPU
    provider: String(c.provider || 'auto').toLowerCase(),
  }
}

/** 解析实际使用的 provider（auto 时探测 pylib_gpu 里的 onnxruntime） */
async function resolveProvider(s) {
  if (s.provider === 'cpu' || s.provider === 'dml') return s.provider
  const r = await runPython(s.pythonPath, ['_ocr_cli.py', 'gpu'], s.ocrDir, 60_000)
  const j = lastJson(r.stdout)
  return j && j.ok ? 'dml' : 'cpu'
}

/** Run a Python CLI command in the OCR directory and return raw stdout. */
function runPython(py, args, cwd, timeoutMs = 120_000, extraEnv = null) {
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
          ...ocrEnv,
          ...(extraEnv || {}),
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

/** Last JSON object printed on stdout (the Python CLI prints exactly one). */
function lastJson(text) {
  const s = String(text || '').trim()
  if (!s) return null
  const nl = s.lastIndexOf('\n{')
  const body = nl >= 0 ? s.slice(nl + 1) : s
  try {
    return JSON.parse(body)
  } catch {
    const i = body.indexOf('{')
    if (i < 0) return null
    try {
      return JSON.parse(body.slice(i))
    } catch {
      return null
    }
  }
}

/** Common guard: is the directory usable? */
function dirProblem(dir) {
  if (!dir) return 'ocrDir 未配置（在插件的 cordis.patch.yml 里填项目目录）'
  if (!existsSync(dir)) return `ocrDir 不存在：${dir}`
  if (!existsSync(join(dir, '_ocr_cli.py')))
    return `ocrDir 里没有 _ocr_cli.py：${dir}`
  return ''
}

/** Human-readable byte/char counts. */
function fmt(n) {
  const v = Number(n) || 0
  if (v >= 1e8) return `${(v / 1e8).toFixed(2)} 亿`
  if (v >= 1e4) return `${(v / 1e4).toFixed(1)} 万`
  return String(v)
}

/* -------------------------------------------------------------------------- */
/* ocr_check                                                                   */
/* -------------------------------------------------------------------------- */

export function ocrCheckTool(config) {
  const s = settingsOf(config)
  return {
    name: 'ocr_check',
    description:
      'Check whether the local OCR toolchain is usable: Python, PyMuPDF, RapidOCR, ' +
      'the knowledge-base file and the archive root. Run this first when OCR fails; ' +
      'it reports each missing piece instead of guessing. Free and local.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {},
    },
    output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] },
    timeoutMs: 60_000,
    isConcurrencySafe: () => true,
    async execute() {
      const bad = dirProblem(s.ocrDir)
      if (bad) return bad
      const r = await runPython(
        s.pythonPath,
        ['_ocr_cli.py', 'check'],
        s.ocrDir,
        60_000,
      )
      const j = lastJson(r.stdout)
      if (!j) {
        return `自检失败，无法解析输出。\nstdout: ${r.stdout.slice(0, 400)}\nstderr: ${r.stderr.slice(0, 400)}`
      }
      const lines = [j.ok ? 'OCR 环境可用。' : 'OCR 环境有问题，逐条见下：']
      for (const it of j.items) {
        lines.push(`  ${it.ok ? '✓' : '✗'} ${it.name.padEnd(12)} ${it.detail}`)
      }

      // GPU 能力单独探一次，失败不影响主自检结论
      const gr = await runPython(s.pythonPath, ['_ocr_cli.py', 'gpu'], s.ocrDir, 60_000)
      const gj = lastJson(gr.stdout)
      if (gj) {
        if (gj.ok) {
          lines.push(`  ✓ ${'GPU (DirectML)'.padEnd(12)} ${gj.ort_version} · ${gj.gpu_name || '已就绪'}`)
        } else {
          lines.push(`  ○ ${'GPU (DirectML)'.padEnd(12)} 不可用：${gj.note || '未安装'}`)
        }
      }
      lines.push('')
      lines.push(`项目目录：${s.ocrDir}`)
      lines.push(`解释器：  ${s.pythonPath}`)
      lines.push(`DPI：${s.dpi}   进程数：${s.workers}   provider：${s.provider}`)
      lines.push('提示：provider=auto 时，GPU 可用就自动走 DirectML（实测约 15× 于 CPU）。')
      return lines.join('\n')
    },
  }
}

/* -------------------------------------------------------------------------- */
/* ocr_status                                                                  */
/* -------------------------------------------------------------------------- */

export function ocrStatusTool(config) {
  const s = settingsOf(config)
  return {
    name: 'ocr_status',
    description:
      'Report OCR progress on the local knowledge base: how many records already have ' +
      'OCR text, how many scanned PDFs still lack a text layer, and optionally which ' +
      'ones (first N). Free and local: no API key and no credits.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        list: {
          type: 'integer',
          description: 'Also list this many pending documents (1–50, default 0).',
        },
      },
    },
    output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] },
    timeoutMs: 180_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs) {
      const args = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const bad = dirProblem(s.ocrDir)
      if (bad) return bad
      const r = await runPython(s.pythonPath, ['_ocr_cli.py', 'status'], s.ocrDir, 150_000)
      const j = lastJson(r.stdout)
      if (!j) return `读取进度失败。\n${r.stderr.slice(0, 300) || r.stdout.slice(0, 300)}`
      const lines = [
        `知识库：${j.lib_total} 条记录`,
        `  已 OCR        ${j.ocr_done} 条（${j.ocr_pages} 页 / ${fmt(j.ocr_chars)} 字）`,
        `  待 OCR        ${j.pending} 条`,
        `  自动摘要      ${j.auto_summary} 条`,
        `  已放弃        ${j.abandoned} 条`,
        `数据库：${j.database}`,
      ]
      const want = Math.max(0, Math.min(50, Number(args.list) || 0))
      if (want > 0 && j.pending > 0) {
        const r2 = await runPython(
          s.pythonPath,
          ['_ocr_cli.py', 'list', '--limit', String(want)],
          s.ocrDir,
          150_000,
        )
        const j2 = lastJson(r2.stdout)
        const items = (j2 && j2.pending) || []
        if (items.length) {
          lines.push('', `待处理前 ${items.length} 条：`)
          for (const it of items) {
            lines.push(`  id=${it.id}  ${it.pages}页  ${it.title.slice(0, 46)}`)
          }
        }
      }
      return lines.join('\n')
    },
  }
}

/* -------------------------------------------------------------------------- */
/* ocr_run                                                                     */
/* -------------------------------------------------------------------------- */

export function ocrRunTool(config) {
  const s = settingsOf(config)
  return {
    name: 'ocr_run',
    description:
      'Run RapidOCR over the scanned PDFs that still have no text layer. The worker runs ' +
      'detached and is resumable; this call starts it, waits a short while and reports the ' +
      'progress made so far. Results go to SQLite (ocr_text) and to sidecar .txt files next ' +
      'to the PDFs. Free and local: runs on the local machine, no credits.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        limit: {
          type: 'integer',
          description: 'Process at most this many documents (omit for all pending).',
        },
        workers: {
          type: 'integer',
          description: 'Parallel processes (default from config, usually 8).',
        },
        provider: {
          type: 'string',
          enum: ['auto', 'dml', 'cpu'],
          description:
            'Inference backend: auto (GPU if available), dml (DirectML), cpu. ' +
            'Defaults to the plugin config.',
        },
        dpi: {
          type: 'integer',
          description: 'Rasterisation DPI (default from config). 200 is a good balance.',
        },
        waitSeconds: {
          type: 'integer',
          description: 'How long to watch progress before returning (default 60, max 600).',
        },
      },
    },
    output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] },
    timeoutMs: 660_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const args = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const bad = dirProblem(s.ocrDir)
      if (bad) return bad
      const script = join(s.ocrDir, '_ocr_scans.py')
      if (!existsSync(script)) return `缺少 _ocr_scans.py：${script}`

      const before = lastJson(
        (await runPython(s.pythonPath, ['_ocr_cli.py', 'status'], s.ocrDir, 120_000)).stdout,
      ) || { pending: 0, ocr_done: 0 }
      if (!before.pending) return '没有待 OCR 的扫描件了（全部已处理）。'

      const argv = [script, '--workers', String(Number(args.workers) || s.workers)]
      if (Number(args.limit) > 0) argv.push('--limit', String(Number(args.limit)))
      const dpi = Number(args.dpi) > 0 ? Number(args.dpi) : s.dpi
      const provider =
        args.provider && args.provider !== 'auto'
          ? String(args.provider).toLowerCase()
          : await resolveProvider(s)
      const logFile = join(s.ocrDir, '_ocr_plugin_run.log')
      const child = spawn(s.pythonPath, argv, {
        cwd: s.ocrDir,
        detached: true,
        stdio: 'ignore',
        windowsHide: true,
        env: {
          ...process.env,
          PYTHONIOENCODING: 'utf-8',
          PYTHONUTF8: '1',
          OCR_PROVIDER: provider,
          OCR_DPI: String(dpi),
        },
      })
      child.unref()

      const wait = Math.max(5, Math.min(600, Number(args.waitSeconds) || 60))
      const t0 = Date.now()
      let last = before.ocr_done
      let lastPending = before.pending
      while ((Date.now() - t0) / 1000 < wait) {
        await new Promise((r) => setTimeout(r, 5_000))
        const cur = lastJson(
          (await runPython(s.pythonPath, ['_ocr_cli.py', 'status'], s.ocrDir, 120_000)).stdout,
        )
        if (cur) {
          last = cur.ocr_done
          lastPending = cur.pending
          if (!lastPending) break
        }
      }
      const doneNow = last - before.ocr_done
      const lines = [
        `OCR 已启动（pid ${child.pid}，${argv.includes('--workers') ? argv[argv.indexOf('--workers') + 1] : s.workers} 进程，DPI ${dpi}，provider ${provider.toUpperCase()}）。`,
        `本次开始前：待 OCR ${before.pending} 条，已 OCR ${before.ocr_done} 条`,
        `已等待约 ${Math.round((Date.now() - t0) / 1000)} 秒：又完成 ${Math.max(0, doneNow)} 条`,
        `当前：已 OCR ${last} 条，待 OCR ${lastPending} 条`,
      ]
      if (lastPending > 0) {
        lines.push(
          '',
          '仍在后台继续（detached，关掉会话也会跑完）。',
          '用 ocr_status 查进度；用 ocr_read 读已完成的正文。',
          `日志：${logFile}`,
        )
      } else {
        lines.push('', '全部扫描件已处理完。')
      }
      return lines.join('\n')
    },
  }
}

/* -------------------------------------------------------------------------- */
/* ocr_bench                                                                   */
/* -------------------------------------------------------------------------- */

export function ocrBenchTool(config) {
  const s = settingsOf(config)
  return {
    name: 'ocr_bench',
    description:
      'Benchmark OCR speed and quality on a few real scanned PDFs, under CPU or ' +
      'DirectML. Reports seconds per page plus character count and confidence so the ' +
      'two backends can be compared on output, not just speed. Free and local.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        n: { type: 'integer', description: 'How many files to test (default 3).' },
        provider: {
          type: 'string',
          enum: ['auto', 'dml', 'cpu'],
          description: 'Backend to test. auto = GPU if available.',
        },
        dpi: { type: 'integer', description: 'Rasterisation DPI (default from config).' },
      },
    },
    output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] },
    timeoutMs: 1_800_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const args = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const bad = dirProblem(s.ocrDir)
      if (bad) return bad
      const script = join(s.ocrDir, '_ocr_bench.py')
      if (!existsSync(script)) return `缺少 _ocr_bench.py：${script}`
      const n = Math.max(1, Math.min(10, Number(args.n) || 3))
      const dpi = Number(args.dpi) > 0 ? Number(args.dpi) : s.dpi
      const provider =
        args.provider && args.provider !== 'auto'
          ? String(args.provider).toLowerCase()
          : await resolveProvider(s)
      const r = await runPython(
        s.pythonPath,
        [script, '--n', String(n)],
        s.ocrDir,
        1_700_000,
        { OCR_PROVIDER: provider, OCR_DPI: String(dpi) },
      )
      const out = (r.stdout || '').trim()
      const head = `基准测试：${n} 个文件，provider=${provider.toUpperCase()}，DPI=${dpi}\n`
      return head + (out || r.stderr.slice(0, 600) || '（无输出）')
    },
  }
}

/* -------------------------------------------------------------------------- */
/* ocr_read                                                                    */
/* -------------------------------------------------------------------------- */

export function ocrReadTool(config) {
  const s = settingsOf(config)
  return {
    name: 'ocr_read',
    description:
      'Read the OCR text of one document from the local knowledge base, in slices. ' +
      'Pass a knowledge-base id or the PDF path. Use the returned next_offset to continue. ' +
      'Free and local: reads stored text, runs no OCR.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        id: { type: 'integer', description: 'Knowledge-base record id.' },
        rel: {
          type: 'string',
          description: 'PDF path relative to the archive root (alternative to id).',
        },
        offset: { type: 'integer', description: 'Character offset to start from (default 0).' },
        max_chars: {
          type: 'integer',
          description: 'Characters to return (default 30000, max 120000).',
        },
      },
    },
    output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] },
    timeoutMs: 120_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs) {
      const args = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const bad = dirProblem(s.ocrDir)
      if (bad) return bad
      const id = Number(args.id) || 0
      const rel = String(args.rel || '')
      if (!id && !rel) return '请给 id 或 rel 之一。'
      const offset = Math.max(0, Number(args.offset) || 0)
      const maxChars = Math.max(1000, Math.min(120_000, Number(args.max_chars) || 30_000))
      const argv = ['_ocr_cli.py', 'read', '--offset', String(offset),
        '--max-chars', String(maxChars)]
      if (id) argv.push('--id', String(id))
      else argv.push('--rel', rel)
      const r = await runPython(s.pythonPath, argv, s.ocrDir, 110_000)
      const j = lastJson(r.stdout)
      if (!j) return `读取失败。\n${r.stderr.slice(0, 300) || r.stdout.slice(0, 300)}`
      if (!j.ok) return j.error || '未找到该篇的 OCR 文本。'
      const head = [
        `OCR 正文：${j.rel}`,
        `${j.pages} 页 / ${j.chars} 字 / 置信 ${j.conf} / 生成于 ${j.ts}`,
        `本次 ${j.offset}–${j.offset + j.returned}` +
          (j.next_offset ? `（还有后续，offset=${j.next_offset}）` : '（已到末尾）'),
        '',
      ]
      return head.join('\n') + j.text
    },
  }
}
