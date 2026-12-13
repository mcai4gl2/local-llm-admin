# Qwen4 setup and serving-engine decision

Date: 2026-12-12
Status: Archived; implementation and approved deployment complete. Qwen4 serves 256K through the existing public gateway; accepted task-quality limitations remain recorded.
Component: Inference / Splash runtime and model profiles
Next decision: Optional broader workloads and capacity are deferred in the Qwen4 follow-up; no required deployment work remains.

Acceptance update (2026-12-13): the user confirmed they are good for deployment after the
explicit quality decision. This supersedes the all-critical/no-material-regression blocker
for the documented current task results, while retaining their failed/partial status.
The [acceptance record](../../../docs/reports/qwen4/20261213_quality_acceptance.json) records
scope and unchanged remaining gates. Historical requirements and outcomes below remain
as recorded; they are not rewritten as passes.

## Recommendation

Evaluate **Splash 1.8.0 first**, **Ollama's MLX/DFlash Qwen4 build second**, and
**oMLX as the next alternative** if compatibility, quality, memory, speed or observability favors it.
The required serving window is **256K (262,144 total tokens)**. Rank qualifying candidates
on **speed and observability**; correctness, memory fit and safe restoration remain hard gates.
This is an evaluation order, not a measured performance ranking or default-engine change.

Requirement update (2026-12-12): the user requires 256K context and explicitly prioritizes
speed and observability. This supersedes the original 128K follow-up target. Short-context
pilots remain diagnostic steps and cannot qualify the final setup.

Splash already has an owning wrapper, backend adapter, authenticated gateway integration,
profiles and telemetry in this repository. Its current contract explicitly pins 1.4.0;
Qwen4 needs a separately audited runtime and profile update, not an extra model entry.
An Ollama or oMLX production backend would need lifecycle and gateway integration that
does not currently exist. First compare isolated candidates before building another adapter.

Use the official post-trained Qwen4 model as the initial target. Do not silently substitute
a modified checkpoint. Compare its usefulness against the existing selected model separately
from the same-Qwen4 comparison between serving engines.

## Verified evidence and limits

Sources were checked on 2026-12-12. A read-only Mac inventory was obtained through the
configured deployment target from a devcontainer. Hardware, live selection, memory,
disk space and runtime receipt were checked; deployment-specific values stay out of git.
Receipt metadata is not independent verification of the installed binary's digest.

- The released model is **Qwen/Qwen4-35B-A3B**, rather than “Qwen4 34B”. Its card lists
  35B main parameters, 3B activated, another 20B n-gram embedding and 2B MTP, with
  native 1,048,576-token context. The MTP weights were updated on December 7. These
  figures do not establish local memory use or a qualified serving window. [S1]
- Splash 1.8.0 explicitly supports Qwen4 MLX and GGUF checkpoints plus an automatically
  selected DFlash2 draft. Its documented platform is Apple M3 or newer and macOS 26.4+.
  Its release reports improvements against older Splash on other hardware/workloads;
  those are upstream results, not this deployment's benchmark. [S2, S3]
- Ollama lists `qwen4:35b-a3b-dflash2-nvfp4` as an MLX build, about 37 GB to download.
  Include this candidate rather than relying on old llama.cpp-only Ollama comparisons.
  Its current release is v0.40.22; verify the selected model manifest against the pinned
  binary before the pilot. [S4, S5]
- oMLX 0.8.5 supports Qwen4 and MTP. Its 0.8.6rc1 release adds Qwen4 DFlash; the latter
  is explicitly a release candidate and should remain a separate optional experiment. [S6]
- `mlx-community/Qwen4-35B-A3B-4bit` is a 32.2 GB text/image conversion, without the
  MTP head or video support. Its card references a specific mlx-lm development PR;
  upstream MLX compatibility must not be assumed for this repository's pinned stack.
  Splash uses a separate DFlash2 draft, so lack of an MTP head does not by itself
  disqualify that Splash candidate. [S7]
- llama.cpp has documented Qwen4 and MTP support and is a useful GGUF control if a
  discrepancy needs isolation. The published vLLM/SGLang examples target NVIDIA
  hardware, so they are not the initial path for this Mac deployment. [S8]

No Qwen4 download, installation, inference, benchmark, service switch or deployment
was performed during planning. Historical Splash results remain unchanged and do not
qualify Qwen4 or the new runtime.

## Options and selection rule

| Option | Role | Main question before adoption |
|---|---|---|
| Splash 1.8.0 + MLX 4-bit + Inco DFlash2 | First pilot; reuses the existing backend design | Does the new launch/status/ownership contract remain compatible, and does the task suite pass? |
| Ollama v0.40.22 + Qwen4 DFlash2 NVFP4 | Second pilot; operational and performance challenger | Do end-to-end results justify adding an owning backend, and does the exact artifact use the intended runtime? |
| oMLX 0.8.5 + suitable Qwen4 oQ4/MTP artifact | Optional alternative | Does it improve required quality, memory or prompt-processing behavior enough to justify another backend? |
| oMLX 0.8.6rc1 + DFlash2 | Experimental follow-up only | Does its benefit justify using an RC and resolving new compatibility differences? |
| Existing MLX stack | Potential low-change baseline after support audit | Does its pinned runtime actually support the architecture and required modalities? |
| llama.cpp + matching GGUF | Diagnostic control | Does a same-weight comparison explain a candidate failure or performance difference? |

Reject candidates that fail the 256K, correctness, memory or minimum observability gates.
Compare eligible candidates on the speed matrix and observability scorecard below. Prefer
a meaningful speed improvement when required observability remains complete; for speed
results within the declared margin or inconclusive, prefer better verified diagnostic
coverage and lower collection overhead. If both axes are equivalent, prefer the existing
Splash integration. If the fastest candidate has weaker optional observability, present
the tradeoff explicitly rather than hiding it in a weighted score. Scope an Ollama or
oMLX adapter only when the retained evidence justifies it. If no candidate qualifies at
256K, retain the current service and report the unmet requirement; do not substitute 128K.

## Starting configuration

- Reference envelope: a 64 GiB Apple-silicon system meeting the selected runtime's OS
  requirements. This is a planning envelope; recheck the private host inventory immediately
  before execution. A 4-bit artifact is plausible here, not proof of capacity.
- Initial Splash target: `mlx-community/Qwen4-35B-A3B-4bit`, with
  `incoai/Qwen4-35B-A3B-DFlash2`. Pin immutable revisions and asset digests, including
  tokenizer/template and vision assets. Confirm the draft/version combination against 1.8.0.
- The final profile must serve **262,144 total tokens**, including rendered input, tool
  definitions/history, reasoning and answer output. Reserve 8,192 tokens for generation
  in the near-limit capacity test, leaving at most 253,952 rendered input tokens. Verify
  these counts with the pinned tokenizer/template and the runtime; no silent truncation.
- Start with a **32K diagnostic smoke**, one concurrent request, and a proposed **40 GiB
  Metal allocation ceiling**. Progress through 128K to the required 256K. The ceiling is
  provisional and excludes some host overhead; inspect the 256K memory plan before launch.
  Do not silently raise the ceiling or shrink context to produce a pass. If the plan fails,
  evaluate a separately identified KV precision/PLE streaming configuration within the
  headroom policy; record an unmet requirement if none qualifies.
- First establish correctness with BF16 KV, FP32 recurrent state, exact cached states and
  BF16 activations where supported. Record ANE use and test GPU-only behavior if needed
  to isolate precision differences. Test INT8 KV or NVFP4 KV as separate candidate profiles
  when needed for 256K capacity or speed. BF16 is a short-context correctness reference,
  not a requirement that the final 256K profile use BF16 KV.
- Begin with reasoning high for representative tasks; test low and off explicitly, with
  each engine's documented parameter mapping. Never assume the older model's reasoning
  behavior or historical reasoning-off failures transfer to Qwen4.
- Keep cache policy explicit: no persistent cache for the initial cold runs; separate
  clean cold sessions from repeated-prefix warm sessions. Record PLE streaming, expert
  residency, file cache and disk I/O. Splash can stream the n-gram table from SSD; model
  download size, Metal allocation, summed RSS and physical memory use are different. [S9]
