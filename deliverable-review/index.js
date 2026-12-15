/**
 * Deliverable review bundle: mechanical checks, number provenance, and an
 * independent-review prompt for academic materials.
 */
import { execFile } from 'node:child_process'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

const HERE = dirname(fileURLToPath(import.meta.url))
const CHECKER = join(HERE, 'scripts', 'check_deliverable.py')
const DEFAULT_TIMEOUT = 180000

export const name = 'deliverable-review'
export const inject = ['tools']

function runChecker(config, args, signal) {
  const python = config.python || process.env.DSH_REVIEW_PYTHON || 'python'
  const env = Object.assign({}, process.env)
  if (config.pythonPath) env.PYTHONPATH = config.pythonPath
  const timeout = Number(config.timeoutMs || DEFAULT_TIMEOUT)
  return new Promise(function (resolve) {
    execFile(python, [CHECKER].concat(args), { timeout: timeout, maxBuffer: 8 * 1024 * 1024, env: env, signal: signal }, function (error, stdout, stderr) {
      resolve({
        code: error ? (typeof error.code === 'number' ? error.code : 1) : 0,
        stdout: stdout || '',
        stderr: stderr || (error ? error.message : ''),
      })
    })
  })
}

function summarize(stdout) {
  const items = []
  let pass = 0
  let warn = 0
  let fail = 0
  const lines = stdout.split(/\r?\n/)
  for (let i = 0; i < lines.length; i += 1) {
    const line = lines[i].trim()
    if (line.indexOf('[PASS]') === 0) { pass += 1; items.push(line) }
    else if (line.indexOf('[WARN]') === 0) { warn += 1; items.push(line) }
    else if (line.indexOf('[FAIL]') === 0) { fail += 1; items.push(line) }
  }
  return { pass: pass, warn: warn, fail: fail, items: items }
}

const CHECK_DESCRIPTION = 'Run the deliverable review checker on one finished .docx or .md file before handing it to the user. '
  + 'It reports placeholders, dangling table or figure references, uncited or phantom references, missing heading styles or table of contents, page-number sections, and with a manifest the mismatch between document numbers and values recomputed from source files. '
  + 'Returns counts plus the item lines; deliver only when ok is true.'

const BRIEF = `Ten-round academic review checklist

Round 1 - Claims vs evidence
- Every conclusion must trace to a result in the document.
- Candidates are not usable methods; in-silico is not validated.
- Unfinished work must be marked as pending, not reported as done.

Round 2 - Reference authenticity
- Every entry must be findable by DOI or volume/page.
- Never fill in volume or page numbers from memory.

Round 3 - Citation coverage and fit
- Every listed reference is cited somewhere; no citation points to a missing entry.
- Each citation must support the sentence it is attached to.

Round 4 - Methods and results closure
- Every element the methods declare (probe, internal standard, software version) has concrete values somewhere.

Round 5 - Change synchronisation
After changing any conclusion, check all five places: Chinese abstract, English abstract, conclusion chapter, figure annotations, table contents.

Round 6 - Data accuracy
- Category counts sum to totals.
- Species and strain attribution matches the sources.
- Units, quantifiers and typography follow the house style.

Round 7 - Argument validity
- No claim inferred from a quantity that does not measure it.
- Single-factor attribution must survive counterexamples in the same data.
- Wording matches the actual state of the work.

Round 8 - Bilingual and provenance
- Chinese and English abstracts carry the same numbers.
- Sequencing, assembly and data ownership are attributed correctly.

Round 9 - Structural usability
- Headings use built-in Heading styles so the table of contents generates.
- Table titles above tables, figure titles below figures, three-line tables.
- Page numbering: cover none, front matter Roman, body Arabic.

Round 10 - Number provenance
For every figure in the text, answer: which file and which command produced it?
Watch for same-symbol different-meaning traps, such as a local panel size reported as a database hit count.

Report at delivery: file path, page count, table/figure/reference counts, checker result, and what manual judgement changed.`

const ROLE_GUIDES = {
  full: `Check, in this order:
1. Numbers: recompute every key figure from the source files and list mismatches.
2. Internal consistency: abstract, results, discussion, conclusion, tables and figures must agree; category counts must sum to totals.
3. Argument: for each claim ask whether the evidence supports it; flag non-sequiturs, single-factor attribution that a counterexample in the data contradicts, and over-claims that treat candidates as validated methods.
4. Citations: every reference must be cited and must support the sentence it is attached to; verify two or three entries against an external database.
5. Methods completeness: every declared element such as probe, internal standard, or software version appears with concrete values.
6. Data provenance: confirm which sample each dataset belongs to; a dataset from another strain or experiment invalidates conclusions drawn from it.`,
  data: `You are a data auditor. Your only scope is numbers, tables, arithmetic and data provenance. Do not comment on writing style, argument structure, or reference formatting; other roles cover those.
1. Dump every cell of every table and verify it against the source files.
2. Extract every number from the abstract, body and conclusion, and trace each one to a file or a command.
3. Check arithmetic: category counts sum to totals; percentages follow from their numerator and denominator; a stated range equals the minimum and maximum of the listed rows.
4. Square the document against its own sources: verify which sample, strain or experiment each dataset belongs to, and flag any figure that came from another sample.
5. Check units and orders of magnitude.
Report only discrepancies: location, document value, source value, nature (miscalculated, mistyped, different source, untraceable), and severity.`,
  argument: `You are an argument reviewer. Your scope is whether each claim is supported by the evidence the document itself presents.
1. For every conclusion in the abstract, discussion and conclusion chapter, locate the supporting result; flag any claim with no supporting result.
2. Flag non-sequiturs: quantities that do not measure what the claim needs them to measure.
3. Flag single-factor attributions that a counterexample elsewhere in the same data contradicts.
4. Flag over-claims: candidates presented as validated methods, in-silico work presented as tested work, hypotheses presented as findings.
5. Check that hedging matches the actual state of the work.
Do not re-derive raw numbers from source files and do not check reference metadata; leave those to the other roles.
Report only discrepancies: location, quoted claim, what the evidence actually supports, and severity.`,
  citation: `You are a citation auditor. Your scope is the reference list and every in-text citation.
1. Every listed reference must be cited in the body; no citation may point to a missing entry.
2. Verify each entry's metadata (authors, title, journal, year, volume, pages, article number, DOI) against CrossRef or OpenAlex and report every mismatch.
3. For each citation, judge whether the cited work actually supports the sentence it is attached to; flag citations whose subject differs from the claim.
4. Flag claims that need a source but carry none.
Do not audit data tables or argument structure.
Report only discrepancies: location, quoted sentence, cited entry, what the source actually says, and severity.`,
}

