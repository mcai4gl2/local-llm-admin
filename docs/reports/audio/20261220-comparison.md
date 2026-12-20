# Offline voice notes · 20 December 2026

**Select Qwen3-ASR-1.7B 4-bit for a human-reviewed pilot.** It was the only
model to meet every provisional language limit and return an empty transcript
for silence. Verify names, numbers and technical terms against the recording
before using a draft. No service was added or replaced.

## Accuracy

Each column covers ten clips. Mixed clips contribute to both rightmost
columns. Lower is better. Counts are pooled edits divided by reference units.

| Model | English WER | Mandarin CER | Cantonese CER | Mixed Chinese CER | Mixed English WER |
|---|---:|---:|---:|---:|---:|
| Limit | 15% | 20% | 20% | 25% | 30% |
| Qwen3-ASR | 7/181 (3.9%) | 20/286 (7.0%) | 3/190 (1.6%) | 20/355 (5.6%) | 4/28 (14.3%) |
| Whisper Large V3 Turbo | 10/181 (5.5%) | 11/286 (3.8%) | 87/190 (45.8%) | 165/355 (46.5%) | 16/28 (57.1%) |
| LFM3-Audio-2B | 9/181 (5.0%) | 23/286 (8.0%) | 134/190 (70.5%) | 816/355 (229.9%) | 96/28 (342.9%) |

Whisper had the lowest Mandarin error rate. It often rewrote spoken
Cantonese into standard written Chinese and translated embedded English.
LFM sometimes produced Korean text or English paraphrases. One mixed clip
triggered a repetition loop with 512 output characters. Insertions can drive
error rates above 100%. Removing that clip would conceal a real failure.

All three recognized the separate English control. On three seconds of
digital silence LFM and Whisper each invented words in both runs. Qwen
stayed empty twice. This checks a single synthetic input. Background noise
still needs testing as a separate no-speech condition.

### Critical details

The preselected audit counted missing exact occurrences after normalization.
The same term twice counts twice. A changed spelling or representation can
count as a miss even when the meaning is clear.

| Model | Names missed / 20 | Numbers missed / 13 | Terms missed / 20 |
|---|---:|---:|---:|
| Qwen3-ASR | 4 | 5 | 2 |
| Whisper | 6 | 1 | 8 |
| LFM3-Audio | 10 | 8 | 7 |

Listening back confirmed that Qwen preserved the five numeric values using
Chinese numerals in place of digits. Its other misses included a repeated
place-name homophone and two English terms rendered partly in Chinese.
Spelling a name from speech can be ambiguous. Preserve the strict counts
and review critical details with the speaker. Never execute commands from
these transcripts.

## Cost on Apple Silicon

All workers ran separately with outbound connections denied. Timing is in
seconds. Warm decode covers 299.05 seconds of audio. The last column lists
median seconds per audio second in English, Mandarin, Cantonese and mixed
order. All medians were below the 1.0 limit.

| Model | Backend import and load | First speech decode | Warm decode total | Sampled peak footprint | Median ratios |
|---|---:|---:|---:|---:|---|
| Qwen3-ASR | 0.93 | 0.17 | 9.43 | 3.2 G | .024 / .021 / .036 / .036 |
| Whisper | 0.18 | 0.42 | 17.53 | 3.1 G | .050 / .048 / .098 / .049 |
| LFM3-Audio | 1.62 | 0.58 | 11.77 | 2.5 G | .022 / .024 / .027 / .034 |

These are fresh processes after control runs. Disk and kernel caches may
be warm. Load excludes interpreter startup and common imports. Warm decode
excludes file conversion, scoring and service operations. The footprint
uses the last sampled vmmap peak and may miss late allocations. The
[aggregate measurements](20261220-summary.json) also include MLX allocator
peaks in bytes. No elevated pressure or swap growth was sampled.

All 120 scored calls returned text. Per model there were zero empty or
failed calls among ten clips up to five seconds and thirty over five
through fifteen seconds. Longer audio is untested. A successful call can
still produce unusable text. Services were restored after each window.
The chat profile, model, fingerprint and context matched the original
snapshot. OCR readiness and embedding health passed.

## Evidence and limits

- English and Mandarin came from Google [FLEURS](https://huggingface.co/datasets/google/fleurs)
  test audio, revision `70bb2e84b976b7e960aa89f1c648e09c59f894dd`,
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
  [Conneau et al.](https://simran-khanuja.github.io/assets/fleurs_slt.pdf)
  describe human validation of read utterances against the text.
- Cantonese and mixed clips came from ASLP-lab [WSYue-ASR-eval](https://huggingface.co/datasets/ASLP-lab/WSYue-ASR-eval),
  Short, revision `0f0596eef6b373b0e265dd9ad8b97743d7fffd1c`,
  [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/).
  Beijing AISHELL Technology provided manual annotations. This was a
  noncommercial comparison. No recordings or transcripts are distributed.
- Selection was purposive. Listen-through covered multiple voices, quiet
  and noisy speech, music and technical vocabulary. Ambiguous overlaps
  were excluded and four references adjusted before freezing. Published
  dataset terms and annotations were used. Individual release records
  and speaker independence were not independently verified.
- The [runner](../../../experiments/audio/README.md) used automatic language
  detection, greedy decoding and the same frozen order with mono 16 kHz
  audio. Scoring kept literal numerals and Cantonese wording. Mixed Chinese
  includes non-Latin insertions. The two mixed measures cannot detect all
  cross-language reorderings. Substitutions were reviewed by ear.
- Only 28 English words appeared in mixed speech. A single additional edit
  changes that WER by 3.6 percentage points. This screening sample cannot
  establish reliability for private voice notes, long recordings, streaming
  or simultaneous service use. The [next decision](../../../plans/backlog/README.md)
  is whether to test reviewed drafts on representative, consented notes.
