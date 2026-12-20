# LFM3-Audio-2B for bilingual voice notes

**Closed · 20 December 2026 · Offline comparison complete**

**Outcome** — Qwen3-ASR alone cleared all four provisional limits. See the [scorecard](../../../docs/reports/audio/20261220-comparison.md). No rollout.

The [research review](../../../researches/2026-12-20-local-model-capabilities.md#3-speech-and-translation)
identifies speech recognition as a new capability. The [model card](https://huggingface.co/LiquidAI/LFM3-Audio-2B)
lists Chinese and an MLX 4-bit option. Cantonese and code-switching need direct tests.
Start with offline transcription. Keep [Qwen3-TTS](../../../host/tts/README.md) unchanged.

## Build a private evaluation set

- [x] Aim for 40 held-out clips, ten each in English, Mandarin, Cantonese and mixed
  Cantonese-English. Include multiple speakers, quiet and noisy settings, names,
  numbers and technical terms. Use separate clips for prompt tuning and smoke tests.
- [x] Use approved public sources under published terms and delete temporary copies. Keep audio, transcripts,
  identifying metadata and per-clip outputs outside git. Use synthetic audio for
  automated file-handling tests. Publish only aggregate results.
- [x] Review verbatim references before inference. Freeze rules for punctuation,
  script variants, numerals, fillers and English spans. Preserve meaningful Cantonese
  wording. Set provisional error limits per required language and acceptable processing time.

## Test offline transcription

- [x] Pin model, processor, MLX runtime and audio conversion settings. Test decoding,
  resampling, silence, corrupt input and temporary-file cleanup in an isolated harness.
- [x] After [experiment approval](../../../experiments/README.md), verify local-only
  inference on a short sample. Then transcribe the held-out clips once with fixed
  settings. Record empty, translated, truncated and invented text as errors.
- [x] Report English word error rate, Mandarin and Cantonese character error rates,
  and separate Chinese and English errors on mixed clips. Count incorrect names,
  numbers and terms against their reference occurrences. Review substitutions by ear.
- [x] Separate cold startup from warm processing. Measure elapsed seconds per second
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

## Comparison protocol

Compare LiquidAI LFM3-Audio-2B MLX 4-bit, mlx-community Whisper Large V3
Turbo and Qwen3-ASR-1.7B 4-bit on identical mono 16 kHz PCM. Use automatic
language detection, greedy transcription and no reference prompts. Freeze
the recording list before scoring. No tuning on scored clips.

Provisional screening limits for a human-reviewed pilot are English WER ≤15%,
Mandarin and Cantonese CER each ≤20%, mixed Chinese CER ≤25% and mixed
English WER ≤30%. Require ten clips per group, no failed or empty decodes
and median warm processing below one second per second of audio per group.
Mixed speech must pass both measures. Report pooled edit counts over reference
units. Normalize Unicode width and case, traditional to simplified script,
ignore punctuation and spacing, retain fillers and literal numerals. Review
critical entities and language order separately. Missing review blocks qualification.

## Preparation record

The [offline runner](../../../experiments/audio/README.md) pins model snapshots and
runtime versions. Five synthetic tests passed in the development container
and on Apple Silicon with outbound network access denied. They cover silence,
corruption, resampling, cleanup, duplicate inputs, empty output and scoring.
The local LFM processor produced one audio placeholder with the automatic
language prompt. This check preceded the approved live windows.

Approved public sources included [FLEURS](https://huggingface.co/datasets/google/fleurs)
for read speech and [WSYue-ASR-eval](https://huggingface.co/datasets/ASLP-lab/WSYue-ASR-eval)
for Cantonese. Selection considered dataset terms, speaker diversity, code switching and reference
quality. WSYue has a noncommercial restriction. A public
read-speech result alone cannot establish quality on personal voice notes.

## Final outcome

The user approved public speech datasets with published terms and human
transcripts and temporary service pauses. We used the published licenses
for this evaluation. Individual releases were unavailable for independent
review. The limits above were chosen for screening and remain provisional.
Temporary media and private receipts were removed after review.

The four model weight files passed hash verification after resumed downloads.
All three models passed the speech control. Whisper and LFM invented speech
on silence. A separate run scored each of the 40 frozen clips once per
model. Qwen had the lowest Cantonese and mixed error rates. Whisper led
on Mandarin. LFM failed Cantonese and mixed speech, including an output
repetition loop. Original chat settings and healthy OCR and embedding
services were verified after restoration.

The [backlog](../../backlog/README.md) tracks a possible Qwen draft pilot.
Translation, live input, synthesis, execution and deployment remain out of scope.
