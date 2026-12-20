# Comparing LiquidAI d1-2B with OpenJev

These are offline Mac workers for a reviewed [experiment window](../../README.md).
No inference listener is started. The worker never changes existing services.
See the [paired report](../../../docs/reports/decision/20261220-d1.md) for measured
limits and failed gates.

## Inputs

- [compare.py](compare.py) contains the synthetic labels, exact questions,
  timing workloads, normalization and decision checks. The order is fixed.
- [lock.json](lock.json) identifies the suite, OpenJev commit, d1 revision,
  weight SHA-256 and processor file identities. Verify the model repository's
  Git blob IDs and LFS SHA-256 digests at this revision. Review the Python
  modules before loading. The native Transformers interface uses custom code.
- Use the installed OpenJev environment and a separate Python 3.12 environment
  with [the measured MPS packages](mps-requirements.txt). Keep a verified local
  snapshot in `checkpoint/` relative to the isolated trial root. Copy the
  experiment module with its relative path intact. Set `HF_HUB_OFFLINE=1` and
  use an isolated cache. The OpenJev worker reads `OPENJEV_MLX_MODEL` and
  `OPENJEV_MLX_CACHE_LIMIT_GB` from the reviewed installation settings.

## Measurement

Record the selected profile, fingerprint, context and resident states privately.
Check the queue and pause services through their owning wrappers during the approved
window. Never load two GPU backends together. A private supervisor must own the
workers through exit, including cleanup on errors. The measured window used a
480-second limit per worker. Sample pressure and swap every second. Stop on
critical pressure, three consecutive warning samples or more than 1 GiB swap
growth. Capture physical footprint with vmmap about every ten seconds.

From the isolated trial root, use each backend's interpreter in turn.

```sh
"$OPENJEV_PYTHON" -m experiments.decision.d1.run openjev baseline.jsonl
"$D1_PYTHON" -m experiments.decision.d1.run compiled candidate.jsonl
```

Use a new filename each time. Preserve initialization and collection failures.
The eager option is for a distinct fallback investigation if compilation fails.
Restore the saved profile and residents even on failure and verify native readiness.

Each file starts with the suite digest and includes load time, first calls, 60 warm
calls, 60 quality cases and a final post-unload RSS sample. The multi-question
workload validates all answers and records the first probability vector. For quality,
pass the ordered case rows to `compare.summary`. For each workload pass the 20 warm
millisecond durations to `compare.timing`. Compare the resulting quality, warm
timing and peak RSS records with `compare.blockers`. Keep raw logs private.
