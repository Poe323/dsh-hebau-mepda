/**
 * Board, archive and knowledge-base tools for dsh-hebau-mepda.
 *
 * These wrap the local Python toolchain generated under DSH_HOME:
 * the download board server, the Downloads/inbox archiver and the SQLite
 * knowledge base.
 *
 * @module dsh-hebau-mepda/lib/board
 */
import { spawn, execFile } from 'node:child_process'
import { existsSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

let boardEnv = {}

/** Read config values with defaults. */
function settingsOf(config) {
  const c = config ?? {}
  const env = {}
  if (c.literatureRoot) env.DSH_LITERATURE_ROOT = String(c.literatureRoot)
  if (c.pylib) {
    const sep = process.platform === 'win32' ? ';' : ':'
    env.PYTHONPATH = [String(c.pylib), process.env.PYTHONPATH || ''].filter(Boolean).join(sep)
  }
  boardEnv = env
  return {
    boardDir: c.boardDir || '',
    pythonPath: c.pythonPath || 'python',
    boardPort: Number.isFinite(Number(c.boardPort)) ? Number(c.boardPort) : 8765,
    edgePath: c.edgePath || '',
  }
}

/** Run a Python script in the board directory and resolve its stdout. */
function runPython(py, script, args, cwd, timeoutMs = 300_000) {
  return new Promise((resolve) => {
    execFile(
      py,
      [script, ...args],
      {
        cwd,
        timeout: timeoutMs,
        maxBuffer: 8 * 1024 * 1024,
        windowsHide: true,
        env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1', ...boardEnv },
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

/** Fetch JSON from the local board; resolves null when it is not serving. */
async function fetchBoard(port) {
  try {
    const res = await fetch(`http://127.0.0.1:${port}/api/items`, {
      signal: AbortSignal.timeout(8000),
    })
    if (!res.ok) return null
    return await res.json()
  } catch {
    return null
  }
}

/** Launch the board server detached, so it outlives this tool call. */
function spawnBoard(py, cwd, port, archive) {
  const args = ['board_server.py', '--port', String(port)]
  if (!archive) args.push('--no-archive')
  const child = spawn(py, args, {
    cwd,
    detached: true,
    stdio: 'ignore',
    windowsHide: true,
    env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1', ...boardEnv },
  })
  child.unref()
  return child.pid
}

/** Build the literature_board tool (start/stop/status/open). */
export function boardTool(config) {
  const s = settingsOf(config)
  return {
    name: 'literature_board',
    description:
      'Control the local literature download board (看板) that lists paywalled papers still to fetch. ' +
      'action=status returns counts and the local URL; action=start launches the server (it archives Downloads and the inbox first, so already-downloaded papers disappear from the list) and returns the URL; ' +
      'action=stop shuts it down; action=open opens it in the system browser. The board shows rows the user already clicked in a darker shade as a reminder. Free and local: no API key and no credits.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['action'],
      properties: {
        action: {
          type: 'string',
          enum: ['status', 'start', 'stop', 'open'],
          description: 'status | start | stop | open',
        },
        archive: {
          type: 'boolean',
          description: 'For action=start: scan Downloads and the inbox and archive them first (default true).',
        },
      },
    },
    output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] },
    timeoutMs: 180_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs) {
      const args = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const action = String(args.action || 'status')
      const dir = s.boardDir
      if (!dir || !existsSync(dir)) return `boardDir 未配置或不存在：${dir || '(空)'}`
      const url = `http://127.0.0.1:${s.boardPort}/`

      if (action === 'status') {
        const items = await fetchBoard(s.boardPort)
        if (!items) return `看板未运行（${url}）。用 action=start 启动。`
        const pending = items.filter((i) => !i.skip).length
        const clicked = items.filter((i) => i.clicked && !i.skip).length
        const skip = items.filter((i) => i.skip).length
        const oa = items.filter((i) => i.oa && !i.skip).length
        return `看板运行中：${url}\n待下载 ${pending} · 已打开 ${clicked} · 需传递 ${skip} · 有开放全文 ${oa}`
      }

      if (action === 'start') {
        const running = await fetchBoard(s.boardPort)
        if (running) return `看板已在运行：${url}（共 ${running.length} 条）`
        const doArchive = args.archive !== false
        spawnBoard(s.pythonPath, dir, s.boardPort, doArchive)
        for (let i = 0; i < 40; i += 1) {
          await new Promise((r) => setTimeout(r, 500))
          const items = await fetchBoard(s.boardPort)
          if (items) {
            return `看板已启动：${url}\n${doArchive ? '已先扫描 Downloads 与 inbox 归档' : '已跳过启动归档'}\n待下载 ${items.filter((x) => !x.skip).length} · 需传递 ${items.filter((x) => x.skip).length}`
          }
        }
        return `启动超时，请稍后再试：${url}`
      }

      if (action === 'stop') {
        const pidFile = join(dir, 'reports', 'board.pid')
        if (!existsSync(pidFile)) return '没有找到 board.pid，看板可能未运行。'
        const pid = Number(readFileSync(pidFile, 'utf8').trim())
        if (!Number.isFinite(pid)) return 'board.pid 内容无效。'
        try {
          process.kill(pid)
          return `已停止看板（PID ${pid}）。`
        } catch (err) {
          return `停止失败：${err?.message || err}`
        }
      }

      if (action === 'open') {
        if (!s.edgePath || !existsSync(s.edgePath)) return `edgePath 无效：${s.edgePath}`
        spawn(s.edgePath, [url], { detached: true, stdio: 'ignore' }).unref()
        return `已在系统浏览器打开 ${url}`
      }

      return `未知 action：${action}`
    },
  }
}

/** Build the literature_archive tool (scan Downloads + inbox, archive, rebuild index). */
export function archiveTool(config) {
  const s = settingsOf(config)
  return {
    name: 'literature_archive',
    description:
      'Archive PDFs that the user downloaded: scan the Downloads folder and the literature inbox, skip anything already in the knowledge base, classify new ones into the nine topic folders, move the originals out of the inbox and rebuild the searchable index. ' +
      'Use it after the user says they downloaded papers. Free and local.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      properties: {
        rebuild: {
          type: 'boolean',
          description: 'Rebuild the index after archiving (default true).',
        },
      },
    },
    output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] },
    timeoutMs: 900_000,
    isConcurrencySafe: () => false,
    async execute(rawArgs) {
      const args = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const dir = s.boardDir
      if (!dir || !existsSync(dir)) return `boardDir 未配置或不存在：${dir || '(空)'}`
      const res = await runPython(s.pythonPath, 'autoarchive.py', [], dir)
      let text = res.stdout.trim() || res.stderr.trim()
      if (args.rebuild !== false) {
        const kb = await runPython(s.pythonPath, 'build_kb.py', [], dir, 600_000)
        const line = (kb.stdout || '').split('\n').find((l) => l.includes('知识库')) || ''
        if (line) text += `\n${line.trim()}`
      }
      return text
    },
  }
}

