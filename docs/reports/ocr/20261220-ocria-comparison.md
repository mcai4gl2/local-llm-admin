# OCRia Nano and PaddleOCR on Apple silicon • 2026-12-20

**Keep PaddleOCR-VL-1.6 BF16 on `local-ocr`.** OCRia Nano 1.5.2 cleared the speed
target but lost information consistently. It returned no usable text on the rotated
page. It preserved every number in the bilingual table while dropping the Chinese
labels those numbers belonged to. Numeric accuracy alone would have missed that loss.

## Primary paired trial

Ten passes of the [frozen references](../../../experiments/ocr/references.json)
yielded 100 documents and 120 pages per engine. Both engines returned complete
responses with no timeouts. The same cases passed or failed in all ten repetitions.
These repetitions measure timing variation on ten documents, not accuracy across
100 independent documents. See the [original measurements](20261220-ocria-paired.json)
for ranges, individual scores and paired ratios.

| Frozen workload | PaddleOCR | OCRia Nano |
|---|---:|---:|
| Median document latency | 1,336 ms | 143 ms |
| p95 document latency | 3,692 ms | 427 ms |
| Pages per second | 0.73 | 7.35 |
| Cases meeting all thresholds | 10/10 | 6/10 |
| Successful quality checks | 100/100 | 60/100 |
| Failed requests | 0 | 0 |

Nano reduced median latency by 89.3%. Dividing the two medians gives 9.3×.
The median of the 100 individual matched speed ratios was 10.4×. Page throughput
uses total completed pages divided by summed request time. Neither measure includes
the health check between requests.

### Results by case

Paddle recorded zero character errors on every case. Times are medians in milliseconds.
CER is the worst character error rate across all passes after the existing normalization.
A document can have perfect text while losing its table structure.

| Input | Paddle | Nano | Nano CER | Nano result |
|---|---:|---:|---:|---|
| English | 1,354 | 150 | 0% | Pass |
| Simplified Chinese | 1,331 | 141 | 0% | Pass |
| Traditional Chinese | 1,372 | 141 | 0% | Pass |
| Numbers and symbols | 2,346 | 148 | 0% | Exact fields |
| Rotated page | 1,287 | 185 | 100% | Unreadable |
| Two columns | 1,823 | 145 | 24.14% | Interleaved left and right columns |
| Table | 1,169 | 105 | 0% | Cell boundaries missing in Markdown |
| Formula | 1,082 | 90 | 11.11% | Added a leading dash |
| Blank | 929 | 84 | 0% | Empty as expected |
| Three-page scan | 3,706 | 431 | 1.35% | Pass, missing a period on page three |

### Supplemental inputs

Each input ran ten times per engine. Supplementary text variants were reviewed
with their labels hidden before attributing the differences. The earlier smoke
run had already revealed some pass/fail outcomes. Paddle passed all three.
The searchable PDF exercises native text extraction and is excluded from OCR speed claims.

| Input | Paddle median | Nano median | Nano result |
|---|---:|---:|---|
| Dense bilingual table | 1,456 ms | 210 ms | Lost Chinese labels and structure, 13.16% CER |
| Noisy JPEG | 1,658 ms | 88 ms | Lost punctuation, 2.27% CER exceeds 2% |
| Searchable PDF | 1,055 ms | 21 ms | Exact text |

## Setup and scope

The [trial guide](../../../experiments/ocr/TRIAL.md) describes the pinned environment
and operating procedure. The native arm64 candidate used LiteParse 2.26.0, ONNX
Runtime 1.31.1, one parser worker and the checked 1.5.2 package. All 20 package
files matched their SHA-256 values. The parser ran under a network-denying sandbox.
The existing Paddle runtime, server, pipeline and worker matched the repository files.
The model, orientation and layout revisions matched the [native release](20261031-native-rollout.md).

