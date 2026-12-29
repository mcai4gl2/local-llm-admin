# Should oMLX serve Qwen4 alongside the existing resident services?

Opened 2026-12-27. Closed after approved live comparison. Splash remains the selected service outside test windows.
The decision is whether a separate admin adapter is worth building. This trial does
not install a permanent service, change routing or select a new default.

## Starting point

Compare Splash 1.8.0 with [oMLX 0.8.9](https://github.com/jundot/omlx/releases/tag/v0.8.9)
on one Mac. Use the observed community Qwen4 35B-A3B 4-bit checkpoint, shared
34 GiB profile, BF16 KV, 262,144 total tokens and one request at a time.
Recheck these inputs before testing. The live selection differs from the stock
reference in the [December qualification](../../../docs/reports/qwen4/20261218_community_qualification.md).
Readiness does not resolve the community model's coding and tool-history failures.

The [0.8.5 audit](../../../docs/reports/qwen4/20261212_offline_inputs_and_omlx_audit.json)
was offline. Image attachment failed and extraction was incomplete. No server or model
ran. The newer release reports gains on concurrent decoding and code edits. Neither
establishes a gain on this machine. Test single-request behavior first.

## 1. Offline feasibility and harness

- [x] Pin the release, source revision, package checksum, dependencies and supported OS.
  Check startup flags and trace the actual chat route through tokenization, scheduler
  and generation. Record how to select exactly one local artifact, disable downloads,
  bind loopback, cap memory and isolate settings, logs and disk cache.
- [x] Identify how to observe Qwen sparse attention (QSA) cache dtype and auxiliary
  state, effective memory ceiling, prompt and completion counts, cache reuse and
  cancellation. Check total-context validation including tools and reserved output.
  A configured value alone is insufficient. If isolation, model identity or bounded
  execution cannot be established, document the blocker before any service switch.
- [x] Reuse the [Qwen4 fixtures](../../../experiments/qwen4/README.md). Freeze a manifest
  in a new experiments/omlx/ bundle with artifact and tokenizer hashes, rendered
  prompt token IDs or digests, tool schema, sampling, reasoning and output budgets,
  deadlines and run order. Check native token counts. Re-freeze mismatches separately.
  No substitute quantization, stock model or silent context reduction.
- [ ] Test the runner first with simulated responses, including malformed streams,
  absent counters, timeout, wrong owner, monitor failure and restoration after abort.
  Run the repository quality gates before using new code on the Mac.

## 2. Bounded live window

- [x] Present the exact commands, temporary files, space requirements, estimated
  outage, hard deadline and restore steps for approval before changing live services.
  Reserve recovery time. Record current engine identity, active profile, residents,
  admission, idle memory, swap and health. Postpone if jobs or requests are active.
- [x] Drain traffic through the existing controls. Measure Splash and oMLX separately
  through their native loopback chat APIs with residents paused for both. Verify
  process ownership and listener release at each handoff. Prevent automatic restarts
  or incoming traffic from invalidating the comparison. Keep production ports,
  model files, cache directories and gateway configuration untouched.
- [x] Sample pressure, available memory, swap, process and Metal usage every second
  with an independent monitor. Abort on abnormal pressure, less than 6 GiB available,
  rising swap for three consecutive samples, budget breach, lost ownership, missing
  monitoring for five seconds or deadline expiry. Stop only verified trial processes.
  On any exit follow the restoration checklist below.

## 3. Matched tests in order

| Test | Procedure and evidence |
|---|---|
| Identity and API | Verify loaded weights, tokenizer, BF16 cache and enforced 34 GiB limit. Exercise basic chat, streaming, JSON, tool arguments, usage, cancellation and a clean next request. Verify restart and port release. |
| Context | Ramp through 4K, 32K, 128K and near 256K with unique start, middle and end markers. Check an exact-fit total and one token over with a legal prompt plus reserved output. Require explicit refusal before generation, no truncation or silent clamping. |
| Correctness | Score the same 24 frozen tasks for both engines. Review async Python, schema fidelity and invented bug details explicitly. Replay the long tool history near 254K and require final JSON. Record shared failures separately from new regressions. |
| Latency | At 4K and 32K run five matched cold-prefix and warm-continuation pairs per engine per size. Use distinct equal-length prefixes for cold runs, then reuse each accepted prefix with a changed suffix. Include a code edit. Separate model startup from prompt processing. |
| Cache integrity | Verify hits with native evidence, test a changed early token for stale answers and repeat with caching disabled. Record unknown counters as missing. Measure disk growth and verify isolation across restarts. |
| Capacity | At 128K and near 256K record single-run timings and memory as feasibility observations only. After single-request success, test two then four simultaneous 4K requests within the same cap if supported. Compare against serialized Splash work, reporting queueing and aggregate throughput separately. |
| Residents | Only with verified combined admission and equivalent safeguards, repeat chat with embeddings and OCR, one then both, and check actual service outputs. Follow the [sharing limits](20261220_splash-residents.md). If unsupported, mark shared operation unproven and leave residents paused until restoration. |

Capture time to first **visible** token, total wall time, prompt and decode tokens/s,
output length, errors and peak memory. Keep raw samples and report medians and ranges.
Use monotonic client timings. Never credit a short, wrong or incomplete response as a
speedup. Keep speculative decoding, alternate KV precision, remote helpers and 1M
context out of the primary comparison.

## 4. Restore and decide

- [x] Stop oMLX, confirm no trial listener or worker remains and remove only owned
  temporary data after retaining evidence. Restore the captured Splash profile and
  original residents, verify their identities and outputs, shared discovery and chat,
  healthy admission, memory and usage accounting. If recovery fails, keep traffic
  drained, report the failure and stop experimentation.
- [x] Apply the proposed thresholds below, frozen before timing. Publish a sanitized
  report under docs/reports/omlx/ with versions, matched and unmatched conditions,
  failures, skipped tests, recovery evidence and recommendation. Link it from the new oMLX
  report index and archive this plan with its outcome.

**Recommend an adapter** only with verified context, cache correctness, memory fit,
resident compatibility, lifecycle recovery and no new correctness failures. Require
at least 20% lower median end-to-end time on the matched 32K warm workload, faster
in at least four of five pairs, with no more than 10% median slowdown in any other
primary latency cell. Confirm the result in a second window with reversed engine order
before proposing integration. A successful native test still needs gateway qualification.

**Keep Splash** if a required check fails or the benefit is too small. If only concurrent
or code-edit work improves, report that narrower result separately. Mark missing evidence,
unmatched tokens or an interrupted run inconclusive. Preserve failed attempts and do
not reopen broader [Qwen4 work](../../backlog/platform/20261213_qwen4-followup.md) automatically.

## Execution record

- User authorized live benchmarking. Temporary CPython wheel install with a dedicated
  home, cache, offline model loading and private loopback listener. The approved
  service change used the existing admin service and engine operations. Each controller
  had a 30-minute measurement deadline and separate restoration on exit.
- The release and checkpoint digests, settings and invocation are recorded in the
  [experiment guide](../../../experiments/omlx/README.md). Pinning and token counts
  succeeded. The standby services were stopped and pressure normalized before testing.
- The first candidate startup stopped on an 8.66 s monitor gap. Splash and both
  residents were restored. Bounded the port check and used native model discovery.
  Completed 21 streamed calls per engine. The next task window hit a stale copied
  module before inference. Restored both residents, copied and checked the module
  hashes, verified imports and repeated the window.
- The [paired measurements](../../../docs/reports/omlx/20261227-comparison.md) miss
  the latency threshold. The task and capacity results also rule out an adapter.

## Outcome

Closed without promotion. oMLX accepted a requested total one token over the
limit and rejected the 128K input for prefill memory. The 32K repeats reused
24,576 tokens compared with 32,704 on Splash. A scripted record lookup was
skipped. The higher capacity, concurrent and resident stages did not proceed.
The original profile, chat, embeddings, OCR and usage collector were verified
after restoration. The temporary installation was removed.

The harness checklist remains partial. Focused tests passed before the live
measurements, with the full repository suite running in parallel. No adapter
or persistent service change was made. The report preserves the two aborted
attempts, incomplete checks and the previous quality failures.
