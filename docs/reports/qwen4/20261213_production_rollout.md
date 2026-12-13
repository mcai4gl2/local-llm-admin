# Qwen4 production rollout — 2026-12-13

Qwen4 is deployed and serving through the existing authenticated shared gateway. The
public URL, model alias and key are unchanged. The selected profile uses Splash 1.8.0,
stock MLX 4-bit Qwen4 with DFlash2, **262,144 total tokens**, BF16 KV, FP32 recurrent
state, a 40 GiB Metal ceiling and one concurrent request.

The previous application, whole runtime/catalog/assets and private environment are
retained for paired rollback. [Operating instructions](../../qwen4-serving.md) cover
request settings and rollback. [Frozen machine-readable evidence](20261213_production_rollout.json)
binds the source inventory, archive, gateway observations, restart and network proof.

## Installed gateway result

Authentication, model discovery, high/low/off streaming, schema output, image input,
a tool call/return cycle, cancellation/recovery and explicit overflow refusal passed.
Three near-limit documents, tool history and a real warm continuation passed exact
retrieval with verified native usage and stop finishes.

| Gateway case | Input tokens | Output tokens | Cached tokens | Elapsed seconds |
|---|---:|---:|---:|---:|
| capacity-1 | 253947 | 127 | 0 | 133.237 |
| capacity-2 | 253930 | 133 | 0 | 133.569 |
| capacity-3 | 253950 | 126 | 0 | 132.948 |
| tool-history | 253950 | 176 | 0 | 133.960 |
| warm-base | 249837 | 130 | 0 | 131.447 |
| warm-continuation | 249991 | 158 | 249952 | 0.821 |

The bounded probe produced 18 gateway records: 15 completed requests, one cancellation,
one unknown-model refusal and one overflow error. There were no dropped, failed or
pending timeline writes. Direct native counters remain a separate population.

Stopping the engine produced stale/unavailable telemetry. Restart changed its process
and telemetry epochs, established new counters and passed inference. Live dashboard,
model and Performance views agreed with the APIs without JavaScript errors. External
network checks passed authenticated discovery/inference, unauthenticated refusal and
request-ledger attribution after the existing public listener was restored. The selected
intent persists; competing candidates and GPU residents are absent.

The final window sampled resources 430 times, with a nominal two-second cadence and
maximum gap of 3.92 seconds. Minimum host available memory was **14.63 GiB**, pressure
remained normal and swap did not grow. Available memory is a host measure, not Metal
allocation or summed process RSS.

## Speed and collection cost

All [60 native speed observations](20261213_native_speed.json) passed. These are
one-candidate workload results, not a comparative engine ranking. Cold means verified
empty prefix state; warm means native cache reuse, not model cold-start.

| Input band | Cold median seconds | Warm median seconds |
|---|---:|---:|
| 1K | 0.785 | 0.362 |
| 8K | 3.834 | 0.572 |
| 24K | 11.267 | 0.586 |
| 120K | 60.617 | 0.595 |
| 248K | 132.831 | 0.632 |

The [controlled collection trial](20261213_collection_controlled.json) measured 120
requests in three paired batches per condition and size, plus six warmups. Answer hashes
and token counts matched across conditions. Observed overhead was -1.30% at 8K and
-0.45% at 248K, within the declared 5% target. Negative estimates are sampling variation,
not evidence of a speedup or zero cost. Every expected record was present. The earlier
variable-output trial and failed terminal-marker trial remain separately recorded.

## Observability and selection

| Requirement | Verified source and scope |
|---|---|
| Identity and capacity | Native owner, gateway discovery, admin API and live DOM agree |
| Outcomes and correlation | Gateway request IDs, completion/refusal/cancellation and elapsed/first-content observations |
| Token accounting | Actual native response usage and explicit ledger completeness; no mixed-population totals |
| Resource health | Host pressure, available memory, swap, owned process liveness and freshness |
| Failure and reset diagnosis | Sanitized overflow, auth/unknown-model refusal, cancellation recovery, stale telemetry and new restart epoch |
| Reviewability | Frozen private transcripts/exports and sanitized public records with source/archive digests |

Native cumulative execution snapshots are not gateway history or LiteLLM billing. Native
prefill/decode phase rates, aggregate billing coverage and qualified final shutdown capture
remain unavailable. HTTP chunks are not individual generated tokens.

Splash was selected because it established the required 256K/resource envelope and the
served-path integration. Ollama did not establish the required memory/context enforcement;
oMLX remains an optional alternative with unresolved context/cache compatibility. There
is no supported claim that Splash is universally fastest.

## Accepted limits and validation

The published-sampling task suite completed **24 cases and accepted 22**. SQL repair used
columns absent from the supplied schema, and a bug-report answer invented an absent error
message. The user explicitly accepted these failures for deployment. The matching
previous-model baseline is incomplete. Failed/partial outcomes remain unchanged, and the
catalog's broad workload qualification remains unverified. Structured long-context retrieval
is a bounded result, tied to explicit JSON mode and the tested output/thinking budgets.

Local gates passed **4,128 tests**, with four skips and **96.49% coverage**. Ruff, strict
mypy, public-data scanning and instruction/profile parity passed. All 116 staged application
files match the tested source. The dependency lock is unchanged. A probe failure exercised
actual full application/runtime/environment/intent rollback before the corrected final
window; the original authenticated service was independently verified afterward.

The deployment transaction is finalized and its temporary supervisor has exited. Repository
changes are staged; no Git commit was created. [Deferred follow-up](../../../plans/backlog/platform/20261213_qwen4-followup.md)
covers 1M context, concurrency two, lower-precision KV, persistent caching, co-resident GPU
services, video and optional challengers. These are not qualified capabilities.
