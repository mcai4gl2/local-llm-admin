# LiquidAI d1-2B versus OpenJev for structured decisions

**Proposed · 20 December 2026 · No runs started**

**Next decision** — Select the routing and classification examples that matter most,
and set the minimum memory saving worth changing the current sidecar.

The [research review](../../../researches/2026-12-20-local-model-capabilities.md#2-structured-decisions)
suggests a smaller model could leave more room for chat. The [publisher’s timings](https://huggingface.co/LiquidAI/d1-2B)
use warmed, compiled MPS calls. Compare total memory and cold starts as well as warm latency.

## Establish a fair baseline

- [ ] Review the [OpenJev contract](../../../host/decision/README.md) and
  [historical decision experiments](../../../experiments/decision/README.md).
  Map yes/no, choice and score outputs to the same labels, ordering and score ranges.
  Flag unsupported semantics explicitly.
- [ ] Prepare a proposed 60 labeled cases, 20 per question type, covering routing,
  classification and evidence relevance. Include ambiguous inputs and longer states.
  Keep development examples separate. Freeze expected answers, error costs,
  confidence threshold and acceptable quality and latency differences before scoring.
- [ ] Pin the d1 checkpoint, processor and MPS environment. Test the comparison
  adapter on reordered choices, invalid probabilities, missing answers and score bounds.

## Measure the trade-off

- [ ] After [experiment approval](../../../experiments/README.md), run each backend
  separately against the same held-out inputs. Measure startup, first-call compilation,
  warm median and p95 latency, peak memory and memory retained after unloading.
  Separate short, 5K-token and multi-question workloads.
- [ ] Report accuracy and high-confidence mistakes by task. Use Brier score for
  probability predictions and mean absolute error for numeric scores. Inspect paired
  disagreements. Treat small slices as exploratory evidence.
- [ ] Only if standalone results pass, propose a bounded joint run with chat,
  embeddings and OCR. Compare against the same workload without d1. Watch chat
  slowdown, memory pressure, swap growth and cleanup. Stop on resource pressure
  or readiness failures and verify the original services recover.

## Decision and evidence

Recommend a resident-service prototype only if the API mapping works, memory savings
meet the agreed minimum, quality and latency stay within tolerance and joint load passes.
A new high-confidence error on a critical routing case blocks automatic routing.
If only one question type works, document that narrower use and retain OpenJev.

Keep the comparison in `experiments/decision/` and publish a sanitized report under
`docs/reports/`. Record incompatible cases and any untested workloads. This trial
leaves the gateway, routing policy and resident configuration unchanged.
