import { mkdir, readFile, writeFile, rename, rm } from 'node:fs/promises';
import { join } from 'node:path';
import { randomUUID } from 'node:crypto';

const SESSION = /^[A-Za-z0-9_-]{1,64}$/;

export function checkSession(id) {
  if (typeof id !== 'string' || !SESSION.test(id)) throw new Error('无效的对话 ID。');
  return id;
}

/** 先写临时文件再 rename，避免并发读到半个 JSON。 */
async function atomic(path, data) {
  const temp = `${path}.${randomUUID()}.tmp`;
  try {
    await writeFile(temp, data, { mode: 0o600, flag: 'wx' });
    await rename(temp, path);
  } finally {
    await rm(temp, { force: true });
  }
}

/** 每个会话一份 figures.json，记录生成过的图。 */
export class FigureStore {
  constructor(root) {
    this.root = root;
    this.queues = new Map();
  }

  dir(sessionId) {
    return join(this.root, checkSession(sessionId));
  }

  figuresPath(sessionId) {
    return join(this.dir(sessionId), 'figures.json');
  }

  /** 同一会话的读-改-写串行执行，避免并发丢条目。 */
  serial(sessionId, task) {
    const previous = this.queues.get(sessionId) ?? Promise.resolve();
    const next = previous.catch(() => undefined).then(task);
    this.queues.set(sessionId, next);
    void next.finally(() => {
      if (this.queues.get(sessionId) === next) this.queues.delete(sessionId);
    }).catch(() => undefined);
    return next;
  }

  async list(sessionId) {
    const now = new Date().toISOString();
    let raw;
    try {
      raw = JSON.parse(await readFile(this.figuresPath(sessionId), 'utf8'));
    } catch (error) {
      if (error.code === 'ENOENT') {
        return { sessionId, revision: 0, createdAt: now, updatedAt: now, figures: [] };
      }
      throw error;
    }
    if (!raw || raw.sessionId !== sessionId || !Array.isArray(raw.figures)) {
      throw new Error('绘图记录数据无效。');
    }
    return raw;
  }

  async add(sessionId, figures) {
    return this.serial(sessionId, async () => {
      const doc = await this.list(sessionId);
      await mkdir(this.dir(sessionId), { recursive: true, mode: 0o700 });
      doc.figures.push(...figures);
      doc.revision += 1;
      doc.updatedAt = new Date().toISOString();
      await atomic(this.figuresPath(sessionId), JSON.stringify(doc, null, 2) + '\n');
      return doc;
    });
  }
}
