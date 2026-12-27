# Operations

Reusable deployment and maintenance tools live here. Start with the
[host guide](../host/README.md) and [Splash operating guide](../host/splash/README.md).
Targets come from the ignored `deploy.env` or environment, never tracked host details.

| Task | Tool |
|---|---|
| Inspect host drift | `host-diff.sh` |
| Preview / apply the versioned host manifest | `deploy-host.sh` / `deploy-host.sh --apply` |
| Deploy / roll back the admin | `deploy-mac.sh` / `rollback-mac.sh` |
| Resolve private deployment settings | `deploy-env.sh`, `deploy.env.example` |
| Review admin service configuration | `env.example`, LaunchAgent template |
| Maintain the original ComfyUI exclusion patch | `apply-mlx-model-guard.sh`, `patches/` |

Run repository commands in the devcontainer as `vscode`. Read-only drift and dry-run
checks do not change services; applying a deployment or rollback requires explicit live
approval. `deploy-host-remote.sh` is an implementation helper, not a separate entry point.

Experiment tools and their reproducibility inputs are under [experiments](../experiments/README.md).
Historical Splash rollout reports and bounded qualification evidence are under
[docs/reports/splash](../docs/reports/splash/INDEX.md). They are records of their original
revision/window, not instructions to rerun those windows or evidence for later changes.

Append-only historical devlogs may cite the old `ops/*-phase0/` or root `plans/` paths.
Use the experiment and plan indexes above to find the moved bundle; old JSON source
labels intentionally retain the original capture locations.
## Local usage and schema 19

Follow the [usage migration and rollback guide](../docs/local-usage.md#release-and-recovery).
Keep the prior application and a verified database snapshot together. A code-only rollback
to schema 18 will fail. Keep all snapshots private.

## OCR release preparation

The [resident OCR runbook](../host/ocr/README.md) describes isolated provisioning, paired
private configuration, per-route rollback and native qualification. Generate a reviewable
private release archive with `uv run python -m local_llm_admin.ocr_release`; preview the
LiteLLM route with `uv run python -m local_llm_admin.ocr_route`. Both run locally in the
devcontainer; route preview makes management reads only. Code deployment, native package
installation/model downloads, configuration changes, service starts/stops and route writes
belong to a separately approved live window. Use configured `MAC_HOST`/`MAC_DEST` targets.
The host allow-list includes the OCR code and both hashed environment locks. Keep deployment
backup manifests, provisioning receipts and route snapshots private for rollback.

## Pinned Splash asset staging

The Qwen4 pilot uses [splash_artifacts.py](splash_artifacts.py) to inventory, stage
and verify only the immutable files in a reviewed model lock. Download requires
an explicit disk reserve; all shards, tokenizer/template and processor assets
are hashed before they are reported verified. It never installs a runtime or
starts a service. Follow the [pilot guide](../experiments/qwen4/README.md) for the
source lock, receipt semantics, runtime migration and live approval boundary.

The challenger uses [ollama_artifacts.py](ollama_artifacts.py) with the pinned OCI manifest
and candidate lock. It stages an isolated model store, verifies all unique blob hashes and
sizes, and publishes the exact local tag only after full verification. It requires an
explicit disk reserve and never invokes Ollama or changes a running service. The same
[pilot guide](../experiments/qwen4/README.md) documents its approval boundary and limitations.


Ollama blob staging defaults to four transfer workers; `--workers` accepts integers from
one through 32. Increase it only when offline transfer throughput benefits and host headroom
allows it. The disk reserve, complete blob verification and publish-after-verification rules
apply at every worker count. Restarting a transfer must first stop its verified downloader;
never overlap writers to the same blob store.

Transient Ollama blob transfers retry at most three times with bounded backoff and a fresh
temporary-file body. Bad size/digest, permanent HTTP errors and longer server backoff stop
staging. The tool reports the draining state without signed URLs or server error text;
wait for that downloader to exit before resuming its verified files.

`ops/splash_context_guard.py RUNTIME [--apply]` reviews or installs the pinned Splash
1.8.0 strict total-budget frontend overlay. It is for a verified stopped runtime;
see [Splash context admission](../host/splash/README.md#explicit-total-context-admission)
for the required catalog/receipt policy and independent process-absence check.
