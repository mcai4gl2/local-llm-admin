# Muse Glimmer 1.5 versus stock Qwen4 for coding and tools

**Closed · 20 December 2026 · Candidate did not qualify**

The [paired comparison](../../../docs/reports/muse/20261220-comparison.md)
completed all 78 scored attempts. Each model passed 22/24 primary cases.
Muse passed 12/15 repeats versus 10/15 for stock but missed five deadlines.
Median time on 21 shared successes was 8.73× stock. No role change is recommended.
The original service selection and residents were restored after every window.

The [research review](../../../researches/2026-12-20-local-model-capabilities.md#1-coding-and-tools)
identifies a gap between published coding scores and what we know about local GGUF
performance. In the [last matched trial](../../../docs/reports/qwen4/20261218_community_qualification.md),
the challenger passed one more case overall but failed long tool history. Use fresh
paired results and inspect individual failures.

## Prepare the comparison

- [x] Pin Meta’s [30B Q4_K GGUF and drafter](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B/blob/main/GETTING_STARTED.md),
  llama.cpp build, template and tool parser. Verify file hashes, disk budget and context
  settings. The two verified files total 17.57 GB before cache and runtime memory.
- [x] Reuse the [24 published-sampling tasks](../../../experiments/qwen4/task-suite-published-sampling.json)
  and rubrics. Test the experiment adapter with recorded responses, including malformed
  tool calls, truncation and timeouts. Allow only scripted tool replies.
- [x] Freeze prompts, output budgets, per-model reasoning settings and a latency budget
  before scoring. Check token counts with each tokenizer. Preserve the
  [stock profile](../../../docs/qwen4-serving.md) and record any unavoidable differences.

## Run in stages

- [x] After [experiment approval](../../../experiments/README.md), run one engine at a
  time with concurrency one. Start with a streaming, schema and tool round-trip check.
  Run the full suite at a 32K candidate limit with matching inputs on stock.
- [x] Repeat async cancellation, datetime assertions, SQL schema adherence, tool
  selection and missing bug-report evidence three times per engine. Review code with
  isolated tests. Count incomplete transports and report failures by case.
- [x] Evaluate the 64K gate. No repeatable gain and a critical binary-search regression
  excluded the longer-history stage. Record first-token latency, time to a correct answer,
  output tokens, peak memory, memory pressure and swap growth at each stage.
- [x] Stop on sustained memory pressure, uncontrolled swap growth or failed cleanup.
  Restore the original engine and verify readiness after each window.

## Decision and evidence

Recommend a coding-only follow-up if gains repeat, the paired pass count holds or
improves, and latency stays within budget. Mixed results remain inconclusive. Evaluate
128K and 256K only for a broader role, including near-limit retrieval, tool history,
warm continuation and overflow rejection. Gateway integration and default changes are
separate decisions.

Keep the harness under `experiments/` and publish a new sanitized paired report under
`docs/reports/` with settings, failures, skipped stages and the recommended scope.

## Trial protocol and progress

- [x] Confirm the installed profile before switching. The current selection differs
  from the stock baseline. Record it privately and restore that selection after testing.
- [x] Freeze the [asset manifest](../../../experiments/muse/lock.json), llama.cpp b13530,
  embedded Jinja template and automatic tool parser. Use high reasoning, a 4096-token
  thinking budget where supported, 8192 maximum output tokens and suite sampling.
  Per-case deadline 300 seconds. Report timeouts as failures. Use a 1.5× paired
  median wall-time ceiling on mutually correct tasks for a coding recommendation.
- [x] Test the adapter with recorded stream events, scripted replies and failures.
- [x] Verify assets and confirm a maintenance window before changing live chat.
- [x] Run 24 tasks plus three additional passes of code-3, code-4, code-6,
  tools-3 and chat-5 for each engine. Review all repetitions before longer contexts.

The operator approved temporary interruption for the paired run with restoration
of the existing profile. The verified macOS arm64 archive reports build 13530
(commit 5ceda6dfc). The original registry returned HTTP 403 for both GGUF files.
The alternative ModelScope listing matches both original SHA-256 digests. Verify
the assembled bytes before any candidate launch.

The first stock window started after checking native admission and idle state.
Record memory pressure every two seconds. Stop at critical pressure, three consecutive
warning samples or 2 GiB of swap growth. Require two or more stock failures in the
three extra repeats and three Muse passes to claim a repeatable gain. Keep incidental
defects separate from the primary rubric. Do not count the tool smoke test as a repeat.

### Stock window

All 24 primary and 15 repeat rows are recorded. An extra post-task ownership
observation disagreed after the third repeat. The initial cleanup could not establish
the selected profile. Four fresh observations matched the original stock generation.
The remaining twelve rows were collected in a separate segment. Every scored row
has the same exact before and after identity. Restoration of the previous profile,
fingerprint, model, context and both residents was verified.

[Stock results](../../../docs/reports/muse/baseline.json) show 22/24 primary and 10/15
extra passes. Async cleanup failed the primary and two repeats. The primary SQL fix
and one repeat needed nonexistent columns. Additional repeat failures were a bug
report claiming there was no message and an incorrect timezone subtraction. Keep
the repeat judgments separate from the core result.

### Muse windows

Both GGUF files passed the pinned size and SHA-256 checks after assembly from
ModelScope and byte-identical public mirror ranges. Actual text and draft weights
total 17,570,253,632 bytes. The server reported one 32K slot, DFlash2 and the
embedded template. Both smoke tests passed. Binary search timed out after 300
seconds in the first window. Cancellation and restoration succeeded. Keep that
failure and continue at index 2. Later timeouts can continue only after checking
that the single slot has drained and ownership still matches. The critical binary
search regression rules out expanding context in this trial.


### Closure

The first Muse window covered indices 0–1, the second 2–35 and the last 36–38.
All five deadline misses remain failures. The 64K gate failed. No broader context,
gateway change or default switch was attempted. See the
[candidate record](../../../docs/reports/muse/candidate.json) and
[experiment guide](../../../experiments/muse/README.md). No implementation remains active.
