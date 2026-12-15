/**
 * Open-access resolution: given an identifier, list every legal free copy of a
 * work (publisher OA, repository, preprint, PMC) with host type, version and
 * licence. Sources are queried in parallel and merged; each URL is reported
 * once, keeping the most specific provenance.
 *
 *   Unpaywall      https://api.unpaywall.org/v2/{doi}?email=...
 *   OpenAlex       https://api.openalex.org/works/{doi}
 *   Semantic Scholar https://api.semanticscholar.org/graph/v1/paper/DOI:{doi}
 *   Europe PMC     https://www.ebi.ac.uk/europepmc/webservices/rest/search
 *   CORE           https://api.core.ac.uk/v3/search/works
 *
 * @module dsh-free-literature/oa
 */
import os from 'node:os'

const REQUEST_TIMEOUT_MS = 12_000
const USER_AGENT = 'dsh-free-literature/1.2 (open-access resolver)'

/** Normalize a DOI to bare lowercase form. */
function normalizeDoi(raw) {
  return String(raw ?? '')
    .trim()
    .replace(/^https?:\/\/(?:dx\.)?doi\.org\//i, '')
    .replace(/^doi:\s*/i, '')
    .toLowerCase()
}

/** Classify what the caller handed us. */
export function parseIdentifier(raw) {
  const value = String(raw ?? '').trim()
  const doi = normalizeDoi(value)
  if (/^10\.\d{4,9}\/\S+$/.test(doi)) return { kind: 'doi', doi, value: doi }
  const pmcid = /\b(PMC\d{5,9})\b/i.exec(value)?.[1]
  if (pmcid !== undefined) return { kind: 'pmcid', pmcid: pmcid.toUpperCase(), value: pmcid }
  if (/^\d{6,9}$/.test(value)) return { kind: 'pmid', pmid: value, value }
  const arxiv = /^(?:arxiv:)?(\d{4}\.\d{4,5}|[a-z-]+(?:\.[A-Z]{2})?\/\d{7})(v\d+)?$/i.exec(value)
  if (arxiv !== null) return { kind: 'arxiv', arxivId: arxiv[1], value }
  throw new Error(`"${raw}" is not a DOI, PMID, PMCID, or arXiv id`)
}

/** Bound one request by a timeout. */
const withTimeout = (signal) => {
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS)
  if (signal === undefined || signal === null) return timeout
  return typeof AbortSignal.any === 'function' ? AbortSignal.any([signal, timeout]) : timeout
}

/** GET JSON, returning undefined on any failure. */
async function getJson(url, signal, accept = 'application/json') {
  try {
    const response = await fetch(url, { headers: { accept, 'user-agent': USER_AGENT }, signal: withTimeout(signal) })
    if (!response.ok) return undefined
    return await response.json()
  } catch {
    return undefined
  }
}