- Start with the MLX artifact to avoid conflating GGUF split-table choices with the first
  runtime migration. A later GGUF candidate must inventory every shard, n-gram table,
  vision projector and draft; a “Q4” label alone does not specify total download or RAM.
- Stage only the first candidate's artifacts initially. Calculate disk requirements from
  the pinned manifests, including source, prepared output, draft, temporary files, old
  runtime and rollback copies. Do not download the whole quantization repository.
- Require 256K at concurrency one before adoption. Concurrency two is a separate bounded
  follow-up and does not imply two simultaneous full 256K requests are qualified. Defer
  1M context, concurrency four, co-resident GPU services and video support.

## Phase 1 — offline preparation and compatibility audit

1. Inspect existing runtime/profile receipts and verify archive/binary identities before
   relying on them. Preserve the old runtime and prepared assets as a rollback set.
2. Obtain the 1.8.0 release metadata, exact archive digest and CLI/API schema. Audit changes
   in local preparation, launch command, native child discovery, authenticated status,
   readiness, aliases, context reporting, telemetry and shutdown semantics.
3. Review these integration points before changing code:
   - `src/local_llm_admin/splash_profiles.py` and byte-identical
     `host/splash/lib/profiles.py`: hard-coded runtime pin, cohort allowlist,
     safetensors/prepared-asset checks, precision validation, context and fingerprints.
     Extend the current 32K/128K allowlist explicitly to 262,144 for eligible new profiles;
     verify loaded readiness and every model-list context against that value. Keep old
     profiles and runtime limits unchanged.
   - `host/splash/bin/splash`, `host/splash/lib/` and runtime/profile/receipt examples:
     pinned invocation, ownership generations, stop proof, preparation receipts.
   - `splash.py`, `backends.py`, `splash_monitor.py`, `splash_telemetry.py`,
     `docs/splash-telemetry.md`: new response shapes and capability evidence.
   - `docs/shared-inference.md`, inference gateway and drain coordination:
     stable public model identity, native alias translation, admission and cancellation.
4. Choose an explicit migration contract: retain support for the audited old runtime while
   adding the new one if feasible; otherwise specify an atomic wrapper/runtime/catalog
   replacement and matching rollback. Never globally change the pin and leave old receipts
   apparently valid.
5. Give the final Qwen4 profile an accurate identity, such as `qwen4-stock-4bit-256k`,
   with distinct precision variants where needed. Keep 32K/128K diagnostic profiles separate.
   Do not reuse the historical modified-4bit profile or its quality record.
6. Write failing tests before implementation for new runtime/profile acceptance, invalid
   receipts, old-profile compatibility, 256K precision/context checks and changed status
   shapes. Cover requested-versus-loaded context mismatches, input-plus-output overflow,
   no silent truncation, missing telemetry, counter reset and stale observation handling.
   Preserve unknown-owner refusal, guarded drain/stop and native listener exit checks.
7. Reuse the existing qualification tooling where applicable. Any experiment additions
   belong in `experiments/`; reusable deployment tooling belongs in `ops/`.
   Do not relax existing cross-runtime comparison restrictions to force a paired score.
8. Prepare a concrete private command sheet with artifact sizes/digests, unused loopback
   endpoint, auth, original engine/residents/intent, drain procedure, stop proof,
   restoration commands, resource limits and deadline. Then request the live window.

## Phase 2 — bounded candidate qualification

Proposed budget: at most two hours for the Splash window, reserving its final 20 minutes
for restoration. The Ollama comparison is a separate bounded window with the same
restoration reserve. These are proposed limits, not execution authorization. Estimate
long-context prefill time and total request counts before scheduling: if the 256K matrix
cannot fit, split it into additional explicitly scoped windows with restoration after each.
Do not silently omit long-context cells, reduce repeats after seeing results or overrun a
window. Unfinished conditions remain unqualified. No paid external judge is needed;
use deterministic checks and reviewed task outputs initially.

At each window, capture current state and successful baseline inference, drain existing
requests, stop the verified original engine through its owning workflow, and suspend
conflicting residents. An alternate port does not permit simultaneous full engines.
Use an isolated candidate runtime directory and loopback endpoint; prevent the admin
watchdog or another operator's switch from starting a competing engine during the window.

Freeze the inputs, settings and pass criteria before candidate inference:

- **Functional:** authenticated model discovery, text streaming, reasoning/final separation,
  stop/EOS behavior, token usage, JSON/schema cases, tool-call/return cycles, one image
  smoke where supported, cancellation followed by successful inference, unknown-model
  refusal, clean shutdown and restoration. Premature EOS is a failure.
- **Tasks:** 24 reviewed cases: six code tasks, six tool/structured-output tasks, six
  extraction/long-document tasks and six representative chat tasks. Require all designated
  critical cases to pass and no material regression versus the selected baseline on the
  reviewed rubric. Report per-case results; this is bounded task acceptance, not broad
  statistical proof of model quality.
- **256K capacity and correctness:** require loaded context of 262,144 from runtime and
  gateway/admin observations, then run three distinct near-limit documents with rendered
  input up to 253,952 tokens and 8,192 generation tokens reserved. Place independently
  checkable facts at early, middle and late positions and require all designated retrieval
  checks to pass. Include a multi-turn/tool-history case, a warm-prefix continuation and
  a deliberate input-plus-output overflow that must be refused clearly. Record actual
  input, reasoning/output counts and finish reasons. A configured limit or short completion
  alone does not prove 256K capacity or broad long-context quality.
- **Speed:** ten frozen prompts, two each near 1K, 8K, 24K, 120K and 248K rendered input
  tokens (K = 1,024), with 512-token output caps. Measure under the final 256K profile
  for all bands so allocation/context settings do not confound the primary comparison.
  Three recorded repeats per candidate in cold-prefix and warm-prefix conditions, plus
  separately accounted warmups. Keep cold-prefix separate from process/model cold-start;
  a warm run must be a real follow-up with a known unchanged prefix, not an assumed hit.
  Record exact token counts and cache reuse, and account for every failed/truncated run.
  Order-balance sessions within the maintenance budget. Report each size/cache cell,
  with the 120K/248K cells primary for selection; never mask them with short-prompt averages.
- **Metrics:** load time, first streamed event, first reasoning token, first answer text,
  total task time, prefill tokens/s, decode tokens/s, useful output rate, native token counts,
  errors, memory pressure, swap delta and disk activity. Label prefill/decode rates as
  unavailable when the runtime lacks valid phase timings; do not derive them from HTTP
  event counts. DFlash can emit bursts: HTTP events are not individual generated tokens.
  Keep native and gateway timing distinct, with p50/p95 where the sample count supports
  them and raw observations/ranges otherwise.
- **Resources:** require normal pressure, a proposed minimum 8 GiB host headroom under
  the declared measurement method, and no sustained swap growth across repeated rounds.
  Existing nonzero swap is a baseline, not an automatic failure. Stop on critical pressure,
  unexplained ownership, crash loops or failure to reserve restoration time.
- **Observability:** complete the source/coverage and overhead scorecard below; all minimum
  diagnostic requirements must pass on the proposed served path, including cancellation,
  counter reset, restart and stale/unavailable telemetry cases.
- **Operational:** every functional lifecycle case must pass. Require three successful
  start/stop/restoration cycles within the declared window or mark that condition untested.
  Never turn missing evidence into a pass.

Different quantizations/drafts make Splash-versus-Ollama a deployment comparison, not
an isolated engine speed claim. Where possible add a same-artifact control; otherwise
label the confound and judge task quality alongside latency. Predeclare a proposed
meaningful-win threshold of at least 15% lower end-to-end median latency in each primary
long-context size/cache cell, with no more than 10% regression in those cells' first-answer
latency medians and no quality, resource or required-observability regression. Conflicting
cells produce a workload-dependent outcome, not a blanket winner. With small samples,
report distributions/ranges and uncertainty; do not claim statistical superiority from
these thresholds alone.

After each window, stop and verify all candidate process generations/listeners are gone;
restore original runtime/catalog/env/intent/residents, then confirm authenticated gateway
inference. Keep failed and partial results, and restore even if the candidate passes.

## Observability scorecard and benchmark overhead

