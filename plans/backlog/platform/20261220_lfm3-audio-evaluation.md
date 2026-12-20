# LFM3-Audio-2B for bilingual voice notes

**Proposed · 20 December 2026 · No runs started**

**Next decision** — Confirm which languages must pass for a useful voice-note pilot
and identify consented recordings with reviewed transcripts.

The [research review](../../../researches/2026-12-20-local-model-capabilities.md#3-speech-and-translation)
identifies speech recognition as a new capability. The [model card](https://huggingface.co/LiquidAI/LFM3-Audio-2B)
lists Chinese and an MLX 4-bit option. Cantonese and code-switching need direct tests.
Start with offline transcription. Keep [Qwen3-TTS](../../../host/tts/README.md) unchanged.

## Build a private evaluation set

- [ ] Aim for 40 held-out clips, ten each in English, Mandarin, Cantonese and mixed
  Cantonese-English. Include multiple speakers, quiet and noisy settings, names,
  numbers and technical terms. Use separate clips for prompt tuning and smoke tests.
- [ ] Confirm recording consent and retention limits. Keep audio, transcripts,
  identifying metadata and per-clip outputs outside git. Use synthetic audio for
  automated file-handling tests. Publish only aggregate results.
- [ ] Review verbatim references before inference. Freeze rules for punctuation,
  script variants, numerals, fillers and English spans. Preserve meaningful Cantonese
  wording. Agree on error limits per required language and acceptable processing time.

## Test offline transcription

- [ ] Pin model, processor, MLX runtime and audio conversion settings. Test decoding,
  resampling, silence, corrupt input and temporary-file cleanup in an isolated harness.
- [ ] After [experiment approval](../../../experiments/README.md), verify local-only
  inference on a short sample. Then transcribe the held-out clips once with fixed
  settings. Record empty, translated, truncated and invented text as errors.
- [ ] Report English word error rate, Mandarin and Cantonese character error rates,
  and separate Chinese and English errors on mixed clips. Count incorrect names,
  numbers and terms against their reference occurrences. Review substitutions by ear.
- [ ] Separate cold startup from warm processing. Measure elapsed seconds per second
  of audio, peak memory and failures by duration. Stop on unexpected external transfer,
  memory pressure or failed cleanup. Remove temporary files after the run.

## Decision and evidence

Recommend a transcription pilot only for language groups meeting the agreed limits.
A good overall score cannot qualify a failed Cantonese or mixed-language group.
If references are missing, record that group as untested. Flag critical number or
name errors for manual review before using transcripts for commands.

Keep the harness under `experiments/` and publish a sanitized scorecard under
`docs/reports/` with sample counts, limitations and supported use cases. Translation,
live microphone access, command execution and voice synthesis need separate decisions.
