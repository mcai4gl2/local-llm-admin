# Local usage

Open **Usage** on the admin site. The first view covers 30 operations days. Select **Today** for hourly bars, tap a bar or use **Chart data** to inspect a count. Choose **Dates and filters** to narrow the range, select a source or engine, or enter the exact resolved model label. Turn off quality work to see only shared requests and admin Chat. **Refresh** reads the latest committed data.

No proxy credential or client change is required. The optional LiteLLM section loads only when opened. It retains its own app attribution, session pagination, route matching and incomplete-result warnings. Other admin features such as Diagnostics can still probe configured services.

## What counts

| Entry | Owner and unit | Limits |
|---|---|---|
| Shared listener, POST `/v1/chat/completions` and `/v1/completions` | Gateway-generated ID per request. Dispatch increments requests once. | A shared credential represents a shared client, including proxy traffic. Caller IDs are ignored. Model discovery, health checks and refusals before dispatch contribute no requests. |
| POST `/api/chat` | Admin Chat per upstream stream | Counts reported before display fallback. Browser Stop can leave token fields missing. |
| Local quality | Benchmark warm-ups and repeats, generating compatibility probes, evaluations and each local judge attempt | Retries are separate dispatches. External judges, discovery, health, metrics and non-generating probes are excluded. |
| Direct native listeners | Independent Performance evidence where available | Can overlap any observed request. No common request ID or reliable per-client attribution. |
| Decision, speech, embedding and OCR | Existing request records with reads, questions, input tokens, characters, audio seconds, inputs, tokens, documents or pages as applicable | Dates only. Each store retains its own units. A downstream service request can belong to the same workflow. |
| Admin image submissions | One accepted Comfy job ID, including jobs whose browser closed | Server polls up to eight due jobs per pass with increasing delays. After 120 polls or a day, unresolved jobs become unknown. Later observed terminal status can resolve them. Gallery files and repeat polls add no jobs. |

Scheduling and execution timestamps on image history messages allow separate sums of observed queue and execution seconds. Queue time runs from recorded acceptance to execution start when ordered. Elapsed time ends at the first observation of completion and can include polling delay. Unavailable intervals remain blank.

### Backend capabilities

The shared gateway accepts reported OpenAI-style usage in both JSON and SSE mode for each engine below. The test matrix uses simulated responses for both modes, including tool-only output. It establishes what the collector can parse. A runtime, version, model or client can omit any of these fields.

| Backend | JSON response | Stream | Independent execution evidence |
|---|---|---|---|
| MLX | Reported fields | Reported chunks | Server log and retained daily rollups. Rotation and parsing can leave gaps. |
| Strata | Reported fields | Reported chunks | Request metrics plus aggregate counter recovery. A recovered count cannot identify a caller. |
| Splash | Reported fields | Reported chunks | Cumulative snapshots within each epoch only. Inspect stale polls, gaps and resets in Performance. Final epoch sample unavailable. |
| Glimmer | Reported fields | Reported chunks | No equivalent native request history in this report. Older missing backend labels stay unknown. |

Admin Chat and benchmark streams request usage. Shared streams preserve the client's options. The last valid cumulative field wins. Conflicts and malformed fields raise an indicator. Valid values are integers from zero through 2,147,483,647. Output follows the engine's reported completion count, with no extra reasoning or delta count added. Cached input comes from `prompt_tokens_details.cached_tokens` and cannot exceed prompt tokens.

- **Requests** includes in-flight dispatches. Terminal outcomes distinguish completed, upstream error, timeout, disconnection, cancellation and interruption. Refusals, pending admissions and interrupted calls with unknown dispatch are separate.
- **Measured** requires both input and output on a terminal dispatch. Each known field contributes even when another is missing or the request failed. A measured zero is valid. The API returns sums and separate `input_measured` and `output_measured` denominators. An empty sum with no measured fields does not prove zero consumption.
- **Cache share** divides known cached tokens by the input sum over just those calls with a cache count. Cached tokens are included in input.
- **Before capture** only retained gateway rows can be imported. No historical admin identities or model labels are inferred. A gap, stale heartbeat, pending import, failed read or lost write means coverage is uncertain. No observed requests does not establish engine idleness.
- **Compare with engine counters** uses the same dates and all sources. The model lists are bounded. Differences remain unexplained. No epoch matching by time, counter subtraction or summing of snapshots. Never add native and proxy figures to local totals.

For example, a gateway response with 100 input, 40 cached and 20 output plus Chat with 30 input and 10 output gives 160 known tokens. A dispatched cancellation with no usage brings the denominator to three, two measured. An admission refusal adds one refusal. Cache share is 40% on one sample.

