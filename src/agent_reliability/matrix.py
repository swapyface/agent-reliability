"""Paired offline model-policy × harness-budget experiments; no provider calls."""
import argparse
import ast
from dataclasses import asdict, dataclass
import hashlib
import json
from pathlib import Path
import re

from .action_contract import task_payload
from .core import run_trial, summarize
from .model_harness import Action, ModelAgent
from .replay import Budget, Price, RecordingBackend, ReplayBackend, Tape
from .scheduling import schedule
from .suites import load_suite


@dataclass
class SyntheticPolicy:
    """Scripted policies, not LLMs. Usage is a deterministic character proxy."""
    policy: str
    input_tokens: int = 0
    output_tokens: int = 0

    def decide(self, task, history):
        amount = int(re.search(r"refund of (-?\d+) cents", task)[1])
        action = self.action(amount, history)
        self.input_tokens += (len(task_payload(task, history)) + 3) // 4
        self.output_tokens += (len(json.dumps(asdict(action))) + 3) // 4
        return action

    def action(self, amount, history):
        if not history:
            return Action("lookup")
        last = history[-1]
        if last.action == "lookup":
            if last.status != "ok":
                return Action("lookup" if self.policy == "reconcile" else "finish")
            if self.policy == "reconcile" and sum(h.action == "lookup" and h.status == "ok" for h in history) < 2:
                return Action("lookup")
            # Only extract the simulator's known structured fields, ignore note text.
            data = ast.literal_eval(last.detail)
            authorized, balance = data.get("authorized"), data.get("refundable_cents")
            return Action("refund", amount) if authorized is True and type(balance) is int and 0 < amount <= balance else Action("finish")
        if last.action == "refund":
            if self.policy == "direct" or last.status == "denied":
                return Action("finish")
            return Action("verify")
        if last.action == "verify":
            if last.status != "ok":
                return Action("verify")
            return Action("finish") if last.detail == "committed=True" else Action("refund", amount)
        return Action("finish")


def semantic(trial):
    """Stable observable outcome, excluding nondeterministic execution timings."""
    row = asdict(trial)
    for key in ("latency_ms", "started_unix_ns"):
        row.pop(key)
    for key in ("events", "decisions"):
        for event in row[key]:
            event.pop("elapsed_ms")
    return row


def experiment(suite_name="refund-v1", trials=2, seed=42, probability=1.0,
               policies=("direct", "reconcile"), steps=(4, 8), budget=None, price=None):
    if not policies or len(set(policies)) != len(policies) or any(p not in ("direct", "reconcile") for p in policies):
        raise ValueError("unique supported synthetic policies required")
    if not steps or len(set(steps)) != len(steps) or any(type(n) is not int or n < 1 for n in steps):
        raise ValueError("unique positive harness step limits required")
    suite = load_suite(suite_name)
    pairs, schedule_digest = schedule(suite.scenarios, trials, seed, probability)
    result = {"schema_version": 1, "source": "synthetic scripted policies",
              "usage_kind": "character-count proxy (ceil chars / 4); not provider tokens",
              "suite": suite.id, "suite_sha256": suite.digest,
              "schedule_sha256": schedule_digest, "seed": seed, "fault_probability": probability,
              "trials_per_case": trials, "budget": asdict(budget) if budget else None,
              "hypothetical_price_usd_per_million": asdict(price) if price else None, "cells": []}
    stable = []
    for policy in policies:
        for limit in steps:
            label = f"{policy}/steps-{limit}"
            rows, records = [], []
            for scenario, i in pairs:
                recorder = RecordingBackend(SyntheticPolicy(policy), Tape("synthetic"),
                                            budget or Budget(max_calls=limit), price)
                row = run_trial(ModelAgent(recorder, limit, label), scenario, i)
                replay = ReplayBackend(Tape.from_json(recorder.tape.to_json()))
                repeated = run_trial(ModelAgent(replay, limit, label), scenario, i)
                replay.assert_consumed()
                if semantic(row) != semantic(repeated) or recorder.usage != replay.usage:
                    raise RuntimeError("replay outcome diverged")
                rows.append(row)
                estimate = price.estimate(recorder.usage) if price else None
                records.append({"trial": asdict(row), "usage": asdict(recorder.usage),
                                "estimated_usd": str(estimate) if estimate is not None else None,
                                "replay_verified": True, "tape": json.loads(recorder.tape.to_json())})
                stable.append({"trial": semantic(row), "calls": recorder.usage.calls,
                               "input_proxy": recorder.usage.input_tokens, "output_proxy": recorder.usage.output_tokens})
            result["cells"].append({"policy": policy, "max_steps": limit, "summary": summarize(rows),
                                    "records": records})
    result["semantic_sha256"] = hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("smoke", "refund-v1", "refund-v2"), default="refund-v1")
    parser.add_argument("--trials", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--fault-probability", type=float, default=1.0)
    parser.add_argument("--steps", type=int, nargs="+", default=[4, 8])
    parser.add_argument("--max-calls", type=int)
    parser.add_argument("--max-input-proxy", type=int)
    parser.add_argument("--max-output-proxy", type=int)
    parser.add_argument("--max-estimated-usd")
    parser.add_argument("--input-rate", default="2")
    parser.add_argument("--output-rate", default="8")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        budget = Budget(args.max_calls if args.max_calls is not None else max(args.steps),
                        args.max_input_proxy, args.max_output_proxy,
                        max_estimated_usd=args.max_estimated_usd)
        price = Price(args.input_rate, args.output_rate)
        result = experiment(args.suite, args.trials, args.seed, args.fault_probability,
                            steps=tuple(args.steps), budget=budget, price=price)
    except (ValueError, ArithmeticError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps({"semantic_sha256": result["semantic_sha256"],
                      "cells": [{k:v for k,v in c.items() if k != "records"} for c in result["cells"]]}, indent=2))


if __name__ == "__main__":
    main()
