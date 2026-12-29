# Qwen4 native serving comparison, 27 December 2026

**Keep Splash.** oMLX missed the latency target at every measured prompt size.
The edit fixture also exposed a correctness problem on both engines. Neither engine
reliably renamed the variable while collecting the digits from the document.
Transport success alone substantially overstates success on this workload.

## Matched requests

We compared the same community Qwen4 35B-A3B 4-bit source checkpoint with the
compatibility tokenizer. We verified the local model view against the existing
artifact lock, including all seven weight shards. Splash used its existing prepared
shared BF16 profile. oMLX used the original shards, automatic VLM discovery with
text inputs, no draft or PLE offload, a 34 GiB custom memory guard, 4 GiB SSD cache
and one active request. No helper machine. Both residents were stopped for both arms.
No changes to production routing. These are native engine measurements and do not
establish shared gateway compatibility.

The [runner](../../../experiments/omlx/README.md) froze 23 prompts before measurement.
Both engines reported the expected prompt lengths on all 42 streamed timing calls.
This checks lengths against the reference rendering, not full native token identity.
Each arm began with a 217-token control, excluded from timed pairs. Five distinct
documents per size each received an immediate second request with a late edit.
Temperature zero, thinking disabled, 128 output tokens. Grade the single assignment
ignoring surrounding and assignment whitespace. Retain incorrect responses in operational latency, never
as successful speedups.

| Prompt tokens | Request | Splash median wall / first answer (s) | oMLX median wall / first answer (s) | Correct Splash / oMLX out of 5 |
|---|---|---:|---:|---:|
| 4,058 | First | 1.593 / 1.549 | 1.814 / 1.741 | 1 / 0 |
| 4,058 | Repeat | 1.593 / 1.550 | 1.890 / 1.813 | 2 / 2 |
| 32,731 | First | 13.275 / 13.232 | 16.295 / 16.219 | 1 / 0 |
| 32,731 | Repeat | 0.114 / 0.068 | 4.955 / 4.876 | 1 / 2 |

[Per-request timings and counts](20261227-timing.json) include the control. The only
repeat at 32K both answered correctly took 0.114 s on Splash and 5.108 s on oMLX.
There are too few matching successes to estimate general coding performance. The
candidate won zero of five 32K repeat timings against a required four. It also missed
the 20% median improvement and exceeded the 10% regression allowance elsewhere.

At 4K neither engine reported reused tokens. At 32K Splash reported 32,704 cached
tokens in all five repeats. oMLX set its block size to 8,192 for this model and
restored three blocks each time. Its logs explicitly show 24,576 tokens restored
and 8,155 processed again. The oMLX allocator also throttled prefill above its
30.6 GiB soft threshold. These observations apply to this prompt alignment, memory
guard and cache configuration. The host pressure monitor stayed normal during the
timed requests. No inference about maximum standalone decoding speed follows.

## Protocol and task checks

**Total context.** The same short prompt consumed 30 tokens on each engine. Both
accepted 262,114 requested output tokens. With 262,115 requested, Splash refused
with HTTP 400 before generation. oMLX returned HTTP 200 and generated the expected
short answer. This fails the required rejection policy. It does not establish
whether oMLX would silently shorten a long generation. The route behavior is
consistent with the prompt-only check identified in the [source review](../../../experiments/omlx/README.md).
After disconnecting a stream on its first visible content, both engines answered
the next control request. This does not measure native cleanup latency.

**24 tasks.** We replayed the frozen thinking-off suite, including scripted
tool replies. The median time across all attempts was 1.512 s on Splash and
2.390 s on oMLX. The collector completed all 24 protocol checks on Splash and
23 on oMLX. These numbers count transport, usage, finish and expected tool
exchanges. They are **not** semantic scores. Review found the following defects.

| Probe | Observation |
|---|---|
| Missing record | Splash requested the lookup and used the supplied result. oMLX claimed to have called the tool and received a negative result in its first response without making a call. |
| SQL uniqueness | Both described a uniqueness constraint but proposed inserts with a name column absent from the schema. |
| Bug report | Both converted missing captured error text into a claim that no message was displayed. |
| Async mapping | The Splash implementation skipped cancelled children when checking exceptions. The oMLX implementation accumulated ordinary failures until all siblings completed. Neither establishes prompt cancellation of failing sibling work. No generated program ran on the Mac. |
| JSON-only reply | Both wrapped the arithmetic JSON object in a Markdown fence. The contained arithmetic was correct. |
| Contradictory requirements | Both noticed the contradiction but failed to ask the user to choose. |

