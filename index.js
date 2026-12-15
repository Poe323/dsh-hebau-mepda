/**
 * dsh-hebau-mepda — free literature search, a download board and a local
 * knowledge base for DeepSeek Harness.
 *
 * Registers five model-facing tools that query public research APIs directly:
 *   free_search_papers  OpenAlex + Crossref + Europe PMC + arXiv, merged and de-duplicated
 *   free_get_paper      one paper's metadata plus its free full-text links
 *   free_read_paper     open-access full text (JATS XML) from Europe PMC
 *   free_find_oa        every legal open-access copy, resolved across five sources
 *   free_get_fulltext   publisher-gated Elsevier full text through a campus WebVPN
 *
 * No API key, no account, and no credit accounting is involved.
 *
 * @module dsh-free-literature
 */
import { fetchFulltext } from './lib/fulltext.js'
import { archiveTool, boardTool, kbTool } from './lib/board.js'
import { DEFAULT_OA_EMAIL, parseIdentifier, renderOpenAccess, resolveOpenAccess } from './lib/oa.js'
import { apply as applyLitLayers } from './lib/lit-layers.js'
import { apply as applyStructRead } from './struct-read/index.js'
import { apply as applyOcrSuite } from './ocr-suite/index.js'
import { apply as applyMultiomics } from './multiomics/lib/index.js'
import { apply as applyReportFormat } from './report-format/index.js'
import { apply as applyDeliverableReview } from './deliverable-review/index.js'
import { ensureWorkspace, resolvePython } from './lib/workspace.js'
import { literatureDoctorTool } from './lib/doctor.js'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))

/** Cordis plugin name used by loader diagnostics. */
export const name = 'literature'

/** Services required before `apply` runs. */
export const inject = ['tools', 'systemPrompt', 'workingDirectory']

const VERSION = '2.0.0'
const USER_AGENT = `dsh-free-literature/${VERSION} (DeepSeek Harness plugin)`
const SOURCES = ['openalex', 'crossref', 'europepmc', 'arxiv']
const DEFAULT_MAX_RESULTS = 10
const HARD_MAX_RESULTS = 50
const DEFAULT_ABSTRACT_CHARS = 400
const DEFAULT_READ_CHARS = 60_000
const HARD_READ_CHARS = 120_000
const REQUEST_TIMEOUT_MS = 25_000
const ABSTRACT_LIMIT_CHARS = 1_200

/* -------------------------------------------------------------------------- */
/* text and identity helpers                                                  */
/* -------------------------------------------------------------------------- */

/** Collapse whitespace and trim; non-strings become an empty string. */
function clean(value) {
  return typeof value === 'string' ? value.replace(/\s+/g, ' ').trim() : ''
}

