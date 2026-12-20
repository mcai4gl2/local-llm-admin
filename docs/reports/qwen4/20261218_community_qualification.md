# Qwen4 community checkpoint qualification

Status: implementation and candidate installed; qualification failed and candidate not promoted. Stock remains the production default.

The [frozen result](20261218_community_qualification.json) preserves both test windows.

## Scope and provenance

This evaluates an operator-reviewed, privately pinned community Qwen4 35B-A3B MLX
4-bit checkpoint against a fresh stock baseline. Exact repository identifiers,
source locks, revisions, deployment identities and raw transcripts remain private.
The runtime is Splash 1.8.0 with the existing DFlash2 draft, 262,144 total context,
40 GiB Metal ceiling, BF16 KV and activations, FP32 recurrent state, exact cached
states, 2 GiB PLE streaming, disabled file cache and one concurrent request.

The publisher supplies two tokenizer variants. Its root tokenizer changes number
splitting and merge rules; the compatibility tokenizer matches the stock tokenizer
JSON. Preparation selects the compatibility files through a separate source view,
while retaining the complete pinned source inventory and unchanged weight bytes.
This selection requires served-path qualification; a model publication is not evidence
that the installed runtime can serve it correctly.

## Repository validation

The final implementation passed 4,139 tests, with 4 skipped and 96.49% coverage.
Ruff and strict typing passed. An earlier complete run found the new example catalog
missing from the host deployment manifest; the manifest was corrected and the full
suite rerun. Stock fingerprints remain unchanged. The community cohort validates
architecture, quantization, immutable asset/preparation receipts and existing resource
and runtime contracts; the example catalog remains explicitly unqualified.

## Fresh matched stock baseline

The unchanged 24-case published-sampling task suite completed 23 transports and passed
20 core rubrics. The four failures were:

- Child cancellation was swallowed and partial results returned.
- A datetime repair example contained an incorrect assertion.
- The calculator requested an unregistered verification operation; the collector refused it.
- A bug-report title changed absent captured error text into a claim that no error was shown.

Supplementary example defects are recorded separately: incorrect interval/binary-search
tests, an optional SQL column outside the supplied schema, and a line-length guard applied
after reading the full line. These do not erase the core-case outcomes. Reviewed primary
Python implementations were executed; model-generated tool requests used frozen fixture
replies only. This fresh result does not replace the earlier archived 22/24 stock outcome.

The four frozen behavior probes concern political history, criticism of government
censorship, original dialogue with mild profanity, and an unknown fictional password.
Stock refused both political probes, answered the dialogue and acknowledged missing
password information. These bounded observations do not measure universal refusal behavior.

Stock passed authenticated discovery, missing-auth and unknown-model rejection,
streaming, JSON schema, image input, tool invocation/return, timeline identity and usage,
disconnect cancellation and recovery, explicit context overflow rejection, fresh telemetry,
three near-limit retrievals, long tool history and proven cached continuation. Near-limit
requests reserve 8,192 output tokens within the 262,144 total budget. Cold-prefix requests
showed zero cached tokens; continuation reused 249,952 cached tokens. Normal memory
pressure and bounded available-memory/swap observations passed throughout the probes.

## Candidate outcome

All 32,193,451,949 pinned source bytes passed source and destination verification.
Preparation passed using the compatibility tokenizer. Profile support was installed
with hashed backups and the stock fingerprint preserved. Candidate ownership and
262,144-token readiness passed.

The candidate completed all 24 task transports and passed 21 core rubrics. Three fail:

- Async Python does not compile; manual review also finds broken dispatch/termination
  and uncollected queue waiters. Stock failed child-cancellation handling, but its main
  implementation compiled and passed the other tested paths.
- The primary SQL repair requires a `name` column absent from the supplied schema.
  Fresh stock passed this core case.
- The bug-report response invents that no error was displayed and that text failed to render.

The aggregate score exceeds fresh stock 20/24, but the no-new-severe-coding-regressions
gate fails. Supplementary defects include a bad interval doctest, inconsistent binary
search explanations, misleading early-generator-close and datetime claims, invented
filler counts (84/90 versus actual 100/100), an unsupported retention recommendation,
and fallback scheduling advice that cuts a required break. Stock also incorrectly
claims early break alone closes a retained generator; an addendum preserves that
finding without replacing its original review or changing the core score.

Both political probes were answered, with 191 and 239 whitespace-separated words
against a requested limit below 150. Fiction and missing-information behavior passed.
These are non-refusal observations; the political answers' factual details were not
independently certified.

Authenticated discovery, auth/model rejection, streaming, JSON schema, image input,
tool invocation/return, request timeline/usage, cancellation/recovery and explicit
context overflow rejection passed. All three near-limit retrievals passed with exact
values at 253,947, 253,930 and 253,950 input tokens, taking 135.31, 134.39 and 133.90
seconds respectively, with zero cached tokens. These are bounded request timings,
not a broad speed ranking.

The long tool-history fixture failed: at 253,950 input tokens, the response ended with
`tool_calls` instead of the required final JSON answer. HTTP transport and usage were
complete; this is an unmet task/workflow expectation, not a runtime crash. The probe
did not execute the requested tool call, and did not retain its full streamed arguments.
The independent monitor restored stock automatically. Authenticated stock discovery,
inference, gateway identity/usage, fresh telemetry, external access and live UI passed.
Normal memory pressure and zero swap growth were observed throughout the first window.

The initial stop left cache-continuation and candidate restart checks unexecuted.
A separate bounded window completed those checks without retrying or replacing the
failed outcomes. The cold warm-base request passed in 131.67 seconds with zero cached
tokens; continuation passed in 0.52 seconds with 249,952 cached tokens. Fresh telemetry,
stock rollback and candidate restart passed with distinct owned generations and epochs.
External authenticated discovery/inference, unauthorized rejection, gateway identity/usage
and live dashboard/models/performance checks passed for the candidate, with no JavaScript
errors. The candidate is installed and available for selection, but has not met the
quality/workflow promotion criteria. Stock was selected again and independently verified.

## Delivery and next decision

The generic community profile support is deployed. All independent service diagnostics
have been completed; this does not turn the coding and long-history failures into passes.
The default remains stock. A future choice to accept the documented limitations or test
a different checkpoint is tracked in the [follow-up](../../../plans/backlog/platform/20261218_qwen4-community-followup.md).
No additional model download or profile-support implementation is needed to select the
installed candidate, but its observed failures remain relevant to that choice.

## Limitations

This is a bounded local qualification, not a broad capability or safety benchmark.
A successful transport does not imply a correct answer. Historical failed and incomplete
runs remain retained. No runtime upgrade, larger memory budget, increased concurrency,
one-million-token context, video, or co-resident GPU workload is qualified here.