For each candidate, record each capability as **verified native**, **verified gateway/host
derived**, **missing**, or **unverified**. Include the endpoint/log source, units, population,
sampling interval, reset semantics and runtime/profile fingerprint. Unsupported counters
remain unknown; aggregate counters must not be presented as per-request observations.

| Area | Minimum adoption requirement | Additional diagnostic value |
|---|---|---|
| Identity and capacity | Verified engine/model/profile and loaded 262,144-token limit; correct attribution across switches/restarts | Artifact/draft/precision identity in a diagnostic export |
| Request outcomes | Request correlation, completion/error/cancellation, elapsed time, first-content observation and explicit missing/partial usage | Prefill, first reasoning, first answer and decode phase breakdowns |
| Token accounting | Actual prompt/output usage on successful test requests, explicit completeness and no duplicate rollups | Reasoning/cache-hit token breakdowns with documented semantics |
| Resource health | Host pressure, swap delta, memory measure scope, owned process liveness and freshness | Metal allocation, KV occupancy, PLE/expert residency and SSD I/O |
| Failure diagnosis | Actionable sanitized logs for load failure, overflow, cancellation, engine exit and refusal; stale/reset states visible | Queue delay/depth, concurrency, draft acceptance and cache eviction reasons |
| Reviewability | Reproducible benchmark export with timestamps, settings, sources and per-case outcomes; no credentials or prompt bodies in routine telemetry | Existing dashboard integration with request-to-log correlation |

Minimum visibility can come from documented gateway/host instrumentation when native
support is absent. Identify implementation effort and collect actual proof in the isolated
pilot; planned instrumentation is not a verified capability. Preserve existing population
boundaries between shared-gateway requests, direct native requests and aggregate snapshots.
Use the existing gateway request timeline where available; extend it only through a scoped,
tested change if a required field is missing.

Measure observability cost with the same candidate/settings and order-balanced runs at
8K and 248K, comparing the minimum measurement harness with proposed production collection
enabled. Use three repeats per condition and the same cache state. Require no dropped
records in this bounded test and a proposed maximum 5% median task-time overhead; report
memory/CPU/I/O costs too. Noise or an incomplete trial makes the overhead result inconclusive,
not zero. Sample host resources at a fixed recorded cadence and avoid per-token database
writes. A different instrumentation setting invalidates the earlier overhead qualification.

The final report must show the speed matrix beside this scorecard, collection overhead,
missing evidence and integration effort. Engine selection requires minimum observability
at 256K; optional diagnostics decide close speed results rather than overriding correctness.

## Phase 3 — integrate only the qualified choice

- For Splash: deliver the tested runtime/profile migration through the existing backend.
  Keep the shared LiteLLM URL and public model aliases stable. Qualify both direct native
  requests and the actual gateway path before selecting Qwen4 for normal use.
- Advertise only verified model/runtime capabilities. New upstream Responses/Anthropic
  endpoints do not automatically exist through this project's Chat Completions gateway.
  Vision and tool behavior need end-to-end checks; MLX artifact video remains unsupported.
- If Ollama wins, scope an owning adapter using the existing backend registry, exclusive
  resource policy, readiness/identity checks, drain barrier, telemetry and rollback.
  No generic process-name killing, automatic model pulls during requests or bypass of
  the shared gateway's model validation.
- Revalidate the required 256K total context through the actual gateway, including rendered
  near-limit input, output allowance, overflow refusal, cancellation and diagnostic attribution.
  Run a bounded sustained workload at the qualified profile; then test concurrency two
  separately. Lower-precision KV and persistent caching require their own checks.
- Expose the qualified 256K limit, runtime/profile identity, request timings/usage, memory
  evidence and telemetry coverage in the admin's existing views. Verify exported evidence
  and visible diagnostics agree. Candidate-side instrumentation alone does not qualify
  the final integrated path; preserve explicit unknown/stale states and source boundaries.
- Retain the previous profile for rollback. A new default requires an explicit rollout
  decision supported by the report, not merely successful loading.

## Validation, records and lifecycle

For this planning-only change: check Markdown links, whitespace, public-safe content and
the private denylist before staging. No application behavior changed; runtime tests do
not establish anything about this research.

For later implementation: run `uv run pytest --cov --cov-fail-under=80`,
`uv run ruff check src tests scripts`, `uv run mypy src scripts`, profile-copy parity and
`cmp AGENTS.md CLAUDE.md` inside the devcontainer. Tests cover changed behavior first.
Linux gates do not substitute for Mac/gateway qualification.

Move this plan into `plans/active/` when implementation starts, updating both indexes and
relative links. Archive the completed record under the relevant component with original
outcomes intact. Store sanitized qualification evidence in `docs/reports/`; never modify
the frozen earlier Splash JSON. Append devlogs; stage only, without an unauthorized commit.

Related work: [Splash qualification backlog](../../backlog/splash-qualification.md),
[existing evidence](../../../docs/reports/splash/INDEX.md),
[candidate qualification](../../backlog/platform/20261101_regression-cases-and-candidate-qualification.md),
[resource-fit previews](../../backlog/platform/20261101_resource-fit-and-qualified-profiles.md),
[host operating guide](../../../host/splash/README.md).

## Sources