## API and persistence

All routes use the admin's existing session policy. GET under `/api/usage/local/` accepts inclusive ISO calendar dates `from` and `to` for reports, defaulting to 30 days and capped at 90. **health** is independent of dates.

| Route | Contents |
|---|---|
| `summary` | One snapshot of totals, series, coverage, groups and weekday/hour heatmap |
| `breakdown` | Grouped subset with totals, heatmap and as-of timestamp |
| `services` | Independent service activity, first record in range, feature and retention information |
| `native` | Separate tracked and execution measurements by engine and model, latest ingest and Splash coverage |
| `health` | Queue depth, write errors, coverage boundaries, heartbeat, recent gaps, unresolved attempts and import cursor |

The first two accept `backend`, `origin`, `model` and `include_quality`. Groups show the top 20 by request count plus Other. Heatmap rows run Monday to Sunday. Service and engine panels use dates alone.

- `OPS_TIMEZONE_OFFSET_MIN` uses minutes west of UTC and falls back to `LITELLM_TIMEZONE_OFFSET_MIN`. Use a fixed offset. UTC start times map to half-open operations hours. The initial import uses the configured offset. Later settings changes preserve previously recorded calendar labels and flag mixed offsets.
- `USAGE_DETAIL_DAYS` defaults to 90 (7–365). `USAGE_AGGREGATE_DAYS` defaults to 365 (90–3650). Detail and image retention are capped by aggregate retention. Service records follow `OBSERVABILITY_RETENTION_DAYS`. Diagnostic timeline retention is independent.
- The bounded writer prioritizes inference availability. A gateway diagnostic write and its projection commit together. A dispatch snapshot records in-flight state. No per-token writes. Each origin and internal ID contributes once. A state transition removes the old hourly contribution and adds the replacement in one transaction. A pruning watermark rejects old replays. At startup unfinished attempts become interrupted and the heartbeat interval is marked uncertain.
- Only bounded metadata and counts enter the projection. No prompts, completions, raw headers, keys, client-supplied IDs or error bodies. The image table needs its internal job ID for polling. Private snapshots contain the entire admin database and must remain private.
- The writer may lose events during database failure, saturation or sudden shutdown. Health exposes live counters even when storage fails. Review `pending_writes`, `failed_writes`, `dropped_writes`, `last_loss`, `gaps` and `cursor` versus `cutover`. Resolve the storage issue before interpreting quiet periods. A complete denominator for observed responses cannot guarantee capture of all traffic.

## Release and recovery

Obtain approval for live operations. Verify idle admission and jobs, preserve the application, private configuration and environment, and stop writers for the final paired snapshot. Use the deployment's Python environment. Run previews on an existing copy before switching. Example paths below are relative to the deployment root and require a new private backup directory.

```sh
.venv/bin/python -m local_llm_admin.db_snapshot backup --database data/admin.sqlite --output private/before.sqlite
.venv/bin/python -m local_llm_admin.usage_backfill --database private/before.sqlite
```

The preview opens schema 18 or 19 read-only. On a disposable copy, start the new stores to apply migration 19. Compare eligible rows with the imported gateway attempts, dispatched totals and both token sums. A second pass must import zero. Exercise restore on that copy before deploying.

Start collection with the old Usage template and script still in place. Startup imports retained gateway IDs through a fixed boundary in batches of 500, atomically advancing the cursor before pruning. Live requests use the same deduplication keys. An interrupted import resumes automatically. For a stopped schema 19 copy, this command runs one bounded batch. Supply the actual operations offset and repeat until the cursor reaches cutover.

```sh
.venv/bin/python -m local_llm_admin.usage_backfill --database private/trial.sqlite --apply --offset -480 --batch 500
```

Verify queue health, no unresolved import, engine identity, known test dispatches and refresh. Switch the Usage template and script together. A UI fallback can restore the prior template and script while keeping the collector and database.

For binary rollback stop all writers. Check for SQLite journal companions and allow SQLite to finish recovery before restoring. Never remove active journals. Use the expected version for the previous release and a fresh preservation path.

```sh
.venv/bin/python -m local_llm_admin.db_snapshot restore --offline --database data/admin.sqlite --snapshot private/before.sqlite --expected-version 18 --preserve-current private/after.sqlite
```

Restore the matching prior app and environment before restarting it. Verify health and admission. The interval since the snapshot is absent from the restored database. Record its boundaries and retain the preserved copy for investigation. The older app rejects schema 19.
