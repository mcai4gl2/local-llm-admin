# Local usage accounting without a LiteLLM dependency

**Implemented and deployed · 2026-12-27.** [Operating guide](../../../docs/local-usage.md) · [Qualification evidence](../../../docs/reports/local-usage-20261227.md)

The local page is the default. Bounded collection prioritizes availability, with independent engine and proxy reports. A verified schema 18 backup and matching application were preserved. The retained gateway import matched source counts and token sums, and a second pass imported nothing. Three live requests matched the expected request and token deltas on the unchanged engine. Automated browser results and physical Safari status are recorded separately in the report. No complete-capture or billing guarantee is claimed.

**Scope** — Implement local request accounting as the default for Usage. Start with the shared gateway, admin Chat and local quality work. Keep direct engine traffic visible as a separate measurement until attribution is proven. Retain optional LiteLLM reports. Changing how clients connect or making the gateway mandatory requires a separate decision.

## What the dashboard should answer

- How many local inference calls ran today, which models handled them and how many input and output tokens did they report?
- How much came from clients, interactive admin Chat, tests and local judges? Which applications can we identify reliably?
- How does that compare with the past week or month, including cached input, peak hours, cancellations and failures?
- Which engines, services and time periods have incomplete data? Can an operator distinguish an idle day from a failed collector?

**Success means** the default page works with no LiteLLM key, no connection to LiteLLM and no client configuration changes. Each observed inference attempt contributes at most once. Every chart states what it covers. Performance retains latency, throughput, raw request diagnostics and native counters. This is operational metering, not billing.

## Pre-implementation evidence and gaps

Paths below are relative to `src/local_llm_admin/`. See the [shared gateway guide](../../../docs/shared-inference.md), [timeline plan](20261101_shared-request-timeline.md) and [current phone navigation](20261227_mobile-tabs.md).

| Path | What exists | What to change |
|---|---|---|
| Usage page | `static/usage.js` asks LiteLLM for daily and session reports via `litellm_usage.py`. Local model filtering and pagination limits can leave gaps. | Load local summaries first. Preserve date controls and move existing reports behind an explicit optional view. |
| Shared completions | `inference_gateway.py` and `gateway_timeline.py` track request IDs, dispatch, outcomes and reported prompt/completion counts. A bounded queue may drop writes. | Reuse the existing request lifecycle. Record valid cached counts and coverage. Extend the backend allowlist, API filters and UI for Glimmer, currently missing from timeline attribution. |
| Admin Chat | `app.py` and `chat.py` call the selected engine directly. A displayed completion count may fall back to counting stream deltas. | Record actual upstream usage before that fallback. A stream event is not a token. |
| Local evaluations | `quality_runner.py`, `quality.py` and `eval_judge.py` cover multiple calls per run. | Record each local inference, including warm-ups, repeats, compatibility probes that generate text, retries and local judges. Exclude external judging and non-generating probes. |
| MLX and Strata | `performance_store.py` combines retained requests with `token_usage_daily`. Strata can recover aggregate counter differences. | Keep as independent execution evidence. Aggregates cannot identify individual callers or prove request matches. |
| Splash and Glimmer | Splash native readings are cumulative within an epoch. Glimmer supports gateway dispatch. | Check actual response fields by engine and mode. Never sum snapshots. Leave unsupported native metrics unavailable. |
| Other services | Decision, speech, embedding and resident service stores already capture activity. Image submission and history polling are separate in `app.py`. | Reuse each authoritative service store. Add durable image job accounting that survives closing the browser. |

A sample of complete responses cannot establish complete capture. A missing backend label cannot be reconstructed from today's selected model. Preserve the existing timeline and Performance semantics during migration.

## Counting rules

