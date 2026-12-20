# Qwen4 serving and rollback

The implementation supports the stock `mlx-community/Qwen4-35B-A3B-4bit` target with
`incoai/Qwen4-35B-A3B-DFlash2` on the audited Splash 1.8.0 runtime. Qualification evidence
and the current rollout outcome are in the [report index](reports/qwen4/INDEX.md).
The [2026-12-13 rollout](reports/qwen4/20261213_production_rollout.md) completed installed-path,
live UI and external-network verification. Example catalogs are configuration templates; copying them does not qualify a deployment.

## Qualified configuration and request settings

The deployed profile is `qwen4-stock-4bit-256k-bf16`, fingerprint
`2aa3e72d27e7555f742f`: 262,144 total tokens, BF16 KV/activations, FP32 recurrent state,
exact cached states, a 40 GiB Metal allocation ceiling and one concurrent request.
PLE streams with the tested 2 GiB budget and file cache disabled. Host memory overhead
is additional to the Metal ceiling. Resource evidence uses host available memory,
normal memory pressure and swap growth against the starting baseline.

Input includes the rendered chat template, history and tool definitions. Reasoning and
answer tokens share the requested output allowance. Near-limit qualification reserves
8,192 generation tokens and uses at most 253,952 rendered input tokens. Model discovery
advertises the verified loaded limit as `max_model_len`; this is not a guarantee of
arbitrary long-context reasoning quality. Input plus requested output above the limit
returns HTTP 400 with `context_length_exceeded`; the service does not silently truncate
input or reduce the requested output budget.

The capacity and speed fixtures use explicit JSON output mode and these sampling values:

```json
{
  "reasoning_effort": "high",
  "temperature": 1.0,
  "top_p": 0.95,
  "top_k": 20,
  "min_p": 0,
  "presence_penalty": 0,
  "repetition_penalty": 1,
  "seed": 0,
  "response_format": {"type": "json_object"},
  "max_tokens": 8192,
  "thinking_token_budget": 4096
}
```

Use JSON mode when the caller needs a JSON object; ordinary conversation need not use it.
The 512-token speed fixtures reserve 256 tokens for thinking. The gateway preserves caller
settings; it does not insert these budgets or promise identical output from repeated seeds.
Reasoning is streamed separately in `reasoning_content`, and actual response usage is the
accounting source. A stop finish and valid transport are necessary but do not prove that
an answer is correct.

The published-sampling task suite completed all 24 cases and accepted 22. SQL repair used
columns absent from the supplied schema, and a bug-report answer invented an absent error
message. The user accepted these limitations for rollout. The matching previous-model
baseline is incomplete, so there is no complete regression comparison. Low/off reasoning
runs also retain their failed and incomplete outcomes. Consult the frozen reports before
changing reasoning settings on the assumption that all modes are equally qualified.

## Community checkpoint selection

Schema-2 catalogs also support an operator-reviewed `qwen4-community-4bit` cohort.
The [community qualification](reports/qwen4/20261218_community_qualification.md) installed
and tested a privately pinned candidate with the same runtime, draft, resource limits
and 256K context. Stock remains the default: the candidate has coding regressions and
returned a tool call instead of the required answer in the long tool-history fixture.
Its service, cache, restart, external-access and UI checks passed; those passes do not
remove the task-quality failures. Exact source and deployment identities stay private.

Use the admin's installed profile list for model selection. The ordinary admin engine
switch drains requests and preserves ownership; switching back to the installed stock
profile restores the qualified default on the same runtime. Keep both profiles' source
views, prepared directories and receipts. The broader paired-runtime rollback below
applies when changing runtime/application versions, not to an ordinary profile selection.

## Sharing Splash with embeddings and OCR

Splash starts with exclusive access. After the reviewed profile is ready, use **Models**
to start embeddings/reranking and OCR individually. Repeat after switching back to Splash.
TTS and Decision remain blocked. Check the service cards for readiness, since the
watchdog suppresses missing-service alerts while Splash owns the engine.

