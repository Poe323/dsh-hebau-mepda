/**
 * Full-text retrieval for publisher-gated articles through a campus WebVPN.
 *
 * The pipeline, all of it keyless and credit-free:
 *   1. Crossref turns a DOI into the Elsevier PII.
 *   2. A real browser (Edge with a DevTools port) opens the WebVPN-rewritten
 *      article page, so Cloudflare and Elsevier's CPS challenge see a genuine
 *      browser fingerprint.
 *   3. The PDF opens in the browser's viewer; its bytes are read from inside
 *      the same-origin `pdf.sciencedirectassets.com` frame.
 *   4. pdfjs-dist extracts plain text, sliced for the model.
 *
 * The browser is launched on demand unless one is already listening on the
 * configured DevTools port.
 *
 * @module dsh-free-literature/fulltext
 */
import { execFile } from 'node:child_process'
import { mkdir, readFile, writeFile } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { pathToFileURL } from 'node:url'

const DEFAULT_WEBVPN_BASE = 'https://webvpn.hebau.edu.cn'
/** Host cipher the WebVPN portal issues for www.sciencedirect.com. */
const DEFAULT_SD_CIPHER = 'e7e056d234336155700b8ca891472636a6d29e640e'
const SIGNATURE = '77726476706e69737468656265737421'
const EDGE_CANDIDATES = [
  'C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe',
  'C:\\Program Files\\Microsoft\\Edge\\Application\\msedge.exe',
]
const PDF_HOST = 'pdf.sciencedirectassets.com'

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** Normalize a DOI to bare lowercase form. */
function normalizeDoi(raw) {
  return String(raw ?? '')
    .trim()
    .replace(/^https?:\/\/(?:dx\.)?doi\.org\//i, '')
    .replace(/^doi:\s*/i, '')
    .toLowerCase()
}

/** Accept a DOI, a ScienceDirect PII, or an article URL and return `{ doi, pii }`. */
export function parseArticleId(raw) {
  const value = String(raw ?? '').trim()
  // Elsevier PIIs are S + 8..15 characters and may end in a check letter (X).
  const pii = /(S\d{8,}[0-9X])/i.exec(value)?.[1]?.toUpperCase()
  const doi = normalizeDoi(value)
  if (/^10\.\d{4,9}\/\S+$/.test(doi)) return { doi, pii }
  if (pii !== undefined) return { doi: undefined, pii }
  throw new Error(`"${raw}" is not a DOI or a ScienceDirect PII`)
}

/** Resolve the Elsevier PII for a DOI through Crossref's alternative-id. */
export async function resolvePii(doi, signal) {
  const response = await fetch(`https://api.crossref.org/works/${encodeURIComponent(doi)}`, {
    headers: { 'user-agent': 'dsh-free-literature/1.1 (fulltext)' },
    signal,
  })
  if (!response.ok) throw new Error(`Crossref answered HTTP ${response.status} for ${doi}`)
  const payload = await response.json()
  const alternatives = payload?.message?.['alternative-id'] ?? []
  return alternatives.find((id) => /^S\d{8,}[0-9X]$/i.test(id))
}

/** Read a plugin config value, falling back to a default. */
function setting(config, key, fallback) {
  const value = config?.[key]
  return value === undefined || value === null || value === '' ? fallback : value
}

/** Absolute path of the directory that receives downloaded PDFs. */
export function outputDirectory(config) {
  const configured = setting(config, 'outputDir', undefined)
  if (configured !== undefined) return path.resolve(String(configured))
  const home = process.env.DSH_HOME ?? path.join(os.homedir(), '.dsh')
  return path.join(home, 'free-literature', 'pdfs')
}

/** Is a DevTools endpoint answering on this port? */
async function devtoolsAlive(port) {
  try {
    const response = await fetch(`http://127.0.0.1:${port}/json/version`, { signal: AbortSignal.timeout(3_000) })
    if (!response.ok) return false
    const payload = await response.json()
    return typeof payload?.webSocketDebuggerUrl === 'string'
  } catch {
    return false
  }
}

/** Launch Edge detached with a DevTools port and wait until it answers. */
async function launchBrowser(config, port) {
  const configured = setting(config, 'edgePath', undefined)
  const executable = configured !== undefined ? String(configured) : EDGE_CANDIDATES.find((candidate) => existsSync(candidate))
  if (executable === undefined || !existsSync(executable)) {
    throw new Error('Microsoft Edge was not found; set `edgePath` in this plugin\u2019s config')
  }
  const profile = path.join(outputDirectory(config), '..', 'edge-profile')
  await mkdir(profile, { recursive: true })
  const args = [
    `--remote-debugging-port=${port}`,
    `--user-data-dir=${profile}`,
    '--no-first-run',
    '--no-default-browser-check',
    '--disable-blink-features=AutomationControlled',
    '--window-size=1280,900',
    'about:blank',
  ]
  await new Promise((resolve, reject) => {
    execFile(executable, args, { detached: true, windowsHide: false }, (error) => {
      // A detached browser keeps running, so this callback reports startup only.
      if (error && error.code !== undefined) reject(error)
      else resolve()
    }).unref()
  })
  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (await devtoolsAlive(port)) return
    await sleep(750)
  }
  throw new Error(`the browser did not open its DevTools port ${port}; run start-edge.cmd manually and retry`)
}

