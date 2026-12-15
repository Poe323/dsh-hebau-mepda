// Elsevier PII 解析桥接：调用插件自带 lib/fulltext.js 的 resolvePii
// 用法: node pii_bridge.mjs <DOI>
import { resolvePii } from './lib/fulltext.js'

const doi = process.argv[2]
if (!doi) {
  console.error('usage: node pii_bridge.mjs <DOI>')
  process.exit(2)
}
try {
  const pii = await resolvePii(doi, undefined)
  console.log(JSON.stringify({ doi, pii: pii || null }))
} catch (err) {
  console.log(JSON.stringify({ doi, pii: null, error: String(err).slice(0, 120) }))
}