To opt in, install the matching Splash CLI, resident guard, service wrappers and admin.
Create a private mode-0600 `etc/residents.json` under the Splash root. Map each reviewed
profile fingerprint to a list of permitted service IDs, for example
`{"<reviewed fingerprint>":["qwen-embed","paddleocr-vl"]}`. Verify the loaded fingerprint
with `bin/splash status --json`. Recheck each fingerprint after any profile change.
Missing or mismatched policy blocks new starts. Stop residents before removing the file.

Both the preview and locked start count the full Splash limit and all resident reservations.
For example, 34 GiB plus 9 GiB and 12 GiB fits a 58 GiB budget. A 40 GiB profile fits
either service individually. Use Splash preparation for a separate profile, keep the original
available for rollback and verify the strict context limit under load. Idle memory alone
cannot establish capacity.

## Diagnostics and scope

Use the admin dashboard and Performance view for loaded identity, context, host resources
and native telemetry freshness. `/api/status`, `/api/performance/engines` and
`/api/inference/timeline` expose the corresponding diagnostic records. Gateway request
records include correlation IDs, outcomes, elapsed/first-content observations and usage
completeness. They exclude direct native requests. Native cumulative execution snapshots
have their own generation epochs; never add them to gateway or LiteLLM token totals.
An absent engine must become unavailable/stale, and restart must establish a new epoch.

Cold-prefix timings use isolated cache namespaces and require zero native cached tokens.
Warm timings require proven prefix reuse. Neither means model cold-start time. HTTP
stream chunks are not individual tokens, and the benchmark does not invent native
prefill/decode phase rates. The evidence supports one eligible deployment configuration;
it does not establish that Splash is faster than every other engine.

Tools and image input require separate served-path checks; native support alone does not
prove gateway support. The public gateway remains Chat Completions-compatible. Upstream
Responses/Anthropic endpoints and video are not added by this migration.

## Runtime integrity and rollback

The optional schema-2 `strict_total_budget_v1` policy requires matching catalog/runtime
metadata, the audited frontend overlay receipt and exact frontend digest. Use
[the context guard installer](../ops/splash_context_guard.py) only on a verified stopped
runtime. It preserves the upstream source, invalidates unchecked frontend bytecode and
requires the owning launcher to use `--check-hash-based-pycs always`. Editing source alone
can leave unchecked release bytecode executing the old behavior.

Keep the previous application, whole runtime/catalog root and private environment as one
rollback set. The original runtime must retain its own prepared assets and receipts.
The new catalog can refer to prepared assets outside its serving root; keep every path
referenced by its catalog/receipts when cleaning staging files. Do not remove assets merely
because their parent directory was originally named as a pilot or candidate.

Rollback is a live engine operation. Resolve targets from private deployment configuration,
drain through the admin, stop the verified current engine through its owner, unload the
application and hold the lifecycle reservation before replacing directories. Restore the
matching previous application/runtime/catalog/environment and desired model intent, then
release the reservation, start the application and verify authenticated discovery and
inference. Never mix a 1.8.0 catalog with a 1.4.0 runtime or replace a directory while its
owner is running. Retain the failed/new files for inspection. A source-only application
rollback command alone is insufficient for this paired runtime migration.

The private deployment handoff records the actual backup locations, file inventories,
owned process generations, environment restoration source and transaction journal. These
facts stay outside this public repository. The migration tests cover rename, validation,
journaling and occupied-destination failures, plus full paired reversal.

## Deferred scope

One-million-token context, concurrent full-context requests, lower-precision KV variants,
persistent caching, additional GPU services and video need separate qualification.
Ollama did not establish the required memory/context enforcement; oMLX remains an optional
alternative with unresolved context/cache compatibility. Neither has a production adapter
from this change. These limitations are not converted into successful results by rollout.
