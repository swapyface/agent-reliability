"""Run reproducible offline benchmarks and optionally save full traces."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from uuid import uuid4
from .core import BaselineAgent, ReliableAgent, run_trial, summarize
from .suites import load_suite
from .diagnostics import diagnostic_summary, failure_label
from .security import security_checks
from .scheduling import schedule


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("smoke", "refund-v1", "refund-v2"), default="smoke")
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--fault-probability", type=float, default=1.0)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    suite = load_suite(args.suite)
    try:
        scheduled, schedule_digest = schedule(suite.scenarios, args.trials, args.seed, args.fault_probability)
    except ValueError as exc:
        parser.error(str(exc))
    report = {}
    for agent in (BaselineAgent(), ReliableAgent()):
        rows = [run_trial(agent, scenario, i) for scenario, i in scheduled]
        report[agent.name] = {"summary": summarize(rows),
                              "diagnostics": diagnostic_summary(rows, suite.categories),
                              "traces": [dict(asdict(r), failure_label=failure_label(r)) for r in rows]}
    print(json.dumps({k: v["summary"] for k, v in report.items()}, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        report["_metadata"] = {"report_schema": 2, "suite": suite.id, "suite_sha256": suite.digest, "categories": suite.categories, "run_id": uuid4().hex,
                               "seed": args.seed, "fault_probability": args.fault_probability,
                               "schedule_sha256": schedule_digest}
        report["_security"] = security_checks()
        args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
