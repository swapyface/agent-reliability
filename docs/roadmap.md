# Development roadmap

## Private v1.0 scope (implemented; release candidate under verification)

- Stateful tool-agent simulator and independent outcome/safety evaluation.
- Versioned 53-case regression suite plus 54 policy/fault matrix variants (107 coverage cases).
- Provider-neutral action contract; opt-in OpenAI, Anthropic, and local Ollama adapters with mocked tests.
- Deterministic and seeded paired faults, bounded recovery, idempotency, structured traces and security checks.
- Statistical comparison, regression CI gate, portable report explorer, offline OTLP export.
- Installable package, documented results, limitations and architecture.

## Beyond v1.0

- Live model comparisons after explicit paid-use approval or a verified local runtime.
- Additional independent domains, multi-fault schedules and controlled context degradation.
- Collector conformance tests, trace replay, MCP tools, distributed execution and production-grade isolation.
- Public release only after explicit approval.

No real client data or proprietary code. No model API calls are required for the offline v1.0.