1. **One attempt per actual dispatch.** Generate an internal ID at the owning boundary, before admission. Record started, admitted, dispatched and terminal state separately. Headline requests count dispatched attempts, including in-flight calls. Show pre-dispatch refusals separately. Keep a distinct unknown-dispatch category after a crash. Client retries are real attempts. Replaying a database write or polling a job is not.
2. **One owner.** The shared gateway owns calls made through it, including calls forwarded by LiteLLM. Direct admin calls belong to Chat or the local runner. If an internal caller later routes through the gateway, propagate trusted origin metadata and let the gateway alone count it. Never trust an arbitrary client-supplied ID for deduplication. Keep proxy and native evidence out of the canonical sum.
3. **Count reported usage independently of outcome.** Preserve known counts on failures or disconnects. Store missing as null, explicit zero as zero. Accept only valid nonnegative integers. Validate cached input as a subset of input. Include reasoning only according to the backend's documented output semantics. Repeated cumulative stream reports replace earlier values, never add them. Flag conflicting or malformed fields.
4. **Publish denominators.** Show dispatched, in-flight, completed, failed, timed out, disconnected, cancelled and interrupted counts. Count reported input and output independently. Label partial sums as known tokens. Show the fraction of terminal dispatched calls with both counts and separate cache coverage. Calculate cache share only over requests with both input and cache measured. Never turn estimates into measured tokens.
5. **Separate attribution dimensions.** Origin describes how the call entered. Backend, model and profile come from the resolved descriptor at dispatch. A trusted client identity is optional. A shared upstream key cannot distinguish downstream applications. Show Unknown or Shared client when necessary. Keep LiteLLM's app/session view separate unless a verified common ID exists.
6. **Stable calendar.** Store UTC timestamps, attribute to the start time and use half-open intervals. Reuse the existing operations offset and `OpsTime` day boundaries. Introduce a neutral operations setting with the legacy offset as fallback. Do not silently rebucket old history after a settings change.

**Worked check.** One gateway call reporting 100 input, 40 cached and 20 output appears in three sources. One direct Chat call reports 30 input and 10 output. One cancelled benchmark was dispatched with no usage. One request was rejected before dispatch. Show 3 dispatched, 1 rejected, 130 known input, 30 known output, 160 known tokens and 2 of 3 measured. Cache share is 40% on the one measured input sample. The native and proxy copies add nothing.

## Delivery sequence

### 1. Audit and establish the contract

- [x] Trace routes from FastAPI registration through engine selection, streaming, cleanup and persistence. Include both completion endpoints, any mounted aliases, internal clients, direct native access and sidecars. Record which component owns each path and where it can bypass capture.
- [x] Build a capability table for MLX, Strata, Splash and Glimmer across supported modes. Use synthetic responses for complete, partial, missing, malformed and repeated usage, tool-only output, disconnects and timeouts. Distinguish response token semantics from native execution counters.
- [x] Write the worked check as an executable fixture. Add failing tests for Glimmer attribution, admin stream fallback, shared credentials, midnight boundaries, duplicate finalization and runs with multiple dispatches. Capture baseline latency and database write volume using the existing gateway benchmark methodology.
- [x] Decide whether the selected deployment needs stricter capture guarantees. Recommend keeping inference available if accounting fails, with explicit coverage warnings.

**Exit** — An owner, deduplication key, supported units, unknown states and a test exist for every path. Document uncovered paths before enabling collection.

### 2. Implement durable local accounting

- [x] Add typed accounting records and a store, for example `usage_accounting.py` and `usage_store.py`. Append a migration in `storage.py` after the latest released step. Test fresh creation, upgrade from an existing database, interruption, retry and snapshot restore. Avoid network work and large backfills in schema migration.
- [x] Persist normalized attempt metadata with a unique (owner, internal request ID), lifecycle timestamps, route, origin, backend, resolved model/profile, bounded client reference, outcome, nullable token fields, provenance and completeness. Index time and common model/origin filters. Keep request bodies, prompts, completions, audio, document text, headers, secrets, raw identifiers and arbitrary error text out of the new tables and logs.
- [x] Store hourly aggregates for the heatmap and daily totals derived from the same buckets. Use bounded dimensions, a consistent calendar version and separate counters for missing fields. Keep per-client breakdowns only within the reviewed retention window. Proposed defaults are 90 days of request detail and 365 days of aggregates, configurable independently of diagnostic pruning.
- [x] Update attempt state and aggregate contribution in one transaction. On a legitimate correction, subtract the prior contribution and apply the replacement once. Reject stale events, repeated terminal events and terminal-to-running transitions. Test late terminal writes, orphan finishes, duplicate imports and restart recovery. Keep a replay guard or closed import watermark beyond detail pruning.
- [x] Reuse the bounded timeline writer for gateway events or project from its persisted rows with a durable cursor that observes updates to running rows. Prefer a shared transaction for the gateway row and accounting update. Do not add a second independent best-effort gateway enqueue. Add equivalent bounded capture for internal calls. Never block streaming on SQLite or enqueue per token.
- [x] Expose coverage start, last successful write, queue depth, drops, failed writes, unresolved attempts, reconciliation lag and affected windows. Persist gaps where possible. Treat restart intervals of uncertain coverage as unknown. Keep the live health signal available if the store cannot be read.

