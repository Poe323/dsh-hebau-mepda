# Microecological agents R&D and application research group workbench

Author: 姜军坡 (Jiang Junpo)

One plugin bundle groups four local research tool sets:

- Literature suite: free search and open access, board/archive/local KB, L1/L2/L3 layering, citation boundaries, recommendations, structured reading, and local OCR.
- Multi-omics figures: `omics_plot` with 55 R-rendered figure kinds; `omics_check_env` checks the local R environment.
- Report format: `report_format_check` runs the 23-item Chinese scientific report format check; `report_kit_install` writes the spec and starter scripts.
- Deliverable review: `deliverable_check`, `deliverable_review_brief`, and `independent_review_prompt`.

## Requirements

- Literature layering, structured reading, and OCR scripts live in the `info-assistant` project; the main database is `info-assistant/kb/kb.sqlite`.
- Multi-omics plotting needs a local Rscript with ComplexHeatmap/ggplot2/ggpubr/patchwork/circlize/ggrepel; set `rscriptPath` if discovery fails.
- Report format and deliverable review need a Python with python-docx and Pillow.

## Limits

- External literature search, open-access resolution, and WebVPN full text depend on the public services and the institutional subscription; local analysis spends no AI4Scholar credits.
- Multi-omics figures use only the CSV data supplied by the user and do not invent statistics or significance.
- Report format and deliverable review are mechanical local checks; complete an independent review before delivery.
