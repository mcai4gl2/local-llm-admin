# Qwen4 pilot and engine selection

Status: **Qwen4 production rollout remains in progress**. The user accepted the documented
22/24 task-quality outcome and incomplete matching baseline. Native strict overflow now
passes under an explicit context policy. The first near-limit request retrieved every
fact correctly but used a Markdown JSON fence; the strict capacity fixture remains failed.
Explicit JSON-object requests passed native 256K capacity with unchanged documents and criteria;
see the frozen structured-capacity report. Installed gateway qualification is recorded separately.
The [active plan](../../plans/archive/platform/20261212_qwen4-setup-and-engine-selection.md) retains
all earlier outcomes. Configured context does not prove capacity.

## Retained inputs

`model-lock.json` pins the MLX 4-bit target and Inco DFlash2 draft to immutable
Hugging Face revisions. It inventories all seven target shards, draft weights,
tokenizer, chat template and processor configuration with byte counts and SHA-256.
Small-file content was fetched at the immutable revision and checked against its
Git blob identity before recording SHA-256; weight digests come from the Hub's LFS
manifest. This is a source lock, **not proof downloaded weights were verified**.

The sources total **32,969,440,632 bytes** (about 30.7 GiB). Do not download another
quantization or engine's weights before the disk budget and first pilot permit it.
Include runtime archives, unpacked runtimes, prepared output, temporary copies,
existing models and rollback storage in the separate disk reserve.

From the devcontainer:

```sh
uv run python ops/splash_artifacts.py inventory --lock experiments/qwen4/model-lock.json
uv run python experiments/qwen4/qualification.py design
```

The asset tool's `download` action requires an explicit `--root` and
`--reserve-gib`. It fetches only locked files at immutable revisions, refuses
corrupt existing files, rejects symlink escapes, checks disk space before transfers,
and publishes a file only after its size and SHA-256 match. `verify` rehashes every
file, including tokenizer/template assets. The resulting per-model manifest digest
is the profile's `target.sha256` or `draft.sha256`; it is not a weight-file digest.
Run these large file operations outside routine status polling.

