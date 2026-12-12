# HyperFlow H3 Flash on the M5 Pro Mac mini — outcome report (2026-11-11)

Sanitized record of replicating the freedidi.com HyperFlow H3 Flash local-deployment
walkthrough on the Mac mini's ComfyUI install. Setup/run notes:
[experiments/hyperflow-h3-flash-mac](../../experiments/hyperflow-h3-flash-mac/README.md).
Delivery plan: [plans/archive/platform/20261110_hyperflow-h3-flash-mac.md](../../plans/archive/platform/20261110_hyperflow-h3-flash-mac.md).

## Scope

Model: HyperFlow H3 Flash (`VideoRebirthAI/hyperflow-h3-flash`) — MiniMax-H3 31B pruned
and low-rank-factorized to 13.7B, 4/6/8-step CFG-free sampling, joint video + 32 kHz
stereo audio. Host: Apple M5 Pro, 64 GB, macOS 27.0.1, torch 2.14.0 (MPS), ComfyUI
0.44.0. Workload: official `hyperflow_t2v` API workflow, 1344×768, 124 frames (5.167 s),
6 steps, fixed upstream prompt (street musician).

## Results

| Run | Weights | Wall time | Sampling | DiT resident | Output |
|---|---|---|---|---|---|
| 1 | GGUF Q4_K_M (8.4 GB) | **28m42s** | 25m23s (~254 s/step) | 8.9 GB | h264 1344×768@24 + AAC 32 kHz stereo, 5.167 s, on-prompt |
| 2 | INT8 convrot safetensors (15 GB) | 33m43s | 29m46s (~298 s/step) | 15.3 GB | same shape, on-prompt |

- Both runs are the *unmodified upstream workflows*; the model loads with the log line
  `HyperFlow: 18 factorized blocks, two-time=True, 6-step schedule`.
- Memory: run 1 peaked at pressure level 2 briefly with ~2.6 GB swap; run 2 pushed swap
  to ~27 GB (INT8 resident + emulated-op overhead). Both returned to normal after unload.
- **Verdict: GGUF Q4_K_M is the right path on 64 GB unified memory.** INT8 works through
  ComfyUI's emulated ops (no Triton on MPS) but is slower *and* much heavier here —
  the opposite of its CUDA positioning.
- Reference speed (upstream, RTX 5090): 92–99 s for the same clip → the M5 Pro is ~17–19×
  slower. Practical for experimentation, not for iteration-heavy use.

## Environment changes (approved window)

- ComfyUI app upgraded 0.37.0 → 0.44.0 (b40cca22); venv deps refreshed
  (`comfy-kitchen 0.2.41`, frontend 1.58.5); torch 2.14.0 kept. Records updated in
  `host/environment/comfyui-app.txt` and `comfyui-venv.freeze.txt`.
- Added custom node `ComfyUI-HyperFlow-Flash` (c807a89); existing leejet `ComfyUI-GGUF`
  kept.
- Downloaded ~59 GB of weights (Q4_K_M GGUF, INT8 safetensors, NVFP4/AWQ text encoder,
  both VAEs); removed a 15 GB community GGUF text encoder after it proved incompatible
  (plain Qwen3-VL-32B hidden 5120 vs the minimax clip type's 4096).
- Splash was stopped for each run and restarted afterwards; the admin/MLX services were
  untouched. All services verified back to their prior state.

## Known limitations / follow-ups

- i2v, flf2v, ref2va and Q8_0 weights are installed-or-downloadable but unmeasured.
- No MLX port of the pruned Flash weights exists (`sublimator/minimax-h3-mlx` covers only
  full-size H3 + 8-step LoRA; needs ~144 GB and peaks 70–88 GB — not viable on 64 GB).
- 15 s clips (362 frames) untested; expect roughly linear sampling scaling (~75 min).
