# Qwen4 qualification evidence

The [implementation record](../../../plans/archive/platform/20261212_qwen4-setup-and-engine-selection.md)
is complete. [Qwen4 is deployed](20261213_production_rollout.md) at 256K through the existing
authenticated gateway, with retained paired rollback and explicitly accepted task-quality
limitations. Earlier failed and partial outcomes below remain unchanged.

- [Final production evidence](20261213_production_rollout.json): installed capacity, functional,
  telemetry/restart, live UI and external access passed; deployment finalized.

- [Initial baseline task capture and review](20261212_baseline.json): 24 cases;
  18 accepted. Two length finishes, two timeouts and two completed-answer rubric
  failures are retained. This is not a speed comparison or candidate qualification.
- [Frozen task inputs](../../../experiments/qwen4/task-suite.json) and
  [collection protocol](../../../experiments/qwen4/README.md).

Raw transcripts and deployment identities stay private. The JSON record is frozen;
later runs and corrected reviews require separate records preserving this outcome.

- [Verified preparation](20261212_preparation.json): all 19 locked sources, five prepared profiles, both runtime archive digests and explicit unqualified status. No live candidate or restoration cycle.

- [First activation failure and restoration](20261212_native_activation_failure.json): OCR intent handling prevented candidate launch; original service recovered and authenticated inference verified. Automatic restoration did not pass.

- [Splash 32K native diagnostic](20261212_splash_native_diagnostic.json): native functional checks and four core task rubrics passed; two additional code-answer defects triggered the broader correctness stop. Original service restored automatically on the corrected retry. No 256K qualification or speed ranking.

- [Ollama verified preparation and disabled preflight](20261212_ollama_preparation.json): all 1,563 blobs and the published manifest verified; original authenticated service and ownership checks passed. No challenger server launched. Separate approval is required for the proposed 32K diagnostic; native memory hard-cap and context enforcement remain unverified.

- [First Ollama activation failure](20261212_ollama_activation_failure.json): startup ownership and automatic restoration failed before successful model load; original service recovered manually and independently verified. Discovery-helper contract corrected with five new regression checks; original failed outcome retained.

- [Ollama 32K native diagnostic](20261212_ollama_native_diagnostic.json): corrected retry reached MLX readiness and passed native functional checks plus the interval core rubric. Added answer claims triggered the broader correctness stop. Automatic restoration passed; 256K, overflow, full tasks, performance and integrated-path gates remain unexecuted.

- [Offline input preparation and stable oMLX audit](20261212_offline_inputs_and_omlx_audit.json): sixteen immutable reference-counted inputs, sixty speed and twelve overhead schedule entries; mandatory native recount remains pending. Isolated pinned-source helper probes expose unresolved context and QSA cache questions; no model loading, capacity execution or runtime selection.

- [Splash full 24-task quality run](20261212_splash_full_quality.json): all cases captured at 32K; 23 completed answers and 21 accepted rubrics. Async output truncation, an unusable SQL repair and invented bug-report detail fail critical gates. Original service restored automatically and independently verified; longer-context probes were prohibited by the failed quality gate.

- [Ollama full-quality first activation failure](20261212_ollama_full_quality_activation_failure.json): listener/identity observation failed before loaded-model readiness; original restored automatically and independently verified. Seven regression checks added bounded reobservation while retaining ownership refusals. Separate retry remains within the same approval deadline.

- [Ollama partial full-quality retry](20261212_ollama_full_quality.json): nine attempted, six completed, two length finishes and one unprovided-tool-fixture stop; five accepted, four failed, fifteen unexecuted. Original restored automatically and independently verified. No context progression or engine ranking.

- [Splash low-reasoning comparison](20261212_splash_low_quality.json): both 24-case suites complete; candidate 22 accepted versus baseline 18. Async failure cleanup and the preferred SQL repair fail critical gates. Original restored and independently verified; 256K and integrated qualification remain unmet.

- [Splash reasoning-off partial comparison](20261212_splash_off_quality.json): four accepted, four failed, one inconclusive collector-formatting stop and fifteen unexecuted; baseline 17/24. Independent critical failures prevent qualification. Original restored and independently verified.

- [Published-sampling baseline timeout](20261212_sampling_baseline_timeout.json): three completed cases, two accepted rubrics, one async failure and one SQL timeout; twenty cases unexecuted. Candidate was never activated; original process identity and authenticated inference verified. The incomplete baseline cannot establish a full regression comparison.

- [Splash published-sampling full task capture](20261212_splash_published_sampling_quality.json): 24 completed, 22 accepted, two critical SQL/schema and bug-report fidelity failures; 28 successful HTTP responses. Matching baseline is incomplete. Original restored and independently verified; no 256K or production qualification.

- [Deployment-readiness audit](20261213_deployment_readiness.json): consolidated gate status, explicit unexecuted speed matrix, unverified final-path observability and unknown overhead. Original service remains ready; quality decision and remaining 256K/integrated qualification are outstanding.

- [User acceptance of documented quality limitations](20261213_quality_acceptance.json): authorizes further qualification/rollout with retained SQL and bug-report failures and partial baseline; remaining capacity, resource, integration and rollback gates still apply.

- [128K diagnostic and failed native 256K overflow](20261213_native_context_overflow.json): original restored; strict budget enforcement pending.

- [Context policy diagnostics](20261213_context_policy_diagnostics.json): canonical tool-schema count fix and unchecked-bytecode startup fix; both failed windows restored.

- [Native overflow pass and near-limit format failure](20261213_native_capacity_format.json): all retrieved values exact, strict JSON fails; original independently restored.

- [Native structured 256K capacity pass](20261213_native_structured_capacity.json): three documents, tool history, actual warm continuation and overflow; original restored.

- [Native speed matrix](20261213_native_speed.json): all 60 observations pass; cold/warm reuse verified, original independently restored. No comparative engine winner.

- [Collection terminal-marker race](20261213_collection_terminal_race.json): bounded trial exposed a completed response recorded as disconnected; original restored, regression fixed, overhead remains incomplete.

- [Corrected collection trial](20261213_collection_corrected.json): all 12 requests and records pass; observed medians are within 5%, with explicit output-length uncertainty and a controlled follow-up.

- [Controlled collection cost](20261213_collection_controlled.json): 120 measured requests in paired batches plus six warmups; identical output work, complete records and both overhead estimates within 5%; original restored.

- [Installed probe failure and paired rollback](20261213_integrated_probe_rollback.json): installed 256K readiness/discovery passed; a probe URL error stopped checks, and the previous application/runtime/environment/intent were restored and independently verified.

- [Community checkpoint qualification](20261218_community_qualification.md): installed and tested; service diagnostics, restart and rollback passed. Coding and long-history workflow failures prevent promotion; stock remains default.
