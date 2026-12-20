# Muse Glimmer 1.5 versus stock Qwen4 · 20 December 2026

**Keep the existing service selection.** Muse corrected the SQL repair but missed
the five-minute deadline on binary search. Both models passed 22 of 24 primary
cases. On the 21 both passed, Muse took 41.725 seconds at the median versus
4.782 seconds for stock. That is 8.73 times as long, above the 1.5× limit.

This comparison used stock Qwen4 as the reference. The profile serving chat before
the experiment was a different community Qwen4 selection. The results do not rank
Muse against that selection.

## Primary results

| Frozen rubric | Stock Qwen4 | Muse 1.5 | Observation |
|---|---:|---:|---|
| Coding | 4/6 | 4/6 | Different failures on binary search and SQL |
| Tools | 6/6 | 6/6 | All scripted exchanges and answers accepted |
| Extraction | 6/6 | 6/6 | Both recovered all three separated facts |
| Chat | 6/6 | 6/6 | Both kept missing error text distinct from a missing message |
| Completed transports | 24/24 | 22/24 | Two primary Muse requests timed out |
| Output tokens on the 21 shared successes | 19,166 | 20,759 | Sum of all reported rounds for these cases |

The [stock case record](baseline.json) and [candidate case record](candidate.json)
preserve elapsed seconds, per-round rendered prompt counts, output tokens and human
rubric decisions. Cases 0–23 are the primary suite. Cases 24–38 are extra repetitions.
The time ratio divides the two medians on the same successful cases. Excluding failed
tasks from this measure avoids treating an early failure as a fast answer.

### What the code review found

- **Binary search.** Stock used a shrinking half-open interval and passed tests for
  empty, singleton, missing and present inputs. Muse reached the deadline without a
  final answer. Treat this as a transport failure. There is no completed solution to grade.
- **Async cancellation.** The final stock implementation tried to cancel integer
  indexes. An isolated failing-child test observed AttributeError in place of the
  original ValueError. Two further attempts mishandled child cancellation or canceled
  the slower sibling on normal completion. The last repeat passed. Muse exceeded the
  deadline in all four attempts.
- **SQL.** Stock recommended a unique constraint but the primary repair inserted
  nonexistent name and timestamp columns. Muse used the supplied email column with
  uniqueness and atomic conflict handling.
- **Other code.** Both interval mergers and both JSONL readers passed isolated tests
  for the requested behavior. Tests included touching intervals, input preservation,
  blank lines and malformed-line numbering. Stock overstated cleanup on early break
  with a retained generator. Its datetime introduction reversed what stays fixed,
  though its table, implementation and resulting local instant were correct. The
  stock retry answer also conflated idempotence with HTTP safety. These issues are
  recorded separately from the narrow core rubrics.

## Conditions and limitations

The [trial bundle](../../../experiments/muse/README.md) uses the unchanged
[24-case suite](../../../experiments/qwen4/task-suite-published-sampling.json)
and its acceptance text. All tool replies came from fixtures. Review included
reading final answers and running selected reviewed Python implementations in
isolated subprocesses. No generated tool request was executed.

Stock used the [256K BF16 profile](../../qwen4-serving.md) and DFlash2 on Splash.
Muse used the [pinned Q4_K model and draft](../../../experiments/muse/lock.json)
in llama.cpp b13530, commit 5ceda6dfc, on the same 64 GB Apple Silicon machine.
The initial source returned HTTP 403. ModelScope and public mirror ranges assembled
to exactly 15,686,273,440 and 1,883,980,192 bytes. Both hashes matched the original
revision. The runtime archive also passed SHA-256 verification. The combined 17.57 GB
text and draft download supersedes the earlier size estimate for this text trial.

Muse reported one 32,768-token slot and the DFlash2 implementation with 15 draft
tokens. The automatic memory fitting pass warned that it could not estimate the extra
model. Loading completed, and accepted speculative tokens were visible in the server
log. The automatic tool parser used the embedded Jinja template, with served template
SHA-256 `fb02e9ce1074e9028d07cb2f7561e61dc98f7dfb1e1e100f6b7480eb0bb5a993`.