**Exit** — The worked example survives duplicate ingestion, restart and pruning. A full queue, locked database or failed writer leaves inference working and produces visible uncertainty.

### 3. Connect producers and reconcile execution

- [x] Extend `RequestTrace` for supported usage fields and Glimmer identity. Handle ordinary JSON and streaming finish, upstream refusal, timeout and disconnect exactly once. Request usage on streams only where supported and client-visible behavior is preserved. Do not buffer entire streams.
- [x] Instrument the upstream call in Chat and each actual local runner call. Ensure cancellation cleanup runs even when the browser closes. Record provenance before presentation fallbacks. Keep credentials, admission, model switching, retry behavior and existing response formats unchanged.
- [x] Compare canonical and native measurements by compatible engine, model, time window and epoch. Match individual events only with a reliable common ID. Without one, show comparable totals side by side and label differences unexplained. Never create requests by subtracting unmatched aggregate counters or matching timestamps heuristically.
- [x] Keep MLX log rotation, Strata aggregate recovery and Splash reset handling in their current collectors. Flag resets, missing final samples, stale polls and unavailable semantics. If a backend can prove non-overlapping native-only calls, qualify that source separately before adding it.
- [x] Add service panels with their own units and coverage dates. Decision uses requests, reads and input tokens. TTS uses requests, characters and audio seconds. Embeddings use requests, inputs and reported tokens. OCR uses documents and pages. Count image jobs once per accepted job ID and track outcome and duration when known. Poll outstanding jobs server-side with bounded retries and restart recovery. Distinguish queue time from execution when available. Never infer jobs from gallery file counts.
- [x] Verify that service retention supports each requested range. Roll up before pruning or display a shorter coverage window. Keep service measurements separate from text generation totals, including workflows that call another service internally.

**Exit** — Mixed traffic produces the expected totals with LiteLLM disabled. Optional services can be absent. A native bypass is visible as separate evidence or explicitly unsupported.

### 4. Provide a local API and mobile-first dashboard

Proposed authenticated endpoints, subject to the existing route conventions in `app.py`:

| Endpoint | Response |
|---|---|
| `GET /api/usage/local/summary` | Selected period, timezone, totals, day or hour series, outcome and coverage counts |
| `GET /api/usage/local/breakdown` | Bounded grouping by backend, model, origin, trusted client or weekday and hour |
| `GET /api/usage/local/services` | Per-service units, totals, available windows and measurement status |
| `GET /api/usage/local/health` | Collector health, coverage boundaries, missing measurements and reconciliation status |

- [x] Support Today, 7, 30 and 90 days plus validated custom dates. Default to 30 days. Bound each query to 90 days initially. Use hourly bars for Today and daily bars for longer ranges. Return explicit unknown buckets and an as-of time. Apply identical filters to cards, charts, accessible tables and breakdowns. Bound high-cardinality groups with an Other row.
- [x] Rework `templates/usage.html`, `static/usage.js` and shared chart helpers as needed. Lead with requests, known input/output, cached input and a coverage indicator. Then show token trends, model and source breakdowns, client attribution where available, a weekday/hour heatmap, services and accounting health. Default to all tracked local LLM traffic with a visible filter for quality and evaluation work.
- [x] Distinguish measured zero, no tracked requests, unsupported data, partial measurements, pre-coverage history, stale results and collection failure. Make missing bars explainable by touch and keyboard. Keep failures in one panel from clearing unrelated results. Discard late responses after filter changes.
- [x] Keep the current Usage tab, More sheet, themes and desktop navigation. Rename the desktop LiteLLM Usage link to Usage. Preserve Performance diagnostics and cross-link coverage explanations. Fit 320–430 pixel phones, landscape and desktop with no page-wide horizontal scrolling. Keep primary controls at least 44 pixels square and supply chart data tables.
- [x] Keep the existing LiteLLM API contract and historical sessions under an optional, explicitly opened report. Do not call its health, spend or session endpoints during local page load. Preserve truncation warnings. Verify that no LiteLLM credentials are required for local accounting, even when the proxy is offline.

