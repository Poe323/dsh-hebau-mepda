import { spawnSync } from 'node:child_process'
import { cpSync, existsSync, mkdirSync, readdirSync, readFileSync, rmSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { tmpdir } from 'node:os'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const CHECKER = join(HERE, 'assets', 'check_format.py')
const KIT = join(HERE, 'assets', 'kit')
const SPEC = join(HERE, 'assets', '写作格式规范.md')
const AGENTS = join(HERE, 'assets', 'AGENTS-template.md')

export const inject = ['tools']

let configuredPython = ''

function pickPython(hint) {
  const cands = [
    hint,
    configuredPython,
    process.env.DSH_REPORT_PYTHON,
    process.env.DSH_HOME
      ? join(process.env.DSH_HOME, 'dsh-runtimes', 'dsh-primary-runtime', 'dependencies', 'python', 'python.exe')
      : null,
    process.env.LOCALAPPDATA
      ? join(process.env.LOCALAPPDATA, 'Programs', 'DeepSeek Harness', 'resources', 'runtime',
             'primary-runtime', 'dependencies', 'python', 'python.exe')
      : null,
    'python3',
    'python',
  ].filter(Boolean)
  for (const py of cands) {
    const probe = spawnSync(py, ['-c', 'import docx, PIL'], {
      stdio: 'ignore', timeout: 30000, windowsHide: true,
    })
    if (probe.status === 0) return py
  }
  throw new Error('找不到可用的 Python：需要安装 python-docx 与 Pillow，或设置环境变量 DSH_REPORT_PYTHON')
}

function runChecker(python, docPath) {
  // 用文件重定向收集输出，避免受限环境下的管道（EPERM）
  const tmp = join(tmpdir(), `report-check-${process.pid}-${Date.now()}.txt`)
  const res = spawnSync(python, [CHECKER, docPath, '--out', tmp], {
    stdio: 'ignore',
    timeout: 180000,
    windowsHide: true,
  })
  let out = ''
  try {
    if (existsSync(tmp)) out = readFileSync(tmp, 'utf8')
  } finally {
    try { rmSync(tmp, { force: true }) } catch { /* ignore */ }
  }
  const summary = out.match(/共\s*(\d+)\s*项：通过\s*(\d+)，未通过\s*(\d+)/)
  const failed = []
  for (const line of out.split(/\r?\n/)) {
    const hit = line.match(/^\[FAIL\]\s*(.+)$/)
    if (hit) failed.push(hit[1].trim())
  }
  return {
    exitCode: res.status === null ? -1 : res.status,
    total: summary ? Number(summary[1]) : 0,
    passed: summary ? Number(summary[2]) : 0,
    failedCount: summary ? Number(summary[3]) : 0,
    failed,
    tail: out.split(/\r?\n/).slice(-40).join('\n'),
  }
}

const checkTool = {
  name: 'report_format_check',
  description:
    'Run the 23-item Chinese scientific report format check on a .docx file and report which items pass or fail.',
  parameters: {
    type: 'object',
    additionalProperties: false,
    properties: {
      path: { type: 'string', description: 'Absolute path of the .docx file to check.' },
      python: {
        type: 'string',
        description: 'Python executable to use; defaults to "python". It needs python-docx and Pillow.',
      },
    },
    required: ['path'],
  },
  output: {
    schema: {
      type: 'object',
      additionalProperties: false,
      properties: {
        exitCode: { type: 'number' },
        total: { type: 'number' },
        passed: { type: 'number' },
        failedCount: { type: 'number' },
        failed: { type: 'array', items: { type: 'string' } },
        tail: { type: 'string' },
      },
      required: ['exitCode', 'total', 'passed', 'failedCount', 'failed', 'tail'],
    },
    render: (args, value) => [{
      type: 'text',
      text: value.total > 0
        ? `格式检查：${value.passed}/${value.total} 项通过。` +
          (value.failedCount > 0 ? `未通过：${value.failed.join('、')}。详见 tail。` : '')
        : `检查器未返回汇总（退出码 ${value.exitCode}）：${value.tail.slice(-400)}`,
    }],
  },
  async execute(args) {
    const doc = resolve(String(args.path))
    if (!existsSync(doc)) throw new Error(`文件不存在：${doc}`)
    return runChecker(pickPython(args.python ? String(args.python) : undefined), doc)
  },
}

const kitTool = {
  name: 'report_kit_install',
  description:
    'Install the Chinese report writing spec, an AGENTS.md template, and docx build scripts into a project directory.',
  parameters: {
    type: 'object',
    additionalProperties: false,
    properties: {
      target: { type: 'string', description: 'Project directory that receives the kit.' },
      overwrite: { type: 'boolean', description: 'Replace existing files; default false.' },
    },
    required: ['target'],
  },
  output: {
    schema: {
      type: 'object',
      additionalProperties: false,
      properties: {
        target: { type: 'string' },
        copied: { type: 'array', items: { type: 'string' } },
        skipped: { type: 'array', items: { type: 'string' } },
      },
      required: ['target', 'copied', 'skipped'],
    },
    render: (args, value) => [{
      type: 'text',
      text: `已写入 ${value.target}：新建 ${value.copied.length} 个文件，跳过 ${value.skipped.length} 个已存在文件。`,
    }],
  },
  async execute(args) {
    const target = resolve(String(args.target))
    const overwrite = args.overwrite === true
    mkdirSync(target, { recursive: true })
    const copied = []
    const skipped = []
    const put = (src, rel) => {
      const dst = join(target, rel)
      if (existsSync(dst) && !overwrite) { skipped.push(rel); return }
      mkdirSync(dirname(dst), { recursive: true })
      cpSync(src, dst, { recursive: true })
      copied.push(rel)
    }
    put(SPEC, '写作格式规范.md')
    put(AGENTS, 'AGENTS.md')
    for (const name of readdirSync(KIT)) {
      if (name === '__pycache__') continue
      put(join(KIT, name), join('analysis', name))
    }
    return { target, copied, skipped }
  },
}

export function apply(ctx, config = {}) {
  configuredPython = config && config.python ? String(config.python) : ''
  ctx.tools.register(checkTool)
  ctx.tools.register(kitTool)
  return () => {}
}