/** Ensure a browser with a DevTools port is available. */
async function ensureBrowser(config, port, signal) {
  if (await devtoolsAlive(port)) return
  if (setting(config, 'autoLaunch', true) === false) {
    throw new Error(
      `no browser is listening on 127.0.0.1:${port}. Open the WebVPN in a real browser first (start-edge.cmd), then retry.`,
    )
  }
  signal?.throwIfAborted?.()
  await launchBrowser(config, port)
}

/** Open a raw CDP session over WebSocket. */
async function openSession(wsUrl) {
  const socket = new WebSocket(wsUrl)
  const pending = new Map()
  let nextId = 1
  await new Promise((resolve, reject) => {
    socket.addEventListener('open', resolve, { once: true })
    socket.addEventListener('error', () => reject(new Error('cannot attach to the browser DevTools socket')), { once: true })
  })
  socket.addEventListener('message', (message) => {
    const payload = JSON.parse(message.data)
    if (payload.id === undefined) return
    const slot = pending.get(payload.id)
    if (slot === undefined) return
    pending.delete(payload.id)
    if (payload.error) slot.reject(new Error(`${slot.method}: ${payload.error.message}`))
    else slot.resolve(payload.result)
  })
  /** Send one CDP command and await its result. */
  const send = (method, params = {}, timeoutMs = 180_000) =>
    new Promise((resolve, reject) => {
      const id = nextId++
      pending.set(id, { resolve, reject, method })
      socket.send(JSON.stringify({ id, method, params }))
      setTimeout(() => {
        if (pending.has(id)) {
          pending.delete(id)
          reject(new Error(`${method} timed out`))
        }
      }, timeoutMs)
    })
  return { send, socket }
}

/** Read devtools target list, tolerating a closing browser. */
async function listTargets(port) {
  try {
    const response = await fetch(`http://127.0.0.1:${port}/json/list`, { signal: AbortSignal.timeout(5_000) })
    return response.ok ? response.json() : []
  } catch {
    return []
  }
}

/**
 * Download the PDF for one PII through the browser and save it.
 * @returns the absolute PDF path.
 */
async function downloadPdf(pii, config, port, signal) {
  const base = String(setting(config, 'webvpnBase', DEFAULT_WEBVPN_BASE)).replace(/\/$/, '')
  const cipher = String(setting(config, 'sdCipher', DEFAULT_SD_CIPHER))
  const prefix = `${base}/https/${SIGNATURE}${cipher}`
  const dir = outputDirectory(config)
  await mkdir(dir, { recursive: true })

  const created = await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' })
  if (!created.ok) throw new Error('the browser refused to open a tab')
  const target = await created.json()
  const session = await openSession(target.webSocketDebuggerUrl)
  let saved
  try {
    await session.send('Page.enable')
    await session.send('Runtime.enable')
    await session.send('Page.navigate', { url: `${prefix}/science/article/pii/${pii}` })
    await sleep(6_000)
    signal?.throwIfAborted?.()
    const md5 = (
      await session.send('Runtime.evaluate', {
        expression: `(/md5[="':\\s]+([0-9a-f]{32})/i.exec(document.documentElement.innerHTML) || [])[1] || null`,
        returnByValue: true,
      })
    ).result?.value
    if (md5 === null || md5 === undefined) {
      throw new Error(
        'this article is not in the subscribed collection (the article page offered no PDF token)',
      )
    }
    await session.send('Page.navigate', {
      url: `${prefix}/science/article/pii/${pii}/pdfft?md5=${md5}&pid=1-s2.0-${pii}-main.pdf`,
    })

    // The browser solves Elsevier's challenge and loads the PDF into a viewer
    // frame on the assets host; reading it from that frame is same-origin.
    let payload
    for (let attempt = 0; attempt < 40 && payload === undefined; attempt += 1) {
      await sleep(2_000)
      signal?.throwIfAborted?.()
      const frames = (await listTargets(port)).filter((entry) => typeof entry.url === 'string' && entry.url.includes(PDF_HOST))
      for (const frame of frames) {
        if (payload !== undefined) break
        try {
          const frameSession = await openSession(frame.webSocketDebuggerUrl)
          const result = await frameSession.send('Runtime.evaluate', {
            expression: `(async () => {
              const response = await fetch(location.href, { credentials: 'include' })
              const buffer = new Uint8Array(await response.arrayBuffer())
              if (String.fromCharCode(...buffer.slice(0, 5)) !== '%PDF-') return { ok: false, status: response.status }
              let binary = ''
              const chunk = 0x8000
              for (let index = 0; index < buffer.length; index += chunk) {
                binary += String.fromCharCode(...buffer.subarray(index, index + chunk))
              }
              return { ok: true, size: buffer.length, base64: btoa(binary) }
            })()`,
            returnByValue: true,
            awaitPromise: true,
          })
          const candidate = result.result?.value
          if (candidate?.ok === true && typeof candidate.base64 === 'string') payload = candidate
          frameSession.socket.close()
        } catch {
          // frame still loading; retry on the next tick
        }
      }
    }
    if (payload === undefined) {
      throw new Error(
        'the browser never exposed the PDF (the publisher challenge may have changed, or the session expired)',
      )
    }
    saved = path.join(dir, `${pii}.pdf`)
    await writeFile(saved, Buffer.from(payload.base64, 'base64'))
  } finally {
    session.socket.close()
    await fetch(`http://127.0.0.1:${port}/json/close/${target.id}`, { method: 'GET' }).catch(() => undefined)
  }
  return saved
}