Prompts, tools, seed 0 and sampling were fixed. Each engine ran alone at concurrency
one. Requests used high reasoning, an 8,192-token output allowance per round and
a 300-second deadline per task. Splash received the 4,096 thinking budget in the
request. Muse received it as a server flag. The engines can interpret reasoning
controls differently. The timing covers requests, fixture rounds and ownership
checks. Background asset transfers overlapped the stock run. Prompt caching and
restarts can affect timings. These results describe these two serving configurations,
not the relative speed of all quantizations or the publishers’ benchmark settings.

## Repeatability

| Three extra attempts per prompt | Stock passed | Muse passed |
|---|---:|---:|
| Async cancellation | 1/3 | 0/3 |
| SQL repair | 2/3 | 3/3 |
| Datetime conversion | 2/3 | 3/3 |
| Calculator exchange | 3/3 | 3/3 |
| Bug report grounded in supplied facts | 2/3 | 3/3 |
| Total | 10/15 | 12/15 |

Stock’s other misses were a SQL statement with an extra column, an incorrect
elapsed-time calculation and a title claiming no error message appeared when no
message had been captured. Muse’s completed final answers for each repeated case
were byte-identical across all four attempts. With one fixed seed, these repetitions
test consistency on five prompts. They add no independent examples. No case met
the predeclared improvement criterion of at least two stock repeat misses and
three candidate repeat successes.

## Time and memory

| Measured quantity | Stock | Muse |
|---|---:|---:|
| Median task time on shared successes | 4.782 s | 41.725 s |
| Sum of primary task times including deadlines | 227.3 s | 1,916.8 s |
| Schema probe time to first reasoning or answer text | 61 ms | 352–354 ms |
| Peak sampled native RSS | 5.30 GiB | 20.69 GiB |
| Highest observed macOS physical footprint peak | 29.1 GiB | 4.3 GiB |
| Highest pressure level | 1 (normal) | 1 (normal) |
| Maximum measured swap growth | 0 MiB | 0 MiB |

First-token timing is from the second streamed schema probe in each window.
Scored tasks used nonstreaming requests. Memory sampling covered the running
collector, excluding launch. The two process memory measures account for mapped
weights differently. During the Muse run, vmmap showed 16.4 GiB of resident
file mappings alongside a 4.3 GiB physical footprint. Do not treat the footprint
alone as the candidate’s memory requirement or add RSS to it.

The serving tokenizers counted the rendered requests including tool history.
The longest shared success used 1,674 stock and 1,801 Muse input tokens. For
timeouts, null usage in the record preserves the missing final response. Replaying
the template and tokenizer with special tokens counted 227 inputs for binary search
and 200 for async. Counts matched reported usage on all four other coding cases.
The 32K setting is a capacity limit. This workload did not exercise near-limit
retrieval.

## Window history and restoration

1. Stock completed the 24 primary tasks and three repeats before an extra identity
   observation disagreed. The first automatic restore could not establish the
   selected profile. Four fresh checks then matched the same stock generation.
   The remaining 12 repeats ran in a separate segment with an exact identity
   check per task. Every scored stock row matched before and after. The cause of
   the transient mismatch remains unknown.
2. The first Muse window recorded indices 0–1. Binary search timed out. The server
   canceled the task and exited. The next window resumed at index 2 and ended
   after 35 to reserve time for cleanup. The final window covered 36–38.
   All four async attempts timed out. After each of those timeouts the collector
   verified an idle slot and unchanged owner before proceeding. Five server
   cancellations matched the five missed deadlines. No timed-out task was replaced.
3. Each window passed the schema stream and calculator preflight. The original
   profile, fingerprint, model and context matched after stock and after all
   three Muse windows. The temporary listener and key were gone, all three Muse
   owners exited cleanly, and final checks confirmed chat readiness, OCR readiness
   and embedding health. The verified weights remain in the isolated trial area.

## Decision

Close this evaluation without integrating another engine. The binary-search
regression, missing repeatable gain and time ratio each weigh against promotion.
The 64K history gate was not met. No broader role warranted 128K or 256K testing.
A materially faster runtime or a distinct SQL workload would be grounds for a
new comparison. Preserve these measurements as the baseline for that decision.
