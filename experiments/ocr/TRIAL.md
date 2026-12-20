# Isolated Mac mini OCR comparison

Run project commands inside the dev container. The operating point is one reviewed
256K chat profile, embeddings and resident PaddleOCR. Leave external client routes
and resident state intact. Schedule an idle window and confirm the deployed pins,
healthy services, approved memory envelope, no queued work and normal pressure.
Review the [model license](https://huggingface.co/llamaindex/OCRia-nano/blob/main/LICENSE)
for the intended use before downloading. This experiment uses public synthetic
documents only. Keep keys, model inventory, raw output and telemetry private.

## Preparation

Use the saved [original corpus](README.md) in the ignored directory
`.private/ocr-corpus`. The trial checks the original manifest and reference hashes.
Recreating the PDF can change its hash. Never edit the pinned checksums to pass
a run. Regenerate the separate supplement only in a new empty destination.

```sh
mkdir -p .private/nano
uv run --with Pillow==12.3.0 --with reportlab==5.1.0 python experiments/ocr/supplement.py .private/nano/extra
uv run ruff check src tests scripts
uv run mypy src scripts
uv run pytest --cov --cov-fail-under=80
ops/ocria-trial.sh preview
```

The trial wrapper loads the Mac target through the normal deployment environment.
After approval, use `ops/ocria-trial.sh install` once on a fresh target. It needs
native arm64 Python 3.12 via uv, macOS command line tools, sandbox-exec and Metal.
The private versioned environment uses [these pins](nano-macos.txt).
The prefix of the [manifest](nano-macos.sha256) SHA-256 identifies Nano in trial
results. Mixed precision is a trial-only label. Production results still require
the existing Paddle identity and precision.

## Run

Set `TRIAL_GATEWAY_CLIENT` to the path of the private JSON file containing the
existing sidecar client key in its `key` field. The wrapper sends the file via SSH
standard input. Use unique labels. Every command finishes in the foreground.
Collect partial runs under their original labels before attempting a new run.

```sh
ops/ocria-trial.sh stage
ops/ocria-trial.sh check
ops/ocria-trial.sh smoke smoke01
ops/ocria-trial.sh cold cold01
ops/ocria-trial.sh paired paired01
ops/ocria-trial.sh load load01
ops/ocria-trial.sh collect smoke01
ops/ocria-trial.sh collect cold01
ops/ocria-trial.sh collect paired01
ops/ocria-trial.sh collect load01
uv run python -m experiments.ocr.score .private/nano/paired01 .private/nano/load01 .private/nano/cold01 .private/nano/extra .private/nano/aggregate.json
```

Check each exit status before continuing. Use `ops/ocria-trial.sh stop` to request
a stop from another session. This latches a STOP marker. Inspect pressure, worker
exit and resident health before manually clearing the marker for another window.
No trial service is registered for startup. Each invocation removes its in-memory
alias by closing the loopback server and drains the worker. If interrupted, verify
the process group exited and the trial lock is gone. Confirm image, PDF, chat and
embedding health through the original routes. Retain raw evidence privately.

## Measurement boundaries

The same LiteLLM SDK sends uncached OpenAI requests through an ephemeral authenticated
loopback server for both engines. Paddle traverses its original sidecar gateway.
Nano runs in a separate network-denied process with one parser worker, a single
request slot and no waiting queue. Concurrent requests get 429. The test does
not change the production proxy. The benchmark collector also accepts an explicit
`ocr_model` of `ocria-nano-trial` for a configured trial proxy. Its default stays
`local-ocr`. Never infer external proxy compatibility from an SDK run alone.

Cold mode measures Nano worker creation separately from first valid response,
including any lazy model load in the latter. A running Paddle service requires
separate restart approval for equivalent measurements. The paired run alternates
block order. Within each block, the ten original cases precede the supplemental
bilingual, noisy and searchable documents. A transport failure ends collection.
Every completed response is scored with the original evaluator. The report groups
the original workload separately. Review supplemental output with model labels
hidden before attributing errors. Inspect individual failures and missing evidence
before any recommendation.

Memory sampling sums per-process lifetime peak footprints conservatively, including
the idle resident, with CPU usage in percent of one core. Lifetime peaks can predate
the measurement. Pressure monitoring stops new submissions on elevated pressure.
Use native pressure and measured peaks together with chat and embedding ratios.
No trial result automatically changes defaults.