/** Describe a licence string compactly. */
function licenceOf(value) {
  if (typeof value !== 'string' || value.length === 0) return ''
  return value.replace(/^https?:\/\/(www\.)?creativecommons\.org\/licenses\//, 'CC ').replace(/\/$/, '')
}

/** Normalize one candidate copy. */
function copyOf(source, fields) {
  return {
    source,
    host: fields.host ?? 'unknown',
    version: fields.version ?? 'unknown',
    licence: licenceOf(fields.licence),
    pdfUrl: fields.pdfUrl,
    landingUrl: fields.landingUrl,
  }
}

/** Unpaywall: the canonical OA location database. */
async function fromUnpaywall(doi, email, signal) {
  if (email === undefined) return []
  const payload = await getJson(`https://api.unpaywall.org/v2/${encodeURIComponent(doi)}?email=${encodeURIComponent(email)}`, signal)
  if (payload === undefined || payload.is_oa !== true) return []
  const copies = []
  for (const location of payload.oa_locations ?? []) {
    copies.push(
      copyOf('unpaywall', {
        host: location.host_type,
        version: location.version,
        licence: location.license,
        pdfUrl: location.url_for_pdf,
        landingUrl: location.url_for_landing_page ?? location.url,
      }),
    )
  }
  return copies
}

/** OpenAlex: best OA location plus every other location. */
async function fromOpenAlex(doi, signal) {
  const payload = await getJson(
    `https://api.openalex.org/works/https://doi.org/${encodeURIComponent(doi)}?select=id,title,open_access,best_oa_location,locations`,
    signal,
  )
  if (payload === undefined) return { copies: [], title: undefined }
  const copies = []
  const seen = new Set()
  for (const location of [payload.best_oa_location, ...(payload.locations ?? [])]) {
    if (location === null || location === undefined) continue
    if (location.is_oa !== true && location.pdf_url === null) continue
    const key = location.pdf_url ?? location.landing_page_url
    if (key === null || key === undefined || seen.has(key)) continue
    seen.add(key)
    copies.push(
      copyOf('openalex', {
        host: location.source?.type ?? 'unknown',
        version: location.version,
        licence: location.license,
        pdfUrl: location.pdf_url ?? undefined,
        landingUrl: location.landing_page_url ?? undefined,
      }),
    )
  }
  return { copies, title: payload.title }
}

/** Semantic Scholar: often the shortest path to a repository PDF. */
async function fromSemanticScholar(doi, signal) {
  const payload = await getJson(
    `https://api.semanticscholar.org/graph/v1/paper/DOI:${encodeURIComponent(doi)}?fields=title,openAccessPdf,externalIds`,
    signal,
  )
  if (payload === undefined) return { copies: [], title: undefined }
  const copies = []
  if (payload.openAccessPdf?.url !== undefined) {
    copies.push(
      copyOf('semantic-scholar', {
        host: 'repository',
        version: 'unknown',
        pdfUrl: payload.openAccessPdf.url,
        landingUrl: payload.openAccessPdf.url,
      }),
    )
  }
  return { copies, title: payload.title }
}

/** Europe PMC: open-access copies deposited in PMC. */
async function fromEuropePmc(identifier, signal) {
  const query =
    identifier.doi !== undefined
      ? `DOI:"${identifier.doi}"`
      : identifier.pmcid !== undefined
        ? `PMCID:${identifier.pmcid}`
        : identifier.pmid !== undefined
          ? `EXT_ID:${identifier.pmid} AND SRC:MED`
          : undefined
  if (query === undefined) return []
  const payload = await getJson(
    `https://www.ebi.ac.uk/europepmc/webservices/rest/search?query=${encodeURIComponent(query)}&format=json&resultType=core&pageSize=1`,
    signal,
  )
  const hit = payload?.resultList?.result?.[0]
  if (hit?.pmcid === undefined) return []
  const base = `https://www.ncbi.nlm.nih.gov/pmc/articles/${hit.pmcid}/`
  return [
    copyOf('europepmc', {
      host: 'repository',
      version: 'published',
      licence: hit.license ?? undefined,
      pdfUrl: `${base}pdf/`,
      landingUrl: base,
    }),
  ]
}

/**
 * CORE: aggregator of repository copies. Its v3 API needs an API key, so this
 * source is skipped unless one is configured — without it the call only burns a
 * timeout.
 */
async function fromCore(doi, apiKey, signal) {
  if (apiKey === undefined) return []
  try {
    const response = await fetch(
      `https://api.core.ac.uk/v3/search/works?q=${encodeURIComponent(`doi:"${doi}"`)}&limit=3`,
      {
        headers: { accept: 'application/json', authorization: `Bearer ${apiKey}`, 'user-agent': USER_AGENT },
        signal: withTimeout(signal),
      },
    )
    if (!response.ok) return []
    const payload = await response.json()
    return (payload.results ?? [])
      .filter((work) => typeof work.downloadUrl === 'string')
      .map((work) =>
        copyOf('core', {
          host: 'repository',
          version: 'unknown',
          pdfUrl: work.downloadUrl,
          landingUrl: work.downloadUrl,
        }),
      )
  } catch {
    return []
  }
}

/** Merge copies, one entry per distinct URL, sources accumulated. */
function mergeCopies(groups) {
  const byUrl = new Map()
  for (const copy of groups.flat()) {
    const key = (copy.pdfUrl ?? copy.landingUrl ?? '').replace(/^http:/, 'https:').replace(/\/$/, '').toLowerCase()
    if (key.length === 0) continue
    const existing = byUrl.get(key)
    if (existing === undefined) {
      byUrl.set(key, { ...copy, sources: [copy.source] })
      continue
    }
    if (!existing.sources.includes(copy.source)) existing.sources.push(copy.source)
    if (existing.pdfUrl === undefined && copy.pdfUrl !== undefined) existing.pdfUrl = copy.pdfUrl
    if (existing.licence === '' && copy.licence !== '') existing.licence = copy.licence
    if (existing.version === 'unknown' && copy.version !== 'unknown') existing.version = copy.version
  }
  const hostRank = { publisher: 0, repository: 1, preprint: 2, unknown: 3 }
  return [...byUrl.values()].sort((a, b) => {
    const rank = (hostRank[a.host] ?? 3) - (hostRank[b.host] ?? 3)
    if (rank !== 0) return rank
    return (b.pdfUrl === undefined ? 0 : 1) - (a.pdfUrl === undefined ? 0 : 1)
  })
}

/**
 * Resolve every legal free copy for one identifier.
 * @param config - plugin config row (`oaEmail` feeds the Unpaywall polite pool).
 * @param identifier - output of {@link parseIdentifier}.
 * @param signal - cancellation from the tool call.
 */
export async function resolveOpenAccess(config, identifier, signal) {
  const email = typeof config?.oaEmail === 'string' && config.oaEmail.includes('@') ? config.oaEmail : undefined
  const doi = identifier.doi
  if (doi === undefined && identifier.kind !== 'pmcid' && identifier.kind !== 'pmid') {
    // arXiv only: point straight at the entry.
    if (identifier.kind === 'arxiv') {
      return {
        title: undefined,
        copies: [
          copyOf('arxiv', {
            host: 'preprint',
            version: 'submitted',
            pdfUrl: `https://arxiv.org/pdf/${identifier.arxivId}`,
            landingUrl: `https://arxiv.org/abs/${identifier.arxivId}`,
          }),
        ],
      }
    }
    return { title: undefined, copies: [] }
  }

  const coreApiKey = typeof config?.coreApiKey === 'string' && config.coreApiKey.length > 0 ? config.coreApiKey : undefined
  const jobs = []
  if (doi !== undefined) {
    jobs.push(
      fromUnpaywall(doi, email, signal),
      fromOpenAlex(doi, signal),
      fromSemanticScholar(doi, signal),
      fromCore(doi, coreApiKey, signal),
    )
  }
  jobs.push(fromEuropePmc(identifier, signal))
  const settled = await Promise.all(jobs.map((job) => job.catch(() => [])))

  const groups = settled.map((entry) => (Array.isArray(entry) ? entry : (entry.copies ?? [])))
  const title = settled.map((entry) => (Array.isArray(entry) ? undefined : entry.title)).find((value) => typeof value === 'string')
  return { title, copies: mergeCopies(groups) }
}

/** Render the resolver result as model-facing text. */
export function renderOpenAccess(identifier, result) {
  const label = identifier.doi ?? identifier.pmcid ?? identifier.pmid ?? identifier.arxivId
  const lines = []
  if (result.title !== undefined) lines.push(result.title)
  lines.push(`Identifier: ${label}`)
  if (result.copies.length === 0) {
    lines.push('')
    lines.push('No open-access copy found. This work is probably behind a subscription:')
    lines.push('- request it through your library\u2019s document delivery (interlibrary loan),')
    lines.push('- or ask the corresponding author for the accepted manuscript,')
    lines.push('- or open it through an institutional subscription you already have.')
    return lines.join('\n')
  }
  lines.push(`${result.copies.length} open-access location(s), publisher copies first:`)
  result.copies.forEach((copy, index) => {
    lines.push('')
    lines.push(`${index + 1}. ${copy.host} · version: ${copy.version}${copy.licence === '' ? '' : ` · ${copy.licence}`}`)
    if (copy.pdfUrl !== undefined) lines.push(`   PDF: ${copy.pdfUrl}`)
    if (copy.landingUrl !== undefined && copy.landingUrl !== copy.pdfUrl) lines.push(`   Page: ${copy.landingUrl}`)
    lines.push(`   Found via: ${copy.sources.join(', ')}`)
  })
  lines.push('')
  lines.push('These are legal free copies (publisher OA, repository, or preprint). Download and read them directly.')
  return lines.join('\n')
}

/** Exported for the contract test. */
export const OPEN_ACCESS_SOURCES = ['unpaywall', 'openalex', 'semantic-scholar', 'europepmc', 'core']

/** Default polite-pool address; users should set their own in the plugin config. */
export const DEFAULT_OA_EMAIL = `dsh-free-literature@users.noreply.github.com`
