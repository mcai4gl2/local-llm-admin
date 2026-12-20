# Offline voice-note comparison

The [plan](../../plans/archive/platform/20261220_lfm3-audio-evaluation.md) defines
provisional screening limits. This runner never controls services. Obtain
[approval](../README.md) before inference and confirm recording consent,
terms, retention and reference review. Use an isolated directory outside git.
Keep the manifest, audio, temporary files, transcripts and logs private.

## Reproduce setup

Use a separate Python 3.12 environment on Apple Silicon. The selected model
snapshots are listed below. Download complete snapshots into separate local
directories and verify file hashes before introducing recordings.

| Argument | Repository | Revision |
|---|---|---|
| lfm | [LiquidAI/LFM3-Audio-2B-MLX-4bit](https://huggingface.co/LiquidAI/LFM3-Audio-2B-MLX-4bit) | `221ddc778422af5354d689b450f1a5e21d2b5616` |
| whisper | [mlx-community/whisper-large-v3-turbo](https://huggingface.co/mlx-community/whisper-large-v3-turbo) | `a4aaeec0636e6fef84abdcbe3544cb2bf7e9f6fb` |
| qwen | [mlx-community/Qwen3-ASR-1.7B-4bit](https://huggingface.co/mlx-community/Qwen3-ASR-1.7B-4bit) | `78a389c776a5483b2d0d4ea5494e11012e0d6159` |

```sh
uv pip install mlx==0.33.0 mlx-vlm==0.8.5 mlx-audio==0.6.12 mlx-whisper==0.4.3 \
  transformers==5.27.1 numpy==2.5.5 scipy==1.18.1 soundfile==0.14.0 \
  opencc-python-reimplemented==0.1.7 regex
```

Run the synthetic tests in the development container without model weights.

```sh
uv run --with opencc-python-reimplemented --with scipy --with soundfile python -m pytest -q experiments/audio/test_trial.py
```

## Prepare and run

Use a JSON array. Start with one separate speech sample, then one synthetic
silent clip, followed by ten reviewed examples per group in a fixed order.
This abbreviated example shows the fields. Paths are relative to the working
directory. Use clips up to 30 seconds long. Store critical name, number and
term annotations separately for manual review.

```json
[
  {"group":"smoke","path":"control.wav"},
  {"group":"silence","path":"zero.wav"},
  {"group":"en","path":"a.wav","ref":"Open the file"},
  {"group":"zh","path":"b.wav","ref":"打开文件"},
  {"group":"yue","path":"c.wav","ref":"開個檔案"},
  {"group":"mixed","path":"d.wav","ref":"開個 file"}
]
```

Freeze normalized audio and reference hashes privately. Confirm the Mac is
idle and record the service state. Use an offline worker with network access
blocked. The script enables Hub offline mode, which alone cannot block
arbitrary connections. Use a fresh process and new output directory per
model. Before scoring, run just the controls and check the smoke transcript.
Use a fresh directory for the full manifest including the same controls.

```sh
umask 077
python -m experiments.audio.trial lfm /path/to/checkpoint manifest.json results-lfm
```

Stop on pressure, unexpected transfer or failed cleanup. Restore and verify
the original services after the window. Check temporary storage if a worker
is forcibly terminated.

## Interpret results

The input path averages channels, uses polyphase resampling and writes
mono 16 kHz signed PCM16 WAV. Model load includes backend imports. The
first decode measures cold inference. Warm timing includes the backend
reading the converted file and excludes conversion and scoring. MLX peak
allocation excludes some process memory. Sample process footprint separately.

Use pooled edit counts. Apply NFKC, case folding and OpenCC t2s, remove
apostrophes and treat other punctuation as boundaries. Keep fillers and
literal numerals. English counts Latin words and digit runs. Chinese counts
characters. Mixed scores separate non-Latin characters including digits
from Latin words, in that order. Check word order across languages by ear.
An absent group is untested. An empty hypothesis incurs deletions.

Inspect private receipts for substitutions, translation, truncation,
invented text, silence output and critical terms. Count each incorrect
occurrence against the annotated total. A positive `screen` only covers
sample count, error rates, decode failures and median real-time factor.
Review controls and references before recommending any pilot. Publish
only reviewed aggregates. Delete private data under the agreed retention terms.
