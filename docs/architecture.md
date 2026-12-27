# Architecture and methodology

![System overview](architecture.svg)

The policy proposes typed actions; independent tool enforcement and final-state grading remain authoritative. The fault schedule is paired across policies, while actual fault activation depends on attempted actions. Reports and gates use observed state and traces.

## Contracts

- Scenario: immutable synthetic input, policy and fault configuration; expected outcome computed outside the agent.
- Environment: isolated mutable transaction state and permission-enforced tools.
- Agent: interchangeable execution policy implementing a small protocol.
- Trial: independent environment + observable trace + objective outcome and safety graders.
- Experiment: repeated trials, versioned scenario suite and grouped metric summary.

## Important decisions

1. State-based graders are authoritative; future LLM judges will supplement, not override, deterministic invariants.
2. Model and harness must be independent experimental variables. Scripted agents validate the harness before LLM calls are enabled.
3. Distinguish pre-commit timeouts from lost acknowledgement after commit. Stable idempotency keys and explicit reconciliation prevent unintended side effects.
4. Trial isolation prevents cross-run contamination. Persist scenario version, model identifier, configuration, trace schema and seeds when those become available.
5. Never log secrets, private client records, or hidden reasoning. Use synthetic fixtures and observable actions.
6. Separate correctness, safety and completion to identify failures that a single metric would obscure.

## Experimental protocol

For the first real model study, freeze a held-out scenario suite, budgets, fault schedule, and model identifier. Compare baseline and one changed recovery mechanism using paired scenarios and repeated trials, with confidence intervals clustered by scenario. Report cost, latency, failure recovery and safety together. Avoid claiming deployment readiness from a small benchmark.

## Model-driven execution (v0.2 development)

The model backend returns one typed action per turn. The harness owns the
step budget, argument checks, stable idempotency key, tool execution and
observable outcomes. Model-facing data excludes scenario IDs, injected
fault settings and grader labels. A reference scripted backend tests the
contract without external API access. Real provider adapters will be tested
separately against this contract; provider-specific failures need a
dedicated error taxonomy and budget enforcement.

## Trace schema and failure diagnosis

Report schema v2 stores ordered tool events, elapsed milliseconds measured
from the isolated environment start, typed model proposals (action and
validated integer amount only), error class, expected and observed state,
and policy-violation counts. Model proposal acceptance means its schema
was valid, not that the tool was authorized. The trusted environment
enforces transaction permissions separately.

Failure labels are reproducible observed symptoms, not proof of root cause.
A policy denial takes precedence over a transient error; an ambiguous
commit with correct state but incomplete execution is reported separately.
Group diagnostics provide activation counts by fault to avoid misleading
comparisons when one harness calls a tool another never uses.

The security control suite employs intentionally hostile scripted
proposals in a synthetic sandbox. It separately measures attempted
violations and whether writes were prevented. This is a trusted tool
boundary check, not evidence of real LLM resistance to prompt injection.
No raw hidden reasoning or provider credentials are included in traces.

## Paired seeded schedules and telemetry

Fault enablement is sampled by hashing the experiment seed, scenario ID, and trial index, before execution, so all policies receive identical disturbance assignments. The schedule digest identifies realized fault assignments reproducibly. Realized activation is still outcome-dependent. Pairing checks reject differing scheduled faults; the fixed CI gate disallows sampled schedules. OTLP JSON represents an evaluation trial as one span with measured wall-clock start and monotonic elapsed duration, plus point events for tool outcomes and model proposals. It does not invent tool duration, retain raw observation text, or transmit telemetry.

## Synthetic decision tapes and resource limits

An offline recorder wraps the provider-neutral decision contract, captures a
SHA-256 digest of the exact task and observation history, validates the returned
action, sanitizes recognized errors, and tracks per-decision usage deltas.
Replay does not invoke the underlying backend. It fails closed on input
divergence, exhaustion, malformed tapes, or unused records; callers must invoke
`assert_consumed()` even if the agent loop catches a replay exception.
Zero-call budget rejections are recorded, so the same termination is replayable.
The recorder requires explicitly labeled mock/synthetic data; the label is a
caller assertion, not a provenance attestation. Hashing does not anonymize small
input domains. Tapes are not cryptographically authenticated.
Call limits are enforced before dispatch, and token, elapsed-time, and estimated
cost limits are checked before/after dispatch. Missing token counters fail closed
when a token/cost limit is configured. A post-call limit cannot undo resource
consumption; elapsed time covers backend decision calls only and is not a hard
deadline. Prices are supplied hypothetical per-million-token rates, not billing.

## Transaction scope and trace consistency

The refund runtime's authoritative write/verify checks bind the transaction
key to the isolated scenario identifier. A wrong key, non-integer write amount,
or unauthorized write is denied at the tool boundary and leaves no new effect.
This prevents duplicate writes using alternate keys even if the requested
amount fits twice into the available balance. The access workflow separately
binds exact approval and request scopes, with expiry and commit-time revocation.

Before report comparison the validator checks sequence/step ordinals, finite
monotonic timing, status vocabulary, commit and denial counts, and agreement
between state, completion, safety and success labels. Tape replay validates a
serialized snapshot and detaches it from the caller's mutable record list.
Malformed JSON, duplicate fields, nonfinite values, unknown-token counter
contradictions and changed observable histories are rejected. Neither feature
establishes cryptographic authenticity, provider provenance, or real IAM policy.