/** Decode the XML entities used by arXiv and Crossref markup. */
function decodeEntities(value) {
  return String(value)
    .replace(/&lt;/g, '<')
    .replace(/&gt;/g, '>')
    .replace(/&quot;/g, '"')
    .replace(/&apos;/g, "'")
    .replace(/&#x([0-9a-f]+);/gi, (_, hex) => String.fromCodePoint(Number.parseInt(hex, 16)))
    .replace(/&#(\d+);/g, (_, num) => String.fromCodePoint(Number.parseInt(num, 10)))
    .replace(/&amp;/g, '&')
}

/** Remove markup tags, decode entities, and collapse whitespace. */
function stripMarkup(value) {
  if (typeof value !== 'string') return ''
  return clean(decodeEntities(value.replace(/<[^>]*>/g, ' ')))
}

/** Normalize a DOI to its bare lowercase form. */
function normalizeDoi(raw) {
  if (typeof raw !== 'string') return ''
  return raw
    .trim()
    .replace(/^https?:\/\/(?:dx\.)?doi\.org\//i, '')
    .replace(/^doi:\s*/i, '')
    .replace(/[.,;)\]]+$/, '')
    .toLowerCase()
}

/** A stable comparison form for titles: letters, digits, and CJK only. */
function normalizeTitle(raw) {
  return clean(raw)
    .toLowerCase()
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .replace(/[^a-z0-9\u3400-\u9fff]+/g, ' ')
    .trim()
}

/** Truncate on a word boundary and mark the cut. */
function truncate(value, limit) {
  const text = clean(value)
  if (limit <= 0 || text.length <= limit) return text
  const cut = text.slice(0, limit)
  const space = cut.lastIndexOf(' ')
  const body = space > limit * 0.6 ? cut.slice(0, space) : cut
  return `${body}…`
}

/** Render an author list, eliding the tail. */
function authorsLine(authors, max = 6) {
  const list = Array.isArray(authors) ? authors.filter((author) => typeof author === 'string' && author.length > 0) : []
  if (list.length === 0) return ''
  if (list.length <= max) return list.join(', ')
  return `${list.slice(0, max).join(', ')}, et al. (${list.length} authors)`
}

/** Add a value to a string array when absent. */
function appendUnique(list, value) {
  if (typeof value !== 'string' || value.length === 0) return list
  return list.includes(value) ? list : [...list, value]
}

/* -------------------------------------------------------------------------- */
/* argument validation                                                        */
/* -------------------------------------------------------------------------- */

/** Reject a non-object argument payload. */
function assertArgs(args) {
  if (args === undefined || args === null) return {}
  if (typeof args !== 'object' || Array.isArray(args)) throw new Error('arguments must be a JSON object')
  return args
}

/** Read a bounded string argument. */
function readString(args, key, options = {}) {
  const { required = false, maxLength = 400 } = options
  const raw = args[key]
  if (raw === undefined || raw === null) {
    if (required) throw new Error(`"${key}" is required`)
    return undefined
  }
  if (typeof raw !== 'string') throw new Error(`"${key}" must be a string`)
  const value = raw.trim()
  if (value.length === 0) {
    if (required) throw new Error(`"${key}" must not be empty`)
    return undefined
  }
  if (value.length > maxLength) throw new Error(`"${key}" must be at most ${maxLength} characters`)
  return value
}

/** Read a bounded integer argument. */
function readInteger(args, key, options = {}) {
  const { min = Number.MIN_SAFE_INTEGER, max = Number.MAX_SAFE_INTEGER, fallback } = options
  const raw = args[key]
  if (raw === undefined || raw === null) return fallback
  const value = typeof raw === 'number' ? raw : Number.parseInt(String(raw), 10)
  if (!Number.isInteger(value)) throw new Error(`"${key}" must be an integer`)
  if (value < min || value > max) throw new Error(`"${key}" must be between ${min} and ${max}`)
  return value
}

/** Read a boolean argument. */
function readBoolean(args, key, fallback) {
  const raw = args[key]
  if (raw === undefined || raw === null) return fallback
  if (typeof raw !== 'boolean') throw new Error(`"${key}" must be a boolean`)
  return raw
}

/** Read an allowlisted string-array argument. */
function readEnumArray(args, key, allowed, fallback) {
  const raw = args[key]
  if (raw === undefined || raw === null || (Array.isArray(raw) && raw.length === 0)) return fallback
  if (!Array.isArray(raw)) throw new Error(`"${key}" must be an array of strings`)
  const values = []
  for (const entry of raw) {
    if (typeof entry !== 'string') throw new Error(`"${key}" must contain only strings`)
    const value = entry.trim().toLowerCase()
    if (!allowed.includes(value)) throw new Error(`"${key}" accepts only: ${allowed.join(', ')}`)
    if (!values.includes(value)) values.push(value)
  }
  return values
}

/* -------------------------------------------------------------------------- */
/* HTTP                                                                       */
/* -------------------------------------------------------------------------- */

/** Bound a request by both the caller's cancellation and a hard timeout. */
function requestSignal(signal) {
  const timeout = AbortSignal.timeout(REQUEST_TIMEOUT_MS)
  if (signal === undefined || signal === null) return timeout
  if (typeof AbortSignal.any === 'function') return AbortSignal.any([signal, timeout])
  return timeout
}

/** Describe a failed request without leaking a stack. */
function describeFetchError(error, url) {
  const reason = error instanceof Error ? error.message : String(error)
  const host = (() => {
    try {
      return new URL(url).host
    } catch {
      return url
    }
  })()
  if (error && typeof error === 'object' && error.name === 'AbortError') {
    return `${host} did not answer within ${Math.round(REQUEST_TIMEOUT_MS / 1000)}s`
  }
  return `${host}: ${reason}`
}

/** Fetch a URL and parse the JSON body, failing with a readable message. */
async function fetchJson(url, signal, headers = {}) {
  let response
  try {
    response = await fetch(url, {
      headers: { accept: 'application/json', 'user-agent': USER_AGENT, ...headers },
      signal: requestSignal(signal),
    })
  } catch (error) {
    throw new Error(`request failed (${describeFetchError(error, url)})`)
  }
  if (!response.ok) throw new Error(`${new URL(url).host} answered HTTP ${response.status}`)
  try {
    return await response.json()
  } catch {
    throw new Error(`${new URL(url).host} returned a body that is not JSON`)
  }
}

/** Fetch a URL and return its text body. */
async function fetchText(url, signal, accept = '*/*') {
  let response
  try {
    response = await fetch(url, {
      headers: { accept, 'user-agent': USER_AGENT },
      signal: requestSignal(signal),
    })
  } catch (error) {
    throw new Error(`request failed (${describeFetchError(error, url)})`)
  }
  if (!response.ok) throw new Error(`${new URL(url).host} answered HTTP ${response.status}`)
  return response.text()
}

/* -------------------------------------------------------------------------- */
/* source adapters: each returns an array of normalized records               */
/* -------------------------------------------------------------------------- */

/** Rebuild an abstract string from OpenAlex's inverted index. */
function abstractFromInvertedIndex(index) {
  if (index === null || typeof index !== 'object' || Array.isArray(index)) return ''
  const words = []
  for (const [word, positions] of Object.entries(index)) {
    if (!Array.isArray(positions)) continue
    for (const position of positions) {
      if (Number.isInteger(position) && position >= 0) words[position] = word
    }
  }
  return clean(words.filter((word) => typeof word === 'string').join(' '))
}

/** Search OpenAlex (free, no key; a shared anonymous daily budget applies). */
async function searchOpenAlex(query, options, signal) {
  const params = new URLSearchParams({
    search: query,
    'per-page': String(options.perSource),
    select:
      'id,doi,title,display_name,publication_year,publication_date,authorships,primary_location,best_oa_location,open_access,cited_by_count,abstract_inverted_index,type',
  })
  const filters = []
  if (options.yearFrom !== undefined) filters.push(`from_publication_date:${options.yearFrom}-01-01`)
  if (options.yearTo !== undefined) filters.push(`to_publication_date:${options.yearTo}-12-31`)
  if (options.openAccessOnly) filters.push('is_oa:true')
  if (filters.length > 0) params.set('filter', filters.join(','))
  const payload = await fetchJson(`https://api.openalex.org/works?${params.toString()}`, signal)
  const items = Array.isArray(payload?.results) ? payload.results : []
  return items.map((work) => {
    const doi = normalizeDoi(work?.doi)
    const best = work?.best_oa_location ?? null
    const primary = work?.primary_location ?? null
    return {
      source: 'openalex',
      sources: ['openalex'],
      title: clean(work?.title || work?.display_name),
      authors: Array.isArray(work?.authorships)
        ? work.authorships.map((entry) => clean(entry?.author?.display_name)).filter(Boolean)
        : [],
      year: Number.isInteger(work?.publication_year) ? work.publication_year : undefined,
      venue: clean(primary?.source?.display_name) || undefined,
      doi: doi || undefined,
      url: doi ? `https://doi.org/${doi}` : clean(work?.id) || undefined,
      oaUrl: clean(best?.pdf_url) || clean(best?.landing_page_url) || clean(work?.open_access?.oa_url) || undefined,
      isOa: work?.open_access?.is_oa === true,
      citations: Number.isInteger(work?.cited_by_count) ? work.cited_by_count : undefined,
      type: clean(work?.type) || undefined,
      abstract: abstractFromInvertedIndex(work?.abstract_inverted_index) || undefined,
    }
  })
}

/** Search Crossref (free, no key; publisher metadata for all disciplines). */
async function searchCrossref(query, options, signal) {
  const params = new URLSearchParams({ query, rows: String(options.perSource), sort: 'relevance' })
  const filters = []
  if (options.yearFrom !== undefined) filters.push(`from-pub-date:${options.yearFrom}-01-01`)
  if (options.yearTo !== undefined) filters.push(`until-pub-date:${options.yearTo}-12-31`)
  if (filters.length > 0) params.set('filter', filters.join(','))
  const payload = await fetchJson(`https://api.crossref.org/works?${params.toString()}`, signal)
  const items = Array.isArray(payload?.message?.items) ? payload.message.items : []
  return items.map((item) => {
    const doi = normalizeDoi(item?.DOI)
    const title = clean(Array.isArray(item?.title) ? item.title[0] : item?.title)
    const year = item?.issued?.['date-parts']?.[0]?.[0]
    return {
      source: 'crossref',
      sources: ['crossref'],
      title,
      authors: Array.isArray(item?.author)
        ? item.author
            .map((author) => clean([author?.given, author?.family].filter(Boolean).join(' ')) || clean(author?.name))
            .filter(Boolean)
        : [],
      year: Number.isInteger(year) ? year : undefined,
      venue: clean(Array.isArray(item?.['container-title']) ? item['container-title'][0] : undefined) || undefined,
      doi: doi || undefined,
      url: doi ? `https://doi.org/${doi}` : clean(item?.URL) || undefined,
      oaUrl: Array.isArray(item?.link) ? clean(item.link.find((entry) => entry?.content_type === 'application/pdf')?.URL) || undefined : undefined,
      isOa: false,
      citations: Number.isInteger(item?.['is-referenced-by-count']) ? item['is-referenced-by-count'] : undefined,
      type: clean(item?.type) || undefined,
      abstract: stripMarkup(item?.abstract) || undefined,
    }
  })
}

/** Search Europe PMC (free, no key; life sciences and preprints). */
async function searchEuropePmc(query, options, signal) {
  let search = query
  const from = options.yearFrom
  const to = options.yearTo
  if (from !== undefined || to !== undefined) {
    search = `(${query}) AND (FIRST_PDATE:[${from ?? 1800}-01-01 TO ${to ?? 2100}-12-31])`
  }
  const params = new URLSearchParams({
    query: search,
    format: 'json',
    pageSize: String(options.perSource),
    resultType: 'core',
  })
  const payload = await fetchJson(`https://www.ebi.ac.uk/europepmc/webservices/rest/search?${params.toString()}`, signal)
  const items = Array.isArray(payload?.resultList?.result) ? payload.resultList.result : []
  return items.map((item) => {
    const doi = normalizeDoi(item?.doi)
    const pmid = clean(item?.pmid) || undefined
    const pmcid = clean(item?.pmcid) || undefined
    return {
      source: 'europepmc',
      sources: ['europepmc'],
      title: clean(item?.title),
      authors: clean(item?.authorString) ? clean(item?.authorString).split(',').map((entry) => entry.trim()).filter(Boolean) : [],
      year: Number.isInteger(Number(item?.pubYear)) ? Number(item.pubYear) : undefined,
      venue: clean(item?.journalTitle) || undefined,
      doi: doi || undefined,
      pmid,
      pmcid,
      url: pmcid ? `https://www.ncbi.nlm.nih.gov/pmc/articles/${pmcid}/` : doi ? `https://doi.org/${doi}` : undefined,
      oaUrl: pmcid ? `https://www.ncbi.nlm.nih.gov/pmc/articles/${pmcid}/` : undefined,
      isOa: item?.isOpenAccess === 'Y',
      citations: Number.isInteger(item?.citedByCount) ? item.citedByCount : undefined,
      type: clean(item?.pubType) || undefined,
      abstract: stripMarkup(item?.abstractText) || undefined,
    }
  })
}

/** Strip the `abs/` URL form and any version suffix from an arXiv id. */
function arxivIdFromUrl(url) {
  return clean(url)
    .replace(/^https?:\/\/arxiv\.org\/abs\//, '')
    .replace(/v\d+$/, '')
}

/** Parse an arXiv Atom feed into normalized records. */
function parseArxivFeed(xml) {
  const records = []
  const entryPattern = /<entry>([\s\S]*?)<\/entry>/g
  let match
  while ((match = entryPattern.exec(xml)) !== null) {
    const body = match[1]
    const tag = (tagName) => {
      const found = new RegExp(`<${tagName}[^>]*>([\\s\\S]*?)</${tagName}>`).exec(body)
      return found === null ? '' : decodeEntities(found[1]).trim()
    }
    const title = clean(tag('title'))
    const arxivId = arxivIdFromUrl(tag('id'))
    if (title.length === 0 || arxivId.length === 0) continue
    const authors = []
    const authorPattern = /<author>\s*<name>([^<]+)<\/name>/g
    let authorMatch
    while ((authorMatch = authorPattern.exec(body)) !== null) authors.push(decodeEntities(authorMatch[1]).trim())
    const published = tag('published')
    const year = /^(\d{4})/.exec(published)
    const doi = normalizeDoi(tag('arxiv:doi'))
    records.push({
      source: 'arxiv',
      sources: ['arxiv'],
      title,
      authors,
      year: year === null ? undefined : Number.parseInt(year[1], 10),
      venue: clean(tag('arxiv:journal_ref')) || undefined,
      doi: doi || undefined,
      arxivId,
      url: `https://arxiv.org/abs/${arxivId}`,
      oaUrl: `https://arxiv.org/pdf/${arxivId}`,
      isOa: true,
      type: 'preprint',
      abstract: clean(tag('summary')) || undefined,
    })
  }
  return records
}

/** Search arXiv (free, no key; preprints in every supported field). */
async function searchArxiv(query, options, signal) {
  const nativeSyntax = /(?:\b[a-z_]+:|\b(?:AND|OR|ANDNOT)\b|[()[\]])/i.test(query)
  let search = nativeSyntax
    ? query
    : (query.match(/"[^"\n]+"|\S+/g) ?? []).map((term) => `all:${term}`).join(' AND ')
  if (options.yearFrom !== undefined) {
    search = `(${search}) AND submittedDate:[${options.yearFrom}01010000 TO 999912312359]`
  }
  const params = new URLSearchParams({
    search_query: search,
    start: '0',
    max_results: String(options.perSource),
    sortBy: 'relevance',
    sortOrder: 'descending',
  })
  const xml = await fetchText(`https://export.arxiv.org/api/query?${params.toString()}`, signal, 'application/atom+xml')
  const records = parseArxivFeed(xml)
  if (options.yearTo !== undefined) {
    return records.filter((record) => record.year === undefined || record.year <= options.yearTo)
  }
  return records
}

/** Dispatch one source by name. */
function searchSource(source, query, options, signal) {
  switch (source) {
    case 'openalex':
      return searchOpenAlex(query, options, signal)
    case 'crossref':
      return searchCrossref(query, options, signal)
    case 'europepmc':
      return searchEuropePmc(query, options, signal)
    case 'arxiv':
      return searchArxiv(query, options, signal)
    default:
      return Promise.reject(new Error(`unknown source "${source}"`))
  }
}

/* -------------------------------------------------------------------------- */
/* merging                                                                    */
/* -------------------------------------------------------------------------- */

const MERGE_FIELDS = ['title', 'venue', 'doi', 'pmid', 'pmcid', 'arxivId', 'oaUrl', 'abstract', 'type', 'url']

/** Identity keys used to join the same paper across sources. */
function identityKeys(record) {
  const keys = []
  if (record.doi) keys.push(`doi:${normalizeDoi(record.doi)}`)
  if (record.pmid) keys.push(`pmid:${record.pmid}`)
  if (record.arxivId) keys.push(`arxiv:${record.arxivId}`)
  const title = normalizeTitle(record.title)
  if (title.length >= 24) keys.push(`title:${title}`)
  return keys
}

/** Fold a duplicate record into the record kept for that paper. */
function mergeInto(target, extra) {
  for (const source of extra.sources ?? [extra.source]) {
    if (typeof source === 'string') target.sources = appendUnique(target.sources ?? [target.source], source)
  }
  for (const field of MERGE_FIELDS) {
    if (!target[field] && extra[field]) target[field] = extra[field]
  }
  if (!target.isOa && extra.isOa) target.isOa = true
  if (!Number.isInteger(target.citations) || (Number.isInteger(extra.citations) && extra.citations > target.citations)) {
    if (Number.isInteger(extra.citations)) target.citations = extra.citations
  }
  if (!target.year && extra.year) target.year = extra.year
  if ((target.authors?.length ?? 0) === 0 && (extra.authors?.length ?? 0) > 0) target.authors = extra.authors
  if ((target.abstract ?? '').length < (extra.abstract ?? '').length) target.abstract = extra.abstract
}

/**
 * Detect supplementary-material entries, which Crossref lists as works but
 * which are not papers.
 */
function isSupplementaryRecord(record) {
  if (record.type === 'component') return true
  const doi = record.doi ?? ''
  return /[./](?:s|t)\d{3,}$/i.test(doi)
}

/**
 * Interleave per-source relevance order, then de-duplicate across sources so
 * every source contributes its best hit before any source repeats.
 */
function mergeBatches(batches) {
  const ordered = []
  const depth = batches.reduce((max, batch) => Math.max(max, batch.length), 0)
  for (let index = 0; index < depth; index += 1) {
    for (const batch of batches) {
      if (batch[index] !== undefined) ordered.push(batch[index])
    }
  }
  const seen = new Map()
  const merged = []
  for (const record of ordered) {
    if (typeof record.title !== 'string' || record.title.length === 0) continue
    if (isSupplementaryRecord(record)) continue
    const keys = identityKeys(record)
    const hit = keys.map((key) => seen.get(key)).find((candidate) => candidate !== undefined)
    if (hit !== undefined) {
      mergeInto(hit, record)
      for (const key of identityKeys(hit)) seen.set(key, hit)
      continue
    }
    merged.push(record)
    for (const key of keys) seen.set(key, record)
  }
  return merged
}

/* -------------------------------------------------------------------------- */
/* rendering                                                                  */
/* -------------------------------------------------------------------------- */

/** One compact block of identifiers for a record. */
function identifierLine(record) {
  const parts = []
  if (record.doi) parts.push(`DOI ${record.doi}`)
  if (record.pmid) parts.push(`PMID ${record.pmid}`)
  if (record.pmcid) parts.push(`PMCID ${record.pmcid}`)
  if (record.arxivId) parts.push(`arXiv ${record.arxivId}`)
  return parts.join(' · ')
}

/** Render a merged search page as model-facing text. */
function renderSearch(response, abstractChars) {
  const lines = []
  const failures = response.failures ?? []
  const sourceNote =
    failures.length === 0
      ? `sources: ${response.sources.join(', ')} (free, no API key)`
      : `sources: ${response.sources.join(', ')} (free, no API key; unavailable: ${failures.map((failure) => failure.source).join(', ')})`
  lines.push(`Free literature search — query "${response.query}"`)
  lines.push(`${response.results.length} paper(s) shown · ${sourceNote}`)
  if (response.results.length === 0) {
    lines.push('')
    lines.push('No paper matched. Try fewer or broader keywords, drop the year bounds, or turn off open_access_only.')
    if (failures.length > 0) {
      for (const failure of failures) lines.push(`- ${failure.source} failed: ${failure.message}`)
    }
    return lines.join('\n')
  }
  response.results.forEach((record, index) => {
    lines.push('')
    lines.push(`${index + 1}. ${record.title}`)
    const meta = []
    if (record.authors?.length) meta.push(`Authors: ${authorsLine(record.authors)}`)
    if (record.year) meta.push(`Year: ${record.year}`)
    if (record.venue) meta.push(`Venue: ${record.venue}`)
    if (Number.isInteger(record.citations)) meta.push(`Cited by: ${record.citations}`)
    if (record.type) meta.push(`Type: ${record.type}`)
    if (meta.length > 0) lines.push(`   ${meta.join(' | ')}`)
    const ids = identifierLine(record)
    if (ids) lines.push(`   ${ids}`)
    if (record.isOa) lines.push(`   Open access: yes${record.oaUrl ? ` — ${record.oaUrl}` : ''}`)
    else if (record.oaUrl) lines.push(`   Free copy: ${record.oaUrl}`)
    else lines.push('   Open access: no free full text found')
    if ((record.sources?.length ?? 0) > 1) lines.push(`   Found in: ${record.sources.join(', ')}`)
    if (abstractChars > 0 && record.abstract) lines.push(`   Abstract: ${truncate(record.abstract, abstractChars)}`)
  })
  if (failures.length > 0) {
    lines.push('')
    for (const failure of failures) lines.push(`- ${failure.source} failed: ${failure.message}`)
  }
  lines.push('')
  lines.push('Next: call free_get_paper with a DOI/PMID/arXiv id for details, or free_read_paper for open-access full text.')
  return lines.join('\n')
}

/** Render one paper record plus full-text links. */
function renderPaper(record, abstractChars, extras) {
  const lines = []
  lines.push(record.title)
  if (record.authors?.length) lines.push(`Authors: ${authorsLine(record.authors, 12)}`)
  const meta = []
  if (record.year) meta.push(`Year: ${record.year}`)
  if (record.venue) meta.push(`Venue: ${record.venue}`)
  if (record.type) meta.push(`Type: ${record.type}`)
  if (Number.isInteger(record.citations)) meta.push(`Cited by: ${record.citations}`)
  if (meta.length > 0) lines.push(meta.join(' | '))
  const ids = identifierLine(record)
  if (ids) lines.push(ids)
  if (record.url) lines.push(`Landing page: ${record.url}`)
  lines.push(`Open access: ${record.isOa ? 'yes' : 'no free full text found'}`)
  if (record.oaUrl) lines.push(`Free full text: ${record.oaUrl}`)
  for (const link of extras ?? []) lines.push(link)
  if (abstractChars > 0 && record.abstract) {
    lines.push('')
    lines.push(`Abstract: ${truncate(record.abstract, abstractChars)}`)
  }
  return lines.join('\n')
}

/* -------------------------------------------------------------------------- */
/* one-paper lookup                                                           */
/* -------------------------------------------------------------------------- */

/** Classify a user-supplied paper identifier. */
function classifyIdentifier(raw) {
  const value = clean(raw).replace(/^arxiv:/i, '').replace(/^doi:\s*/i, '')
  const doi = normalizeDoi(value)
  if (/^10\.\d{4,9}\/\S+$/.test(doi)) return { kind: 'doi', value: doi }
  const openalex = /(?:https?:\/\/openalex\.org\/)?(W\d{4,})$/.exec(value)
  if (openalex !== null) return { kind: 'openalex', value: openalex[1] }
  const pmcid = /(?:PMC)?(\d{5,9})$/i.exec(value)
  if (/^PMC\d+/i.test(value) && pmcid !== null) return { kind: 'pmcid', value: `PMC${pmcid[1]}` }
  if (/^\d{6,9}$/.test(value)) return { kind: 'pmid', value }
  if (/^([a-z-]+(\.[A-Z]{2})?\/\d{7}|\d{4}\.\d{4,5})(v\d+)?$/i.test(value)) return { kind: 'arxiv', value }
  if (/^https?:\/\//i.test(value)) {
    const abs = /arxiv\.org\/abs\/(.+)$/i.exec(value)
    if (abs !== null) return { kind: 'arxiv', value: arxivIdFromUrl(abs[1]) }
  }
  throw new Error(`"${raw}" is not a DOI, PMID, PMCID, arXiv id, or OpenAlex id`)
}

/** Fetch a single paper from the source that owns its identifier. */
async function lookupPaper(identifier, signal) {
  if (identifier.kind === 'doi') {
    try {
      const payload = await fetchJson(`https://api.openalex.org/works/https://doi.org/${encodeURIComponent(identifier.value)}`, signal)
      const [record] = await searchOpenAlexByWork(payload)
      if (record !== undefined) return record
    } catch (error) {
      // Fall through to Crossref when OpenAlex does not know the DOI.
      const fallback = await lookupCrossrefDoi(identifier.value, signal)
      if (fallback !== undefined) return fallback
      throw error
    }
    const fallback = await lookupCrossrefDoi(identifier.value, signal)
    if (fallback !== undefined) return fallback
    throw new Error(`no metadata found for DOI ${identifier.value}`)
  }
  if (identifier.kind === 'openalex') {
    const payload = await fetchJson(`https://api.openalex.org/works/${encodeURIComponent(identifier.value)}`, signal)
    const [record] = await searchOpenAlexByWork(payload)
    if (record === undefined) throw new Error(`OpenAlex work ${identifier.value} has no usable metadata`)
    return record
  }
  if (identifier.kind === 'pmid' || identifier.kind === 'pmcid') {
    const query = identifier.kind === 'pmid' ? `EXT_ID:${identifier.value} AND SRC:MED` : `PMCID:${identifier.value}`
    const [record] = await searchEuropePmc(query, { perSource: 1 }, signal)
    if (record === undefined) throw new Error(`Europe PMC has no record for ${identifier.kind} ${identifier.value}`)
    return record
  }
  if (identifier.kind === 'arxiv') {
    const params = new URLSearchParams({ id_list: identifier.value, max_results: '1' })
    const xml = await fetchText(`https://export.arxiv.org/api/query?${params.toString()}`, signal, 'application/atom+xml')
    const [record] = parseArxivFeed(xml)
    if (record === undefined) throw new Error(`arXiv has no entry ${identifier.value}`)
    return record
  }
  throw new Error(`unsupported identifier kind "${identifier.kind}"`)
}

/** Normalize one OpenAlex work payload using the shared search adapter. */
async function searchOpenAlexByWork(payload) {
  const records = []
  const work = payload
  if (work === null || typeof work !== 'object') return records
  const doi = normalizeDoi(work.doi)
  const best = work.best_oa_location ?? null
  const primary = work.primary_location ?? null
  records.push({
    source: 'openalex',
    sources: ['openalex'],
    title: clean(work.title || work.display_name),
    authors: Array.isArray(work.authorships)
      ? work.authorships.map((entry) => clean(entry?.author?.display_name)).filter(Boolean)
      : [],
    year: Number.isInteger(work.publication_year) ? work.publication_year : undefined,
    venue: clean(primary?.source?.display_name) || undefined,
    doi: doi || undefined,
    url: doi ? `https://doi.org/${doi}` : clean(work.id) || undefined,
    oaUrl: clean(best?.pdf_url) || clean(best?.landing_page_url) || clean(work.open_access?.oa_url) || undefined,
    isOa: work.open_access?.is_oa === true,
    citations: Number.isInteger(work.cited_by_count) ? work.cited_by_count : undefined,
    type: clean(work.type) || undefined,
    abstract: abstractFromInvertedIndex(work.abstract_inverted_index) || undefined,
  })
  return records
}

/** Look up one DOI through Crossref as a metadata fallback. */
async function lookupCrossrefDoi(doi, signal) {
  try {
    const payload = await fetchJson(`https://api.crossref.org/works/${encodeURIComponent(doi)}`, signal)
    const item = payload?.message
    if (item === null || typeof item !== 'object') return undefined
    const year = item?.issued?.['date-parts']?.[0]?.[0]
    return {
      source: 'crossref',
      sources: ['crossref'],
      title: clean(Array.isArray(item?.title) ? item.title[0] : item?.title),
      authors: Array.isArray(item?.author)
        ? item.author
            .map((author) => clean([author?.given, author?.family].filter(Boolean).join(' ')) || clean(author?.name))
            .filter(Boolean)
        : [],
      year: Number.isInteger(year) ? year : undefined,
      venue: clean(Array.isArray(item?.['container-title']) ? item['container-title'][0] : undefined) || undefined,
      doi,
      url: `https://doi.org/${doi}`,
      isOa: false,
      citations: Number.isInteger(item?.['is-referenced-by-count']) ? item['is-referenced-by-count'] : undefined,
      type: clean(item?.type) || undefined,
      abstract: stripMarkup(item?.abstract) || undefined,
    }
  } catch {
    return undefined
  }
}

/* -------------------------------------------------------------------------- */
/* full text                                                                  */
/* -------------------------------------------------------------------------- */

/** Turn a JATS XML full text into readable plain text. */
function jatsToText(xml) {
  const render = (fragment) =>
    decodeEntities(
      fragment
        .replace(/<xref[^>]*>[\s\S]*?<\/xref>/gi, '')
        .replace(/<\/(?:p|title|sec|abstract|list-item|article-title|caption|label|table-wrap)>/gi, '\n')
        .replace(/<br\s*\/?>/gi, '\n')
        .replace(/<[^>]*>/g, ' '),
    )
      .replace(/[ \t\u00a0]+/g, ' ')
      .replace(/\s*\n\s*/g, '\n')
      .replace(/\n{3,}/g, '\n\n')
      .trim()
  const titleMatch = /<article-title[^>]*>([\s\S]*?)<\/article-title>/i.exec(xml)
  const abstractMatch = /<abstract[^>]*>([\s\S]*?)<\/abstract>/i.exec(xml)
  const bodyMatch = /<body[^>]*>([\s\S]*?)<\/body>/i.exec(xml)
  const title = titleMatch === null ? '' : render(titleMatch[1])
  const abstract = abstractMatch === null ? '' : render(abstractMatch[1]).slice(0, 4_000)
  const body = bodyMatch === null ? '' : render(bodyMatch[1])
  const pieces = []
  if (title.length > 0) pieces.push(title)
  if (abstract.length > 0) pieces.push(`ABSTRACT: ${abstract}`)
  if (body.length > 0) pieces.push(body)
  if (pieces.length === 0) return render(xml.replace(/<journal-meta[\s\S]*?<\/journal-meta>/i, ' '))
  return pieces.join('\n\n')
}

/** Resolve an identifier to the Europe PMC record that carries its PMCID. */
async function resolvePmcRecord(identifier, signal) {
  const query =
    identifier.kind === 'pmcid'
      ? `PMCID:${identifier.value}`
      : identifier.kind === 'pmid'
        ? `EXT_ID:${identifier.value} AND SRC:MED`
        : identifier.kind === 'doi'
          ? `DOI:"${identifier.value}"`
          : undefined
  if (query === undefined) return { pmcid: undefined, record: undefined }
  const [record] = await searchEuropePmc(query, { perSource: 1 }, signal)
  const pmcid = record?.pmcid ?? (identifier.kind === 'pmcid' ? identifier.value : undefined)
  return { pmcid, record }
}

/**
 * Download open-access full text for a PMCID, trying Europe PMC first and the
 * NCBI E-utilities copy second. Returns readable plain text.
 */
async function fetchPmcFullText(pmcid, signal) {
  const attempts = [
    () =>
      fetchText(
        `https://www.ebi.ac.uk/europepmc/webservices/rest/${encodeURIComponent(pmcid)}/fullTextXML`,
        signal,
        'application/xml',
      ),
  ]
  const numeric = /^PMC(\d+)$/i.exec(pmcid)?.[1]
  if (numeric !== undefined) {
    attempts.push(() =>
      fetchText(
        `https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=pmc&id=${numeric}&retmode=xml`,
        signal,
        'application/xml',
      ),
    )
  }
  const failures = []
  for (const attempt of attempts) {
    try {
      const parsed = jatsToText(await attempt())
      if (parsed.length >= 200) return parsed
      failures.push('the XML carried no article body')
    } catch (error) {
      failures.push(error instanceof Error ? error.message : String(error))
    }
  }
  throw new Error(
    `free full text is unavailable for ${pmcid} (${failures.join('; ')}). Only open-access articles deposited in PMC have free XML full text — call free_get_paper for the free links this paper does have.`,
  )
}

/* -------------------------------------------------------------------------- */
/* tool definitions                                                           */
/* -------------------------------------------------------------------------- */

const PAPER_ID_SCHEMA = {
  type: 'string',
  description: 'A DOI, PMID, PMCID, arXiv id (e.g. 2106.12345), OpenAlex id (e.g. W4232533539), or paper URL.',
}

const SEARCH_PARAMETERS = {
  type: 'object',
  additionalProperties: false,
  required: ['query'],
  properties: {
    query: {
      type: 'string',
      description:
        'Keywords in any language, Chinese or English; separate terms with spaces (e.g. "large language model reasoning", "阿尔茨海默病 早期诊断").',
    },
    sources: {
      type: 'array',
      items: { type: 'string', enum: SOURCES },
      description: 'Free sources to query; defaults to all four: openalex, crossref, europepmc, arxiv.',
    },
    max_results: {
      type: 'integer',
      description: `De-duplicated results to return, default ${DEFAULT_MAX_RESULTS}, max ${HARD_MAX_RESULTS}.`,
    },
    year_from: { type: 'integer', description: 'Earliest publication year, inclusive.' },
    year_to: { type: 'integer', description: 'Latest publication year, inclusive.' },
    open_access_only: {
      type: 'boolean',
      description: 'Keep only results with a free full-text copy (Crossref and arXiv filter weakly here).',
    },
    include_abstract: {
      type: 'boolean',
      description: `Attach abstracts, default true, at most ${DEFAULT_ABSTRACT_CHARS} characters each.`,
    },
  },
}

const SEARCH_OUTPUT_SCHEMA = { type: 'string' }

/** Build the free_search_papers definition. */
function searchTool() {
  return {
    name: 'free_search_papers',
    description:
      'Search free, keyless literature sources in one call: OpenAlex, Crossref, Europe PMC, and arXiv. No API key, no account, and no AI4Scholar credits are spent. Returns merged, de-duplicated papers with authors, year, venue, DOI/PMID/PMCID/arXiv ids, citation counts, open-access full-text links, and abstracts. Use this first for literature discovery, then free_get_paper for one paper and free_read_paper for open-access full text.',
    parameters: SEARCH_PARAMETERS,
    output: {
      schema: SEARCH_OUTPUT_SCHEMA,
      render: (_args, value) => [{ type: 'text', text: value }],
    },
    timeoutMs: 90_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs, exec) {
      const args = assertArgs(rawArgs)
      const query = readString(args, 'query', { required: true, maxLength: 400 })
      const sources = readEnumArray(args, 'sources', SOURCES, SOURCES)
      const maxResults = readInteger(args, 'max_results', { min: 1, max: HARD_MAX_RESULTS, fallback: DEFAULT_MAX_RESULTS })
      const yearFrom = readInteger(args, 'year_from', { min: 1500, max: 2200 })
      const yearTo = readInteger(args, 'year_to', { min: 1500, max: 2200 })
      if (yearFrom !== undefined && yearTo !== undefined && yearFrom > yearTo) {
        throw new Error('"year_from" must not be greater than "year_to"')
      }
      const openAccessOnly = readBoolean(args, 'open_access_only', false)
      const includeAbstract = readBoolean(args, 'include_abstract', true)
      const perSource = Math.min(maxResults, 25)
      const options = { perSource, yearFrom, yearTo, openAccessOnly }
      const settled = await Promise.allSettled(
        sources.map((source) => searchSource(source, query, options, exec?.signal)),
      )
      const batches = []
      const failures = []
      settled.forEach((outcome, index) => {
        if (outcome.status === 'fulfilled') batches.push(outcome.value)
        else failures.push({ source: sources[index], message: outcome.reason instanceof Error ? outcome.reason.message : String(outcome.reason) })
      })
      if (batches.length === 0) {
        const detail = failures.map((failure) => `${failure.source}: ${failure.message}`).join('; ')
        throw new Error(`every source failed (${detail})`)
      }
      let results = mergeBatches(batches)
      if (openAccessOnly) {
        const openAccess = results.filter((record) => record.isOa || Boolean(record.oaUrl))
        results = openAccess
      }
      results = results.slice(0, maxResults)
      const response = { query, sources, results, failures }
      return renderSearch(response, includeAbstract ? DEFAULT_ABSTRACT_CHARS : 0)
    },
  }
}

/** Build the free_get_paper definition. */
function paperTool() {
  return {
    name: 'free_get_paper',
    description:
      'Get one paper from free public sources: its metadata plus every free full-text link available (OpenAlex open-access locations, PMC, arXiv). No API key and no AI4Scholar credits. Accepts a DOI, PMID, PMCID, arXiv id, OpenAlex id, or a paper URL.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['paper_id'],
      properties: {
        paper_id: PAPER_ID_SCHEMA,
        include_abstract: {
          type: 'boolean',
          description: `Attach the abstract, default true, at most ${ABSTRACT_LIMIT_CHARS} characters.`,
        },
      },
    },
    output: {
      schema: { type: 'string' },
      render: (_args, value) => [{ type: 'text', text: value }],
    },
    timeoutMs: 60_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs, exec) {
      const args = assertArgs(rawArgs)
      const paperId = readString(args, 'paper_id', { required: true, maxLength: 300 })
      const includeAbstract = readBoolean(args, 'include_abstract', true)
      const identifier = classifyIdentifier(paperId)
      const record = await lookupPaper(identifier, exec?.signal)
      const extras = []
      const alreadyListed = new Set(record.oaUrl === undefined ? [] : [record.oaUrl])
      const addLink = (label, url) => {
        if (url === undefined || alreadyListed.has(url)) return
        alreadyListed.add(url)
        extras.push(`${label}: ${url}`)
      }
      if (record.pmcid) addLink('Free full text (PMC)', `https://www.ncbi.nlm.nih.gov/pmc/articles/${record.pmcid}/`)
      if (record.arxivId) addLink('Free full text (arXiv)', `https://arxiv.org/pdf/${record.arxivId}`)
      return renderPaper(record, includeAbstract ? ABSTRACT_LIMIT_CHARS : 0, extras)
    },
  }
}

