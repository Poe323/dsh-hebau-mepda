import { spawn, spawnSync } from 'node:child_process';
import { existsSync, readdirSync } from 'node:fs';
import { homedir } from 'node:os';
import { join } from 'node:path';

/** 从注册表读 R 安装目录（Windows 安装器会写 HKLM/HKCU\SOFTWARE\R-core\R）。 */
function registryInstallPaths() {
  const keys = [
    'HKLM\\SOFTWARE\\R-core\\R',
    'HKCU\\SOFTWARE\\R-core\\R',
    'HKLM\\SOFTWARE\\WOW6432Node\\R-core\\R',
  ];
  const found = [];
  for (const key of keys) {
    try {
      const r = spawnSync('reg.exe', ['query', key, '/v', 'InstallPath'], {
        encoding: 'utf8', windowsHide: true, timeout: 5000,
      });
      if (r.status !== 0 || !r.stdout) continue;
      const m = /InstallPath\s+REG_SZ\s+(.+)/i.exec(r.stdout);
      if (m) {
        const value = m[1].trim();
        if (value && !found.includes(value)) found.push(value);
      }
    } catch {
      // 注册表不可读时跳过，继续用其它候选
    }
  }
  return found;
}

/** 常见安装位置：C:\Program Files\R\R-x.y.z。 */
function programFilesInstallPaths() {
  const roots = [process.env.ProgramFiles, process.env['ProgramFiles(x86)']].filter(Boolean);
  const found = [];
  for (const root of roots) {
    try {
      for (const name of readdirSync(join(root, 'R'))) {
        if (/^R-\d/.test(name)) found.push(join(root, 'R', name));
      }
    } catch {
      // 目录不存在就跳过
    }
  }
  return found;
}

function rscriptIn(base) {
  return [join(base, 'bin', 'Rscript.exe'), join(base, 'bin', 'x64', 'Rscript.exe')];
}

/** R 运行时的候选路径：显式配置 → R_HOME → 项目 tools/R → 注册表/Program Files → PATH。 */
export function candidates(configured, cwd) {
  const list = [];
  if (configured) list.push(configured);
  if (process.env.DSH_LITERATURE_RSCRIPT) list.push(process.env.DSH_LITERATURE_RSCRIPT);
  if (process.env.R_HOME) list.push(...rscriptIn(process.env.R_HOME));
  const home = process.env.DSH_HOME || join(homedir(), '.dsh');
  for (const base of [
    join(home, 'literature-workbench', 'runtime', 'tools', 'R'),
    join(home, 'literature-workbench', 'runtime', 'R'),
  ]) list.push(...rscriptIn(base));
  if (cwd) list.push(join(cwd, 'tools', 'R', 'bin', 'Rscript.exe'));
  for (const base of [...registryInstallPaths(), ...programFilesInstallPaths()]) {
    list.push(...rscriptIn(base));
  }
  list.push('Rscript.exe', 'Rscript');
  return [...new Set(list)];
}

function probe(command) {
  try {
    const r = spawnSync(command, ['--version'], { encoding: 'utf8', timeout: 15000, windowsHide: true });
    if (r.status === 0) {
      const text = `${r.stdout ?? ''}${r.stderr ?? ''}`.trim();
      return text.split(/\r?\n/)[0] || 'R';
    }
  } catch {
    // 探测失败继续试下一个候选
  }
  return null;
}

/** 找到可用的 Rscript，返回 { command, version } 或 null。 */
export function findRscript(configured, cwd) {
  for (const command of candidates(configured, cwd)) {
    const version = probe(command);
    if (version) return { command, version };
  }
  return null;
}

/** 运行一次 R 脚本，返回 { code, stdout, stderr, timedOut }。 */
export function runR(command, script, args, { cwd, env, timeoutMs = 300000, signal } = {}) {
  return new Promise((resolve) => {
    const child = spawn(command, [script, ...args], {
      cwd,
      env,
      windowsHide: true,
      stdio: ['ignore', 'pipe', 'pipe'],
    });
    let stdout = '';
    let stderr = '';
    let timedOut = false;
    const timer = setTimeout(() => {
      timedOut = true;
      child.kill();
    }, timeoutMs);
    const onAbort = () => child.kill();
    signal?.addEventListener('abort', onAbort, { once: true });
    child.stdout?.on('data', (d) => { stdout += d.toString(); });
    child.stderr?.on('data', (d) => { stderr += d.toString(); });
    child.on('error', (error) => {
      clearTimeout(timer);
      signal?.removeEventListener('abort', onAbort);
      resolve({ code: -1, stdout, stderr: `${stderr}${error.message}`, timedOut });
    });
    child.on('close', (code) => {
      clearTimeout(timer);
      signal?.removeEventListener('abort', onAbort);
      resolve({ code: code ?? -1, stdout, stderr, timedOut });
    });
  });
}

export function assertFile(path, label) {
  if (!existsSync(path)) throw new Error(`${label} 不存在：${path}`);
}
