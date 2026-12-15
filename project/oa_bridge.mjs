// OA 解析桥接：调用插件自带 lib/oa.js
// 用法: node oa_bridge.mjs <DOI|PMID|PMCID|arXiv id> [email]
import { parseIdentifier, resolveOpenAccess } from './lib/oa.js'

const raw = process.argv[2]
const email = process.argv[3] || 'dsh-info-assistant@users.noreply.github.com'

if (!raw) {
  console.error('usage: node oa_bridge.mjs <identifier> [email]')
  process.exit(2)
}

const identifier = parseIdentifier(raw)
const result = await resolveOpenAccess({ oaEmail: email }, identifier, undefined)
const copies = (result.copies || [])
  .filter((c) => c.pdfUrl)
  .map((c) => ({ host: c.host, version: c.version, pdfUrl: c.pdfUrl, landingUrl: c.landingUrl, licence: c.licence }))

// 优先级：publisher 的 published 版 > repository 版 > preprint
const rank = (c) => {
  const h = { publisher: 0, repository: 1, preprint: 2, aggregator: 3 }[c.host] ?? 9
  const v = { published: 0, accepted: 1, submitted: 2 }[c.version] ?? 9
  return h * 10 + v
}
copies.sort((a, b) => rank(a) - rank(b))

console.log(JSON.stringify({ title: result.title || null, copies }))
