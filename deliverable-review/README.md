# Deliverable review bundle

Three tools for the pre-delivery review of academic materials.

| Tool | Purpose |
|---|---|
| `deliverable_check` | Runs the structural and number-provenance checker on one finished `.docx` or `.md` file. |
| `deliverable_review_brief` | Returns the ten-round review checklist for the parts a script cannot judge. |
| `independent_review_prompt` | Builds a ready-to-send prompt for a fresh-context reviewer subagent. |

## Review roles

`independent_review_prompt` takes a `role`: `full` (all six checks), `data`
(numbers, tables, arithmetic, provenance), `argument` (claims versus evidence),
or `citation` (reference list and citation fit). For a final submission use two
different roles instead of repeating the same review; for routine deliverables
one `full` review is enough.

## Configuration

Set in the bundle's plugin row:

| Key | Meaning |
|---|---|
| `python` | Python executable that has `python-docx`. |
| `pythonPath` | Optional `PYTHONPATH` for that interpreter. |
| `timeoutMs` | Checker timeout, default 180000. |

## Usage

Call `deliverable_check` with the absolute file path. Add `manifest` to verify
document numbers against recomputation over source files. Deliver only when the
returned `ok` is true; explain any warning in the delivery message.

Then call `deliverable_review_brief` and work through the ten rounds, and for a
high-stakes document call `independent_review_prompt`, send its text to a
subagent with a fresh context, and reconcile its findings.