/** Build the literature_kb tool (search / stats / insights over the local knowledge base). */
export function kbTool(config) {
  const s = settingsOf(config)
  return {
    name: 'literature_kb',
    description:
      'Search the local literature knowledge base built from everything archived so far: a curated set with Chinese/English abstracts and reading notes plus the large pre-existing collection. ' +
      'action=search queries both layers and returns titles, journals, DOIs and highlighted snippets; action=stats returns per-topic counts; action=insights returns the distilled conclusions recorded for each topic; action=tags lists capability tags. ' +
      'Use it before answering a domain question, so the answer is anchored in this library. Free and local.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['action'],
      properties: {
        action: {
          type: 'string',
          enum: ['search', 'stats', 'insights', 'tags'],
          description: 'search | stats | insights | tags',
        },
        query: { type: 'string', description: 'For action=search: keywords, Chinese or English.' },
        topic: { type: 'string', description: 'Optional topic filter, e.g. 03 or 02_氮循环.' },
        tag: { type: 'string', description: 'Optional capability tag filter for action=search.' },
        limit: { type: 'number', description: 'Result count, default 8.' },
      },
    },
    output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] },
    timeoutMs: 180_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs) {
      const args = rawArgs && typeof rawArgs === 'object' ? rawArgs : {}
      const dir = s.boardDir
      if (!dir || !existsSync(dir)) return `boardDir 未配置或不存在：${dir || '(空)'}`
      const action = String(args.action || 'search')
      const py = s.pythonPath

      if (action === 'stats') {
        const r = await runPython(py, 'kb.py', ['stats'], dir, 120_000)
        return r.stdout.trim() || r.stderr.trim()
      }
      if (action === 'tags') {
        const r = await runPython(py, 'kb.py', ['tags'], dir, 120_000)
        return r.stdout.trim() || r.stderr.trim()
      }
      if (action === 'insights') {
        const argv = ['insights']
        if (args.topic) argv.push('--topic', String(args.topic))
        const r = await runPython(py, 'kb.py', argv, dir, 120_000)
        return r.stdout.trim() || r.stderr.trim()
      }
      const query = String(args.query || '').trim()
      const argv = ['search']
      if (query) argv.push(query)
      if (args.topic) argv.push('--topic', String(args.topic))
      if (args.tag) argv.push('--tag', String(args.tag))
      argv.push('--limit', String(Math.min(Math.max(Number(args.limit) || 8, 1), 30)))
      const r = await runPython(py, 'kb.py', argv, dir, 180_000)
      return r.stdout.trim() || r.stderr.trim() || '（无结果）'
    },
  }
}