/** Build the free_read_paper definition. */
function readTool() {
  return {
    name: 'free_read_paper',
    description:
      'Read the full text of an open-access paper from Europe PMC, free and keyless. Accepts a PMCID, DOI, or PMID. Returns plain text in slices: pass offset to continue. Only open-access articles deposited in PMC have free full text; for other papers use free_get_paper and open the publisher or repository link yourself.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['paper_id'],
      properties: {
        paper_id: PAPER_ID_SCHEMA,
        offset: {
          type: 'integer',
          description: 'Character offset to start from, default 0; use the returned next offset to continue.',
        },
        max_chars: {
          type: 'integer',
          description: `Characters to return, default ${DEFAULT_READ_CHARS}, max ${HARD_READ_CHARS}.`,
        },
      },
    },
    output: {
      schema: { type: 'string' },
      render: (_args, value) => [{ type: 'text', text: value }],
    },
    timeoutMs: 120_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs, exec) {
      const args = assertArgs(rawArgs)
      const paperId = readString(args, 'paper_id', { required: true, maxLength: 300 })
      const offset = readInteger(args, 'offset', { min: 0, max: 5_000_000, fallback: 0 })
      const maxChars = readInteger(args, 'max_chars', { min: 1, max: HARD_READ_CHARS, fallback: DEFAULT_READ_CHARS })
      const identifier = classifyIdentifier(paperId)
      const { pmcid } = await resolvePmcRecord(identifier, exec?.signal)
      if (pmcid === undefined) {
        throw new Error(
          'no PMCID could be resolved for this identifier. free_read_paper only reads open-access Europe PMC articles; call free_get_paper instead and open the free link it returns.',
        )
      }
      const text = await fetchPmcFullText(pmcid, exec?.signal)
      const slice = text.slice(offset, offset + maxChars)
      const next = offset + slice.length
      const header = `Europe PMC full text · ${pmcid} · ${text.length} characters total`
      const footer =
        next < text.length
          ? `\n\n[slice ${offset}–${next} of ${text.length}; call free_read_paper again with offset=${next} for more]`
          : `\n\n[end of full text]`
      return `${header}\n\n${slice}${footer}`
    },
  }
}

