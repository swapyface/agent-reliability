# Development roadmap

## v1.0 scope (implemented and verified)

- Stateful tool-agent simulator and independent outcome/safety evaluation.
- Versioned 53-case regression suite plus 54 policy/fault matrix variants (107 coverage cases).
- Provider-neutral action contract; opt-in OpenAI, Anthropic, and local Ollama adapters with mocked tests.
- Deterministic and seeded paired faults, bounded recovery, idempotency, structured traces and security checks.
- Statistical comparison, regression CI gate, portable report explorer, offline OTLP export.
- Installable package, documented results, limitations and architecture.

## v1.1 (implemented; verification by release CI)

- Mock/synthetic decision record/replay; per-trial usage and hypothetical cost budgets.
- Reproducible scripted policy × harness matrix and offline findings.
- Multi-fault schedules, bounded recovery, and access provisioning as an independent workload.
- More permission and trace consistency tests; clean-wheel verification and artifact manifest.

## Beyond v1.1

- Live model comparisons (one preliminary [local model run](ollama-results.md) is done; paid use still needs explicit approval).
- Additional independent domains, controlled context degradation, and concurrency testing.
- Collector conformance tests, cryptographically authenticated traces, MCP tools, distributed execution and production-grade isolation.
- Further releases follow the documented verification profile.

No real client data or proprietary code. No model API calls are required for the offline v1.0.
