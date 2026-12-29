# Experiments

These tools are retained for reproducibility and reviewing measurements. They are not
imported by the running admin or deployed by the host manifest. Routine deployment and
maintenance remain in [ops](../ops/README.md).

| Bundle | Scope |
|---|---|
| [Splash](splash/README.md) | Phase 0 benchmark, qualification harnesses, designs and sanitized evidence |
| [Strata](strata/README.md) | Original engine benchmark and sandbox capture tools |
| [Embeddings](embed/reference.py) | Original embedding/rerank reference capture |
| [Decision](decision/README.md) | Original decision-sidecar qualification tools |
| [Muse Glimmer](muse/README.md) | Isolated coding and tool comparison against stock Qwen4 |
| [oMLX](omlx/README.md) | Isolated Qwen4 latency, context boundaries, cache and task comparisons with Splash |
| [Offline transcription](audio/README.md) | LFM3-Audio, Whisper and Qwen3-ASR on private voice clips |
| [Gateway timeline](gateway_timeline/README.md) | Fixed off/on client latency and cancellation workload for an approved rollout |
| [HyperFlow H3 Flash on Mac](hyperflow-h3-flash-mac/README.md) | ComfyUI-MPS replication of the HyperFlow H3 Flash video walkthrough; setup notes and gotchas |

Old reports retain their pass/fail/inconclusive outcomes and original measurement scope.
Moving a bundle does not authorize new live experiments. Any tool that changes a running
service or launches model inference needs its own reviewed scope and explicit approval.
Raw target details, credentials and receipts stay private. Historical JSON source-path
labels describe the original capture location; their frozen bytes have not been rewritten.
The corresponding bundles moved from `ops/*-phase0/` to this directory.