/** Build the free_find_oa definition (legal open-access resolver). */
function oaTool(config) {
  const settings = config ?? {}
  const withEmail = { ...settings, oaEmail: settings.oaEmail ?? DEFAULT_OA_EMAIL }
  return {
    name: 'free_find_oa',
    description:
      'List every legal free copy of one paper \u2014 publisher open access, institutional repository, or preprint \u2014 each with host type, version (published/accepted/submitted), licence and a direct PDF link. Queries Unpaywall, OpenAlex, Semantic Scholar, Europe PMC and CORE together. Free and keyless: only an email in the plugin config feeds the Unpaywall polite pool. Use it when free_get_paper lists no free full text, and before asking a library for document delivery.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['paper_id'],
      properties: {
        paper_id: {
          type: 'string',
          description: 'A DOI, PMID, PMCID (e.g. PMC13202438), or an arXiv id (e.g. 2106.12345).',
        },
      },
    },
    output: {
      schema: { type: 'string' },
      render: (_args, value) => [{ type: 'text', text: value }],
    },
    timeoutMs: 90_000,
    isConcurrencySafe: () => true,
    async execute(rawArgs, exec) {
      const args = assertArgs(rawArgs)
      const paperId = readString(args, 'paper_id', { required: true, maxLength: 300 })
      const identifier = parseIdentifier(paperId)
      const result = await resolveOpenAccess(withEmail, identifier, exec?.signal)
      return renderOpenAccess(identifier, result)
    },
  }
}

