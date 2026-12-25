# Architecture and methodology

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
