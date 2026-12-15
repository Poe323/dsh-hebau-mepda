# Deliverable review

This bundle packages a review process that was developed and debugged over
eleven rounds on a single academic manuscript. Two mechanisms are included: the
mechanical checks a script can decide, and the independent review that catches
what the author cannot see.

## Tools

### deliverable_check

Runs `scripts/check_deliverable.py` against one file.

- For `.docx`: placeholders, table and figure numbering, dangling cross
  references, reference list coverage, heading styles, table-of-contents field,
  page-number sections, and abstract-versus-conclusion number agreement.
- For `.md`: placeholders, dangling references, and reference coverage; style
  and page checks are skipped because Markdown has none.
- With `manifest`: recomputes each mapped number from the source files and
  compares it with the number in the document. The manifest is a JSON file:

```json
{
  "name": "project name",
  "doc": "absolute path of the document",
  "checks": [
    {
      "name": "panel size",
      "pattern": "(\\d+) strains in the panel",
      "source": "panel_meta.tsv line count",
      "compute": "sum(1 for _ in open(r'E:\\data\\panel_meta.tsv', encoding='utf-8'))"
    },
    {
      "name": "depth floor",
      "pattern": "depth (\\d+)",
      "source": "pileup output",
      "expected": "437"
    }
  ]
}
```

`compute` is evaluated with `json`, `os`, `open`, `len`, `sum`, `int`, `float`,
`round`, `re` and `numpy` available. Use `expected` plus `source` only when the
value comes from an external tool that cannot be recomputed here.

### deliverable_review_brief

Returns the ten-round checklist:

1. Claims versus evidence
2. Reference authenticity
3. Citation coverage and fit
4. Methods and results closure
5. Change synchronisation across abstract, conclusion, figures and tables
6. Data accuracy, including category sums and species attribution
7. Argument validity, including non-sequiturs and single-factor attribution
8. Bilingual consistency and data provenance
9. Structural usability of headings, captions and page numbering
10. Number provenance: which file and command produced each figure

### independent_review_prompt

Builds the prompt for a reviewer subagent that never saw the writing context.
Give it the document path and the source paths. The prompt asks the reviewer to
recompute numbers, test each argument, verify citations externally, and report
findings with severity, without modifying files.

## Review roles

The review prompt takes a `role`:

| Role | Scope | Use |
|---|---|---|
| `full` | all six checks | routine deliverables |
| `data` | numbers, tables, arithmetic, provenance | whenever tables or figures changed |
| `argument` | claims versus evidence, over-claims | before submission |
| `citation` | reference metadata and citation fit | before submission |

Repetition is weaker than division of labour. Two reviews with different roles
cover different ground; three identical reviews mostly repeat each other,
because the same model with the same prompt has correlated blind spots.

Reviews should follow versions, not a fixed count. Every substantive revision
can introduce a new defect: in the case this bundle came from, the second review
found errors created by the fixes made after the first.

## Why both mechanisms are needed

The checker prevents regression and mechanical error. In the eleven-round case
it would have caught only about a quarter of the actual defects: the serious
ones were a conclusion that outran its evidence, three fabricated reference
entries, a non-sequitur in the discussion, and a dataset taken from the wrong
strain. Only a reader with the raw evidence can catch those, which is why the
independent review prompt exists and why its findings must be reconciled rather
than assumed.

## Limitations

- The checker judges only what is encoded in it. A new project brings new
  failure modes.
- Self-review has a blind spot: the author reads what they meant to write.
  Switch the inspection surface instead, for example parse the document as a
  program would, or recompute from source, or hand it to a fresh reviewer.
- A fix can introduce a new defect. Re-run the checker after every change.
- Neither mechanism substitutes for external peer review or experimental
  validation.