This is a small single-run regression check. It does not isolate the effect of sampling,
prompt rendering, tool parsers or engine implementation. The [December 18 results](../qwen4/20261218_community_qualification.md)
retain their original settings and scores.

## Cache and memory evidence

The oMLX startup log confirmed a custom 34 GiB ceiling and one model, with a
reported 30.37 GiB loaded size. Seventeen saved cache blocks exposed 170 QSA
layer records. Each had BF16 key and value tensors, a third BF16 tensor and I32
auxiliary state. This verifies the saved representation on the inspected path only.
The cache reached its configured 4 GiB limit and evicted entries. A cache miss after
restart therefore cannot by itself establish a persistence defect.

## Capacity and repeatability

| Native check | Splash | oMLX |
|---|---|---|
| 131,036 reference input tokens | Correct edit, 58.17 s | HTTP 400, prefill memory guard, 4.24 s |
| 261,980 input tokens | Correct edit, 119.97 s | Skipped after memory refusal |
| 253,950-token tool history | 134.55 s, requested a tool instead of final JSON | Skipped after memory refusal |

The 128K request reached the oMLX guard after the standard tasks and cache checks.
The error identified 30.89 GiB in use plus an estimated 3.04 GiB for KV and
attention, above the 32.30 GiB prefill allowance after the 1.70 GiB reserve.
This is an estimate at admission. We did not raise the ceiling, change precision
or try to infer the largest possible prompt from one refusal. Splash reproduced
the previous long tool-history failure. No live tools were called.

The [check records](20261227-checks.json) retain the original collector output
with private details omitted. Its initial refusal flag matched any mention of
context, including the memory error's suggestion to reduce context. Inspecting
the native response confirmed `prefill_memory_exceeded` on oMLX at 128K and
`context_length_exceeded` on Splash for overflow. The runner now checks the
specific code and records it. A subsequent whitespace check against the recorded
answer digests confirmed the original edit passes used intact identifiers and numbers.

After a restart and the task suite, oMLX reprocessed a 32K prompt with zero reported
cache hits in 59.81 s. It included an explanation with the correct assignment. The
cache-disabled request took 54.15 s and returned the original variable name with
382. Changing the early digit produced 782 in 54.49 s, again with the wrong name.
All three missed the exact-output requirement. They used non-streaming requests
and a different thinking control from the paired timing arm. They cannot establish
persistent reuse or a cache speedup.

## Operations and disposition

The [prior audit](../qwen4/20261212_offline_inputs_and_omlx_audit.json) did not
start a server. This run installed the official wheel in a temporary environment.
We checked the shared admission state and existing jobs before engine changes,
used the admin controls and kept both native listeners exclusive. The shared route
was unavailable while the isolated candidate ran. No permanent configuration changed.

- Window 1 captured the Splash timings. The first candidate startup stopped after
  an 8.66 s monitor gap. The original profile and residents were restored.
- Window 2 bounded the readiness socket timeout, used automatic type discovery and
  collected the oMLX timings. Host pressure was normal. Peak process RSS is not
  comparable across engines because the first arm sampled the Splash controller.
- Window 3 stopped on a stale copy of a helper module before task inference.
  The residents were restored and we checked the updated module hashes and imports.
- Window 4 ran the remaining checks. The monitor observed 755 samples, normal host
  pressure, at least 21.59 GiB available, no swap growth and a maximum interval of
  1.07 s. The application-level memory limit still applied. The first window began
  with elevated pressure before residents were paused. No tests ran under that pressure.

The full local suite was still running when live measurements began. Focused tests
had passed. The final checks used a separate test run for later harness changes.
After measurement, the original profile, fingerprint and both residents were verified.
Shared model discovery and chat, embedding similarity and the public English OCR
reference passed. Admission was accepting with no active requests, no open alerts
and no dropped, failed, queued or unresolved usage writes. The trial listener was
gone. We removed the isolated environment and cache, approximately 6.6 GiB.

**Do not build an adapter for this configuration.** The single-request context,
memory, tool and timing checks failed. We did not attempt multi-request load,
resident coexistence, a reverse-order confirmation or gateway integration.
Consider another trial if a release enforces the requested total window and can
admit this long context under the shared budget. Keep the previous quality
limitations visible independently of any engine decision.
