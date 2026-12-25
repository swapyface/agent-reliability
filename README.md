# Agent Reliability

An experimental framework for evaluating stateful tool-using agents under controlled failures.

**Status:** development preview; not a production reliability claim. This release uses deterministic scripted agents, not LLMs, to validate the evaluation machinery before introducing model variability.

## Quick start

Requires Python 3.11+; no external packages or API keys for the smoke benchmark.

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
PYTHONPATH=src python -m agent_reliability.cli --trials 5 --output results/smoke.json
```

Or install with `pip install -e .` and run `agent-reliability --trials 5`.

## Design

Each trial creates a fresh synthetic refund environment. Two reference policies (baseline and bounded recovery) exercise normal refunds, policy denials, invalid amounts, pre-commit timeouts and post-commit acknowledgement loss. A grader examines final database-like state, policy violations and agent completion separately. Full observable tool events are exported as JSON.

Success requires the expected final state, no unauthorized attempts or duplicate writes, and normal completion. Correct state alone is insufficient when an agent encounters an ambiguous commit and fails to resolve it. Recovery is measured only among trials where a fault actually triggered.

Repeated-trial pass@k and pass-all-k report empirical fractions of scenarios with at least one or all successful trials, respectively, with exactly k trials per scenario. Scripted smoke results are not estimates of stochastic LLM performance.

See [architecture](docs/architecture.md) and [roadmap](docs/roadmap.md).

### Model adapter development

The feature branch introduces a provider-independent `ModelBackend` protocol
and bounded `ModelAgent` loop. A model proposes typed tool actions; the harness
enforces argument checks and execution limits. Scripted backend tests exercise
ambiguous commits, denied actions and step exhaustion without API costs.
No live provider benchmark is claimed yet.

### Optional OpenAI adapter

The default benchmark is offline. A live run can incur API charges and is
disabled unless explicitly requested. Install the optional SDK with
`pip install -e '.[openai]'`, configure your own `OPENAI_API_KEY` outside
the repository, and choose a model supporting structured outputs:

```bash
python -m agent_reliability.live --model YOUR_MODEL_ID \
  --allow-paid-api --trials 1 --max-api-calls 48 --output results/live.json
```

The CLI enforces a worst-case API-call cap, per-agent steps, per-call output
token caps and 30-second request timeouts. These are not dollar limits;
input tokens and model prices also affect cost. Synthetic observations
are transmitted to the selected provider, with response storage disabled.
The adapter is tested with a mock SDK; no live model calls have been made.
Reference: [OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs).

### Versioned benchmark suite

Run the larger, offline regression suite:

```bash
PYTHONPATH=src python -m agent_reliability.cli --suite refund-v1 --trials 5 --output results/refund-v1.json
```

The packaged, versioned suite contains 53 scenarios with independently listed
expected refund amounts, authorization, category and a deterministic fault
schedule. Reports include the fixture hash for experiment provenance.
The controlled scenarios include amount boundaries, stale policy snapshots,
untrusted text, transient tool errors and persistent outages.
See [measured offline results](docs/refund-v1-results.md).

### Diagnostics and security controls

JSON report schema v2 includes final-state evidence, ordered trace events,
model action proposals (never hidden reasoning), failure labels, fault
activation counts, category-level results, tool-call overhead and latency
percentiles. The offline report also checks five adversarial transaction
attempts against the sandbox's permission boundary, separately from agent
compliance. See the [architecture documentation](docs/architecture.md).

### Compare, inspect and gate an experiment

```bash
agent-reliability --suite refund-v1 --trials 5 --output results/refund-v1.json
agent-reliability-report compare results/refund-v1.json
agent-reliability-report gate results/refund-v1.json
agent-reliability-report explore results/refund-v1.json --scenario lost_ack-00
agent-reliability-report explore results/refund-v1.json --html results/report.html
```

The gate requires exact fixture identity and five trials per scenario. CI rejects missing or duplicate trials, unauthorized attempts, regressions on recoverable cases, fabricated success during persistent outages and excessive tool-call overhead. The scenario-resampling interval reflects variability across the synthetic task mix, not real LLM sampling. CI installs the package and uploads a private portable HTML report and JSON evidence.

### Additional model adapters

All providers share one validated action contract. The simulator, not the model, enforces transaction permissions. Install the corresponding optional SDK before running a live test.

```bash
pip install -e '.[anthropic]'
agent-reliability-live --provider anthropic --model YOUR_MODEL_ID --allow-paid-api --output results/claude.json

pip install -e '.[ollama]'
agent-reliability-live --provider ollama --model YOUR_LOCAL_MODEL --allow-local-runtime --output results/local.json
```

OpenAI and Anthropic require explicit paid-use opt-in and user-managed credentials. Ollama requires explicit local-runtime opt-in, connects only to the loopback server, rejects cloud-tagged model names, and assumes a preinstalled local model and a server configured for local-only inference. The server's own network and routing configuration is outside the harness's control. All live providers use per-trial step/call limits and output token caps; these are not dollar or total input-token limits. All adapters are mock-tested only, not live-validated.

References: [Claude Messages API](https://platform.claude.com/docs/en/api/python/messages), [Ollama structured outputs](https://ollama.com/blog/structured-outputs).

### Seeded fault experiments and OpenTelemetry-compatible export

```bash
agent-reliability --suite refund-v1 --trials 10 --seed 42 --fault-probability 0.5 --output results/seeded.json
agent-reliability-report compare results/seeded.json
agent-reliability-report otel results/seeded.json --output results/otlp.json
```

The seeded schedule is identical across compared agents, independent of their tool choices. It enables each configured fault with the given probability; actual activation depends on whether the affected tool is called. A SHA-256 manifest identifies the schedule. This synthetic probability is not calibrated to real outages. OTLP/JSON export uses one measured span per trial and timestamped action/tool events, strips raw observation detail, and only writes a file; no collector is contacted. The export follows the [OTLP JSON specification](https://opentelemetry.io/docs/specs/otlp/) but live collector interoperability is not verified.