/** Build the free_get_fulltext definition (WebVPN full text for Elsevier). */
function fulltextTool(config) {
  const settings = config ?? {}
  return {
    name: 'free_get_fulltext',
    description:
      'Fetch the full text of a subscription Elsevier article through the campus WebVPN, free and keyless. Accepts a DOI or a ScienceDirect PII. A real Edge window opens so the publisher sees a genuine browser, then the PDF is downloaded and its text returned in slices (pass offset to continue); the PDF and a .txt copy are saved under DSH_HOME/free-literature/pdfs. Covers only the collections the institution subscribes to: outside them the article page offers no PDF and the tool says so. Use free_search_papers or free_get_paper first to find candidates; use this when the free full-text link is missing.',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['paper_id'],
      properties: {
        paper_id: {
          type: 'string',
          description:
            'A DOI (e.g. 10.1016/j.foodchem.2026.151990) or a ScienceDirect PII (e.g. S0308814626041506).',
        },
        offset: {
          type: 'integer',
          description: 'Character offset to start from, default 0; use the returned next offset to continue.',
        },
        max_chars: {
          type: 'integer',
          description: `Characters to return, default ${DEFAULT_READ_CHARS}, max ${HARD_READ_CHARS}.`,
        },
      },
    },
    output: {
      schema: { type: 'string' },
      render: (_args, value) => [{ type: 'text', text: value }],
    },
    timeoutMs: 300_000,
    // One shared browser session: never run two of these at once.
    isConcurrencySafe: () => false,
    async execute(rawArgs, exec) {
      const args = assertArgs(rawArgs)
      const paperId = readString(args, 'paper_id', { required: true, maxLength: 300 })
      const offset = readInteger(args, 'offset', { min: 0, max: 5_000_000, fallback: 0 })
      const maxChars = readInteger(args, 'max_chars', { min: 1, max: HARD_READ_CHARS, fallback: DEFAULT_READ_CHARS })
      return fetchFulltext(settings, { paperId, offset, maxChars }, exec?.signal)
    },
  }
}

