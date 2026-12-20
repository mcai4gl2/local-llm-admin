# Resident sharing follow-up

Status: Deferred; the bounded PaddleOCR rollout is complete.
Component: Platform / resident services

The [native rollout report](../../../docs/reports/ocr/20261031-native-rollout.md) and
[archived rollout plan](../../archive/platform/20261030_paddleocr-rollout-qualification.md)
preserve successful and failed outcomes. The original OCR rollout covered one chat model. Other model names, private settings and raw evidence stay outside git.

## Additional sharing models

The [Splash sharing check](../../archive/platform/20261220_splash-residents.md)
covers short joint inference and a cold near-capacity prompt with both residents loaded.
The original OCR corpus and sustained maximum-load qualification remain open.
For additional combinations, choose a model and context, freeze a separate
baseline and collect the same task, load, complete-memory and lifecycle evidence before
expanding the private OCR allow-list. Existing static compatibility estimates are not a
measured joint-load result. Keep the original corpus and failed outcomes intact.

## Long-running embedding allocator drift

Observed, not fixed by this rollout: a long-running embedding process held about 49 GiB
physical footprint before restart; the fresh runtime used about 5.85 GiB. The bounded
qualification and maximum-input tests passed with normal pressure, but do not establish
indefinite memory stability or validate a 9 GiB reservation for every embedding workload.

Next decision: define representative sustained embedding/reranking traffic, capture
allocator/cache and physical-footprint growth, and evaluate an explicit bound or safe
maintenance policy. Do not treat restarting before a measurement as proof of a leak fix.
Current automatic crash recovery remains off; preserve histories and unrelated runtimes.
