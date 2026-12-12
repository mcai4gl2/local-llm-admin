# HyperFlow H3 Flash local video generation on the Mac — feasibility and replication plan

Date: 2026-11-10
Status: Complete (2026-11-11). T1–T5 qualified the GGUF and INT8 t2va paths on the
M5 Pro (28m42s / 33m43s per 5.2 s clip); T7 packaged the evidence. Deferred scope lives
in plans/backlog/platform/20261111_hyperflow-followup.md.

**Goal:** Replicate the freedidi.com walkthrough (`https://www.freedidi.com/25977.html`):
run the pruned HyperFlow H3 Flash video model (MiniMax H3 31B distilled/pruned to 13.7B,
6-step sampling, no CFG, 1344×768, 32 kHz stereo audio) locally in ComfyUI — but on our
Apple M5 Pro Mac mini (64 GB unified memory) instead of an RTX 4090.

**Non-goal:** Changing the admin service or its MLX engine. This is a side experiment;
deliverables are a feasibility verdict, a repeatable setup bundle under `experiments/`,
and a sanitized report under `docs/reports/` if it runs.

## What the article deploys

| Component | Size / notes | Mac outlook |
|---|---|---|
| ComfyUI ≥ v0.44.2 | desktop app or pip install | ✅ runs on Apple Silicon via PyTorch MPS |
| HyperFlow Flash core node | custom node, loader for the pruned DiT | ⚠️ unverified — must check for CUDA-only deps (triton, flash-attn, sageattention) |
| GGUF loader node (city96 ComfyUI-GGUF) | `pip install gguf` | ✅ pure-torch dequant, has macOS notes (torch 2.4.1 workaround; newer torch fine); slower on MPS than CUDA |
| Main DiT weights, 6 GGUF variants | 13.7B; Q8 ≈ 14 GB, Q4 ≈ 8–9 GB | ✅ fits |
| Text encoder (original MiniMax H3) | 15.7 GB (GGUF quants available) | ✅ fits; Q8 ~8 GB if tight |
| Video VAE | 5.21 GB | ✅ |
| Audio VAE | 605 MB | ✅ |
| Official GGUF workflows (t2v / i2v / flf2v / ref2v) | JSON | ✅ should run as-is on MPS |
| Community INT8 ConvRot loader + sparse attention (sol-attn) | ~20% faster | ❌ almost certainly CUDA-only custom kernels — skip on Mac |

**Memory budget (64 GB):** Q8 main (~14 GB) + Q8 text encoder (~8–16 GB) + VAEs (~6 GB)
+ activations for 1344×768 frames (several GB) ≈ 32–42 GB peak. Feasible, but tight if
the resident MLX engine is holding memory → run the experiment with the MLX engine
stopped or with a small model loaded.

**Speed expectation:** the 4090 does this in near-real-time-ish; M5 Pro MPS will be
minutes per clip. Success criterion is *correct output*, not parity speed.

## Constraints

- Public repo: placeholders only (per `AGENTS.md`); no real host/paths in plans,
  experiments, reports or devlogs.
- Project commands run in the dev container; Mac-side steps go through the existing
  ssh/ops pattern and need approval before they change the machine (installs, downloads).
  Read-only checks (`ssh … 'sysctl …'`, `ops/host-diff.sh`) are fine without approval.
- Do not disturb the running MLX/admin service except at an approved, bounded window;
  record memory pressure before/after.
- Devlog entry after each work session; keep this single plan updated.

## Tasks

### T1 findings (2026-11-10) — verdict: GO

Upstream is real and current (released 2026-11-09):
- **`Video-Rebirth/hyperflow-h3-flash`** (GitHub) + HF **`VideoRebirthAI/hyperflow-h3-flash`**:
  GGUF quants Q3_K_M–Q8_0 (7.2–15.2 GB) for `fl2va` and `ref2va`; `Q4_K_M` = 9.1 GB is
  the recommended quant. License: MiniMax H3 Community License (model derivative) —
  note the regional clause (EU/UK/KR/US need MiniMax authorization).
