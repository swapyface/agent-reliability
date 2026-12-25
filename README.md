# Agent Reliability

An experimental framework for evaluating stateful tool-using agents under controlled failures.

**Status:** v0.1 foundation; not a production reliability claim. This release uses deterministic scripted agents, not LLMs, to validate the evaluation machinery before introducing model variability.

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