- S1: [Official Qwen4 model card](https://huggingface.co/Qwen/Qwen4-35B-A3B)
- S2: [Splash 1.8.0 README](https://github.com/incoai/splash/blob/1.8.0/README.md)
- S3: [Splash 1.8.0 release and benchmark scope](https://github.com/incoai/splash/releases/tag/1.8.0)
- S4: [Ollama Qwen4 DFlash2 NVFP4 artifact](https://ollama.com/library/qwen4:35b-a3b-dflash2-nvfp4)
- S5: [Ollama v0.40.22 release](https://github.com/ollama/ollama/releases/tag/v0.40.22)
- S6: [oMLX release notes and stable/RC distinction](https://github.com/jundot/omlx/releases)
- S7: [MLX 4-bit conversion and limitations](https://huggingface.co/mlx-community/Qwen4-35B-A3B-4bit)
- S8: [Hugging Face Qwen4 launch and inference support](https://huggingface.co/blog/qwen4)
- S9: [Splash 1.8.0 server settings and PLE streaming](https://github.com/incoai/splash/blob/1.8.0/docs/server.md)

## Implementation progress

- [x] Inspect existing profile, ownership, launch and telemetry contracts.
- [x] Audit and pin 1.8.0 release, model/draft manifests and API schemas.
- [x] Add failing migration/precision/context tests; implement versioned profiles and launch.
- [x] Prepare frozen reference-counted inputs, evidence validation and private command sheets.
- [x] Independently recount matching inputs against the final native 256K owner.
- [x] Pass Linux quality gates and public-content scan.
- [x] Obtain authorization for remaining bounded live windows and qualified rollout.
- [x] Complete bounded candidate disposition: Splash deployed with the explicitly accepted quality exception; Ollama remains ineligible and its failed/partial diagnostics are retained.
- [x] Integrate the accepted choice; actual gateway/admin, external access, restart and paired rollback verified.
- [x] Record selection outcome and archive after required deployment work is complete.

Existing research outcomes above are retained. Local tests cannot qualify live 256K capacity.

### Offline implementation evidence

- Added schema-2 Qwen4 profiles for Splash 1.8.0 while retaining schema-1 1.4.0
  profiles, limits and fingerprints. Runtime and preparation receipts stay bound.
- Added explicit execution/precision settings, indexed-shard and tokenizer/template/
  vision presence checks, strict schema-8 loaded-context/memory/concurrency/freshness
  checks, and full model-list context validation in host and admin paths.
- Gateway discovery advertises verified loaded context only. Overflow errors are
  sanitized and clear; requests are not silently truncated. UI displays runtime,
  precision, fingerprint and separate unverified workload qualification.
- Runtime identity is carried in telemetry epochs/exports; missing runtime identity
  remains unknown. Existing reset/stale/population boundaries are retained.
- Locked the target/draft manifests (32,969,440,632 source bytes) and Ollama OCI
  manifest; added bounded staging/verification tooling, concrete 24-case inputs/
  rubrics, speed/overhead schedules, a deadline-bound streaming collector and
  conservative worksheet/comparison checks. These are not live pass results.
- The [pilot guide](../../../experiments/qwen4/README.md) records commands, sources,
  contracts, limitations and remaining live evidence. A private maintenance worksheet
  exists; fresh host state is captured, while preparation and the guarded sequence remain incomplete.
- Initial full gate: 3,966 passed, four skipped, one deployment-manifest failure;
  fixed by listing the two new example catalogs. Preserve that original result.
- Focused profile contract: 314 tests passed with 100% statement/branch coverage.
  Host deployment tests: 74 passed. Browser checks: 17 passed.
- Final full gate: 4,007 passed, four skipped; 96.49% total coverage, with the
  profile contract at 100%. Ruff, strict mypy, parity and public-content scan passed.

### Initial external prerequisites (superseded by the host SSH checkpoint)

The configured Mac rejected the devcontainer's SSH authentication. Its forwarded
agent socket refused connections; no local identity was available. An asynchronous
request to restore forwarding is pending. A final authentication/forwarded-agent
recheck remained unavailable. No live service mutation was attempted.

Published Splash/Ollama archive pins were retrieved, but the attempted independent
Splash archive download and bounded retry encountered TLS/network timeouts. Binary/archive verification
remains incomplete. No runtime or full-model download has been performed on the Mac.
The plan stays active: remaining original gates, live reports, engine selection and
final integrated-path qualification have not been reduced or marked complete.

### Host SSH preparation resumed

The user authorized SSH from the host machine. That route succeeded; the earlier
devcontainer authentication failure remains a historical observation, not a current
access blocker. Project tooling and repository edits still run in the devcontainer.

- Captured fresh private owning-engine, listener, launchd, intent, resident, resource
  and authenticated discovery state. A baseline gateway request completed successfully.
- Independently downloaded and hashed the Splash 1.8.0 archive; its native payload
  also has a recorded SHA-256. The old release archive matches its pin and the
  currently installed native binary matches that archive.
- Deployed source hashes match the expected base/candidate versions. A private
  rollback snapshot of runtime, helpers, configuration and app source was copied
  and verified before any service mutation.
- Staged the candidate runtime and configuration in an isolated pilot tree with
  a verified unused loopback endpoint and a separate private key. No live catalog,
  runtime link, admin environment or serving selection was changed.
- Locked target/draft downloads are in progress, with three additional transfer
  workers and a separate disk reserve. Whole-file digests remain mandatory;
  partial files and transfer completion are not asset verification.
- Frozen 24-case baseline capture and output review are complete against the original
  service; the immutable report below retains all failures and method limits.
- Preparation receipts, the final maintenance command sequence and window approval
  remain outstanding. Full capacity, comparison and integrated-path gates still apply.

### Frozen baseline task evidence

The [baseline record](../../../docs/reports/qwen4/20261212_baseline.json) preserves
24 captured cases: 20 completed responses, 18 accepted against the frozen rubrics,
two length finishes, two timeouts and two completed-answer rubric failures.
Inputs/decoding settings are now frozen in the public task-suite artifact. The
original owning generation was unchanged. This bounded baseline does not qualify
Qwen4, 256K capacity, speed, restoration or the final integrated path.

Latest full gate after task collection and reasoning-dialect support: **4,024 passed,
four skipped, 96.49% coverage** (644.78 seconds). This does not qualify live behavior.

### Verified preparation and first-window readiness

The [preparation record](../../../docs/reports/qwen4/20261212_preparation.json) preserves
independent size/SHA-256 verification of all 19 source files (32,969,440,632 bytes),
five prepared profiles with matching runtime/source receipts, and both runtime archive
pins. No candidate server has started. The original authenticated gateway still passes
its baseline check with semantic intent preserved and GPU residents absent.

The first native-only window has a concrete private command sheet, disabled configuration,
loopback endpoint/auth, frozen functional inputs/task subset, deadline/resource supervisor,
owning stop/exit checks and restoration verifier. Seventeen simulated supervisor checks
passed, including two new failing-before-fix checks for retaining clean startup refusals
without continuing after unknown cleanup. These checks do not prove live restoration.

The first window estimates long-context timing and tests diagnostic profiles before the
larger matrix is scheduled. It preserves the two-hour maximum and final twenty-minute
restoration reserve. Production admin/shared inference are unavailable during these
native trials. Production source/runtime configuration stays installed. Full 24-case,
three-document, speed/overhead, three-cycle and integrated-path requirements remain.

### First approved native window outcome

The user approved the first two-hour window. Its [activation failure](../../../docs/reports/qwen4/20261212_native_activation_failure.json)
and [corrected retry](../../../docs/reports/qwen4/20261212_splash_native_diagnostic.json)
are preserved separately. The original service is restored and authenticated inference,
semantic intents, candidate exit and reservation release were verified within the deadline.

The 32K BF16 profile loaded and passed bounded native authentication/discovery, streaming,
reasoning high/low/off, JSON schema, image, cancellation/recovery and unknown-model checks.
The four selected task cores passed their frozen rubrics; however, the code answer also
contained a failing supplied test and an optional function with an undefined variable.
The broader correctness-stop rule ended the pilot. These additional defects do not
retroactively change the frozen core rubric scores. No 128K/256K inference, complete task
suite, speed/overhead matrix or final integrated-path qualification was performed.

The first automatic restoration failed because the procedure missed OCR's desired running
intent; recovery also encountered the API's already-active selection refusal. Both defects
were corrected with failing-before-fix private tests, and the retry restored automatically.
This is one successful candidate restoration cycle, not the required three-cycle gate.

The separately planned Ollama source staging now uses its pinned OCI manifest and requires
all 1,563 blobs (36,682,127,728 bytes) plus the exact published local manifest to verify.
The isolated archive/version probe succeeded without starting a server. Its live window
still needs separate approval after preparation is complete. No candidate is selected.


### Challenger preparation checkpoint

The full repository gate after OCI staging tests passed: **4,039 passed, four skipped,
96.49% coverage** (650.75 seconds). Fifty-two private lifecycle/capture simulations pass,
including generation reuse, unknown listeners, remembered runner ports, native status
field casing, sampled health-triggered restoration and explicit overflow-refusal parsing.
The isolated tool bundle compiles on the Mac; no Ollama serving process has launched.

Model downloads remain in progress. A controlled offline downloader restart retained
verified whole blobs and increased its bounded worker count from four to eight; partial
transfers were discarded only after the original downloader generation exited. The exact
published manifest and every blob must verify before disabled-window preflight/approval.
The separately proposed diagnostic retains the restoration reserve and current-service
rollback. Native authentication, context enforcement, memory sample freshness and the
lack of an audited native allocation ceiling are explicit limitations; none is a pass.


### Conditional alternative source check

While challenger assets transfer, a read-only review of pinned oMLX v0.8.5 found an
authentication dependency and chat-tokenization endpoint. Its server context check compares
prompt tokens with the configured window; that check alone does not establish this plan's
input-plus-output refusal contract. No oMLX runtime/model was downloaded or executed.
[Server source](https://github.com/jundot/omlx/blob/v0.8.5/omlx/server.py)
(blob `5806ff6d889a3ecb9f57cec78ea5bd3f71b37bb4`).

Upstream [issue 6165](https://github.com/jundot/omlx/issues/6165) is closed and contains
reports of long-context Qwen4 prefill/MTP memory spikes under different artifacts/settings.
Its discussion references proposed fixes; closure alone does not prove those fixes are in
this pinned stable release. Treat this as a follow-up audit target if oMLX is needed, not as
local evidence, a performance ranking or a reason to silently change release/artifact pins.


Latest validation after the transfer-bound change: **4,043 passed, four skipped,
96.49% coverage** (653.93 seconds); Ruff and strict mypy pass. The private suite now has
56 passing checks, including activation-time asset refusal and hidden listener ownership.
No further repository code change is pending validation. Whole-model verification and
fresh disabled-window preflight remain outstanding while downloads continue.


The expanded-concurrency transfer ended with a staging failure after its in-flight files
finished, retaining 743 verified blobs (24,644,232,281 bytes). The earlier tool discarded
the underlying error detail, so its cause remains unclassified. Added tested bounded
transient retries and prompt safe draining diagnostics, then resumed with eight workers
after proving the prior downloader exited and its partial files were absent. All 25 focused
staging tests, Ruff and strict mypy pass; the full repository gate is rerunning. Source pins
are unchanged. Full asset verification and separate live approval remain outstanding.


The retry-tool full gate passed: **4,049 passed, four skipped, 96.49% coverage**
(742.39 seconds). Ruff and strict mypy pass. Private lifecycle/capture checks now total
71, including serialized observer access, atomic process/port snapshots and refusal-reason
validation. The resumed transfer continues without a reported error; no candidate is qualified
or selected, and no Ollama live window has been approved.


The eight-worker retry also stopped, retaining 1,171 verified blobs (33,440,727,657
bytes); its reported validation class may have masked the original failure. A single
missing-blob probe then downloaded and verified successfully. Two new regressions
reproduced clean short-response handling and secondary cancellation masking; both are
fixed, with strict digest rejection preserved. All 28 staging tests, Ruff and strict
mypy pass. The full gate is rerunning, and remaining blobs are resuming from verified
whole files. Neither historical transfer failure is assigned an unproven cause.


The corrected transfer completed: all **1,563 blobs / 36,682,127,728 bytes** and the
exact published manifest verify. Fresh disabled-window preflight passed protected-file,
original-generation/profile, desired-intent, idle-work, candidate-absence, free-reservation
and resource checks, plus authenticated original discovery/inference. The challenger
configuration remains unapproved with no deadline; no Ollama server has launched. The
full repository gate is still running before the final preparation report is frozen.


### Ready for separate challenger window decision

[Ollama preparation evidence](../../../docs/reports/qwen4/20261212_ollama_preparation.json)
is frozen. Final repository validation: **4,052 passed, four skipped, 96.45% coverage**
(968.77 seconds); Ruff and strict mypy pass. All 28 staging tests and 71 private
lifecycle/capture checks pass. Whole-store verification and fresh disabled preflight pass.

The concrete proposal is a separate native 32K, concurrency-one diagnostic, at most two
hours with its final twenty minutes reserved for restoration. Production admin/shared
inference will be unavailable during the trial. Restore on correctness, protocol,
identity, context-refusal or resource failure. A sampled runner-memory stop above 40 GiB
is proposed because no native hard allocation cap is established; the cached memory
sample has no exported timestamp and may miss transient overshoot. Require normal host
pressure, at least 8 GiB available and the sustained-swap stop rule. This limitation must
be explicit in approval. Configuration remains unapproved with no deadline until then.

The earlier Splash outcomes remain frozen. No candidate is selected; the 256K, full task,
speed/overhead, integrated-path and restoration-cycle gates remain unmet. The active plan
must not be archived as complete or described as an E2E-qualified setup.


### Approved Ollama window outcome

The user approved the separate two-hour 32K diagnostic, explicitly including the sampled
memory policy. Fresh preflight passed. The [first activation attempt](../../../docs/reports/qwen4/20261212_ollama_activation_failure.json)
failed in startup ownership and automatic restoration before successful model load.
After proving the supervisor exited and its reservation remained unchanged, manual
recovery restored the original service; independent authenticated and ownership checks passed.

The pinned runtime's discovery-helper contract was incompatible with the initial private
owner. Five failing-first checks now cover strict helper forms, retained listener history
and orphan refusal; all 76 private checks pass. The original exception detail was not
retained, so that causal inference remains labeled. An immutable corrected retry retained
the same absolute collection deadline and twenty-minute restoration reserve.

The [corrected native diagnostic](../../../docs/reports/qwen4/20261212_ollama_native_diagnostic.json)
reached exact runtime/model/MLX readiness and reported 32K. Native high/low/off streams,
unknown-model refusal, schema output, image input and post-cancellation recovery passed.
Native discovery accepted absent/invalid bearer credentials; this is not an authentication
pass. Cancellation counters and independently verified rendered token counts remain absent.

The interval task passed seven core checks and the answer's supplied assertions. Added
claims nevertheless failed: a one-element malformed interval raises IndexError despite
the documented ValueError, and one of eight docstring examples fails because its expected
output includes a trailing comment. The same broader correctness stop used for Splash
was applied without retroactively failing the core rubric. Remaining tasks and the frozen
overflow probe were not run after that stop. Neither capacity nor explicit overflow is
qualified, and this is not evidence of a measured 256K capacity failure.

Automatic restoration passed on the corrected retry. Independent verification confirmed
original profile/fingerprint/context, authenticated discovery/inference, all desired intents,
protected files, candidate exit and free reservations. This is one successful Ollama
restoration cycle, not the required three. All 93 resource samples met the pressure/headroom
gates with no observed swap growth; a maximum 15.086-second sampling gap and unknown native
memory-sample age prevent any claim of continuous headroom or a hard allocation ceiling.

The latest public-code gate remains 4,052 passed, four skipped, 96.45% coverage; subsequent
changes are private pilot fixes, reports and documentation. No production configuration
replacement, default-engine change, commit or performance ranking occurred. Keep this plan
active: 256K capacity, full quality, speed/overhead, integrated-path and cycle gates remain
unmet. A later experiment must have its own explicit scope and may not rewrite these frozen
outcomes, silently relax the stop policy, or substitute a smaller serving window.


### Continued implementation: complete inputs and next-candidate audit

The resumed goal remains the complete 256K setup and engine decision. Current read-only
host checks confirm the restored original identity, no candidate and free reservations.
Offline work now fills the incomplete fixture preparation gate while auditing stable
oMLX 0.8.5. No new service window or model loading is authorized by these preparation steps.

- Add failing-first checks for three distinct near-limit documents, all ten speed inputs,
  tool history, a warm continuation retaining its exact prefix, overflow probes and
  immutable manifest verification. Count receipts must distinguish offline preparation
  from native verification; a guessed count can never qualify capacity.
- Implement a reusable fixture freezer in experiments/qwen4, with explicit tokenizer
  provenance and mandatory revalidation against the candidate's rendered-token path.
  Preserve the existing task suite and all captured results.
- Audit oMLX's exact stable context, memory, KV, tokenizer and startup contracts before
  any model transfer. Its prompt-only context helper and reported QSA quantization issue
  are unresolved adoption risks, not measured local capacity failures. Stage the isolated
  hash-pinned runtime archive for inspection; do not start a server.
- Validate focused tests before the required full pytest/coverage, Ruff/mypy and public
  scan. Append the evidence and devlog here; no new checkpoint plan or commit.

A clarification is pending on the next run's stopping policy: complete the original
24-case rubric/material-regression evaluation, or retain immediate stopping for any
defect in added answer content. Prior frozen outcomes remain unchanged either way.


The fixture freezer now passes nineteen focused checks (52 with existing measurement and
qualification tests). A pinned offline counter built all sixteen requests with 291 count
calls. The three near-limit documents measured 253,947, 253,930 and 253,950 reference input
tokens; tool history measured 253,949. Every count remains explicitly unverified against
the native encoder. The pinned compatibility template warns against assuming flat-string
re-tokenization equivalence. The frozen bundle, sixty speed entries and twelve overhead
entries are preparation, not executed observations. Warm continuation still requires a
real accepted response and native cache proof.

Stable oMLX 0.8.5 archive size/digest verified. Read-only mounting failed without escalation;
container extraction refused one interpreter symlink, so complete app extraction is not
claimed. The extracted tokenizer imported in isolation for CPU-only counting. Stubbed
source-helper probes confirmed prompt-only validation and rejection of auxiliary-state
QSA caches on the audited conversion path. They do not prove full-route behavior or local
capacity. See the separate [offline evidence](../../../docs/reports/qwen4/20261212_offline_inputs_and_omlx_audit.json).
No new model download, service activation or production selection occurred.


### Prepared next live run (disabled; approval pending)

A separate two-hour Splash 1.8.0 run is staged with a twenty-minute restoration reserve.
It first collects the frozen 24-task suite at 32K with the existing settings and
180-second per-task limit. The proposed policy completes the rubric-based review while
retaining added-content defects; timeout, protocol, ownership and resource failures still
stop collection. Context progression is prohibited until all critical cases and the
material-baseline-regression gate pass. This policy needs explicit confirmation because
the two completed diagnostics used a broader immediate stop.

If quality passes and the time budget permits, inspect the native memory plan before
128K and 256K BF16 profiles. Freeze and independently recount a separate native 256K
bundle, then attempt explicit overflow refusal, three capacity documents, tool history
and actual warm continuation in that order. No request may enter the restoration reserve;
unexecuted cases remain pending. Lower KV precisions are outside this proposal. Keep the
40 GiB native ceiling, normal pressure, 8 GiB available and existing sustained-swap stop.
No default change, final-profile quality qualification, integrated-path result or speed
ranking follows from this bounded run alone.

The isolated tool bundle is hash-pinned and compiles on the Mac. The disabled configuration
guards 22 files and permits only those three profiles. Initial configuration preparation
refused the already repaired shadow topology without switching service. Four failing-first
regression checks now validate the retained adapter/port-file hashes and actual owner link,
rather than replacing them. Combined private preparation checks: 43 passed. The original
service remains selected; approval has not been recorded for this next window.


Validation after this preparation: 4,071 passed, four skipped, 96.50% coverage (928.13s).
Ruff and strict mypy pass, canonical instruction/profile copies match, and the public scan
has zero hits across 23 patterns including new files. Private next-window checks total 43.
No candidate activation or engine selection occurred; the complete E2E goal remains active.


### Second approved Splash window: complete quality result and restoration

The user approved the prepared two-hour run and rubric-based full-suite policy. Fresh
whole-asset verification, pinned binary digest, guarded files and original authenticated
inference passed before activation. All 24 frozen cases were captured at the 32K BF16
profile. Twenty-three answers completed; 21 rubrics passed. Three critical failures remain:

- code-3 exhausted all 8,192 completion tokens in reasoning without a final implementation.
- code-4 gives an invalid expression-index constraint conversion and a transaction write
  path requiring columns absent from the supplied schema; the concrete repair is unusable.
- chat-5 invents absence of a displayed error message from absence of captured error text.

The baseline accepted 18 cases. Four previous failures improved, but chat-5 regressed;
aggregate improvement cannot override the all-critical or material-regression gates.
Added answer defects are recorded separately. The PostgreSQL constraint restriction was
checked against [its primary documentation](https://www.postgresql.org/docs/current/sql-altertable.html);
reviewed Python implementations were exercised with bounded synthetic checks. See the
[frozen full-quality report](../../../docs/reports/qwen4/20261212_splash_full_quality.json).

The failed gate prevented every longer-context probe. Restoration completed automatically
351.370 seconds after window approval, well before the reserve. Independent proof confirmed
original identity, authenticated inference, desired state, protected files, absent candidate
and free reservations. All 151 resource observations had normal pressure and at least
24.002 GiB available, with no observed swap growth. Maximum sample gap was 23.289 seconds;
these samples do not establish continuous bounds or peak allocation. This is the second
successful Splash diagnostic restoration, not three final-profile cycles.

No production files/default were replaced, and no 256K or performance result is inferred.
Public implementation is unchanged since 4,071 passed / four skipped / 96.50% coverage.
Preserve earlier frozen reports, including stricter diagnostic stops and failed activations.

### Next challenger full-quality preparation

Prepare a distinct disabled two-hour Ollama run with all 24 frozen task IDs, unchanged
settings and rubric-based review. Reuse the exact tested owner, supervisor and collector;
only isolated paths and the explicit scope document differ. Permit only the audited 32K
NVFP4 profile. Stop collection on protocol, timeout, identity or resource failures. Only
if quality passes may the already frozen overflow diagnostic run; no 128K/256K progression
is included. Preserve the twenty-minute restoration reserve and sampled 40 GiB stop,
normal pressure, 8 GiB headroom and sustained-swap policy. Native hard cap/authentication
and total-context enforcement remain unavailable or unverified. Approval is not recorded.


The challenger preparation is now staged disabled. All 1,563 blobs (36,682,127,728 bytes)
and the exact manifest re-verify; 80 guarded files match, tools compile, candidate/status
listener and reservations are absent/free. The immutable bundle keeps runtime code equal
to the previously tested implementation. All 76 private owner/capture/supervisor checks pass.
No challenger server or model was started. The separate live window still requires approval.


### Approved challenger full-quality window: startup observation failure

The user approved the staged run. Fresh original identity/guard checks and authenticated
inference passed; all locked blobs reverified before the original service was drained.
The first launch failed before loaded-model readiness: listener inventory returned no
visible owner while the subsequent connect probe succeeded. Immediate cleanup encountered
AccessDenied on the recorded server PID; later owning status proved absence, and the
supervisor restored the original automatically. No task inference occurred in this attempt.

Use the debugging workflow within this existing coherent plan. The leading hypothesis is
listener binding between the two non-atomic observations; persistent permission-related
invisibility remains a competing explanation. The cleanup denial may coincide with process
exit, but the retained error alone does not establish that cause. Add deterministic failing
checks for inventory/probe interleaving and transient identity denial. Re-observe up to three
times with full generation checks; never treat persistent denial as absence, never accept
an unrelated listener, and never signal a reused PID. Preserve the failed attempt, verify
restoration independently, then prepare an immutable corrected retry using the original
absolute approval deadline. No wider permission or resource relaxation is proposed.


### Corrected challenger retry: partial quality capture and verified restoration

Seven failing-first private owner checks now reproduce the observation races and retain
refusal for persistent denial, invisible listeners, foreign listeners and reused PIDs.
All 83 private owner/capture/supervisor checks pass. An immutable retry used a new owner
directory and the original absolute approval deadline; no permission or resource bound changed.

The retry reached the pinned MLX runner at 32K. Nine frozen tasks were attempted: six
completed answers, two length finishes and one collector fixture-contract stop. Five rubrics
passed; four failed. The async answer had no final implementation; the JSONL answer ended
with incomplete tests; the primary PostgreSQL upsert illegally assigns a generated column;
and the calculator case requested an unprovided second fixture. That last outcome is not
malformed native HTTP. All eleven captured HTTP responses were 200. Fifteen tasks and the
overflow probe remain unexecuted. The final case lacks its post-case identity snapshot due
to the contract stop; the preceding eight retain matching before/after ownership.

Only common cases can be compared: baseline accepted four of these nine, with two code
improvements and a calculator regression. Do not compare this partial score to Splash's
complete 24-case score. Added defects and partial implementation checks remain distinct
from critical acceptance. See the [frozen retry report](../../../docs/reports/qwen4/20261212_ollama_full_quality.json).

Automatic restoration and independent authenticated discovery/inference, original identity,
desired-state, guarded-file, candidate-absence and free-reservation checks passed. There
were 292 resource observations, all normal pressure, minimum 22.522 GiB available and no
observed swap growth; maximum gap 14.136 seconds. The 271 cached native observations peaked
at 26.558 GiB, with unknown native sample age. These are sampled bounds, not a hard native
allocation ceiling. This is two successful loaded Ollama diagnostic restoration cycles;
failed startup attempts do not count toward final-profile lifecycle qualification.

The next controlled configuration is low reasoning, explicitly required by the original
plan. Freeze a separate suite changing only reasoning_effort, collect a matching original
baseline and repeat Splash quality before any longer-context progression. Preserve all
high-reasoning records; a low pass cannot retroactively qualify high. Preparation is offline
or read-only; another service-changing window still requires approval. Public runtime code
remains unchanged since 4,071 tests passed, four skipped and 96.50% coverage.


### Low-reasoning quality window prepared, disabled

The [reviewable window definition](../../../experiments/qwen4/low-reasoning-window.json)
and [separate suite](../../../experiments/qwen4/task-suite-low.json) are now frozen. Exactly
one body field changes in each of the 24 cases: reasoning_effort high to low. All prompts,
tool fixtures, critical rubrics, temperature zero, seed zero and 8,192 output allowance match.
Low-suite SHA-256: `059777fb6524917f7683b863fc8e4a5b70f999351003368c79a1e5c71c87bc23`.
The new immutable tool bundle retains every runtime script byte from the tested Splash
window; only its suite data changes. Its SHA-256 is
`8004e9c9ba6c504f150c9a5404ba48a21f6aa6aaa2f51fa4cc27da54c0142f36`.

Proposed maximum is two hours, including a twenty-minute restoration reserve and a matching
low-reasoning baseline through the original authenticated gateway. Then run Splash's 32K
BF16 profile on the same suite, at 180 seconds per complete task, with frozen-rubric review.
The native 40 GiB ceiling, normal pressure, 8 GiB available and sustained-swap stop remain.
No 128K/256K activation, overflow, KV change or production selection is included. Every
unexecuted gate remains pending; low results cannot overwrite high failures. On any stopped
baseline, inspect before candidate activation and retain incomplete comparison limits.

Both candidate owners/listeners are absent, reservations are free, protected files match,
original identity matches and authenticated original inference succeeds. The disabled
configuration permits only 32K and explicitly guards against an Ollama process being present.
Ninety-five combined private supervisor/configuration/fixture/owner/capture checks pass.
No model was loaded for this preparation. Another live window is not yet approved.


### Broad authorization to finish remaining work

The user explicitly authorized all remaining qualification, integration and final rollout
work. This resolves the prior per-window approval dependency. Continue within the declared
two-hour window limits and twenty-minute restoration reserve, preserve resource and
correctness gates, and restore between separately scoped experiments. No new approval is
needed for those remaining steps. This does not authorize silently lowering requirements,
rewriting frozen failures, committing changes or selecting an unqualified configuration.
The existing goal record remains blocked because its tool cannot reactivate an unfinished
goal; that metadata limitation does not prevent authorized work.


The context fixture freezer currently hard-codes high reasoning. Before a low/off candidate
can reach longer-context testing, add an explicit validated reasoning setting to fixture
construction. Native counting must receive the selected setting before fitting, and body
and schedule digests must bind it. Preserve high as the default and leave frozen inputs
unchanged. Test low/off rendering and count effects, invalid-setting refusal and default
compatibility before implementation; the deliberate overflow control remains reasoning off.


### Completed low-reasoning comparison; reasoning-off follow-up

Both original-service baseline and native Splash captured all 24 low-reasoning cases with
completed answers, no length finish, timeout or protocol stop. Baseline accepted 18; Splash
accepted 22. Six prior baseline failures improved, while async cleanup and the preferred
SQL repair regressed. The async answer waits for all children before inspecting exceptions;
a failing child plus blocked sibling reproduces failure to cancel/propagate. The preferred
SQL upsert requires columns absent from the supplied schema; a valid alternative is retained
in the review rather than claiming every SQL path fails. Added answer defects remain separate.
See the [frozen low report](../../../docs/reports/qwen4/20261212_splash_low_quality.json).

The original was automatically restored and independently verified. All 287 resource
observations had normal pressure, at least 20.414 GiB available and no observed swap growth;
maximum sampling gap 14.680 seconds. Three Splash diagnostic restorations have now succeeded,
but these do not satisfy three cycles on a qualified final 256K configuration.

Under the user's broad authorization, a new two-hour reasoning-off window is active with
the same twenty-minute restoration reserve. Its separate 24-case suite changes only
reasoning_effort to none; SHA-256
`c590002f023b0f932e86d18fed183c1fede6353349af5f20ab93804a6fde5204`.
The matching original-service baseline runs first. Then evaluate Splash 32K; only a complete
critical-quality and material-regression pass permits native memory-plan inspection and
128K/256K BF16 progression. Native fixture freezing must select none, independently recount,
and retain actual generation identity. No lower KV precision or automatic default selection
is included. Incomplete matrices remain pending for further bounded windows already authorized.

The native freezer's two new CLI checks failed first and now pass (ten adapter checks total).
The next immutable tool bundle digest is
`49db4db750b27cbccf9124404f122dd41fe44fdc24f273697c60d414a98a2bd0`.
It incorporates the tested reasoning-aware fixture builder; the earlier live bundles remain
unchanged. The full repository coverage gate is running after that public code change.


### Off diagnostic stop and next configuration audit

The reasoning-off collector stopped at calculator input `137*29`, while its fixture spells
`137 * 29`. This is a formatting-equivalent expression, not a malformed native request.
Preserve the original stop and add a collector correction that matches only identical
parsed integer-multiplication expressions; no expression is evaluated and arbitrary/new
operations or duplicate calls remain refused. Test whitespace variants, invalid syntax,
changed operands/operators, non-calculator strictness and duplicate canonical calls first.
The off async implementation and SQL examples independently fail critical rubrics, so
correcting the collector does not qualify the old run or permit context progression.

The official Qwen4 card recommends nonzero sampling: thinking temperature 1.0/top_p .95/
top_k 20, non-thinking .7/.80/20 with presence penalty 1.5. Previous temperature-zero
runs remain diagnostic evidence. Audit exact native parameter support before freezing a
separate published-sampling comparison. Preserve prompts/rubrics and the 8,192 total cap;
a uniform, separately declared thinking budget may reserve room for final output. Keep
one fixed seed; do not search seeds or select a lucky answer. Source:
https://huggingface.co/Qwen/Qwen4-35B-A3B#best-practices


### Reasoning-off outcome and published-sampling configuration

The [off result](../../../docs/reports/qwen4/20261212_splash_off_quality.json) preserves
nine attempted cases: four accepted, four failed and one inconclusive calculator fixture
stop; fifteen remain unexecuted. Baseline accepted 17 of 24. Async cleanup, schema-valid
SQL, timezone conversion and JSON-only output fail independently of the collector bug.
Original restoration passed automatically and independently. All 186 resource samples
had normal pressure, minimum 20.453 GiB available, no observed swap growth and a maximum
13.636-second gap. This is the fourth Splash diagnostic restoration, not a final 256K cycle.

A separate published-sampling suite retains the same prompts, rubrics, tool replies and
8,192 total output cap. Its digest is
`9e8a1bd8f1f7a37db5c2e1403556670e161fe21da7c18ddb46aa43ac18bf0fba`.
Settings are high reasoning, temperature 1.0, top_p .95, top_k 20, min_p 0, presence
penalty 0, repetition penalty 1 and fixed seed 0. A separately declared local 4,096-token
thinking budget reserves output room; this half-budget is not an upstream recommendation.
Native request support was audited in both runtime versions before freezing inputs.
The two-hour window includes a matching original baseline, Splash 32K quality and the
20-minute restoration reserve. It does not include context progression. Corrected fixture
matching is identified by collector digest and policy in the new capture. Earlier bundles
and outcomes remain immutable. New tool archive SHA-256:
`64bb4dee6cfb1998e82646cf6d74808cd8e07f8292ffec15f7117f5cf3e927df`.


Capacity/speed preparation now accepts an explicit published-thinking sampling policy,
with half-output thinking budgets (256 speed, 4,096 capacity). Four public regression
checks failed before implementation and pass afterward; all 91 focused checks pass.
The default frozen inputs and overflow control are unchanged. The native-freezer CLI
forwards this policy before native counting; three CLI cases failed first. No capacity
bundle has been generated or executed with this policy yet, and the current live tools
archive remains unchanged.


### Published-sampling baseline timeout; separately scoped candidate capture

The baseline completed three cases and timed out at SQL after 180 seconds. Two rubrics
pass; async failure cleanup is independently reproduced as failing. Twenty baseline cases
remain unexecuted. The frozen stop policy ended that window before candidate activation.
Original process identity was unchanged and authenticated discovery/inference passed.
All 338 resource samples had normal pressure, minimum 22.628 GiB available and no observed
swap growth. See the [frozen baseline stop](../../../docs/reports/qwen4/20261212_sampling_baseline_timeout.json).

Under the existing broad approval, a new two-hour candidate-only window uses the exact
same published-sampling suite and immutable collector, with 20 minutes reserved for
restoration. It can establish candidate task outcomes but cannot establish the missing
full baseline comparison. No context progression or default selection is in its scope.
The original-window stop remains unchanged; no seed or answer retry selection is used.

All eleven native-freezer adapter checks pass after the explicit sampling CLI change.
The prior full coverage run passed 4,091 tests with four skipped and 96.49% coverage;
a final run now includes the four newer sampling-policy checks.


### Published-sampling candidate result and current deployment blocker

The [separate candidate report](../../../docs/reports/qwen4/20261212_splash_published_sampling_quality.json)
retains all 24 completed cases and 28 successful HTTP responses, with no timeout,
length finish or protocol stop. Twenty-two critical rubrics pass. The primary SQL repair
still requires absent columns, and the bug-report rewrite invents that no error message
was produced. Primary async behavior now passes bounded-concurrency, ordering, error and
cancellation cleanup checks. Additional answer defects remain separate, without changing
prior review criteria. The incomplete matching baseline cannot establish a full regression pass.

Automatic restoration and independent original identity, authenticated discovery/inference,
protected-file, desired-intent, candidate-exit and reservation checks pass. All 176 resource
samples have normal pressure, minimum 22.599 GiB available, no observed swap growth and
maximum 15.207-second sampling gap. This is the fifth successful Splash diagnostic
restoration; no final 256K lifecycle cycle has been qualified.

No examined configuration currently satisfies the prerequisite quality gate. The plan's
explicit fallback therefore applies: retain the current service and report unmet requirements.
Higher-context activation, native 256K capacity/overflow, controlled performance/observability
comparison, integrated candidate qualification and production promotion remain blocked.
Ollama's retained high run also fails quality and its native hard-cap/context evidence remains
unqualified; its explicit high/low/off functional smoke does not establish workload quality.
oMLX remains an optional source-audited alternative, with unresolved context/cache questions
and no qualified model runtime. No engine ranking or automatic adapter selection is supported.

The user has already authorized bounded live work and rollout. Further approval is not the
missing gate. An additional candidate/configuration needs a concrete technical rationale;
do not repeatedly regenerate the same tasks, alter critical rubrics, or deploy an unqualified
candidate merely to make the delivery status complete. The active plan retains incomplete
live qualification and rollout work rather than marking it delivered.


### Final repository validation and pending acceptance decision

The final code state passes 4,095 tests (four skipped), with 96.45% coverage against the
80% requirement. Ruff, strict mypy, canonical instruction/profile parity and whitespace
checks pass. The public-data scan reports zero hits across 23 private denylist patterns,
including the new report files. Recent window supervisors have exited; original ready
identity remains correct. Changes are staged without committing.

Asked the user whether to retain the all-critical correctness requirement or explicitly
accept the two known limitations and continue remaining qualification. This is a pending
acceptance-requirement decision, not a request to repeat the already granted live-action
approval. Until a reply changes the requirement, preserve the current gate and original
service. No silence or elapsed time is treated as acceptance.


### Resumed completion audit (2026-12-13)

Goal status is active again; reactivation does not answer the pending quality-requirement
question. A fresh read-only live check confirms the original ready identity, candidate
absence, closed candidate listener and exited last supervisor. The preceding work turn
made concrete progress through captures, collector fixes, final tests and restoration;
there is no live collector or test process to wait on now.

The [consolidated readiness audit](../../../docs/reports/qwen4/20261213_deployment_readiness.json)
links immutable source evidence to each remaining gate and places the empty speed matrix,
final-path observability scorecard and unmeasured collection overhead together. Empty cells
are explicit missing evidence, not zero latency or overhead. Preparation and authorization
checkboxes now reflect completed work; native recount and live qualification remain open.
No acceptance criterion, current model selection or deployment status changed.


### Accepted quality exception; context policy repair (2026-12-13)

User acceptance now permits remaining qualification. The next native window completed
a 128K diagnostic (exact values inside a Markdown fence, not strict JSON), activated
256K, and froze/recounted all 16 fixtures. Overflow failed because upstream clamps the
requested output budget. Original service restored and independently verified. See the
[immutable context result](../../../docs/reports/qwen4/20261213_native_context_overflow.json).

Implement a pinned frontend source overlay that rejects input plus requested output
above the loaded window. Add an opt-in schema-2 context policy to the profile fingerprint
and runtime receipt; verify the exact patched source at load/start/readiness. Keep legacy
fingerprints unchanged. Test policy validation, boundaries, invalid budgets and source
drift before applying to stopped candidate and staged production runtime. Recount frozen
inputs under the new identity and rerun overflow before capacity. No quality waiver
waives resource, context, integration or restoration requirements.


### Context admission, canonical fixtures and structured capacity (2026-12-13)

The guarded frontend now returns HTTP 400 `context_length_exceeded` for combined
overflow. The installed release contained unchecked-hash bytecode, so the installer
invalidates frontend pycs and guarded launches force source-hash validation. The actual
imported function and native endpoint were both verified. Original archive/runtime source
and failed diagnostics remain preserved.

A separate fixture defect changed tool-history counts when persisted JSON reordered
schema keys. Native repeated counts established the one-token difference. Counting now
uses persisted canonical order; the replacement bundle preserves documents and rubrics.
See [context diagnostics](../../../docs/reports/qwen4/20261213_context_policy_diagnostics.json).

The [first near-limit request](../../../docs/reports/qwen4/20261213_native_capacity_format.json)
retrieved all three exact values with 253,947 input tokens, but wrapped JSON in Markdown.
Strict presentation remains failed. A newly frozen request configuration uses explicit
`response_format: {"type": "json_object"}` without supplying answer values. Fresh native
recount and all original capacity checks remain required. Nine diagnostic restorations
have succeeded; this does not convert failed generation checks into qualification.

The prepared speed matrix also uses this explicit JSON mode. Each cold/warm pair shares
one frozen request and salt; each pair receives a previously unused native cache namespace.
The audited runtime hashes `cache_salt` into the native cache key. Require zero native
cached tokens for cold observations and positive reuse on the immediate identical warm
request. All 60 observations and separate warmups remain required; no performance request
has run yet. This controls prefix state without mixing model reload time into measurements.


### Native structured capacity accepted (2026-12-13)

All six generation cases pass exact JSON, retrieval, usage and stop checks under explicit
JSON-object mode: three near-limit documents, tool history, warm base and actual
continuation. The continuation reuses 249,984 of 250,029 input tokens. Strict overflow and
all 16 native recounts pass. Resources remain within the declared limits. Original
restoration is independently verified; see the
[capacity report](../../../docs/reports/qwen4/20261213_native_structured_capacity.json).

The native 60-observation speed window has begun after restoration and fresh preflight.
Collection overhead, final gateway/admin qualification and production promotion remain
open. The native result does not establish arbitrary long-context task quality.


### Native speed and terminal-marker correction (2026-12-13)

All 60 native speed observations pass with verified cold/warm prefix state; the
[report](../../../docs/reports/qwen4/20261213_native_speed.json) retains every measurement.
The original service was independently restored. A subsequent incomplete monitoring
trial exposed a completed-response timeline race at SSE DONE. The
[frozen failed trial](../../../docs/reports/qwen4/20261213_collection_terminal_race.json)
is retained; two real-socket regressions failed before the gateway correction and
pass with all 89 gateway/timeline checks. Corrected application staging is prepared;
production collection and installed gateway rollout remain pending.


## Final outcome — deployed 2026-12-13

[The production rollout report](../../../docs/reports/qwen4/20261213_production_rollout.md)
and [frozen record](../../../docs/reports/qwen4/20261213_production_rollout.json) confirm the
installed source/runtime, 256K gateway capacity, tools/image/cancellation, restart and
stale/counter-epoch behavior, live DOM, external authenticated access and persistent
selection. The existing public URL, model alias and key are preserved; concurrency is one.
The previous whole application/runtime/catalog/assets/private environment are retained.
Actual paired rollback was exercised successfully after a probe failure before the final
successful window. The final deployment supervisor exited after finalization.

All 60 native speed observations and 120 controlled collection observations passed.
There is no comparative engine-speed winner claim. Native execution counters remain
separate from gateway/billing populations. Final installed resources had a minimum of 14.63 GiB
available with normal pressure and no swap growth. Local gates: 4,128 passed, four skipped,
96.49% coverage; Ruff, strict mypy, public scanner and source/profile parity passed.

The 22/24 task result and incomplete matching baseline remain failed/partial evidence under
the user's explicit acceptance. They are not converted into full quality qualification.
The [operating guide](../../../docs/qwen4-serving.md) records tested settings and rollback;
[optional follow-up](../../backlog/platform/20261213_qwen4-followup.md) tracks broader scope.
No Git commit was authorized or created; changes are staged.
