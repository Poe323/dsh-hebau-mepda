/**
 * First-run workspace bootstrap for the self-contained research workbench.
 *
 * The plugin package ships scripts, templates and an empty SQLite schema; it
 * never ships the user's literature database or PDF library. A user's data is
 * materialized under DSH_HOME/literature-workbench on first use (or at the
 * configured dataDir), and all paths are configurable.
 */
import { existsSync, mkdirSync, readFileSync, writeFileSync, readdirSync, copyFileSync, statSync } from 'node:fs'
import { dirname, join, resolve } from 'node:path'
import { homedir } from 'node:os'
import { fileURLToPath } from 'node:url'

export const DEFAULT_DATA_DIR_NAME = 'literature-workbench'

export function dshHome() {
  return process.env.DSH_HOME || join(homedir(), '.dsh')
}

export function resolveDataDir(config = {}) {
  if (config.dataDir) return resolve(config.dataDir)
  // Backward compatibility with the pre-4.x rows that named boardDir.
  if (config.boardDir) return resolve(config.boardDir)
  return join(dshHome(), DEFAULT_DATA_DIR_NAME)
}

function readJson(path) {
  return JSON.parse(readFileSync(path, 'utf8'))
}

function writeJson(path, value) {
  mkdirSync(dirname(path), { recursive: true })
  writeFileSync(path, JSON.stringify(value, null, 1), 'utf8')
}

function renderTemplate(value, replacements) {
  if (typeof value === 'string') {
    let out = value
    for (const [key, replacement] of Object.entries(replacements)) {
      out = out.split(key).join(replacement)
    }
    return out
  }
  if (Array.isArray(value)) return value.map((item) => renderTemplate(item, replacements))
  if (value && typeof value === 'object') {
    const out = {}
    for (const [key, item] of Object.entries(value)) out[key] = renderTemplate(item, replacements)
    return out
  }
  return value
}

/**
 * Create the data workspace, copy the bundled Python project template, and
 * generate configurations that point only at caller-owned paths.
 *
 * @returns {{dataDir:string, projectDir:string, configPath:string, litConfigPath:string, lit:object, error:string}}
 */
