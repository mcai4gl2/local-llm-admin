# Muse Glimmer 1.5 coding and tool comparison

This bundle runs only inside a reviewed, isolated [experiment window](../README.md).
It never switches production engines. Keep the private launcher, credentials, model
files, transcripts and generated code outside the repository. Use the existing owner
to pause and restore services. Stop if the owner, resident state or available memory
cannot be verified.

## Preparation

Use Python 3.12 with httpx 0.28.1. Copy the two experiment directories into an isolated
trial root on the Mac, preserving their relative paths. The Qwen4 subset needed here
is `tasks.py`, `measure.py` and `task-suite-published-sampling.json`. Run commands
from the trial root. Do not overwrite a previous output directory.

- [Model manifest](lock.json) uses the LFS digests at the pinned
  [Meta revision](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF/tree/916bf4e6737f6e99751310a7d4c569f21da516aa).
  The [ModelScope distribution](https://modelscope.cn/models/meta-models/Muse-Glimmer-1.5-30B-GGUF/files)
  lists matching digests. The [public mirror](https://huggingface.co/emee-ai/Muse-Glimmer-1.5-30B-GGUF/tree/321b5b5e2a040c31b99116f338aa058c611cc659)
  has identical files. Use the pinned digests regardless of transfer source. Leave the vision projector out.
- Place the [arm64 archive](https://github.com/ggml-org/llama.cpp/releases/tag/b13530)
  and both GGUFs in the trial root. Run `trial.verify(Path.cwd())` before extracting
  the archive to the trial root. Confirm the binary reports build 13530.
- Record the original Splash profile, fingerprint and running residents privately.
  Check active requests and queues before draining. Check disk, pressure and swap.
  Only one engine may own the GPU. Restore the original selection between windows.

## Per-engine window

For stock, start the installed 256K stock BF16 profile via the owning wrapper. Load
the existing private Splash environment into the collector without logging it.
For Muse, create a fresh random mode-600 `trial.key` and launch
`trial.command(Path.cwd(), 32768)` as a subprocess. Keep its handle, set
`TRIAL_PID` to that child PID and wait for loopback health. Check the server log
for context, Metal offload, draft model and template before interpreting results.
The server uses the embedded Jinja template with automatic tool parsing.

Run one of these commands per window with the private launcher managing cleanup.

```sh
uv run --no-project --python 3.12 --with httpx==0.28.1 python -m experiments.muse.window stock stock-run
uv run --no-project --python 3.12 --with httpx==0.28.1 python -m experiments.muse.window muse muse-run
```

The first schema stream calibrates rendered input count and the second checks it,
including finish reason, usage and stream termination. First-token latency is time
to the first reasoning or answer text on this second probe. The next probe checks
a frozen calculator exchange. The suite uses nonstreaming requests, including all
scripted tool rounds, and records each round’s actual input and output token counts.
Wall time includes the collector’s ownership checks. The first 24 cases count once.
The last 15 are three extra passes of five selected cases, with unchanged settings.

Each task has a 300-second deadline. The collection timeout is one hour. Monitor
pressure, swap and native RSS every two seconds. Also capture physical footprint
with the Mac’s process tools because RSS misses some Metal allocations. Stop on
identity loss, unsafe memory or failed transport. Preserve partial records.
On every exit, stop only the owned trial process, remove its temporary key, verify
listener cleanup and restore the previous profile and residents. Verify readiness,
fingerprint and context. Never force a switch past an unknown owner.

## Review

Review final answers against the frozen acceptance text. Check tool arguments and
inspect code before running any isolated examples. Never execute generated tool calls.
Pass the 39 ordered suite and repeat rows and the reviewed set of zero-based failure
indices to `review.summarize`. Use `review.compare` on the two summaries. The latency
ratio divides Muse median time by stock median time on mutually correct primary
cases. Report repeat counts separately and preserve individual regressions. A 64K
history trial requires a separate workload after the 32K quality gate.

A deadline miss counts as a failed case even if the slot drains. Following a Muse
timeout, check the single slot for idleness and verify ownership before continuing.
Stop if idleness is uncertain. Stock timeouts require external cleanup. After a
verified restoration, a new window may use `--start N` with the next unattempted
zero-based index. Keep each window separate. Never replace a failed case or include
a repeated smoke test in scoring. Missing final usage means output length is unknown.