- **Node pack `Video-Rebirth/ComfyUI-HyperFlow-Flash`** (GPL-3.0): 4 small Python files,
  requirements = `gguf` only. Code review: the GGUF path (`gguf_io.py`, `model_patch.py`)
  is pure torch/comfy ops (LowRankLinear, FactorizedMLP on ComfyUI's native MiniMax DiT,
  two-time embedder) — **no CUDA/Triton imports, device-agnostic → should run on MPS**.
  The INT8 path (`safetensors_io.py`) relies on comfy_kitchen Triton kernels → **CUDA-only,
  skip on Mac** as predicted.
- **Text encoder risk resolved:** the official `qwen3vl_32b_minimax_h3_nvfp4_awq`
  (15.7 GB) is an NVIDIA-oriented format and may not dequant on MPS, but community GGUF
  text encoders exist (`nif0/Qwen3-VL-32B-Instruct-MiniMax-H3-GGUF`, 47k downloads;
  also a 16 GB variant from pottokao) and load via ComfyUI-GGUF's CLIP loader. The bf16
  TE (~62 GB) is too big for us.
- **MLX alternative assessed and deferred:** `sublimator/minimax-h3-mlx` (h3mlx) ports
  full MiniMax H3 + the *8-step LoRA* to MLX, but not the pruned 13.7B Flash weights
  (no open issues for Flash). Full H3 needs ~144 GB of weights and peaks 70–88 GB on an
  M3 Ultra — does not fit 64 GB at useful resolutions. Keep as backlog follow-up
  (watch for an h3mlx Flash port; its `docs/porting-hyperflow.md` is the starting point).
- Speed anchors (official): 5.2 s clip / 6 steps = 92 s on RTX 5090, ~2 min on RTX 4090.
  Expect roughly 10–30 min on M5 Pro MPS at 768p; start at 124 frames.

Revised memory budget for 64 GB: Q4_K_M main 9.1 GB + TE GGUF Q4 ~19 GB (or 16 GB
variant) + VAEs ~6 GB + activations ~5–8 GB ≈ **39–42 GB peak** — fits with headroom,
likely even with the MLX engine loaded if its model is small.

### T2 findings (2026-11-10, read-only ssh) — Mac is ready, one upgrade needed

- **Hardware/OS:** M5 Pro, 64 GB, macOS 27.0.1. Memory pressure level 1 (normal),
  swap barely used. Disk: **3.3 TiB free** on /Volumes/Models (need ~35 GB).
- **ComfyUI already installed** at `/Volumes/Models/comfyui/` (app, venv, wrapper
  `bin/comfyui`, port 8188) with **torch 2.14.0, MPS built and available**,
  `PYTORCH_ENABLE_MPS_FALLBACK=1` already exported, ffmpeg present, and
  **ComfyUI-GGUF already in custom_nodes** (leejet fork — verify upstream-compat at T4;
  the official guide references city96).
- **Version gap:** app is **0.37.0** (2026-09-29); MiniMax-H3 native support needs
  **≥ 0.43.0** → T4 must `git pull` the app and refresh deps before anything else.
- **Coexistence solved by existing policy:** the wrapper enforces exclusive GPU/memory
  use — MLX, Strata, decision, TTS must be stopped before ComfyUI starts
  (`engine_resident_guard exclusive`). At check time **all engines were stopped**.
- Existing weights are Qwen-Image-era; no MiniMax-H3 files yet. Note: the user already
  keeps `int8_convrot` Qwen-Image weights on this Mac — if those actually run, the
  HyperFlow INT8 safetensors path may also work despite the CUDA-oriented docs; test in
  T6 as a bonus, GGUF remains primary.
- **T4 download set (~31 GB):** Q4_K_M fl2va GGUF 9.1 GB + TE GGUF ~16–19 GB +
  video VAE 5.2 GB + audio VAE 0.6 GB (+ optional ref2va GGUF 9.2 GB later).

- [x] **T1 — Verify upstream claims and Mac compatibility (container, read-only).**
  Done 2026-11-10 — see "T1 findings" above. Verdict: GO via ComfyUI GGUF path.
