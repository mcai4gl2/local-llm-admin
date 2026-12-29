# Plans

| Location | Use |
|---|---|
| [active](active/README.md) | Work being implemented now |
| [backlog](backlog/README.md) | Proposed or deferred work with an explicit next decision |
| [archive](archive/README.md) | Completed implementations and closed investigation records |

The [admin website consistency implementation](archive/platform/20261030_admin-web-consistency-and-usability.md)
records all 28 cross-backend UI findings, delivered changes and local validation.

The [PaddleOCR-VL and generic resident-services implementation](archive/platform/20261030_paddleocr-resident-services.md)
records completed local code and tests. [Live rollout and qualification](archive/platform/20261030_paddleocr-rollout-qualification.md)
completed the approved native release and bounded qualification. The [Splash sharing check](archive/platform/20261220_splash-residents.md) covers a reviewed 256K profile. Broader sharing and
long-running memory behavior are [deferred](backlog/platform/20261031_resident-sharing-followup.md).

The [drain-before-switch implementation](archive/platform/20261101_drain-before-switch.md)
records the shared admission barrier, deployment and bounded live qualification.

The [shared request timeline implementation](archive/platform/20261101_shared-request-timeline.md)
passed local gates. Its approved [live rollout](archive/platform/20261101_shared-request-timeline-rollout.md)
qualified the bounded shared-gateway workload; the
[sanitized report](../docs/reports/shared-request-timeline-20261101.md) records the evidence.

New plans use `active/YYYYMMDD_<name>.md`. Keep one active plan for a coherent change;
update its progress instead of creating another file for every checkpoint. Move it into
`archive/<component>/` when the change is complete. Put a concise follow-up in backlog
when a proposal needs a future decision rather than leaving old work apparently active.

An archived investigation can have a failed or inconclusive outcome. Its original task
progress and evidence remain historical; archiving does not turn missing qualification
into a pass. Use the current [design](../docs/DESIGN.md), [operating guides](../ops/README.md)
and [report index](../docs/reports/splash/INDEX.md) before consulting historical plans.
All plans are public-safe; deployment details remain outside git (see `AGENTS.md`).

The [Qwen4 implementation](archive/platform/20261212_qwen4-setup-and-engine-selection.md) is deployed at 256K through the existing gateway. [Optional follow-up](backlog/platform/20261213_qwen4-followup.md) remains deferred.

The [oMLX qualification](archive/platform/20261227_omlx-qualification.md) retained Splash after context, memory, latency and tool-use failures.

The [community checkpoint qualification](archive/platform/20261218_qwen4-community-rollout.md) is closed with the candidate installed but not promoted. Stock was retained at qualification. The [next decision](backlog/platform/20261218_qwen4-community-followup.md) preserves observed quality failures.

The [OCRia Nano trial](archive/platform/20261220_ocria-nano-comparison.md) retained PaddleOCR. See the [measurements](../docs/reports/ocr/20261220-ocria-comparison.md) and [optional follow-up](backlog/platform/20261220_ocria-followup.md).

The [Muse Glimmer trial](archive/platform/20261220_muse-glimmer-evaluation.md) closed without promotion. The [paired results](../docs/reports/muse/20261220-comparison.md) cover coding, tools, extraction and chat.

The [LiquidAI d1 evaluation](archive/platform/20261220_d1-decision-evaluation.md) retained OpenJev. The [comparison](../docs/reports/decision/20261220-d1.md) covers probability quality, cold and warm latency and memory.

The [offline voice-note trial](archive/platform/20261220_lfm3-audio-evaluation.md) selected Qwen3-ASR for a possible reviewed pilot. See the [language scores and limitations](../docs/reports/audio/20261220-comparison.md).
