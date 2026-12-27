# Local usage qualification · 2026-12-27

## Scope and interpretation

[Operating guide](../local-usage.md) · [Synthetic gateway benchmark](../../experiments/local_usage/bench.py)

The shared gateway, direct admin Chat and local quality clients own their dispatches. The writer favors availability. The tests below check observed events, startup recovery and the cost of the projection. They cannot establish universal coverage of third-party native traffic, missing upstream fields, all runtime versions or power loss.

## Regression evidence

The initial accounting, API and browser tests failed before implementation. Additional failing cases exposed deadline expiry counted as cancellation, partial measurements displayed as zero, overlooked cached-count conflicts, possible external-judge attribution with a metered client, consumed error responses, missing job timing and merging of distinct model namespaces. Each has a passing regression case. Tests include an interrupted schema update, duplicate and late events, midnight and offset changes, no-token disconnect, model filtering, session enforcement, a failed database write and a simulated full queue.

The worked example yielded three dispatches, one refusal, 130 input, 30 output, 40 cached and two of three measured. Separate admin and gateway simulations cover warm-ups, repeats, generating probes, local judge retries and exclusion of external judging. Both JSON and repeated SSE usage with tool-only output passed on synthetic MLX, Strata, Splash and Glimmer descriptors. Native counters never enter the worked total.

## Matched simulated streams

From the devcontainer, export the gateway writer from the pre-accounting revision and supply its path as the first argument. Use trusted repository code only.

```sh
git show "$BASE_REV:src/local_llm_admin/gateway_timeline.py" > /tmp/timeline_before.py
uv run python experiments/local_usage/bench.py /tmp/timeline_before.py
```

Both arms use the same ASGI gateway, fresh schema 19 databases and a mock SSE transport with two 10 ms delays. Each run includes 32 completions, one mid-stream cancellation and a final forced-full-queue call. The table gives the median of three run medians in milliseconds, with observed ranges. First event is measured after dispatch. Completion includes the whole client request. Database growth excludes initial schema and the forced drop.

| Writer | Parallel | First event | Completion | DB growth | 90-day query |
|---|---:|---:|---:|---:|---:|
| Prior | 1 | 10.52 (10.51–10.54) | 22.10 (21.99–22.22) | 8 KiB | unavailable |
| Local | 1 | 10.49 (10.46–10.54) | 22.08 (21.82–22.28) | 16 KiB | 1.13 |
| Prior | 4 | 10.95 (10.89–11.22) | 24.09 (23.87–25.28) | 12 KiB | unavailable |
| Local | 4 | 11.12 (11.00–11.13) | 24.68 (24.07–24.76) | 20 KiB | 1.10 |

All six local runs recorded 33 distinct dispatches apiece, 32 measured responses and one disconnection. Normal drops and failed writes were zero in both arms. The prior writer enqueued two snapshots, the new writer three per completed gateway call. Forced saturation dropped exactly two and three snapshots respectively. All saturated clients completed in 21–24 ms. Median timings stayed within the earlier observed range. This simulation does not measure model speed or sustained production throughput.

A separate disposable schema 18 database with 20,000 synthetic dispatches matched detail and hourly request and token sums after import. Retry imported zero. Growth was 3,232 KiB and five 90-day queries averaged 31 ms. Integrity check, preservation of the migrated copy and schema 18 restore passed.

## Browser coverage

Chromium passed 138 tests. WebKit passed 16 phone cases, with 122 unrelated tests deselected. A request guard checked for unexpected proxy traffic. Tests cover the 320–430 pixel range, landscape, desktop, a proxy outage, stale panel errors and a delayed response after a filter change. These are automated checks. No physical iPhone Safari result was available.

## Release evidence

A checksum comparison allowed a selective update with unrelated host differences left untouched. On a private copy of the retained schema 18 database, the schema 19 import matched all eligible rows, dispatches and reported token sums. Retry added zero rows. The integrity check and restoration of the schema 18 copy passed. An initial readiness guard treated the cumulative unverified-cleanup counter as active work. Checking the admission implementation established that the counter only increments. Live admission was accepting with zero active requests, no active quality work and no current job.

After explicit approval and local checks, the admin was stopped for a fresh verified SQLite snapshot. The prior app and matching snapshot were retained privately. The updated collector ran with the previous Usage template and script until the import completed. The live import matched the backup, hourly sums reconciled and replay was a no-op.

One non-streaming completion, one streaming completion and one direct Chat stream on the existing engine produced three measured dispatches. The two shared responses matched their individual projected input and output counts. Request, input, output and cached deltas matched all three records. The engine, model, profile and generation signature stayed unchanged. No model switch, live saturation, cancellation or quality run was required. After the UI switch all updated files matched their checksums. Health reported no losses, queued writes or unresolved attempts.

Live WebKit and Chromium verified bars, heatmap, other services, engine comparison, Today, the Chat filter, no page overflow at 320, 390, 430, 844 and 1440 pixels, and zero proxy report requests. Older retained timeline rows carry no cache measurements. The rollout establishes current behavior on the active engine only.

## Test history

The first full run passed 4,220 tests at 92.83% coverage. A concurrent expanded run had 17 engine-control failures involving ownership checks and simulated process transitions. A focused rerun passed the controls but hit a Chat 409 after a simulated engine start. The aggregation test now supplies its simulated inference descriptor directly. The rerun passed 214 tests and all 17 control cases passed separately. No production ownership checks were changed.

The final standalone run passed **4,235 tests, 4 skipped, 95.98% coverage**. The regular environment skipped Playwright, optional LiteLLM and Pillow OCR integrations, and a Python 3.9 download case. The Playwright suites ran separately. Ruff, strict mypy and the private-pattern scan passed. Physical Safari testing was deferred by the operator. A later live check reconfirmed report availability, unchanged engine identity, matching release checksums and retained rollback assets.