**Exit** — The dashboard loads with the proxy disconnected, the same filters reconcile across panels, and a recorded local Chat response updates the dashboard after refresh.

### 5. Backfill, qualify and release

- [x] Record the cutover boundary for each producer. Import retained gateway rows using their original IDs, including explicit unknown fields. Handle requests spanning cutover once. Backfill admin or service records only with reliable identities, known semantics and proven non-overlap. Keep historical native totals and LiteLLM sessions separate. Do not invent historical client identities or imply full coverage before capture began.
- [x] Provide a resumable, bounded dry run and import with per-source counts, checkpoints and a second-run no-op check. Compare aggregates against retained detail before pruning. Test legacy dates, gaps, timezone changes, partial days and rollback on a disposable database copy.
- [x] Run in parallel with the existing UI before switching defaults. Compare a controlled mix of direct Chat, shared gateway, local evaluation, cancellation, rejected calls and unsupported counters. Confirm no duplicate contributions, no unexplained losses in the controlled workload, no changes to inference payloads, and no new prompt or secret retention. Include a no-LiteLLM browser run that fails on any unexpected proxy request.
- [x] Compare baseline and instrumented runs using identical workloads, including serial and concurrent streams, cancellation and writer saturation. Report time to first event, completion latency, queue drops, database growth and query latency. Stop rollout on lost controlled requests, unbounded growth, broken cancellation or sustained regression outside baseline variation.
- [x] Before a live change obtain explicit approval, take a WAL-consistent backup via `db_snapshot.py`, verify restore and preserve the matching application release. Enable collection first, then switch the page after qualification. A UI fallback should preserve collected rows. For binary rollback, stop writers and restore the compatible database and app together. Preserve post-snapshot evidence before restoring and document any lost interval. An older binary rejects newer schema versions.
- [x] Update README, the [design](../../../docs/DESIGN.md), gateway guide and operating instructions. Record sanitized results under `docs/reports/`. Archive this plan with original failures and remaining limitations. Keep CI and delivery status in PR checks.

## Validation checklist

Use the project dev container. Extend `test_gateway_timeline.py`, `test_inference_gateway.py`, `test_chat.py`, runner tests, `test_storage.py`, `test_db_snapshot.py`, Performance and service tests. Add focused accounting store, API, migration and browser tests. Require a failing regression case before each fix.

- [x] Run `uv run pytest --cov --cov-fail-under=80`, `uv run ruff check src tests scripts` and `uv run mypy src scripts`.
- [x] Run `uv run --with playwright pytest tests/browser -q` and the phone cases with `MOBILE_WEBKIT=1` and matching browsers. Check skips explicitly. Record physical iPhone Safari results separately.
- [x] Run the private public-data scanner before staging. Review schema, API output, logs, exports and fixtures for sensitive content.
- [x] Verify all terminal outcomes, recovery after lost writes, delayed finalization, repeated stream counts, model switches, source filters, disabled features, calendar boundaries, old database upgrades and duplicate-free backfill.

## Delivery notes

Regression tests initially failed for the new API, accounting fields and dashboard. Follow-up tests found partial response, cancellation, model namespace, external judge and image timing issues. The [qualification record](../../../docs/reports/local-usage-20261227.md) preserves failed checks, reruns and the release boundary. One shared credential provides only a shared-client label. Unsupported engine fields remain missing. Service detail windows are stated separately. The [deferred decision](../../backlog/platform/20261227_usage-guarantees.md) covers stronger guarantees.

## Limits and later decisions

A complete request count requires every generating path to be instrumented or routed through an observed boundary. Exact token totals additionally require reliable final counts even on cancellation and a durable delivery guarantee. The proposed availability-first writer can lose records. Coverage indicators must remain visible even if all observed responses have usage.

If stronger guarantees become necessary, separately review mandatory gateway routing, native listener restrictions, per-application credentials and durable admission before dispatch. These choices can affect compatibility, privacy, latency and availability. They are outside this dashboard rework.
