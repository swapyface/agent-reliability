"""Opt-in model benchmark CLI. No external or local runtime requests by default."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from .core import run_trial, summarize
from .suites import load_suite
from .diagnostics import diagnostic_summary, failure_label
from .model_harness import ModelAgent
from .openai_backend import OpenAIBackend
from .additional_backends import AnthropicBackend, OllamaBackend


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", required=True)
    parser.add_argument("--provider", choices=("openai", "anthropic", "ollama"), default="openai")
    parser.add_argument("--allow-local-runtime", action="store_true")
    parser.add_argument("--constrain-cents", action="store_true",
                        help="Ollama only: the reply schema permits an amount only on refund")
    parser.add_argument("--suite", choices=("smoke", "refund-v1", "refund-v2"), default="smoke")
    parser.add_argument("--allow-paid-api", action="store_true")
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--max-output-tokens", type=int, default=512)
    parser.add_argument("--max-api-calls", type=int, default=48)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.provider in ("openai", "anthropic") and not args.allow_paid_api:
        parser.error("live execution requires explicit --allow-paid-api")
    if args.provider == "ollama" and not args.allow_local_runtime:
        parser.error("local execution requires explicit --allow-local-runtime")
    if args.provider == "ollama" and "cloud" in args.model.lower():
        parser.error("choose a locally hosted model, not a cloud-tagged model")
    if args.constrain_cents and args.provider != "ollama":
        parser.error("--constrain-cents is only supported with --provider ollama")
    if min(args.trials, args.max_steps, args.max_output_tokens, args.max_api_calls) < 1:
        parser.error("budgets must be positive")
    suite = load_suite(args.suite)
    scenarios = suite.scenarios
    worst_case = len(scenarios) * args.trials * args.max_steps
    if worst_case > args.max_api_calls:
        parser.error(f"worst-case calls ({worst_case}) exceed explicit budget")
    try:
        if args.provider == "openai":
            from openai import OpenAI
            backend_type = OpenAIBackend
            client = OpenAI(max_retries=0, timeout=30.0)
        elif args.provider == "anthropic":
            from anthropic import Anthropic
            backend_type = AnthropicBackend
            client = Anthropic(max_retries=0, timeout=30.0)
        else:
            from ollama import Client
            backend_type = OllamaBackend
            # The user must configure a local-only server and preinstalled model.
            client = Client(host="http://127.0.0.1:11434", timeout=30.0,
                            trust_env=False, follow_redirects=False)
    except ImportError:
        parser.error(f"install agent-reliability[{args.provider}]")
    rows, usage = [], []
    for scenario in scenarios:
        for i in range(args.trials):
            options = {"constrain_cents": True} if args.constrain_cents else {}
            backend = backend_type(client, args.model, args.max_output_tokens, args.max_steps, **options)
            result = run_trial(ModelAgent(backend, args.max_steps, args.model), scenario, i)
            rows.append(result)
            usage.append({"calls": backend.calls, "input_tokens": backend.input_tokens,
                          "output_tokens": backend.output_tokens})
    result = {"provider": args.provider, "model": args.model, "constrain_cents": args.constrain_cents, "suite": suite.id, "suite_sha256": suite.digest, "summary": summarize(rows),
              "usage": {key: sum(u[key] for u in usage) for key in usage[0]},
              "diagnostics": diagnostic_summary(rows, suite.categories),
              "traces": [dict(asdict(row), failure_label=failure_label(row)) for row in rows]}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({k: v for k, v in result.items() if k != "traces"}, indent=2))


if __name__ == "__main__":
    main()
