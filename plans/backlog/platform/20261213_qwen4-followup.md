# Qwen4 optional follow-up

Date: 2026-12-13
Status: Deferred; not required for the completed 256K/concurrency-one deployment.
Next decision: Choose a concrete workload or capacity need and predeclare a separate bounded window.

The [rollout](../../../docs/reports/qwen4/20261213_production_rollout.md) leaves Qwen4 serving
through the existing endpoint. Its known 22/24 task-quality outcome and incomplete matching
baseline remain explicit accepted limitations.

Potential follow-up: add regression tasks for SQL/schema fidelity and bug-report invention;
complete a matching baseline if a comparative quality claim is needed. Separately qualify
concurrency two, 1M context, lower KV precision, persistent caching, co-resident GPU services
or video only when a real workload requires them. The [oMLX investigation](../../archive/platform/20261227_omlx-qualification.md) retained Splash.
Revisit oMLX only with evidence of total-context enforcement and long prompts fitting
the shared memory ceiling. Ollama adapter work still needs evidence on context,
memory and caching.

Keep the current serving configuration and paired rollback assets until a replacement
passes its own criteria. Do not delete prepared assets referenced by the active catalog.
