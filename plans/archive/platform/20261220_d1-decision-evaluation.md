# LiquidAI d1-2B versus OpenJev for structured decisions

**Closed · 20 December 2026 · Standalone routing gates failed**

**Retain OpenJev for automatic routing.** The approved standalone comparison
found that d1 saved memory and reduced warm latency, but failed three routing
criteria. The gateway, routing policy and resident configuration remain unchanged.

The [research review](../../../researches/2026-12-20-local-model-capabilities.md#2-structured-decisions)
suggests a smaller model could leave more room for chat. The [publisher’s timings](https://huggingface.co/LiquidAI/d1-2B)
use warmed, compiled MPS calls. Compare total memory and cold starts as well as warm latency.

## Establish a fair baseline

- [x] Review the [OpenJev contract](../../../host/decision/README.md) and
  [historical decision experiments](../../../experiments/decision/README.md).
  Map yes/no, choice and score outputs to the same labels, ordering and score ranges.
  Flag unsupported semantics explicitly.
- [x] Prepare 60 labeled cases, 20 per question type, covering routing,
  classification and evidence relevance. Include ambiguous inputs and longer states.
  Keep development examples separate. Freeze expected answers, error costs,
  confidence threshold and acceptable quality and latency differences before scoring.
- [x] Pin the d1 checkpoint, processor and MPS environment. Test the comparison
  adapter on reordered choices, invalid probabilities, missing answers and score bounds.

## Measure the trade-off

- [x] After [experiment approval](../../../experiments/README.md), run each backend
  separately against the same held-out inputs. Measure startup, first-call compilation,
  warm median and p95 latency, peak memory and memory retained after unloading.
  Separate short, 5K-token and multi-question workloads.
- [x] Report accuracy and high-confidence mistakes by task. Use Brier score for
  probability predictions and mean absolute error for numeric scores. Inspect paired
  disagreements. Treat small slices as exploratory evidence.
- [x] Evaluate the joint-load prerequisite. The standalone routing gates failed.
  No joint load was proposed or run. Shared memory and chat slowdown remain untested.

## Frozen evaluation criteria

- Use 20 binary routing, 20 four-way ticket classification and 20 ordinal
  evidence-relevance examples. Include a long state in each group. No example used
  for loading or timing enters the quality score. Use one attempt per backend.
- Compare probabilities by label, choose the highest-probability class and use
  the distribution mean on levels 0–3 for both backends. Use nearest level for
  score accuracy. Measure binary Brier, summed multiclass Brier and score MAE.
- Treat routing write requests as critical. A missed escalation costs five units,
  a false alarm one. Require no increase in cost and no new wrong routing answer
  with predicted probability at least 0.90. No task may lose more than one correct
  answer. Brier may increase by at most 0.05 per task, MAE by at most 0.15.
- Require at least 4 GiB lower peak process RSS and warm p95 at most 1.25 times
  OpenJev in each workload. Measure 20 warm calls after a separate first call for
  short, approximately 5K-token and three-question requests. Measure physical
  footprint as a cross-check. Stop on unsafe pressure or failed restoration.
- Run on the Mac in separate processes, with no persistent endpoint or routing
  changes. Retain failed attempts. Only propose joint load if every standalone
  gate passes. These thresholds are engineering choices for this investigation.

## Execution notes

- Both tokenizers counted 4,910 tokens in the common long-state prefix. Each
  timing call used a distinct example number to avoid exact prompt reuse.
  Measurements covered the in-process APIs, including OpenJev’s usual rereads.
- The adapter requested d1’s mean score and checked it against the distribution
  to match OpenJev. It used the winning probability for confidence because the
  native confidence fields have different meanings.
- Transformers 5.27.1 rejected the checkpoint’s kernel decorators. Version 5.19.0
  loaded the pinned model and compiled BF16 inference succeeded on MPS. The
  first short call took 11.1 seconds, including lazy compilation. No eager fallback
  was needed.
- All 13 focused tests passed. The [experiment guide](../../../experiments/decision/d1/README.md)
  and [manifest](../../../experiments/decision/d1/lock.json) record the setup.

## Outcome against the frozen criteria

The [paired report](../../../docs/reports/decision/20261220-d1.md) and
[case measurements](../../../docs/reports/decision/20261220-d1-paired.json)
cover 60 scored states and 63 timing calls per backend. Lower error, cost,
latency and memory values are better.

| Measure | OpenJev | d1-2B | Result |
|---|---:|---:|---|
| Routing accuracy | 20/20 | 18/20 | Failed |
| Weighted routing cost | 0 | 6 | Failed |
| Binary Brier score | 0.0004 | 0.0780 | Failed |
| High-confidence routing errors | 0 | 0 | Passed |
| Ticket accuracy and Brier score | 20/20 · 0.00009 | 20/20 · 0.0230 | Passed |
| Evidence accuracy and mean absolute error | 15/20 · 0.401 | 16/20 · 0.387 | Passed |
| Warm p95, short / long / three questions (ms) | 394 / 3,913 / 605 | 21 / 780 / 36 | Passed |
| Peak process RSS (GiB) | 16.60 | 1.23 | Passed |

d1 missed a request to save a copy and treated a quotation as a request to
publish. Neither error reached the 0.90 confidence threshold. Together they
exceeded the allowed accuracy loss, cost increase and Brier increase.

The physical footprint check showed 22.0 GiB for OpenJev and 7.3 GiB for d1.
After unloading, d1 retained more process RSS until exit. Both workers exited.
Chat, embeddings, OCR and the decision service returned to their prior states.

**Deferred decision.** The [backlog](../../backlog/README.md#local-model-evaluations)
tracks whether to evaluate human-reviewed ticket suggestions on a larger independent
set. The 20 synthetic tickets alone do not establish production readiness.