export function apply(ctx, config) {
  const cfg = config || {}
  ctx.tools.register({
    name: 'deliverable_check',
    description: CHECK_DESCRIPTION,
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['path'],
      properties: {
        path: { type: 'string', description: 'Absolute path of the .docx or .md file to check.' },
        manifest: { type: 'string', description: 'Absolute path of a JSON manifest that maps document numbers to recomputation expressions over source files.' },
      },
    },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        required: ['ok', 'pass', 'warn', 'fail', 'items'],
        properties: {
          ok: { type: 'boolean' },
          pass: { type: 'integer' },
          warn: { type: 'integer' },
          fail: { type: 'integer' },
          items: { type: 'array', items: { type: 'string' } },
        },
      },
      render: function (_args, value) {
        const lines = [(value.ok ? 'PASS' : 'FAIL') + ': ' + value.pass + ' passed, ' + value.warn + ' warned, ' + value.fail + ' failed']
        for (let i = 0; i < value.items.length; i += 1) lines.push(value.items[i])
        return [{ type: 'text', text: lines.join('\n') }]
      },
    },
    async execute(args, exec) {
      const argv = [args.path]
      if (args.manifest) argv.push('--manifest', args.manifest)
      const result = await runChecker(cfg, argv, exec.signal)
      const summary = summarize(result.stdout)
      const ok = result.code === 0 && summary.fail === 0
      if (summary.items.length === 0) {
        summary.items.push('checker produced no parsable output: ' + (result.stderr || '').slice(0, 500))
      }
      return { ok: ok, pass: summary.pass, warn: summary.warn, fail: summary.fail, items: summary.items.slice(-80) }
    },
  })

  ctx.tools.register({
    name: 'deliverable_review_brief',
    description: 'Return the ten-round academic review checklist: what to verify beyond the mechanical checker before delivering a report, paper or dataset.',
    parameters: { type: 'object', additionalProperties: false, properties: {} },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        required: ['text'],
        properties: { text: { type: 'string' } },
      },
      render: function (_args, value) { return [{ type: 'text', text: value.text }] },
    },
    async execute() { return { text: BRIEF } },
  })

  ctx.tools.register({
    name: 'independent_review_prompt',
    description: 'Build a ready-to-send prompt for a fresh-context reviewer subagent. Pick a role so separate reviews cover different ground instead of repeating each other: data (numbers, tables, provenance), argument (claims versus evidence), citation (reference list and citation fit), or full (all six checks).',
    parameters: {
      type: 'object',
      additionalProperties: false,
      required: ['document', 'sources'],
      properties: {
        document: { type: 'string', description: 'Absolute path of the file under review.' },
        sources: { type: 'array', items: { type: 'string' }, description: 'Absolute paths of source data files or directories the reviewer must recompute numbers from.' },
        role: {
          type: 'string',
          enum: ['full', 'data', 'argument', 'citation'],
          description: 'Review scope. Use two different roles for a final submission instead of repeating the same review; defaults to full.',
        },
        python: { type: 'string', description: 'Python executable the reviewer may use to read the document.' },
      },
    },
    output: {
      schema: {
        type: 'object',
        additionalProperties: false,
        required: ['text'],
        properties: { text: { type: 'string' } },
      },
      render: function (_args, value) { return [{ type: 'text', text: value.text }] },
    },
    async execute(args) {
      const python = args.python || cfg.python || 'python'
      const role = args.role || cfg.defaultRole || 'full'
      const guide = ROLE_GUIDES[role] || ROLE_GUIDES.full
      const sources = (args.sources || []).map(function (s) { return '- ' + s }).join('\n')
      const parts = [
        'You are an independent academic reviewer. You did not write this material; do not assume it is correct.',
        'Review role: ' + role,
        '',
        'Document under review: ' + args.document,
        'Source data you must recompute numbers from:',
        sources || '- (none provided: report that provenance could not be verified)',
        '',
        'Use this Python to read the document: ' + python,
        'Do not modify any file. Report findings only.',
        '',
        guide,
        '',
        'For each finding give: location, quoted text, the problem, the evidence, and severity (high, medium, or low).',
        'End with one sentence on whether the document conclusions stand on the evidence provided.',
      ]
      return { text: parts.join('\n') }
    },
  })
}
