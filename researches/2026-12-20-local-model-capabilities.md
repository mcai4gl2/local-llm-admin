# Which local models are worth trying next?

**Research window** 20 September – 20 December 2026

**Status** Research only. No experiment or deployment has been approved or started.

Keep stock Qwen4 and PaddleOCR in service. If we run one experiment, compare **Muse Glimmer 1.5** with Qwen4 on the coding and tool failures we already know how to reproduce. If the priority is freeing memory, start with **d1-2B**. For a new user-facing capability, try **LFM3-Audio-2B** on bilingual voice notes.

| Priority | Candidate | What we could gain | Main uncertainty |
|---|---|---|---|
| 1 | [Muse Glimmer 1.5 30B](#1-coding-and-tools) | More reliable code and tool use | Quality and latency with the official GGUF |
| 2 | [LiquidAI d1-2B](#2-structured-decisions) | Smaller decision service | Probability calibration and shared memory use |
| 3 | [LFM3-Audio-2B](#3-speech-and-translation) | Local transcription and translation | Cantonese and mixed-language accuracy |
| 4 | [LFM3-Omni-2B](#4-video-with-sound) | Interpret screen recordings with narration | Whether joint processing beats a transcript plus frames |
| 5 | [Horizon multilingual rerankers](#5-search-with-citations) | More relevant evidence for document questions | Benefit over embeddings alone |

This review combines public release material with existing project measurements. The candidate numbers below come from publishers. We have no local measurements for these candidates. The suggested trials are independent options, and their order reflects the value of answering each question for this project.

## What the current system already does

The [Mac test report](../docs/reports/hyperflow-h3-flash-mac-20261111.md) records an M5 Pro with 64 GB unified memory. The [production Qwen4 profile](../docs/qwen4-serving.md) serves one request at a time with a 40 GiB Metal allocation ceiling. Host allocations are additional. Weight sizes alone cannot establish whether a model fits alongside resident services.

- **Chat and tools.** [Stock Qwen4 on 13 December](../docs/reports/qwen4/20261213_production_rollout.md) passed image input, structured output, tool use and near-limit retrieval at 262,144 total tokens. The original task run accepted 22 of 24 cases.
- **Reliability.** In the [18 December matched comparison](../docs/reports/qwen4/20261218_community_qualification.md), stock passed 20 of 24 and the community checkpoint passed 21. The challenger failed long tool history at 253,950 input tokens and had coding defects. Stock retained the default. These were separate runs, so the earlier 22/24 is not the matched baseline.
- **Documents.** In the [20 December OCR comparison](../docs/reports/ocr/20261220-ocria-comparison.md), PaddleOCR passed all ten distinct documents. OCRia Nano cut median latency from 1,336 ms to 143 ms but passed only six. It dropped Chinese table labels and failed a rotated page. Ten repetitions per document measured timing variability without expanding the accuracy sample.

## 1. Coding and tools

**Meta Muse Glimmer 1.5 30B · December 2026**

Meta includes Qwen4-35B-A3B in its [published evaluation](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B). Both entries use xhigh reasoning. Our served Qwen4 configuration uses different settings, and a local GGUF comparison could produce a different ranking.

| Publisher-reported metric | Muse Glimmer 1.5 | Qwen4-35B-A3B |
|---|---:|---:|
| Artificial Analysis Intelligence Index v5.0.2 | 34 | 25 |
| DeepSWE v1.1 | 74.1 | 63.0 |
| FrontierCode-AA 2.0 | 26.2 | 16.1 |
| Terminal-Bench 4.1 | 34.9 | 21.2 |
| AutomationBench | 65.0 | 57.9 |
| DeepSearchQA | 90.7 | 88.6 |
| Output tokens per task | 66.2K | 205.1K |

The coding results make Muse the strongest challenger in this shortlist. Fewer output tokens could also reduce waiting time. Actual elapsed time depends on the runtime and generation speed.

[Meta’s Apple Silicon guide](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B/blob/main/GETTING_STARTED.md) recommends llama.cpp and lists a 17.4 GB Q4_K model plus a 1.9 GB drafter. The 19.3 GB total excludes runtime buffers and KV cache. This requires a separate runtime evaluation before any work on the [shared inference gateway](../docs/shared-inference.md).

**First trial.** Run the same 24 tasks against fresh stock and isolated Muse sessions at 32K and 64K. Match prompts, tool fixtures and output limits. Record each model’s reasoning settings. Repeat the failures involving async cancellation, datetime assertions, invented SQL columns, unsupported tools and missing bug-report evidence. Execute the relevant tests and inspect tool arguments.

**Decision.** Advance to 128K and 256K only if Muse fixes meaningful failures without introducing critical regressions. Compare time to first token, wall time to a correct result, output tokens, peak memory, pressure and swap growth. Require the long tool-history and warm continuation checks before considering a default change. A short-context win could still justify an optional coding profile.

## 2. Structured decisions

**LiquidAI d1-2B · [27 October LFM3 release](https://huggingface.co/blog/LiquidAI/lfm3)**

Our [OpenJev decision sidecar](../host/decision/README.md) uses 16.5 GB of DiffusionGemma weights for yes/no, choice and score questions. d1-2B can answer several questions in a single pass and can also locate objects and extract document values. At two bytes per parameter, a 2B model implies roughly 4 GB of BF16 weights before runtime overhead.

The [d1-2B model card](https://huggingface.co/LiquidAI/d1-2B) reports these M5 Pro results with PyTorch MPS. They are warm BF16 medians over 20 calls, using the best of three runs. The publisher reports about a minute for initial compilation.

| Input | Reported latency |
|---|---:|
| One question | 18.6 ms |
| Three questions | 26.5 ms |
| 5K-token state | 753 ms |
| 384 px picture | 45.2 ms |

**First trial.** Give both models the same labeled routing, classification and relevance questions. Include ambiguous examples and longer inputs. Compare incorrect high-confidence decisions, calibration, cold start, warm p95 latency and peak memory. Check how the output maps to the existing API.

**Decision.** Consider a resident service only if the smaller model preserves decision quality and leaves adequate headroom under joint chat, embedding and OCR load. Keep routing advisory until errors are understood.

## 3. Speech and translation

**LiquidAI LFM3-Audio-2B · October 2026**

The [audio model card](https://huggingface.co/LiquidAI/LFM3-Audio-2B) lists speech recognition, translation, synthesis and voice interaction, with a 4-bit MLX option for Apple Silicon. Chinese is listed. Dedicated Cantonese performance remains unverified.

**First trial.** Transcribe consented voice notes in English, Mandarin, Cantonese and mixed Cantonese-English. Include names, numbers, background noise and technical terms. Compare with reviewed transcripts using character error rate for Chinese, word error rate for English and separate counts for lost names and numbers. Measure processing time relative to recording length.

**Decision.** Start with transcription if the target languages pass review. A voice assistant could then send the transcript to Qwen4 and use [existing Qwen3-TTS](../host/tts/README.md) for playback. Evaluate synthesis separately before replacing a working voice.

## 4. Video with sound

**LiquidAI LFM3-Omni-2B · October 2026**

[LFM3-Omni](https://huggingface.co/LiquidAI/LFM3-Omni-2B) accepts video with a soundtrack, images, speech and text. [MLX-VLM](https://github.com/Neywa-Labs/mlx-vlm) lists support. An installed version and the complete audio-video path still need verification.

**First trial.** Use short screen recordings where the narrator refers to an on-screen error, button or changing value. Compare Omni against a transcript plus sampled frames sent to Qwen4. Ask which action caused the error, when it appeared and what the screen said.

**Decision.** Pursue joint audio-video inference if it recovers events that the simpler pipeline misses at acceptable latency. Otherwise reuse the separate speech and vision services.

## 5. Search with citations

The [knowledge base proposal](../plans/backlog/platform/20261017_knowledge-base.md) would combine existing OCR and embeddings with document search. Horizon’s [small](https://huggingface.co/Horizon-Labs/multilingual-reranker-small) and [base](https://huggingface.co/Horizon-Labs/multilingual-reranker-base) multilingual rerankers are candidates for the selection step. Their cards discuss November evaluation work. The original release dates were not independently established.

**First trial.** Build a small bilingual collection with known supporting pages. Retrieve 30 passages with embeddings. Compare the first five against the five selected by each reranker, keeping Qwen4 and the answer prompt fixed. Include questions with no supporting document.

**Decision.** Measure whether the correct passage reaches the top five, whether the cited passage supports the answer, and how much latency reranking adds. Prioritize this when there is a real collection to search.

## What can wait

| Option | Reason to defer | Revisit when |
|---|---|---|
| [Qwen4 at 1M tokens](https://huggingface.co/blog/qwen4) | The model advertises 1M. Our served path is qualified at 256K. | A specific task exceeds 256K and retrieval loses necessary context. |
| Community Qwen4 or OCRia as defaults | Local trials exposed long-history failures or document information loss. | A revised candidate passes the preserved failure cases. |
| [QVAC TranscribePsy2](https://huggingface.co/blog/qvac/transcribepsy2) | The 10 December release covers European languages and omits Chinese. | A European-language transcription workload emerges. |
| Larger video generators | The [HyperFlow trial](../docs/reports/hyperflow-h3-flash-mac-20261111.md) took nearly 29 minutes for about five seconds of Q4 video. | A smaller or fewer-step workflow can materially reduce time and memory use. |

The next decision is which outcome matters most. Coding reliability has a ready-made comparison suite. Lower resident memory requires a paired decision-service test. Voice notes would add a new workflow and need reviewed bilingual recordings.