export function ensureWorkspace({
  config = {},
  packageRoot = join(dirname(fileURLToPath(import.meta.url)), '..'),
}) {
  const dataDir = resolveDataDir(config)
  const projectTemplate = join(packageRoot, 'project')
  const projectDir = dataDir
  const configPath = join(dataDir, 'config.json')
  const litConfigPath = config.litConfigPath && existsSync(config.litConfigPath)
    ? resolve(config.litConfigPath)
    : join(dataDir, 'lit.config.json')
  const libraryRoot = config.literatureRoot
    ? resolve(config.literatureRoot)
    : join(dataDir, 'library')
  let error = ''

  try {
    for (const dir of [
      dataDir,
      join(dataDir, 'kb'),
      join(dataDir, 'reports'),
      join(dataDir, 'reports', 'formatted'),
      join(dataDir, 'lib'),
      libraryRoot,
      join(libraryRoot, 'inbox'),
      join(libraryRoot, 'info_assistant'),
      join(dataDir, 'omics'),
    ]) {
      mkdirSync(dir, { recursive: true })
    }

    // Copy the bundled project scripts only when missing so local upgrades do
    // not overwrite a user's customized scripts.
    if (existsSync(projectTemplate)) {
      for (const name of readdirSync(projectTemplate)) {
        if (name === 'config.template.json' || name === 'kb.template.sqlite') continue
        const src = join(projectTemplate, name)
        const dst = join(projectDir, name)
        if (statSync(src).isFile() && !existsSync(dst)) copyFileSync(src, dst)
      }
    }

    // The two Node bridge helpers imported by assistant.py/assist_download.py.
    for (const name of ['oa.js', 'fulltext.js']) {
      const src = join(packageRoot, 'lib', name)
      const dst = join(dataDir, 'lib', name)
      if (existsSync(src) && !existsSync(dst)) copyFileSync(src, dst)
    }

    // Project config consumed by board_server.py / autoarchive.py / build_kb.py.
    if (!existsSync(configPath)) {
      const templatePath = join(projectTemplate, 'config.template.json')
      const template = readJson(templatePath)
      const archiveRoot = join(libraryRoot, 'info_assistant')
      const rendered = renderTemplate(template, {
        __ARCHIVE_ROOT__: archiveRoot,
        __FALLBACK_DIR__: 'library/info_assistant',
        __DOWNLOADS__: join(homedir(), 'Downloads'),
        __INBOX__: join(libraryRoot, 'inbox'),
        __NODE__: resolveNode(),
      })
      writeJson(configPath, rendered)
    }

    // Lit-layer config consumed by lit.py and the structured/OCR helpers.
    if (!existsSync(litConfigPath)) {
      const templatePath = join(packageRoot, 'lit', 'lit.config.template.json')
      const template = readJson(templatePath)
      const dshPylib = join(dshHome(), 'pylib')
      const rendered = renderTemplate(template, {
        __ROOT__: libraryRoot,
        __DB__: join(dataDir, 'kb', 'kb.sqlite'),
        __REPORTS__: join(dataDir, 'reports'),
        __PYLIB__: config.pylib
          ? resolve(config.pylib)
          : (existsSync(dshPylib) ? dshPylib : ''),
      })
      writeJson(litConfigPath, rendered)
    }

    // Default gate policy; users can replace it with gate-set.
    const gatePath = join(dirname(litConfigPath), 'kb', 'lit.gate.json')
    if (!existsSync(gatePath)) {
      const gateScript = join(packageRoot, 'lit', 'resources', 'gate', 'check_digest.py')
      writeJson(gatePath, {
        l3: {
          preset: 'structural',
          script: gateScript,
          allowWarn: 0,
        },
        onFail: 'block',
        version: 2,
      })
    }

    // Empty schema for a fresh install. No user library is ever required.
    const dbPath = join(dataDir, 'kb', 'kb.sqlite')
    const emptyDb = join(projectTemplate, 'kb.template.sqlite')
    if (!existsSync(dbPath) && existsSync(emptyDb)) copyFileSync(emptyDb, dbPath)
  } catch (err) {
    error = err instanceof Error ? err.message : String(err)
  }

  const lit = existsSync(litConfigPath) ? readJson(litConfigPath) : {}
  return {
    dataDir,
    projectDir,
    configPath,
    litConfigPath,
    lit,
    libraryRoot: lit.root || libraryRoot,
    dbPath: lit.db || join(dataDir, 'kb', 'kb.sqlite'),
    reportsDir: lit.reportsDir || join(dataDir, 'reports'),
    pylib: lit.pylib || (config.pylib ? resolve(config.pylib) : ''),
    error,
  }
}

/** Resolve a Python executable without baking a machine-specific path into the bundle. */
export function resolvePython(config = {}) {
  const candidates = [
    config.pythonPath,
    process.env.DSH_PYTHON,
    join(dshHome(), 'dsh-runtimes', 'dsh-primary-runtime', 'dependencies', 'python', 'python.exe'),
    process.env.LOCALAPPDATA
      ? join(process.env.LOCALAPPDATA, 'Programs', 'DeepSeek Harness', 'resources', 'runtime', 'primary-runtime', 'dependencies', 'python', 'python.exe')
      : '',
    'python.exe',
    'python',
  ].filter(Boolean)
  for (const candidate of candidates) {
    if (!candidate.includes('/') && !candidate.includes('\\')) return candidate
    if (existsSync(candidate)) return candidate
  }
  return 'python'
}

/** Resolve a plain Node executable for the optional Python -> Node bridges. */
export function resolveNode() {
  const candidates = [
    process.env.DSH_NODE_EXECUTABLE && /node(\.exe)?$/i.test(process.env.DSH_NODE_EXECUTABLE)
      ? process.env.DSH_NODE_EXECUTABLE
      : '',
    join(dshHome(), 'dsh-runtimes', 'dsh-primary-runtime', 'dependencies', 'node', 'bin', 'node.exe'),
    process.env.LOCALAPPDATA
      ? join(process.env.LOCALAPPDATA, 'Programs', 'DeepSeek Harness', 'resources', 'runtime', 'primary-runtime', 'dependencies', 'node', 'bin', 'node.exe')
      : '',
    'node.exe',
    'node',
  ].filter(Boolean)
  for (const candidate of candidates) {
    if (!candidate.includes('/') && !candidate.includes('\\')) return candidate
    if (existsSync(candidate)) return candidate
  }
  return 'node'
}