/**
 * Register the five free literature tools on this plugin's context.
 * @param ctx - plugin context with `tools` ready.
 * @param config - optional row config; `fulltext` settings tune the WebVPN tool.
 */
export function apply(ctx, config) {
  const cfg = config ?? {}
  const workspace = ensureWorkspace({ config: cfg, packageRoot: HERE })
  const pythonPath = cfg.pythonPath || resolvePython(cfg)
  const tempDirectory = ctx.workingDirectory?.defaultDirectory || process.cwd()
  const boardCfg = {
    ...cfg,
    boardDir: workspace.dataDir,
    pythonPath,
    literatureRoot: workspace.libraryRoot,
    pylib: workspace.pylib,
  }
  ctx.tools.register(searchTool())
  ctx.tools.register(paperTool())
  ctx.tools.register(readTool())
  ctx.tools.register(oaTool(cfg))
  ctx.tools.register(fulltextTool(cfg))
  ctx.tools.register(boardTool(boardCfg))
  ctx.tools.register(archiveTool(boardCfg))
  ctx.tools.register(kbTool(boardCfg))
  ctx.tools.register(literatureDoctorTool({ config: cfg, workspace, pythonPath, tempDirectory }))
  applyLitLayers(ctx, {
    litDir: cfg.litDir || join(HERE, 'lit'),
    pythonPath: cfg.litPythonPath || pythonPath,
    configPath: workspace.litConfigPath,
  })
  applyStructRead(ctx, {
    structDir: cfg.structDir || workspace.projectDir,
    pythonPath: cfg.structPythonPath || pythonPath,
    defaultLimit: cfg.defaultLimit ?? 8,
    root: workspace.libraryRoot,
    pylib: workspace.pylib,
  })
  applyOcrSuite(ctx, {
    ocrDir: cfg.ocrDir || workspace.projectDir,
    pythonPath: cfg.ocrPythonPath || pythonPath,
    dpi: cfg.dpi ?? 200,
    workers: cfg.workers ?? 3,
    provider: cfg.provider || 'auto',
    root: workspace.libraryRoot,
    pylib: workspace.pylib,
  })
  applyMultiomics(ctx, {
    dataDirectory: cfg.multiomicsDataDirectory || join(workspace.dataDir, 'omics'),
    rscriptPath: cfg.rscriptPath,
    dpi: cfg.figureDpi,
    baseSize: cfg.figureBaseSize,
    tempDirectory,
  })
  applyReportFormat(ctx, { python: cfg.reportPython || pythonPath || '' })
  applyDeliverableReview(ctx, {
    python: cfg.reviewPython || pythonPath || 'python',
    pythonPath: cfg.reviewPythonPath || '',
    timeoutMs: cfg.reviewTimeoutMs ?? 180000,
  })
}