- [x] **T2 — Mac readiness check (read-only, no approval needed).** Done 2026-11-10 —
  see "T2 findings" above. Ready; one ComfyUI app upgrade (0.37 → ≥0.43) required in T4.
- [ ] **T3 — Approval gate.** Present T1/T2 outcome; get explicit approval to install
  ComfyUI + nodes + weights on the Mac (user dir, e.g. `~/comfyui-hyperflow`, not the
  admin paths), and to pause the MLX engine during benchmark runs if memory is tight.
- [x] **T4 — Install on Mac (approved).** Done 2026-11-10. App upgraded 0.37.0 →
  **0.44.0** (b40cca22) with deps refreshed in the existing venv (torch 2.14.0 MPS
  intact); leejet ComfyUI-GGUF fork confirmed to expose `CLIPLoaderGGUF` (kept);
  `ComfyUI-HyperFlow-Flash` cloned (c807a89). Weights downloaded via `hf download`
  with `HF_HUB_DISABLE_XET=1` (Xet stalled on this network): fl2va Q4_K_M GGUF (8.4 GB),
  nif0 Qwen3-VL-32B MiniMax-H3 TE Q4_K_M GGUF (14 GB), video VAE fp16 (4.8 GB),
  audio VAE fp32 (577 MB). `host/environment/comfyui-app.txt` refresh still owed at T7.
- [x] **T5 — Smoke test t2v.** Done 2026-11-11 — **PASS**. Stopped Splash (approved),
  started ComfyUI, queued the official t2va API workflow via `/prompt`. Fixes needed on
  the way: (1) leejet `CLIPLoaderGGUF` requires `type`; (2) GGUF Qwen3-VL TE needed its
  mmproj file, then failed with a hidden-size mismatch (5120 vs the 4096 the `minimax`
  clip type expects) → community GGUF TEs are plain Qwen3-VL, not the MiniMax variant;
  (3) switched to the official `qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors` (15 GB) —
  NVFP4 dequants via ComfyUI **emulated ops** on MPS (as the Mac's old Qwen-Image logs
  suggested). Result: `output/hyperflow/t2v_00001_.mp4` — h264 1344×768 @ 24 fps,
  AAC 32 kHz stereo, 5.167 s, visually on-prompt. Total 28m42s (sampling 25m23s,
  ~254 s/step; TE + VAE decode the rest). Peak pressure level 2 briefly during sampling,
  swap ~2.6 GB, back to normal after. ComfyUI stopped, Splash restarted.
- [x] **T6 — Characterize.** Done 2026-11-11. INT8 convrot safetensors path runs on
  MPS via emulated ops but is *slower* than GGUF here: 33m43s total (~298 s/step,
  15.3 GB resident, ~27 GB peak swap) vs GGUF Q4_K_M 28m42s (~254 s/step, 8.9 GB
  resident). Output verified on-prompt. Q8 / i2v / flf2v / ref2va deferred to backlog.
- [x] **T7 — Package + report.** Done 2026-11-11. Setup notes in
  `experiments/hyperflow-h3-flash-mac/README.md`; outcome report
  `docs/reports/hyperflow-h3-flash-mac-20261111.md`; `host/environment/comfyui-app.txt`
  and `comfyui-venv.freeze.txt` refreshed; incompatible 15 GB GGUF TE removed from the
  Mac; Splash restored. Follow-ups in `plans/backlog/platform/20261111_hyperflow-followup.md`.

## Decision gates

1. After T1: if the core node is CUDA-only with no MPS fallback → stop, archive as
   inconclusive with evidence.
2. After T3: no approval → plan stays here; nothing touches the Mac.
3. After T5: if Q4 smoke test OOMs or CPU-fallback makes a 5 s clip exceed ~30 min →
   report as "runs but impractical" and stop before T6.

## Risks

- MPS op coverage for the pruned architecture (custom norms/rotations may CPU-fallback).
- The freedidi article is a video companion; download links may point to mirrors of
  mirrors — verify checksums/official HF source in T1 before downloading anything.
- Coexistence with the resident MLX engine (memory) — mitigated by the T3 window.