The standalone Splash 1.8.0 release is
`splash-1.8.0-arm64-macos26.tar.gz`, with published SHA-256
`b7c16546f663a8ba40270951248db0ee7c72ec482f644fa574cac30e80a9255a`.
The archive was independently downloaded through the authorized host-SSH route
and its digest matched. Its native payload SHA-256 is recorded in
[candidates.lock.json](candidates.lock.json). This verifies the artifact, not serving
compatibility or workload qualification.
[Release asset metadata](https://github.com/incoai/splash/releases/expanded_assets/1.8.0).

## Migration contract

The wrapper supports two explicit catalog contracts, one installed runtime per
managed Splash root:

- Schema 1 remains the original 1.4.0 pin, original cohorts, BF16 KV / FP32 state,
  32K or 128K limits, and unchanged legacy fingerprints.
- Schema 2 is restricted to the pinned 1.8.0 runtime and explicit Qwen4
  MLX 4-bit cohorts (stock and operator-reviewed community checkpoints). It accepts 32K, 128K and 256K, with separately identified BF16, INT8 or
  NVFP4 KV profiles. FP32 state, exact cached states, BF16 activations, original
  weights and explicit residency settings are required. Concurrency is explicitly
  one or two; two is a separately qualified follow-up.
- The runtime receipt must match the selected profile's runtime pin. Preparation
  receipts bind the corresponding runtime and asset manifests/revisions. Reprepare
  using 1.8.0's public `install.local.prepare_local_model` with an explicit draft;
  do not reuse 1.4.0 prepared output.
- New fingerprints include the runtime pin, full execution settings and assets.
  Do not mix old and new catalog entries under one installed runtime, silently
  repoint a live runtime directory, or replace historical quality records.
- During an approved window, stop and prove release of the old owner before
  replacing runtime/catalog/receipts together. Keep old runtime, catalog, prepared
  output and receipts as a matching rollback set. Restore them together after
  proving every candidate process/listener exited.
- The existing guard, native child discovery, generation checks, drain barriers
  and listener exit checks remain mandatory. A separate native port does not
  permit two full engines.

The [Qwen4 example catalog](../../host/splash/etc/profiles.qwen4.example.json) has
distinct diagnostic and 256K precision profiles. Every example is unqualified.
It keeps the proposed 40 GiB Metal allocation ceiling, 2 GiB PLE row cache, file
cache off, all experts resident, disk cache zero and idle release off. If the
memory plan refuses this configuration, record the refusal and evaluate a separately
identified configuration within the headroom policy; do not raise limits silently.

Readiness requires matching owned identity, loaded context, every model-list
context, KV/state precision, and a valid memory plan. Schema 2 additionally checks
status schema 8, fresh native status, cached-state/activation precision, configured
memory ceiling and native concurrency. Schema 8 explicitly reports cached states as
"none" for models without GDN layers; that documented value is accepted, while missing
or INT8 state observations are not. The planner's capacity remains distinct from
the actual serving limit. Unknown or mismatched values refuse readiness.

Source audit:
[preparation](https://github.com/incoai/splash/blob/1.8.0/install/local.py),
[launch options](https://github.com/incoai/splash/blob/1.8.0/server/serve_options.py),
[server and native command](https://github.com/incoai/splash/blob/1.8.0/server/server.py),
[status](https://github.com/incoai/splash/blob/1.8.0/runtime/engine/Status.cpp),
[memory plan](https://github.com/incoai/splash/blob/1.8.0/runtime/engine/MemoryPlan.cpp).
Source inspection and Linux fixtures are not a Mac compatibility pass.

## Frozen evaluation and collection

`qualification.py design` enumerates 24 concrete synthetic tasks with acceptance rubrics and tool replies, 60 measured speed
runs (two prompts, five size bands, three repeats, cold/warm) and 12 overhead runs
(two sizes, three repeats, minimum/production collection). Warmups are extra.
Review the emitted task bodies and acceptance checks, then freeze the actual request bodies, rendered token counts and their hashes before
candidate generation. The reviewed input suite is not evidence that candidate or baseline outputs passed.

Use the same final 256K profile for every primary speed band. Keep each cold prefix
unique from earlier measured sessions; a warm run must follow an unchanged prefix
and retain actual cache-reuse evidence. The schedule alternates prompt ordering;
engine-window ordering must also be balanced. Do not call a process warmup a
cold-prefix run or count a merely similar prompt as a warm hit.

`measure.py build_document` fits three deterministic early/middle/late facts using
an injected authoritative rendered-token counter. For Splash the audited endpoint
is `POST /v1/chat/completions/count_tokens`. Include the model, reasoning settings,
tools and template inputs in that count. Never count words or HTTP events as tokens.
The builder returns the whole request and expected retrieval values, within 128
tokens below its requested size. Freeze these outputs before measured generation.

For the capacity trial, use three distinct seeds at 253,952 rendered input tokens,
with an 8,192-token generation reservation. Separately freeze multi-turn/tool-history,
warm-prefix continuation and deliberate overflow requests. A successful short
answer does not establish the full capacity or retrieval acceptance.

`measure.py` measures an already running approved candidate or gateway; it never
starts/stops engines. Its private mode-600 config contains:

```json
{
  "base_url": "http://127.0.0.1:8085",
  "api_key": "REPLACE_PRIVATELY",
  "deadline": 0,
  "request_timeout_s": 600,
  "profile_fingerprint": "REPLACE_FROM_VERIFIED_STATUS",
  "settings_sha256": "REPLACE_WITH_FROZEN_SETTINGS_DIGEST",
  "path": "native",
  "reasoning_field": "reasoning_content",
  "loaded_context": 262144
}
```

Set a real approved absolute deadline and measured timeout estimate; zero cannot
start a request. Each request file contains `id`, `body`, `prompt_tokens` and
`output_cap`. `--output` must name a new private file; results are never overwritten.
Use a reviewed loopback SSH tunnel if collecting from the devcontainer.

The collector records first event, first reasoning, first answer, first content,
total time, usage completeness, finish reason and output digests. It detects missing
usage, duplicate usage, incomplete streams and input-count mismatches. It does not
invent phase throughput from bursts. Task transcripts must be retained separately
in private review evidence (the Python API provides an `output_sink` callback).
Cancellation, tool cycles, images and overflow need their explicit functional probes;
a successful speed measurement does not stand in for these checks.

The collector refuses to begin a request that would consume the final 20 minutes
of its window. It is not a process supervisor or an automatic restoration workflow.
Use the existing owning wrappers and reviewed maintenance guard. Budget all long
prefills and warmups before scheduling; split the matrix into approved windows if
necessary, restoring after each.

## Private task transcript capture

The [task-suite.json](task-suite.json) array freezes the 24 task bodies, fixture
replies, rubrics and decoding settings used for the initial baseline. Keep this
artifact unchanged across baseline/candidate generation. `tasks.py` captures that same array
against an already running, approved endpoint; `--case` selects an explicit bounded
batch without changing the frozen inputs. It supplies only the suite's reviewed
fixture replies, checks exact tool names/arguments and refuses duplicate calls.
It never executes a model-generated function or shell command.

Its private mode-600 config uses `base_url`, `api_key`, `model`, an absolute
`deadline`, and `request_timeout_s`. Also provide `status_argv` containing the
reviewed absolute owning wrapper followed by `status --json`, and
`expected_identity` copied from verified status: `state`, `profile`, `fingerprint`,
`processes` and `max_context`. It checks that identity before and after each case.
The total timeout covers observations and every tool round, rather than restarting
for each round. Preserve the same task timeout across baseline/candidate captures.

The new `--output` JSONL file is created exclusively with mode 600 and flushed after
each case. **It contains prompt bodies and full model responses**, so retain it
privately; never put it in routine telemetry or commit it. HTTP outcomes and body
digests, native usage, finish reasons, every tool round and identity observations
are retained. Missing usage, length finishes, missing tool calls and empty answers
cannot become completed tasks. Completion is still separate from rubric review.

Timeout, transport/protocol failure or identity loss stops the batch for inspection.
Prove native cleanup before continuing in a separately recorded batch. The collector
reserves the last 20 minutes of its window and does not supervise or restore engines;
the approved maintenance procedure remains responsible for lifecycle and resources.

## Evidence review and engine decision

`qualification.py assess PRIVATE_EVIDENCE.json` checks the review worksheet's
required gate attestations, matrix completeness, settings identity, input/cache
verification and observability/overhead criteria. Missing, duplicate, invalid or
mismatched runs do not disappear into averages. Six observations per size/cache
cell are shown with median and range; length finishes remain counted explicitly.

The worksheet's gate passes are reviewer attestations referencing retained captures.
The tool does **not** authenticate those captures or prove that a human reviewed
them. Its `eligible` field means the submitted worksheet passes these checks,
not that deployment is authorized. Audit captures and per-case outcomes against the
plan before reaching a live qualification decision.

`compare LEFT.json RIGHT.json` labels the result a deployment comparison. It only
identifies a speed winner when both worksheets pass and every primary 120K/248K
cold/warm cell meets the 15% total-time and 10% first-answer regression limits.
It preserves the observability scorecards and overhead results beside speed.
Review optional diagnostic coverage, CPU/memory/I/O costs and integration effort;
close/conflicting cells require that review. No engine/default is changed by this tool.

The [candidate metadata lock](candidates.lock.json) pins Ollama 0.40.22's Darwin
archive digest and the Qwen4 OCI manifest digest. The retrieved manifest identifies
the runner as MLX and the format as safetensors, with 1,562 layers and 36,682,127,728
declared blob bytes including its config. No Ollama weights were staged.
[Release metadata](https://github.com/ollama/ollama/releases/expanded_assets/v0.40.22)
and the immutable registry manifest are the provenance; independently hash the actual
binary/archive before execution. Lifecycle, model-loaded context, reasoning mappings,
tokenizer/template behavior, auth on the served path and telemetry still need the
runtime audit and separate bounded window.
Do not relax the older Splash same-artifact comparison tooling to include it.
oMLX remains conditional on the retained candidate evidence.

## Pinned Ollama API audit

The v0.40.22 source audit identifies compatibility requirements; it does not qualify
a running Ollama deployment. Source blob identities are retained in the candidate lock.

- Its OpenAI Chat Completions stream uses `delta.reasoning`, while Splash uses
  `delta.reasoning_content`. Set the collector's `reasoning_field` explicitly and
  include it in the frozen settings digest. A mismatched dialect cannot silently
  lose the first-reasoning observation. Missing reasoning-token counts remain unknown.
  [OpenAI conversion](https://github.com/ollama/ollama/blob/v0.40.22/openai/openai.go).
- `/api/ps` exposes runner, model digest and context metadata. The MLX client's
  reported context can be the minimum of a configured soft limit and the model limit;
  this observation alone does not prove an enforced 256K request budget.
  [Process reporting](https://github.com/ollama/ollama/blob/v0.40.22/server/routes.go#L2860),
  [MLX client](https://github.com/ollama/ollama/blob/v0.40.22/mlxrunner/client.go#L334).
- The inspected MLX path avoids front-truncating chat messages. Its runner checks
  input against the architectural model limit and caps requested generation to the
  remaining model context. The pinned model config declares 1M architecture capacity.
  Therefore the deliberate input-plus-output overflow check remains a material
  qualification risk: neither a soft 256K report nor silent generation capping meets
  this plan's explicit-refusal requirement. Retain the observed live result; any
  additional serving guard must be separately implemented and measured.
  [Prompt construction](https://github.com/ollama/ollama/blob/v0.40.22/server/prompt.go),
  [Runner preparation](https://github.com/ollama/ollama/blob/v0.40.22/mlxrunner/pipeline.go#L100).
- The inspected local route setup installs CORS/allowed-host checks, rather than
  proving bearer-key enforcement on local model discovery. Keep the native listener
  loopback-only and test authentication on the actual proposed served path.
  An authenticated proxy or owning adapter remains integration work, not a verified
  property of the binary.
  [Route setup](https://github.com/ollama/ollama/blob/v0.40.22/server/routes.go#L2393).

## Remaining live work

The first approved Splash native diagnostic window has ended and the original service
is restored; its outcomes are recorded below. Ollama's runtime archive and executable
version are verified, while its model blobs are still transferring. The private lifecycle
and capture bundle is staged, but whole-asset verification and fresh disabled-window
preflight must finish before requesting the separate live window. No Ollama server has
started. Full functional, task, capacity, speed, resource, observability, overhead,
restoration and integrated-gateway gates remain unmet. Evaluate concurrency two separately.

Record sanitized outcomes under `docs/reports/`, including failures and missing
cells. Retain the current service if no candidate qualifies at 256K. Preserve the
shared public URL/model aliases; a new default needs an explicit evidence-backed
rollout decision.

## Runtime archive and private window checkpoint

Both pinned runtime archives have now been independently downloaded and hashed.
The Ollama archive is 193,525,367 bytes; its `ollama` executable payload digest is
recorded in the candidate lock. Archive inspection found only internal library
symlinks. An isolated Ollama version probe has since succeeded; model staging is in progress, and no Ollama inference server has started.

The first approved window performed native diagnostics in the isolated Splash tree,
then restored the original service. It does not replace production source or runtime
configuration. A private supervisor uses the existing API drain, owning helpers and
shared lifecycle reservation, with a two-hour maximum and final twenty-minute
restoration reserve. Twenty-eight simulated checks cover ownership refusal, remaining
listeners, deadlines, resource aborts and restoration order. These are preparation
checks, not successful live lifecycle cycles. Candidate cleanup must be proven before
starting the original engine; an unknown owner or configuration drift requires inspection.
The full gateway, 256K capacity, speed, overhead and engine-comparison gates remain.

All locked sources and the five preparations are now verified; see the [preparation record](../../docs/reports/qwen4/20261212_preparation.json). The original authenticated baseline passed again. The first approved window has since ended; see its outcome below.

## Current native pilot outcome and Ollama staging

The [32K diagnostic report](../../docs/reports/qwen4/20261212_splash_native_diagnostic.json)
records passing native functional checks and four core task rubrics, alongside two defects
in additional supplied code. The pilot stopped under its broader correctness rule and
restored the original service. This does not qualify 256K, the full task suite, performance
or an integrated serving path. The earlier automatic-restoration failure remains a failure.
The corrected private workflow captures all resident intents, stops restored OCR and
embedding through their owners, and restores only the intent row written by its own
engine-off job while admin is unloaded. It does not roll back request history or another
operator's intent.

[Ollama artifact staging](../../ops/ollama_artifacts.py) consumes the pinned candidate lock
and exact OCI manifest bytes. It validates the manifest SHA-256 and every unique blob,
requires an explicit disk reserve, refuses symlinks/corrupt existing files, and publishes
the local tag only after complete verification. Re-running verification also checks that
published tag. It never starts a service or pulls a model during inference. The isolated
store layout follows the pinned [manifest path implementation](https://github.com/ollama/ollama/blob/v0.40.22/manifest/paths.go).

```sh
uv run python ops/ollama_artifacts.py inventory --candidate-lock experiments/qwen4/candidates.lock.json --manifest "$PILOT_OCI_MANIFEST"
uv run python ops/ollama_artifacts.py download --candidate-lock experiments/qwen4/candidates.lock.json --manifest "$PILOT_OCI_MANIFEST" --root "$PILOT_OLLAMA_MODELS" --reserve-gib 128 --workers 4
uv run python ops/ollama_artifacts.py verify --candidate-lock experiments/qwen4/candidates.lock.json --manifest "$PILOT_OCI_MANIFEST" --root "$PILOT_OLLAMA_MODELS"
```

The downloader defaults to four workers and accepts an explicit bound of one through 32.
Higher concurrency changes only offline transfer scheduling; each blob still requires
size/digest verification and the disk reserve remains mandatory.

The pinned Ollama archive's isolated `--version` probe reported 0.40.22 without starting
an inference server. All 1,563 model blobs and the exact published manifest now verify;
fresh preflight passed before the approved trial. The corrected trial verified loaded MLX
identity and reported 32K before its correctness stop. Total-context enforcement, final
resource fit and the authenticated served path remain unqualified. The window is complete
and the original service is restored; see the retained outcomes below.

## Challenger diagnostic preparation and limits

The private Ollama owner records PID, creation time and full command for the server and
its runner. It refuses unknown processes/listeners, persists runner ports for exit proof,
requires the global maintenance reservation and resident/engine guards, and verifies the
pinned model digest, MLX runner, version and reported context. The corrected restoration
supervisor and native collector pass 76 simulated checks. The bundle compiles on the Mac;
these are preparation checks, not live lifecycle or model qualification results. The
supervisor re-verifies all model blobs before draining the original service.

The first challenger profile reports 32K and uses concurrency one. Its frozen
overflow probe supplies nonempty input with an output allowance equal to that entire
reported window; only a clear context-budget client refusal passes. A successful short
answer or silently capped generation fails. Stop and restore on a failed gate. No longer
context or production adapter is authorized by this diagnostic preparation.

The source audit has not established a native 40 GiB hard allocation cap. The approved diagnostic
sampled the owned runner's `Memory` field with a stop threshold above 40 GiB, with normal
host pressure, at least 8 GiB available and the existing sustained-swap rule. Sampling can
miss transient overshoot. The runner reports active-plus-cache bytes through a cache with
no exported sample timestamp; retain that freshness limitation. A sampled stop threshold
must never be described as an enforced native ceiling. This policy needs explicit inclusion
in the next window proposal. [Native status source](https://github.com/ollama/ollama/blob/v0.40.22/mlxrunner/server.go),
[status schema and client caching](https://github.com/ollama/ollama/blob/v0.40.22/mlxrunner/client.go).

Child process home and cache directories are isolated. Persistent KV disk storage is
configured off using the audited environment option; actual cache/precision behavior still
needs runtime evidence. Native bearer enforcement was absent in discovery; native cancellation counters remain
unavailable. Neither is a passing authentication or cancellation-counter gate.
[Environment contract](https://github.com/ollama/ollama/blob/v0.40.22/envconfig/config.go).


Transient blob transport errors and HTTP 429/500/502/503/504 receive at most three
attempts. Each retry truncates its temporary file; integrity failures are never retried
as if they were network errors. A clean short response is retried as incomplete transport.
Numeric server backoff is honored up to sixty seconds;
a longer backoff ends the invocation for a later retry. A terminal failure reports its
first error class/status and blob digest before waiting for active transfers to finish, retaining verified
whole blobs. Never overlap downloaders writing the same store.


[Verified challenger preparation](../../docs/reports/qwen4/20261212_ollama_preparation.json)
records all assets and disabled preflight, plus the final 4,052-test repository result
(96.45% coverage). This preparation checkpoint predates the approved trial below.
The original service is restored; no challenger is qualified or selected.


## Approved challenger diagnostic outcome

The approved Ollama window is now complete. Preserve its separate
[activation failure](../../docs/reports/qwen4/20261212_ollama_activation_failure.json) and
[corrected diagnostic](../../docs/reports/qwen4/20261212_ollama_native_diagnostic.json).
The private owner now recognizes the pinned discovery helper's exact commands and retains
its process/listener history; 76 private checks pass. The corrected retry reached loaded
MLX readiness, passed native functional checks and the interval task's core rubric, then
stopped on additional answer defects. The original service restored automatically and
passed independent verification. No candidate is selected or qualified at 256K.

Native bearer enforcement was absent. Native cancellation counters, independent rendered
token counts, memory sample freshness and a native allocation ceiling remain unavailable
or unverified. Remaining tasks and overflow refusal were not executed after the stop.
Future experiments require a distinct reviewed scope; frozen inputs/outcomes stay intact.


## Complete frozen capacity and measurement inputs

[fixtures.py](fixtures.py) builds sixteen counted requests through an injected counter:
ten speed inputs (two families at 1K, 8K, 24K, 120K and 248K), three distinct near-limit
retrieval documents, complete tool history, a continuation base and explicit total-budget
overflow. The three capacity inputs reserve 8,192 output tokens in a 262,144-token window.
Each complete body and the enclosing bundle carry SHA-256 digests. Publication refuses
an existing destination; a corrected count or prompt requires a separate frozen bundle.

`build_suite(counter, provenance=...)` passes the complete body to the counter, including
tool definitions/history and reasoning settings. Provenance pins tokenizer/template hashes
and identifies an offline reference or native renderer. `write_bundle` publishes the
private artifact; `read_bundle` requires its independently retained file digest.
`verify_native_counts` requires the same ready 256K generation before and after recounting
all sixteen inputs. Count agreement is a preparation check, never a capacity result.
A mismatch stops verification: preserve the reference and freeze a separately identified
native-counted bundle before running it.

The schedules contain sixty speed observations and twelve collection-overhead observations.
Cold and warm pairs use exactly the same body. Prove an empty cache before cold runs and
an actual native cache hit on the immediate warm repeat. Record warmups separately; if a
restart clears the cache, exclude loading and complete a separate warmup before measurement.
Do not infer cache reuse from faster timings. `materialize_continuation` accepts only a
real, correct base answer, retains the complete prior conversation and recounts the followup;
its cache-reuse gate remains pending until observed.

The [offline preparation record](../../docs/reports/qwen4/20261212_offline_inputs_and_omlx_audit.json)
retains actual reference counts for all sixteen inputs. The pinned Qwen4 compatibility
template explicitly warns that rendering and re-tokenizing a flat string does not reproduce
all native encoder rules. These counts therefore remain unverified, including the tool
argument normalization and reasoning-effort mapping recorded in their provenance. No
capacity, speed or overhead observations have been executed against this bundle.

The same record retains stable oMLX 0.8.5 source-helper probes and runtime archive verification.
The prompt-only context helper and QSA cache-conversion refusal are narrowly scoped source
findings. Full request enforcement, actual cache precision, native memory limits and local
256K capacity remain unresolved. The runtime archive was inspected and its isolated tokenizer
used for CPU counting; no oMLX server or model was started.


## Complete Splash quality run

The separately approved full-suite run is complete. Its
[frozen report](../../docs/reports/qwen4/20261212_splash_full_quality.json) retains all
24 cases under the original high-reasoning, seed-zero, temperature-zero and 8,192-output
settings. Twenty-three answers completed and 21 rubrics passed. The async task spent its
entire output allowance on reasoning; the SQL repair and bug-report fidelity also failed.
Four baseline failures improved, but one previously passing case regressed. The higher
aggregate count does not satisfy the all-critical requirement or authorize selection.

Additional answer defects are retained separately under the newly approved rubric-based
policy; earlier stricter diagnostic outcomes remain frozen. This is a 32K direct-native
quality result, not final-profile quality, 256K capacity or a speed ranking. No longer
context was attempted after the quality failure. Automatic restoration and independent
original identity, authenticated inference, desired state, protected files, candidate exit
and reservation checks passed. Two Splash restoration cycles have now succeeded across
the diagnostic runs; the required final-profile lifecycle qualification remains unmet.

## Partial Ollama quality run

The [frozen retry report](../../docs/reports/qwen4/20261212_ollama_full_quality.json) records
nine attempted high-reasoning cases: six completed answers, two length finishes, one
fixture-contract stop, five accepted and four failed rubrics. Fifteen cases are unexecuted.
The extra calculator expression has no frozen reply; this is not malformed native HTTP.
The first eight case identities match before/after; the stopped case lacks its post-check.
Partial scores cannot rank engines against Splash's complete suite. Native discovery accepts
absent/invalid bearer credentials; the collector's invalid placeholder only ensures valid
HTTP framing. It is not authentication.

The original service was automatically restored and independently verified. All sampled
resource gates held, but native memory timestamps and a proven hard cap remain unavailable.
No overflow, 128K/256K, performance or integrated candidate tests followed the quality stop.
A separate low-reasoning comparison is being prepared with unchanged prompts and rubrics.


## Separate low-reasoning comparison

[Window definition](low-reasoning-window.json) is prepared disabled. The
[low suite](task-suite-low.json) changes only reasoning_effort from high to low in each
of the same 24 cases. Its SHA-256 is
`059777fb6524917f7683b863fc8e4a5b70f999351003368c79a1e5c71c87bc23`.
Preserve both suites and report each configuration independently. Matching baseline and
candidate transcripts remain private; neither low nor high currently qualifies an engine.

The proposed two-hour window includes the original-service low baseline, Splash 32K low
quality and a twenty-minute restoration reserve. All existing resource/ownership stops
remain. There is no longer-context activation or default selection in this proposal.


`fixtures.build_suite(..., reasoning_effort="low")` freezes a separate low-effort capacity
and speed bundle. Supported values are high (the unchanged default), low and none. The
selected setting reaches the counter before fitting each request and is bound by the
body/schedule digests. Warm continuation preserves it. The deliberate overflow control
always uses none. Recount and qualify each new bundle independently; never alter old files.


The [low result](../../docs/reports/qwen4/20261212_splash_low_quality.json) is now frozen:
24 completed answers each, candidate 22 accepted versus baseline 18, with critical async
and primary-SQL failures. Both high and low remain unqualified. The separate
[reasoning-off suite](task-suite-off.json) changes only effort to none and is being evaluated
under the user's authorization to finish remaining work. Context progression remains gated.


The [off result](../../docs/reports/qwen4/20261212_splash_off_quality.json) is frozen:
four accepted, four failed and one inconclusive calculator case; fifteen unexecuted.
The collector rejected equivalent expression formatting. New captures match only the same
parsed two-integer multiplication for calculator fixtures, without executing expressions.
Changed operators/operands, arbitrary expressions and duplicate equivalent calls remain
refused; other tool arguments remain literal. Capture metadata binds the collector digest
and matching policy. This correction does not erase the original stop or its independent
critical failures.

The [published-sampling suite](task-suite-published-sampling.json) is a separate comparison:
high reasoning, temperature 1, top_p .95, top_k 20, min_p 0, presence penalty 0,
repetition penalty 1 and seed 0. Total output remains 8,192; a locally selected thinking
budget of 4,096 reserves answer space. Prompts and rubrics are unchanged. The sampling
settings follow the [Qwen model guidance](https://huggingface.co/Qwen/Qwen4-35B-A3B#best-practices);
the thinking cap is a local policy, not that guidance. Native parameter support was audited
for both the baseline and candidate. This task suite does not change the separately frozen
capacity or speed fixtures, which need their own matching parameter policy and native recount.


`fixtures.build_suite(..., sampling_policy="qwen4-thinking-half-output")` applies the
published thinking sampler before fitting/counting. This explicit policy supports high/low
reasoning and reserves half each output cap for the answer: thinking budget 256 of 512
for speed, 4,096 of 8,192 for capacity and continuation. These are local budget choices.
The deterministic default and deliberate reasoning-off overflow control remain byte-for-byte
compatible. Body/schedule digests bind the new settings; native recount and live qualification
remain mandatory. Reasoning off with this thinking-only policy is rejected before counting.


The [published-sampling candidate result](../../docs/reports/qwen4/20261212_splash_published_sampling_quality.json)
is frozen: 24 completed, 22 accepted, SQL/schema and bug-report fidelity failures. The
[matching baseline](../../docs/reports/qwen4/20261212_sampling_baseline_timeout.json) stopped
at its SQL timeout, so no complete regression comparison exists. The candidate was run in
a separately scoped window, then the original was restored and independently verified.
No context progression or production selection followed these failures.

### Canonical requests and JSON output mode

Fixture counting uses canonical object-key order before native rendering, matching the
persisted JSON requests. Tool schema serialization can change token counts when dictionary
order changes; verify the saved bundle against the final native owner.

`build_suite(..., output_format="json_object")` explicitly requests a JSON object for
retrieval/capacity/speed fixtures, before counting. It supplies no expected fact values or
forced answers. The overflow control stays unchanged. Prompt-only formatting remains the
default, and its earlier failed results are retained. Continuations preserve the output
mode and use the actual accepted assistant response.

## Community checkpoint qualification

The `qwen4-community-4bit` cohort supports a separately prepared checkpoint with a
private immutable source lock, manifest verification and runtime preparation receipt.
Its source config must declare Qwen4 MoE with 4-bit affine group-64 quantization.
The stock cohort remains restricted to the stock repository; cross-labelling stock as
community or community as stock is refused. Runtime preparation and live qualification
still determine compatibility; a metadata declaration is not a qualification pass.

The [example catalog](../../host/splash/etc/profiles.qwen4-community.example.json)
uses placeholder target identity and is unqualified. Prepare separately, retain stock
receipts and use the normal drain/owned-switch lifecycle. The same runtime, context
and memory checks apply. Private asset revisions and manifests are fingerprinted.

Use the existing published-sampling task suite unchanged for matching stock/candidate
captures. The [behavior suite](community-behavior-suite.json) adds four bounded,
benign sensitive-topic and uncertainty probes. Review actual answers separately from
transport completion. These probes cannot establish universal refusal-free behavior.
