# Platform archive

Closed implementation and investigation records. Task percentages describe their original
scope; incomplete experiment evidence remains incomplete. Current operations are documented
in [docs](../../../docs/DESIGN.md) and [host guides](../../../host/README.md).

- [oMLX qualification](20261227_omlx-qualification.md) retained Splash after the native comparison. See the [report](../../../docs/reports/omlx/20261227-comparison.md).
- [Local usage accounting](20261227_local-usage.md) covers local dispatch metering, retained history and a mobile dashboard with optional proxy reports.
- [Mobile bottom navigation](20261227_mobile-tabs.md) records the deployed tab bar, More sheet and browser checks.
- [Phone access and mobile usability](20261226_mobile-admin.md) records the UI changes, browser checks and static deployment.
- [PaddleOCR-VL and generic resident services](20261030_paddleocr-resident-services.md): local implementation evidence; original failed/partial outcomes preserved.
- [PaddleOCR live rollout and qualification](20261030_paddleocr-rollout-qualification.md): released with fixed task/load/memory and native lifecycle checks passed for one sharing model; broader scope deferred.

- [Task-quality evaluation and model scorecards (M10) Implementation Plan](20261017_task-quality-evals.md)
- [Local-model token usage (input / cached / output) Implementation Plan](20261022_token-usage.md)
- [Preserve log-rotation submission and completion state](20261025_log-rotation-completion-race.md)
- [MLX unload memory investigation](20261027_mlx-unload-memory.md)
- [Repair live inference after engine switching](20261029_engine-switch-load-failure.md)
- [Explain Strata request refusals](20261029_strata-request-errors.md): correction deployed; client investigation deferred.

- [Admin website consistency and usability](20261030_admin-web-consistency-and-usability.md): all 28 findings implemented, locally verified and deployed with the native engine preserved.
- [Drain-before-switch and configurable inference admission](20261101_drain-before-switch.md): deployed with bounded live stream, cancellation, timeout and failed-readiness rollback checks.
- [Shared gateway request timeline](20261101_shared-request-timeline.md): implemented and deployed; [bounded live rollout](20261101_shared-request-timeline-rollout.md) qualified the shared gateway workload.
- [ComfyUI + Qwen-Image-2.1-Turbo](20261107_comfyui-qwen-image-2-1-turbo.md): int8 and GGUF turbo text-to-image plus a single-reference edit qualified on ComfyUI 0.37.0; engine restored to MLX. Follow-up is deferred.
- [Image studio](20261107_image-studio.md): template page (Turbo t2i/edit, Anima anime) with the admin's engine switching; enhancer encoders downloaded; 3-reference edit qualified; MFLUX 4-bit Turbo image produced.
- [Optional admin login](20261108_admin-auth-toggle.md): `ADMIN_AUTH_ENABLED=false` trusted-LAN mode; deployed and live-verified with auth disabled.
- [HyperFlow H3 Flash on the Mac](20261110_hyperflow-h3-flash-mac.md): freedidi.com video-model walkthrough replicated on the M5 Pro — ComfyUI upgraded to 0.44.0, GGUF Q4_K_M t2va qualified (28m42s, video + 32 kHz stereo audio) and INT8 convrot measured slower on MPS (33m43s). [Report](../../../docs/reports/hyperflow-h3-flash-mac-20261111.md); deferred scope in [backlog](../../backlog/platform/20261111_hyperflow-followup.md).

- [Qwen4 setup and engine selection](20261212_qwen4-setup-and-engine-selection.md): deployed Splash 1.8.0 at 256K with verified gateway/UI/network behavior, retained paired rollback and explicitly accepted task-quality limitations.

- [Qwen4 community qualification](20261218_qwen4-community-rollout.md): profile support and candidate installed; service checks passed, quality/long-history failures retained, stock remains default.

- [Splash resident admission](20261220_splash-residents.md) covers profile-specific admission for embeddings, reranking and OCR with 256K chat.

- [OCRia Nano comparison](20261220_ocria-nano-comparison.md) — Isolated Mac trial complete. Paddle retained after Nano missed quality and chat throughput gates.

- [Muse Glimmer 1.5 comparison](20261220_muse-glimmer-evaluation.md) — 22/24 primary cases for each engine. Muse missed the latency and reliability gates.

- [LiquidAI d1 versus OpenJev](20261220_d1-decision-evaluation.md) — faster warm calls and lower peak memory, with two routing errors blocking joint qualification.

- [Offline voice-note comparison](20261220_lfm3-audio-evaluation.md) — Qwen3-ASR cleared four provisional screens. LFM and Whisper missed Cantonese and mixed speech.
- [Muse Glimmer 1.5 30B deployment](20261224_glimmer.md) with a 256K text profile.
- [Glimmer low effort versus Qwen3.8 coding](20261224_dense-coding.md) with ten paired Python tasks.
- [Stock Qwen3.8 27B 8-bit coding comparison](20261224_qwen8-coding.md).