/** Load pdfjs from the plugin's dependencies, with environment fallbacks. */
async function loadPdfjs() {
  const candidates = ['pdfjs-dist/legacy/build/pdf.mjs']
  const profileDir =
    process.env.DSH_PROFILE_DIR ??
    (process.env.DSH_HOME === undefined
      ? path.join(os.homedir(), '.dsh', 'profiles', process.env.DSH_PROFILE ?? 'desktop')
      : path.join(process.env.DSH_HOME, 'profiles', process.env.DSH_PROFILE ?? 'desktop'))
  for (const base of [profileDir, path.join(process.cwd(), 'node_modules')]) {
    candidates.push(pathToFileURL(path.join(base, 'node_modules', 'pdfjs-dist', 'legacy', 'build', 'pdf.mjs')).href)
    candidates.push(pathToFileURL(path.join(base, 'pdfjs-dist', 'legacy', 'build', 'pdf.mjs')).href)
  }
  const errors = []
  for (const specifier of candidates) {
    try {
      return await import(specifier)
    } catch (error) {
      errors.push(`${specifier.slice(0, 60)}: ${error instanceof Error ? error.message.split('\n')[0] : String(error)}`)
    }
  }
  throw new Error(`pdfjs-dist could not be loaded (${errors[0] ?? 'no candidate'}); reinstall this plugin so its dependencies are fetched`)
}

/** Extract page text from a PDF. */
async function extractText(pdfPath) {
  const { getDocument } = await loadPdfjs()
  const data = new Uint8Array(await readFile(pdfPath))
  const document = await getDocument({ data, useSystemFonts: true, isEvalSupported: false }).promise
  const pages = []
  for (let pageNumber = 1; pageNumber <= document.numPages; pageNumber += 1) {
    const page = await document.getPage(pageNumber)
    const content = await page.getTextContent()
    pages.push(
      content.items
        .map((item) => (typeof item.str === 'string' ? item.str : ''))
        .join(' ')
        .replace(/\s+/g, ' ')
        .trim(),
    )
    page.cleanup()
  }
  return { pages: document.numPages, text: pages.map((page, index) => `--- page ${index + 1} ---\n${page}`).join('\n\n') }
}

/**
 * Fetch one article's full text and return a readable slice.
 * @param config - plugin config row.
 * @param params - parsed tool arguments.
 * @param signal - cancellation from the tool call.
 */
export async function fetchFulltext(config, params, signal) {
  const port = Number(setting(config, 'debugPort', 9222))
  const identifier = parseArticleId(params.paperId ?? params.paper_id)
  const pii = identifier.pii ?? (identifier.doi === undefined ? undefined : await resolvePii(identifier.doi, signal))
  if (pii === undefined) {
    throw new Error('could not resolve a ScienceDirect PII for that DOI; this tool only covers Elsevier ScienceDirect')
  }
  await ensureBrowser(config, port, signal)
  const pdfPath = await downloadPdf(pii, config, port, signal)

  const offset = Number.isInteger(params.offset) && params.offset > 0 ? params.offset : 0
  const maxChars = Number.isInteger(params.maxChars) && params.maxChars > 0 ? params.maxChars : 60_000
  let text
  let pages
  try {
    const extracted = await extractText(pdfPath)
    text = extracted.text
    pages = extracted.pages
  } catch (error) {
    return `PDF saved: ${pdfPath}\nText extraction failed (${error instanceof Error ? error.message : String(error)}); open the file directly.`
  }
  const textPath = pdfPath.replace(/\.pdf$/i, '.txt')
  await writeFile(textPath, text).catch(() => undefined)
  const slice = text.slice(offset, offset + maxChars)
  const next = offset + slice.length
  const footer =
    next < text.length
      ? `\n\n[slice ${offset}\u2013${next} of ${text.length} characters; call again with offset=${next} for more]`
      : '\n\n[end of full text]'
  return `Full text via WebVPN \u00b7 ${pii} \u00b7 ${pages} pages \u00b7 ${text.length} characters\nPDF: ${pdfPath}\nText: ${textPath}\n\n${slice}${footer}`
}

/** Exported for tests: does a PDF look like a PDF? */
export function looksLikePdf(buffer) {
  return Buffer.from(buffer).subarray(0, 5).toString('latin1') === '%PDF-'
}
