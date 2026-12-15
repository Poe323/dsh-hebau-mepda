/**
 * dsh-ocr-suite — OCR toolchain for scanned PDFs in a local knowledge base.
 *
 * Registers five model-facing tools:
 *   ocr_check   environment self-check (Python, PyMuPDF, RapidOCR, GPU, database)
 *   ocr_status  how many scanned PDFs still have no text layer
 *   ocr_run     run RapidOCR over a batch (detached, resumable, progress reported)
 *   ocr_bench   CPU vs DirectML speed/quality comparison on real PDFs
 *   ocr_read    read one document's stored OCR text in slices
 *
 * Inference can run on the CPU or, when the optional `pylib_gpu` directory holds
 * onnxruntime with DirectML, on the GPU (measured ~15x faster with identical output).
 *
 * No API key, no account, and no credit accounting is involved: OCR runs locally
 * through RapidOCR, driven by the project's own Python scripts.
 *
 * @module dsh-ocr-suite
 */
import {
  ocrBenchTool,
  ocrCheckTool,
  ocrReadTool,
  ocrRunTool,
  ocrStatusTool,
} from './lib/ocr.js'

/** Cordis plugin name used by loader diagnostics. */
export const name = 'ocr-suite'

/** Services required before `apply` runs. */
export const inject = ['tools']

const VERSION = '1.1.0'

/** Register every tool; configuration comes from the bundle's patch row. */
export function apply(ctx, config) {
  void VERSION
  ctx.tools.register(ocrCheckTool(config))
  ctx.tools.register(ocrStatusTool(config))
  ctx.tools.register(ocrRunTool(config))
  ctx.tools.register(ocrBenchTool(config))
  ctx.tools.register(ocrReadTool(config))
}
