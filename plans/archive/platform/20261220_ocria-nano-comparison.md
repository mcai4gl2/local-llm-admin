# Mac mini OCRia Nano setup and PaddleOCR comparison

**Closed • 2026-12-20.** Bounded deployment and comparison complete. Nano did not qualify. Keep PaddleOCR-VL-1.6 BF16 on `local-ocr` throughout.

- [x] 🟩 Test and implement paired measurement and offline scoring.
- [x] 🟩 Test and provision isolated Nano worker and supplemental cases.
- [x] 🟩 Run gates, deploy, compare, restore and publish evidence.

## What we need to learn

Can Nano reduce time to a usable document without losing Chinese text, numbers,
tables or reading order, and without slowing other services beyond existing limits?
The [native PaddleOCR report](../../../docs/reports/ocr/20261031-native-rollout.md)
recorded zero character errors on ten cases and a failed unpaced sharing run.
Rerun Paddle under current conditions. Historical timings and vendor scores cannot
answer the comparison.

## Prepare and install

1. Verify the [Paddle release](../../../host/ocr/README.md), model revisions,
   pacing, allowed chat profile, embedding state and available memory privately.
   Freeze the configuration for both trials. Defer if services are busy or unhealthy.
2. Use the [32M Nano 1.5 release](https://huggingface.co/llamaindex/OCRia-nano)
   as the primary candidate. Review license eligibility and verify native macOS
   arm64 support. Pin a compatible LiteParse release (2.23 or later), ONNX Runtime
   CPU build, model revision, hashes and thread count. Keep original 8.1M Nano 1.0
   optional for a later size study with its compatible runtime.
3. In the devcontainer, write failing tests first for benchmark target selection,
   timers, hash checks, timeouts, failed samples and output mapping. Extend
   `ocr_benchmark.py` with an explicit trial target while retaining its current
   default and preview mode. Test the [OCR contract](../../../docs/ocr.md)
   including PNG, JPEG, PDF, page order, boxes, Markdown, blank and invalid input.
   Flag unsupported output explicitly. Never fill gaps from reference answers.
   Run repository coverage, Ruff and strict mypy gates before the trial.
4. After explicit approval for a bounded Mac window, provision a separate versioned
   environment and private cache. Pull and verify weights once, then confirm offline
   parsing with OCRia selected and no silent Tesseract fallback. Start one loopback
   worker with bounded queue, deadlines and temporary file cleanup. Use a temporary
   authenticated benchmark alias through the same gateway and LiteLLM path.
   Verify image and PDF round trips and isolation from the default route. If only
   direct testing works, compare both directly and leave gateway qualification open.

## Paired benchmark

- Preserve the [frozen corpus and scorer](../../../experiments/ocr/README.md).
  Verify the saved manifest and reuse the same bytes for both engines. Include
  English, simplified and traditional Chinese, numbers, rotation, columns, tables,
  math, blank and the three-page scan. Separately freeze a supplemental public set
  of noisy scans, dense bilingual tables and searchable PDFs with reviewed answers.
  Report native PDF text extraction separately from raster OCR.
- Run one engine at a time on the same Mac with identical input order per pair,
  concurrency one, identical client, deadlines and output format. Alternate which
  engine goes first across blocks. Preserve deployed pacing and record queue,
  pacing and processing times where observable. Label these service measurements.
- Measure three process starts per engine with weights cached, separating readiness
  from first document latency. Only restart the resident in an approved idle window.
  Otherwise mark cold data missing. After one discarded warm-up per engine, run
  ten paired passes over the ten cases. Time upload through validated response
  with a monotonic clock. Disable retries and result caching.
- Report sample counts, failures, timeouts, warm median and p95 ms/document,
  successful pages per elapsed second and paired speedups by workload. Include
  failed attempts in elapsed time. Show per-case ranges for small samples. Compare
  quality on every pass and preserve worst cases and inconsistent outputs.
- Score with `ocr_qualification.py` against unchanged references. Report character
  error rate by task and language, exact numeric and table matches, blank output,
  page completeness and order. Require all ten gates including CER at most 2% for
  English, numbers and columns and 5% for CJK, rotation, tables and math. Highlight
  any regression from Paddle even within limits. Review supplemental errors blind.
- For each engine repeat the same no-OCR and combined workload with at least 30
  chat and 30 embedding requests per phase and one serial OCR stream during load.
  Track completed OCR pages, CPU load, idle and peak process-tree footprint,
  rendering peaks, aggregate memory, wired use, swap and pressure. Account for any
  idle resident separately. Require normal pressure, verified reservation and
  headroom, zero errors, both p95 ratios at most 1.25 and chat throughput at least
  90% of baseline. Stop on elevated pressure or service disruption. Missing load
  or memory evidence leaves qualification open.

## Decision and cleanup

Proposed speed target to freeze before testing is at least 20% lower warm median
latency with no p95 regression. Recommend a default trial only if the target,
accuracy, contract, memory and sharing gates pass with no observed quality loss.
If only specific document classes benefit, propose opt-in use for those classes
and test any routing or fallback rule separately. Otherwise retain Paddle alone.
No automatic promotion.

On success, failure or interruption, drain and remove the temporary alias and worker,
restore prior resident state, check chat, embeddings and Paddle image/PDF requests,
and verify temporary files are gone. Keep raw samples private. Publish a sanitized
side-by-side scorecard, versions, limitations and failed runs under
[OCR reports](../../../docs/reports/ocr/INDEX.md). Preserve all frozen outcomes.
Archive this plan with the recommendation and update indexes after the trial.

## Execution notes

The isolated arm64 deployment uses LiteParse 2.26.0, package 1.5.2 and ONNX Runtime
1.31.1. All model checksums matched. Native network-denied image parsing and a
synthetic image round trip through the authenticated temporary gateway passed.
The configured external proxy refused connections at preflight. Both contenders
therefore use a local LiteLLM SDK and a single temporary loopback gateway. Paddle
retains its existing authenticated sidecar hop and pacing. External proxy
qualification stays open. No default routing changes or resident restarts.

Freeze the 20% median target, no p95 regression and unchanged quality gates above.
Reserve at most 3 GiB for the trial worker in addition to the current 55 GiB
resident allocation, retaining 6 GiB headroom. Verify measured aggregate use against
the native wired working-set limit. See the [trial guide](../../../experiments/ocr/TRIAL.md).

## Outcome

[Results and frozen measurements](../../../docs/reports/ocr/20261220-ocria-comparison.md)
show 6/10 Nano cases passed versus 10/10 for Paddle. The primary warm median fell
from 1,336 ms to 143 ms. Nano met the speed and memory targets. Quality and combined
chat throughput failed. The first sampler grouped a parser child incorrectly.
The corrected repeat preserved all 260 outputs and included the child in Nano memory.
All temporary services exited and original service checks passed. No promotion.
The installed isolated runtime and private evidence remain available.
[Optional follow-up](../../backlog/platform/20261220_ocria-followup.md) is deferred.
