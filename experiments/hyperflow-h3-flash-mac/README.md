# HyperFlow H3 Flash on the Mac (ComfyUI, MPS)

Replication of the freedidi.com walkthrough (`/25977.html`) on the Apple M5 Pro Mac mini
(64 GB): Video Rebirth's HyperFlow H3 Flash — MiniMax-H3 31B pruned/factorized to 13.7B,
4–8 step CFG-free sampling, joint video + 32 kHz stereo audio — running locally in the
Mac's ComfyUI install. Outcome report: [docs/reports/hyperflow-h3-flash-mac-20261111.md](../../docs/reports/hyperflow-h3-flash-mac-20261111.md).

## What works (qualified 2026-11-11)

| Path | Weights | Total wall | Sampling | Resident |
|---|---|---|---|---|
| **GGUF Q4_K_M (recommended)** | `fl2va_gguf/…-Q4_K_M.gguf` (8.4 GB) | **28m42s** | ~254 s/step | 8.9 GB |
| INT8 convrot (works, slower here) | `fl2va_int8_convrot_comfyui/…-int8_convrot.safetensors` (15 GB) | 33m43s | ~298 s/step | 15.3 GB |

Both produce h264 1344×768 @ 24 fps + AAC 32 kHz stereo, 5.2 s clips (124 frames).
The INT8 path runs through ComfyUI's *emulated* ops on MPS (no Triton) and pushed the
machine into ~27 GB of swap; GGUF Q4_K_M is the better fit for 64 GB unified memory.

## Setup (already done on the Mac; kept for reproduction)

1. ComfyUI ≥ 0.43.0 (the Mac runs 0.44.0; see `host/environment/comfyui-app.txt`) with
   custom nodes `ComfyUI-GGUF` (leejet fork) and `ComfyUI-HyperFlow-Flash`.
2. Model files under `/Volumes/Models/comfyui/models/`:
   - `diffusion_models/minimax_h3_fl2va_hyperflow_flash_14b-Q4_K_M.gguf`
     (from `VideoRebirthAI/hyperflow-h3-flash`, folder `fl2va_gguf/`)
   - `text_encoders/qwen3vl_32b_minimax_h3_nvfp4_awq.safetensors`
     (from `Comfy-Org/MiniMax-H3`, 15 GB — loads via emulated `nvfp4` ops on MPS)
   - `vae/minimax_h3_video_vae_fp16.safetensors` and `vae/minimax_h3_audio_vae_fp32.safetensors`
   - optional: `diffusion_models/minimax_h3_fl2va_hyperflow_flash_14b-int8_convrot.safetensors`
3. Download with `HF_HUB_DISABLE_XET=1` — the default Xet backend stalls on this network;
   plain HTTP sustains ~8–9 MB/s.

## Gotchas that cost us time

- **Text encoder:** community "MiniMax-H3" GGUF text encoders are plain Qwen3-VL-32B
  (hidden 5120) and fail against ComfyUI's `minimax` clip type (hidden 4096). Use the
  official Comfy-Org NVFP4/AWQ file; it dequants through emulated ops on MPS.
- The leejet `CLIPLoaderGGUF` requires a `type` input (city96 upstream does not).
- The Qwen3-VL GGUF loader additionally demands a matching `mmproj` GGUF (moot, see above).
- **Do not use `ssh -n` when piping a heredoc script** — `-n` discards stdin.

## Running

Everything is exclusive with the other engines; the wrappers enforce it:

```sh
ssh you@mac-mini.local
/Volumes/Models/splash/bin/splash stop        # and MLX/Strata/sidecars if running
/Volumes/Models/comfyui/bin/comfyui start
# open http://mac-mini.local:8188, Workflow > Browse Templates > ComfyUI-HyperFlow-Flash
#   hyperflow_t2v / _i2v / _flf2v / _ref2v            (GGUF)
#   hyperflow_t2v_int8 …                              (INT8 safetensors)
/Volumes/Models/comfyui/bin/comfyui stop
/Volumes/Models/splash/bin/splash start <profile>
```

Headless: `curl -X POST localhost:8188/prompt -d @workflow_api.json` on the Mac; the API
JSONs live in `ComfyUI-HyperFlow-Flash/example_workflows/api/`. Outputs land in
`/Volumes/Models/comfyui/output/hyperflow/`.

## Expectations

~29 min per 5.2 s clip at 1344×768/6 steps on the M5 Pro (vs ~2 min on an RTX 4090).
Short clips, 4-step mode and Q3/Q4 quants are the practical dials. Ref2va and i2v/flf2v
are installed but unmeasured (see the backlog follow-up).

License note: the weights are a MiniMax H3 Community License model derivative — check the
regional clause before sharing outputs commercially.
