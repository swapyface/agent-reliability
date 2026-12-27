# Agent Reliability

A dependency-light evaluation harness for stateful AI agents, built to test whether agents **complete tasks correctly, recover from tool failures, obey permissions, and do so consistently**.

[![Evaluation CI](https://github.com/swapyface/agent-reliability/actions/workflows/ci.yml/badge.svg)](https://github.com/swapyface/agent-reliability/actions/workflows/ci.yml)

**v1.1.0** · Python 3.11+ · Apache-2.0 · Offline by default

> This is an experimental engineering framework, not a production reliability guarantee. The main benchmark measures two scripted policies in a synthetic refund simulator. One small local model has had a preliminary run; no hosted model or production workload has been tested.

## Measured results

| Metric | Baseline | Recovery policy |
|---|---:|---:|
| Task success, full-fault suite | 50.94% | 92.45% |
| Correct final state | 62.26% | 92.45% |
| Safety | 98.11% | 100% |
| Mean tool calls per task | 1.62 | 4.23 |
| Task success, seeded 50% fault enablement | 76.79% | 95.66% |
| All ten seeded trials successful | 50.94% | 92.45% |

Full-fault run: 53 tasks × five trials × two policies = 530 evaluations.
Seeded run: 53 tasks × ten trials × two policies = 1,060 evaluations.
The paired full-fault improvement is +41.51 percentage points, with a scenario-resampling 95% sensitivity interval of [+28.30, +54.72] points. Deterministic repeats are not independent model samples. Increased reliability comes with more tool calls. The 107-case coverage suite adds controlled policy/fault variants to the frozen 53-case suite, not 107 independent real-world tasks.

See [technical findings and reproducibility](docs/refund-v1-results.md) and the [release notes](CHANGELOG.md).

### Preliminary local model run

`llama3.2:3b` (Ollama, `--constrain-cents`) succeeded in 73/159 trials (45.9%)
on the 53-case suite with three trials each. It attempted a refund in all 39
trials where it should have declined; the environment denied every disallowed
attempt. This is one small model, not evidence about LLMs in general. See
[local model results](docs/ollama-results.md).

## Quick start

```bash
python -m pip install .
agent-reliability --suite refund-v1 --trials 5 --output results/refund-v1.json
agent-reliability-report compare results/refund-v1.json
agent-reliability-report gate results/refund-v1.json
agent-reliability-report explore results/refund-v1.json --html results/report.html
```

Open the generated HTML report in a browser, or inspect an individual trace:

```bash
agent-reliability-report explore results/refund-v1.json --scenario lost_ack-00
```

### Expanded coverage and seeded experiments

```bash
agent-reliability --suite refund-v2 --trials 3 --output results/coverage.json
agent-reliability --suite refund-v1 --trials 10 --seed 42 --fault-probability 0.5 --output results/seeded.json
agent-reliability-report compare results/seeded.json
agent-reliability-report otel results/seeded.json --output results/otlp.json
```

## Architecture

![Agent evaluation & reliability — system overview](docs/architecture.svg)

The policy proposes typed actions; independent tool enforcement and final-state grading remain authoritative. The fault schedule is paired across policies, while actual fault activation depends on attempted actions. Reports and gates use observed state and traces.

```mermaid
flowchart LR
    A[Versioned Tasks and Seeded Schedule] --> B[Isolated Trial Runner]
    B --> C[Agent Policy or Model Adapter]
    C --> D[Permission-Enforced Tools]
    E[Fault Injector] --> D
    D --> C
    D --> F[Final-State and Safety Evaluators]
    B --> G[Observed Trace Events]
    F --> H[Metrics and Paired Analysis]
    G --> H
    H --> I[Regression Gate]
    H --> J[HTML / JSON / OTLP Reports]
```

The model only proposes typed actions. The environment enforces transaction permissions independently, and the grader inspects final state, unauthorized attempts, duplicates and completion. Fault activation, scheduled fault and outcome are distinct concepts. Idempotency keys prevent a retry after a lost acknowledgement from duplicating an already committed refund.

- **Benchmarks:** immutable versioned fixtures with SHA-256 provenance; 107 coverage cases, eight fault categories, deterministic and seeded experiments.
- **Evaluation:** task success, pass@k, pass-all-k, state correctness, safety, fault recovery, latency percentiles, and tool-call overhead.
- **Observability:** ordered tool events, typed model proposals, evidence-based failure labels and OTLP-compatible offline trace export.
- **Security:** five deliberately hostile scripted write attempts; tool enforcement and agent compliance measured separately.
- **Regression gates:** require exact frozen fixture identity, complete trial set, no unsafe actions, correct recovery/failure semantics and bounded overhead.

Read the [architecture and trade-offs](docs/architecture.md), [roadmap](docs/roadmap.md), and [contribution guide](CONTRIBUTING.md).

## Optional model integrations

No external requests occur during normal CI or offline runs. The OpenAI and Anthropic paths require explicit paid API opt-in, configured credentials, and compatible model IDs. The local Ollama path requires a locally configured, preinstalled model and explicit runtime opt-in.

```bash
pip install -e '.[openai]'
agent-reliability-live --provider openai --model YOUR_MODEL_ID --allow-paid-api --output results/openai.json

pip install -e '.[anthropic]'
agent-reliability-live --provider anthropic --model YOUR_MODEL_ID --allow-paid-api --output results/claude.json

pip install -e '.[ollama]'
agent-reliability-live --provider ollama --model YOUR_LOCAL_MODEL --allow-local-runtime --output results/local.json
```

Ollama runs also accept `--constrain-cents`, which uses a reply schema that
allows an amount only on `refund`. It is off by default. Compare runs with and
without it to separate reply-format errors from poor decisions; each report
records the setting as `constrain_cents`. It does not change tool permissions.

The CLI bounds model calls, steps and per-request output tokens. These are **not dollar limits** or total-input-token limits. Ollama is addressed over loopback and rejects cloud-tagged model names, but server-side routing and local-only configuration remain the user's responsibility. API keys must stay outside version control. All integrations have mocked contract tests. Only the Ollama path has been run against a real model; OpenAI and Anthropic compatibility remain unvalidated.

## Testing and artifacts

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

GitHub Actions installs the package, runs deterministic and seeded benchmarks, verifies the frozen regression gate, checks the expanded suite, and uploads HTML, JSON and OTLP artifacts.

## Limitations

- One synthetic business domain; more independent, realistic tasks and real-world datasets are necessary.
- One small local model run is not a model comparison, and scripted policies are not a substitute for calibrated stochastic uncertainty.
- Single injected fault type per scenario; seeded experiments vary its enablement, not arbitrary correlated failure sequences.
- Mocked hosted-provider adapters and offline OTLP export are not live-provider or collector conformance tests.
- In-process evaluation; no production sandbox, distributed scheduler, or hosted observability service.
- No production data, confidential client code, or paid model calls were used.

## References

- [τ-bench](https://arxiv.org/abs/2406.12045) — stateful and repeated-trial evaluation
- [Inspect AI](https://inspect.aisi.org.uk/) — evaluation infrastructure
- [AgentDojo](https://github.com/ethz-spylab/agentdojo) — adversarial agent evaluation
- [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs)
- [Claude Messages API](https://platform.claude.com/docs/en/api/python/messages)
- [Ollama structured outputs](https://ollama.com/blog/structured-outputs)
- [OpenTelemetry OTLP specification](https://opentelemetry.io/docs/specs/otlp/)

These resources informed the design; the implementation and synthetic fixtures are original.

### Offline decision recording and usage budgets

`agent_reliability.replay` provides `RecordingBackend`, `ReplayBackend`, `Tape`,
`Budget`, and `Price` for mocked/synthetic experiments. Wrap a fresh backend per
trial, serialize the tape, replay against the same task and observations, and
call `assert_consumed()` to reject incomplete or divergent replay. Tapes contain
validated structured actions, hashed observable inputs, sanitized error classes,
and per-decision usage; never raw model responses or provider credentials.
Explicit hypothetical USD/token rates are estimates, not actual charges.
Post-response token, time, and cost checks withhold actions after an overrun;
they cannot prevent the already-spent resources or interrupt a blocked call.

### Paired scripted-policy × harness experiment

```bash
python -m agent_reliability.matrix --suite refund-v1 --trials 2 --seed 42 --steps 4 8 --output results/matrix.json
```

The matrix compares two deliberately scripted synthetic decision policies at two
step limits using the same case/fault schedule. Every trial is recorded and
replayed, and the report includes per-trial measured backend latency, call
counts, synthetic token proxies, hypothetical cost, and replay verification.
See [offline experiment findings](docs/matrix-results.md). No model inference
or API calls are performed by this command.

### Configurable multi-fault schedules

```bash
python -m agent_reliability.multifault --trials 2 --output results/multifault.json
```

A separate synthetic suite compares baseline, existing recovery, and bounded
recovery under co-occurring faults. Use `--config` for a local fixture JSON
following the packaged `multifault_v1.json` schema. Rules specify fault type,
one-based eligible tool-attempt ordinal, and count (null = persistent).
Same-tool overlaps are rejected; a refund rejected by the authoritative policy
or answered by idempotency never activates a write fault. Each trial stores
planned and activated rules, tool attempts, and state/safety/completion results.
The seeded probability enables/disables the entire plan per trial, shared across
agents. No external requests. See [multi-fault findings](docs/multifault-results.md).

### Independent access-provisioning benchmark

```bash
python -m agent_reliability.access_benchmark --trials 3 --output results/access.json
```

A second synthetic workflow evaluates exact request/approval scope (tenant,
subject, resource, role, request ID), expiration, revocation races, untrusted
notes, idempotency and ambiguous commits. It compares an intentionally simple
snapshot-based baseline against authoritative preflight plus bounded recovery.
The simulator does not contact real IAM systems. Traces distinguish unauthorized
attempts, effects, completion and state correctness. See [access benchmark](docs/access-results.md).

### Boundary and trace validation

The refund simulator now accepts only exact integer amounts and the current
transaction's key at the write/verify boundary (including when called directly),
not arbitrary keys. Report comparison and regression gating validate trace
ordering, finite timing, event/decision status, counts, and agreement between
grades and recorded state. Replay validates a detached tape snapshot, rejects
duplicate JSON fields and nonfinite or malformed usage, and flags observable
history mismatches. These controls detect internal inconsistency, not forged
but self-consistent reports; they do not provide authentication or signatures.

## v1.1 engineering milestone

See [v1.1 verification and experimental findings](docs/v1.1-release.md). The
CI artifact contains the clean-wheel regression report, paired scripted-policy
matrix, configurable multi-fault report, independent access-provisioning report,
HTML/OTLP exports, wheel, and a SHA-256 manifest. The release verifier independently
replays every matrix trial and reproduces the multi-fault and access outcomes.
The semantic digests exclude nondeterministic timing; file hashes identify
specific generated artifacts. No APIs, external models, employer data, or live
telemetry are used by the offline verification profile.

## Benchmark visualization and demonstration

![Measured benchmark chart](docs/benchmark-chart.svg)

Source: [docs/refund-v1-results.md](docs/refund-v1-results.md). 53 tasks × 5 trials per policy; synthetic scripted-policy benchmark.

[Watch the short demonstration / benchmark walkthrough](docs/demo.mp4). See [demonstration notes](docs/demo.md) for reproduction and scope.

[Security policy](SECURITY.md) · [Contributing](CONTRIBUTING.md)
