# dsh-struct-read

Structured reading over a local SQLite literature base — per-paper fields that can be
filtered and compared across thousands of papers, with original-page anchors.

中文说明见 `docs/DETAIL.md`。

## Tools

| Tool | Purpose |
|---|---|
| `struct_status` | Coverage: how many papers have numbers / method / anchor / judgment fields |
| `struct_query` | Cross-paper filtering (keyword, ids, raw SQL) with unit-aware matching |
| `struct_fill` | Machine-prefill numbers + method + page anchor (idempotent, resumable) |

## Why

Paragraph notes can only be keyword-hit; they cannot be compared across papers.
Field rows can:

```sql
SELECT lib_id, numbers FROM read_struct
WHERE method LIKE '%45℃%' AND numbers LIKE '%U/%'
```

## Unit guard

`U/g` must not match `cfu/g`. The query tool turns keywords into bounded regexes with
conflict lookaheads (`U/g ↔ cfu/g`, `g/L ↔ mg/L`, `mg/kg ↔ g/kg`).

## Field reliability (measured)

| Field | Usable | Note |
|---|---|---|
| `anchor` | ~97% | `rel#pN-M`, jump straight back to the PDF |
| `numbers` | 70–80% | Extracted result sentences; occasional OCR residue |
| `method` | ~50% | Noisy: may include TOC lines, citations, section headers |
| judgment fields | filled by hand | `strength` / `limits` / `utility` |

Always verify with `anchor` before quoting a number.

## Config

```yaml
structDir:   <project holding _struct_query.py and _read_struct.py>
pythonPath:  <interpreter with pymupdf>
defaultLimit: 8
```

Free and local: no API key, no credits.
