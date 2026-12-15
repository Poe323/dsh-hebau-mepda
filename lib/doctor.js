/**
 * Runtime dependency doctor for the self-contained workbench.
 * It reports what is present and what the user still needs to install; it does
 * not install software, modify the profile, or send data anywhere.
 */
import { execFile } from 'node:child_process'
import { existsSync, mkdtempSync, rmSync } from 'node:fs'
import { join } from 'node:path'
import { findRscript } from '../multiomics/lib/r.js'

function run(cmd, args, timeoutMs = 60_000, extraEnv = {}) {
  return new Promise((resolve) => {
    execFile(cmd, args, {
      timeout: timeoutMs,
      maxBuffer: 8 * 1024 * 1024,
      windowsHide: true,
      env: { ...process.env, PYTHONIOENCODING: 'utf-8', PYTHONUTF8: '1', ...extraEnv },
    }, (error, stdout, stderr) => {
      resolve({
        ok: !error,
        code: error && typeof error.code === 'number' ? error.code : (error ? 1 : 0),
        stdout: String(stdout || ''),
        stderr: String(stderr || '') + (error ? `\n${error.message}` : ''),
      })
    })
  })
}

function findEdge(config = {}) {
  const candidates = [
    config.edgePath,
    process.env.ProgramFiles ? join(process.env.ProgramFiles, 'Microsoft', 'Edge', 'Application', 'msedge.exe') : '',
    process.env['ProgramFiles(x86)'] ? join(process.env['ProgramFiles(x86)'], 'Microsoft', 'Edge', 'Application', 'msedge.exe') : '',
    process.env.LOCALAPPDATA ? join(process.env.LOCALAPPDATA, 'Microsoft', 'Edge', 'Application', 'msedge.exe') : '',
    '/usr/bin/microsoft-edge',
    '/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge',
  ].filter(Boolean)
  return candidates.find((p) => existsSync(p)) || ''
}

async function pythonReport(pythonPath, pylib = '') {
  const sep = process.platform === 'win32' ? ';' : ':'
  const env = pylib
    ? { PYTHONPATH: [String(pylib), process.env.PYTHONPATH || ''].filter(Boolean).join(sep) }
    : {}
  const py = await run(pythonPath, ['-c',
    "import importlib.util as u, json; " +
    "names=['fitz','pymupdf','pypdf','rapidocr_onnxruntime','onnxruntime','cv2','numpy','PIL','docx']; " +
    "print(json.dumps({n: bool(u.find_spec(n)) for n in names}))"], 60_000, env)
  if (!py.ok) return { ok: false, detail: (py.stderr || py.stdout || 'Python 不可用').trim().slice(-300) }
  let modules = {}
  try { modules = JSON.parse(py.stdout.trim().split(/\r?\n/).pop()) } catch { /* keep empty */ }
  return { ok: true, modules }
}

async function rReport(rscript, packages, extraEnv = {}) {
  const r = await run(rscript, ['-e',
    `pkgs <- c(${packages.map((p) => `'${p}'`).join(',')}); ` +
    "ok <- vapply(pkgs, function(p) requireNamespace(p, quietly=TRUE), logical(1)); " +
    "cat(paste(pkgs[!ok], collapse=','))"], 60_000, extraEnv)
  if (!r.ok) return { ok: false, detail: (r.stderr || r.stdout || 'Rscript 不可用').trim().slice(-300), missing: packages }
  const missing = (r.stdout || '').trim().split(',').filter(Boolean)
  return { ok: true, missing }
}

/**
 * @param {{config:object, workspace:object, pythonPath:string, tempDirectory:string}} options
 */
export function literatureDoctorTool({ config = {}, workspace = {}, pythonPath = 'python', tempDirectory = '' }) {
  return {
    name: 'literature_doctor',
    description:
      '检查本工作台的运行条件：数据目录与初始化文件、Python 解释器和模块、Rscript 和绘图包、Edge、WebVPN 配置。' +
      '只做只读检查，不安装软件、不改配置、不上传数据。首次安装或某个工具报错时先运行它。',
    parameters: { type: 'object', additionalProperties: false, properties: {} },
    output: { schema: { type: 'string' }, render: (_a, v) => [{ type: 'text', text: v }] },
    timeoutMs: 120_000,
    isConcurrencySafe: () => true,
    async execute(_args, exec) {
      const lines = []
      lines.push(`数据目录：${workspace.dataDir || '(未创建)'}`)
      lines.push(`进程目录：${process.cwd()}`)
      lines.push(`文献根：${workspace.libraryRoot || '(未配置)'}`)
      lines.push(`数据库：${workspace.dbPath || '(未配置)'}`)
      lines.push(`脚本目录：${workspace.projectDir || '(未配置)'}`)
      lines.push(`项目配置：${workspace.configPath} ${existsSync(workspace.configPath) ? '✓' : '✗'}`)
      lines.push(`lit 配置：${workspace.litConfigPath} ${existsSync(workspace.litConfigPath) ? '✓' : '✗'}`)
      lines.push(`Python：${pythonPath}`)
      const py = await pythonReport(pythonPath, workspace.pylib)
      if (!py.ok) lines.push(`  ✗ Python 不可用：${py.detail}`)
      else {
        const wanted = ['fitz', 'rapidocr_onnxruntime', 'onnxruntime', 'cv2', 'numpy', 'PIL', 'docx']
        const missing = wanted.filter((n) => !py.modules[n] && !(n === 'fitz' && py.modules.pymupdf))
        lines.push(`  模块：${missing.length ? '缺少 ' + missing.join(', ') : '核心模块齐全'}`)
      }
      const rscript = config.rscriptPath || findRscript(undefined, process.cwd())?.command || ''
      lines.push(`Rscript：${rscript || '(未找到)'}`)
      if (rscript) {
        const tmpBase = exec?.agent?.session?.header?.cwd || tempDirectory || process.cwd()
        const tmp = mkdtempSync(join(tmpBase, 'dsh-lit-doctor-'))
        const rr = await rReport(rscript, ['ComplexHeatmap', 'ggplot2', 'ggpubr', 'patchwork', 'circlize', 'ggrepel'],
          { TMP: tmp, TEMP: tmp, TMPDIR: tmp })
        rmSync(tmp, { recursive: true, force: true })
        lines.push(`  绘图包：${rr.ok ? (rr.missing.length ? '缺少 ' + rr.missing.join(', ') : '齐全') : '检查失败：' + rr.detail}`)
      } else {
        lines.push('  未安装 R 或不使用 omics_plot 时，其他文献/报告工具仍可用。')
      }
      const edge = findEdge(config)
      lines.push(`Edge：${edge || '(未找到，仅 free_get_fulltext 需要)'}`)
      const vpn = cfgVpn(config)
      lines.push(`WebVPN：${vpn ? '已配置（仅影响校园订阅全文）' : '未配置（其余工具不受影响）'}`)
      lines.push('', '说明：插件安装不会自动安装 Python/R 包；缺失项按上面的提示安装后重试。')
      return lines.join('\n')
    },
  }
}

function cfgVpn(config) {
  return Boolean(config.webvpnBase && config.sdCipher)
}
