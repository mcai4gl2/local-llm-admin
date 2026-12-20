# Muse Glimmer 1.5 versus stock Qwen4 for coding and tools

**Proposed · 20 December 2026 · No runs started**

**Next decision** — Choose whether to run the isolated 32K comparison first. A useful
outcome could be a short-context coding option even if stock remains the general default.

The [research review](../../../researches/2026-12-20-local-model-capabilities.md#1-coding-and-tools)
identifies a gap between published coding scores and what we know about local GGUF
performance. In the [last matched trial](../../../docs/reports/qwen4/20261218_community_qualification.md),
the challenger passed one more case overall but failed long tool history. Use fresh
paired results and inspect individual failures.

## Prepare the comparison

- [ ] Pin Meta’s [30B Q4_K GGUF and drafter](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B/blob/main/GETTING_STARTED.md),
  llama.cpp build, template and tool parser. Verify file hashes, disk budget and context
  settings. The 19.3 GB weights estimate excludes cache and runtime memory.
- [ ] Reuse the [24 published-sampling tasks](../../../experiments/qwen4/task-suite-published-sampling.json)
  and rubrics. Test the experiment adapter with recorded responses, including malformed
  tool calls, truncation and timeouts. Allow only scripted tool replies.
- [ ] Freeze prompts, output budgets, per-model reasoning settings and a latency budget
  before scoring. Check token counts with each tokenizer. Preserve the
  [stock profile](../../../docs/qwen4-serving.md) and record any unavoidable differences.

## Run in stages

- [ ] After [experiment approval](../../../experiments/README.md), run one engine at a
  time with concurrency one. Start with a streaming, schema and tool round-trip check.
  Run the full suite at a 32K candidate limit with matching inputs on stock.
- [ ] Repeat async cancellation, datetime assertions, SQL schema adherence, tool
  selection and missing bug-report evidence three times per engine. Review code with
  isolated tests. Count incomplete transports and report failures by case.
- [ ] If the candidate improves a recurring failure without a new critical regression,
  test 64K with longer histories. Record first-token latency, time to a correct answer,
  output tokens, peak memory, memory pressure and swap growth at each stage.
- [ ] Stop on sustained memory pressure, uncontrolled swap growth or failed cleanup.
  Restore the original engine and verify readiness after each window.

## Decision and evidence

Recommend a coding-only follow-up if gains repeat, the paired pass count holds or
improves, and latency stays within budget. Mixed results remain inconclusive. Evaluate
128K and 256K only for a broader role, including near-limit retrieval, tool history,
warm continuation and overflow rejection. Gateway integration and default changes are
separate decisions.

Keep the harness under `experiments/` and publish a new sanitized paired report under
`docs/reports/` with settings, failures, skipped stages and the recommended scope.