Both engines used the same local LiteLLM SDK and temporary authenticated gateway.
Paddle retained its production sidecar hop and region pacing. The external proxy
refused connections, so external proxy integration remains unqualified. Timings
include full document handling and validation. Internal queue, pacing and kernel
timings were unavailable separately. Each engine warmed up once, then each paired
block ran the same files serially with alternating engine order. No retries or
response caching were enabled.

With cached weights, Nano worker readiness took 132, 137 and 137 ms. First English
document requests took 418, 344 and 343 ms respectively, including lazy initialization.
Paddle stayed resident throughout. Its cold time remains unknown because no restart
window was approved.

## Simultaneous chat and embeddings

Each engine had a fresh no-OCR baseline and a combined phase with a continuous,
serial English PNG workload. Each phase ran 30 chat and 30 embedding requests on
the same 256K chat profile with unchanged prompts, settings and concurrency.
Both OCR engines remained loaded. Only one received OCR requests at a time.
No requests failed. The roughly 49-second combined windows represent sustained
short-document traffic. They do not establish long-term allocator behavior.

| Metric | Paddle baseline → combined | Nano baseline → combined |
|---|---:|---:|
| Chat p95 | 886 → 969 ms | 869 → 1,035 ms |
| Embedding p95 | 1,620 → 1,623 ms | 1,625 → 1,643 ms |
| Chat tokens/second | 112.99 → 107.09 | 114.09 → 99.87 |
| Chat throughput retained | 94.8% | **87.5%** |
| Completed OCR pages | 0 → 33 | 0 → 307 |
| Mean OCR process CPU during combined phase | 74% | 448% |

Both p95 ratios stayed under 1.25×. **Nano missed the 90% chat throughput floor.**
It completed more work during the same interactive workload. This test measures
the effect of a continuously busy queue. An equal arrival rate could yield different
results. CPU percentages sum across processes with 100% representing one core.
A single document worker can use several CPU cores inside the native runtime.

### Resource measurements

| Load-phase measurement | Paddle | Nano |
|---|---:|---:|
| Idle footprint after warm-up | 3.52 GiB | 0.23 GiB |
| Process-tree peak bound | 5.03 GiB | 0.61 GiB |
| Budget | 12 GiB | 3 GiB |
| Aggregate peak bound including both engines | 48.88 GiB | 49.50 GiB |
| System wired peak | 35.72 GiB | 35.69 GiB |
| Net swap growth | 0 GiB | 0 GiB |
| Samples including corresponding baseline | 89 | 90 |

All load samples reported normal pressure. Aggregate bounds fit the 51.84 GiB
Metal working-set limit and 64 GiB physical RAM with 6 GiB headroom. Zero swap
growth does not mean the system had no previously allocated swap. The candidate
budget was an experiment limit. No production reservation changed.

The smoke run exposed a measurement error. A LiteParse subprocess with an absolute
managed path was counted in the aggregate but attributed to other services.
The original paired trial shares this limitation. Its timings and quality scores
are preserved. The load measurements above include the corrected process tree.

### Repeat with corrected sampling

A second ten-pass run returned identical structured results for all 260 matched
requests, including supplemental documents. Frozen-workload medians were 1,358 ms
for Paddle and 146 ms for Nano. The 232 samples showed normal pressure, no net swap
growth and a 49.71 GiB aggregate peak bound. Across the mixed documents Paddle
peaked at 5.03 GiB and Nano at 0.82 GiB. See the [repeat, load and cold data](20261220-ocria-qualification.json).
The repeated quality failures and the chat throughput regression rule out automatic replacement.

## Disposition

The trial gateway closed, its temporary alias disappeared and the worker and parser
exited. The environment and cached weights remain installed for offline experiments.
The original Paddle instance stayed ready. The unchanged chat profile, embedding
endpoint, single-page image and three-page PDF returned HTTP 200 after cleanup.
Both Paddle documents passed scoring. Request directories were clear and pressure
was normal.

Only consider explicit opt-in for known upright single-column text after testing
a pacing limit alongside interactive traffic. Preserve Paddle for general documents.
No automatic classifier, fallback or production Nano route was enabled. The small
synthetic sample cannot predict performance on arbitrary uploads.
