# HyperFlow H3 Flash — follow-up

Date: 2026-11-11
Status: Deferred. Next decision: pick any item when a bounded GPU window is available;
each requires the usual engine-exclusivity stop/start cycle (approved per window).

Qualified core: [docs/reports/hyperflow-h3-flash-mac-20261111.md](../../docs/reports/hyperflow-h3-flash-mac-20261111.md)
(GGUF Q4_K_M t2va 28m42s and INT8 t2va 33m43s on the M5 Pro). Setup notes:
[experiments/hyperflow-h3-flash-mac](../../experiments/hyperflow-h3-flash-mac/README.md).

Remaining scope, in rough value order:

1. **i2v / flf2v / ref2va runs** — workflows installed; ref2va needs the `ref2va` GGUF
   (9.2 GB, not yet downloaded). Measure wall time and peak memory for each.
2. **Q8_0 GGUF quality check** (14.9 GB download) — same workflow, compare against the
   Q4_K_M outputs; expected slower (~+30–40% sampling time).
3. **4-step mode** (`HyperFlowSigmas steps=4`) — ~⅓ faster; judge quality loss.
4. **Long clips** — 243–362 frames; watch swap (INT8 run already hit ~27 GB swap) and
   expect ~linear sampling scaling.
5. **Watch for an MLX port of the pruned Flash weights** — `sublimator/minimax-h3-mlx`
   covers only full H3 + 8-step LoRA; its `docs/porting-hyperflow.md` is the starting
   point if a Flash port appears. A native port could beat ComfyUI-MPS dequant.
6. **Optional admin integration** — a video sidecar next to the image studio
   ([backlog entry](20261107_comfyui-image-followup.md) context), reusing the engine
   exclusivity guard. Decide only after items 1–3 show acceptable latency.
