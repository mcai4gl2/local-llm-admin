# Backlog

| Proposal | Status / next decision |
|---|---|
| [Stronger usage guarantees](platform/20261227_usage-guarantees.md) | Deferred. Decide whether billing-grade capture or individual app attribution justifies changing the client access model. |
| [Glimmer long-context qualification](platform/20261224_glimmer.md) | Deferred pending a decision on a longer exclusive test window |
| [Regression cases and candidate qualification](platform/20261101_regression-cases-and-candidate-qualification.md) | Proposed; choose reviewed chat-capture scope, task suite and thresholds |
| [Resource-fit and qualified profiles](platform/20261101_resource-fit-and-qualified-profiles.md) | Proposed; confirm advisory scope and first bounded qualification workload |
| [Resident sharing follow-up](platform/20261031_resident-sharing-followup.md) | Bounded Splash checks complete. Sustained joint load and long-running embedding memory drift remain open |
| [Knowledge base](platform/20261017_knowledge-base.md) | Proposed, not started; choose an implementation scope |
| [Splash broader qualification](splash-qualification.md) | Deferred; define new windows and criteria before further measurements |
| [Strata client requests](platform/strata-request-followup.md) | Correction deployed; await the exact client failure and image requirement before further changes |
- [ComfyUI image follow-up](platform/20261107_comfyui-image-followup.md) | MFLUX 4-bit done; only optional 6/8-bit timings and a 10-image pass remain |
| [HyperFlow H3 Flash follow-up](platform/20261111_hyperflow-followup.md) | Deferred; GGUF and INT8 t2va qualified, i2v/ref2va, Q8 and 4-step measurements remain |

Backlog items are not current implementation commitments. Move a scoped plan into
[active](../active/README.md) when work begins.

- [Qwen4 optional follow-up](platform/20261213_qwen4-followup.md): deployed at 256K/concurrency one; choose a concrete need before broader quality, context, concurrency, cache or challenger work. The [oMLX comparison](../archive/platform/20261227_omlx-qualification.md) closed without promotion.

- [Qwen4 community default decision](platform/20261218_qwen4-community-followup.md): candidate installed and tested, stock retained after coding/long-history failures; decide whether to accept those limitations or evaluate an alternative.

- [OCRia opt-in](platform/20261220_ocria-followup.md) — Deferred. Decide whether a paced single-column workload warrants further testing.

## Local model evaluations

The [December research review](../../researches/2026-12-20-local-model-capabilities.md) recommends three independent trials. The [Muse comparison](../archive/platform/20261220_muse-glimmer-evaluation.md) closed without promotion. The [d1 comparison](../archive/platform/20261220_d1-decision-evaluation.md) closed after routing failures. The [audio comparison](../archive/platform/20261220_lfm3-audio-evaluation.md) selected Qwen3-ASR for a possible pilot.

| Plan | Next decision |
|---|---|
| [d1 ticket classification](../../docs/reports/decision/20261220-d1.md) | Deferred. Decide whether human-reviewed ticket suggestions justify a larger independent test set. |
| [Qwen3-ASR voice notes](../../docs/reports/audio/20261220-comparison.md) | Deferred. Decide whether to test human-reviewed drafts on longer consented notes with more English switches, noise and name checks. |
