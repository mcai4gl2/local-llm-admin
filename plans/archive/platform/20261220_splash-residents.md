Overall Progress: 100%

# Splash resident admission

Allow manual embedding/reranking and OCR starts on explicitly reviewed running profiles.
Keep engine launch exclusive and preserve existing memory reservations, ownership and stop rules.

- [x] 🟩 Test denied, single and aggregate resident admission first.
- [x] 🟩 Check the same private fingerprint policy at preview and locked launch.
- [x] 🟩 Verify readiness, service inference and chat with normal pressure, at least 6 GiB available and no sustained swap growth. Stop trial services on failure.
- [x] 🟩 Run uv run pytest --cov --cov-fail-under=80, Ruff and mypy. Record results.

No automatic switching or reduced context. Remove the optional policy after stopping residents to revert.

## Evidence

The original profile admitted either service and rejected both at 61 GiB against 58 GiB.
The copied preparation failed validation and the switch rolled back. Native preparation
of a separate 34 GiB profile succeeded. Both services started with a 55 GiB combined
reservation. Chat, PDF recognition, similarity and ranking passed. With both services
loaded, a cold 253,947-token prompt returned exact JSON and stopped normally. Available
memory stayed above 18.2 GiB with normal pressure and zero swap growth. The live Models
page showed the separate 256K option and both services ready after an admin reload.
This check did not stress all three workloads at maximum input sizes simultaneously.

A short simultaneous chat, embedding, ranking and OCR check passed after the reload.
The initial suite exposed two availability regressions when sharing was disabled.
The fix uses the explicit Splash reservation for stopped services. After environment
recovery the full parallel suite had 34 failures and six errors. All 40 passed on
serial rerun, with combined coverage of 96.44%. Ruff and strict mypy passed.
See the [operating guide](../../../docs/qwen4-serving.md#sharing-splash-with-embeddings-and-ocr)
and [remaining qualification work](../../backlog/platform/20261031_resident-sharing-followup.md).
