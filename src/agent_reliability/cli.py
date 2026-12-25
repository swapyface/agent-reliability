"""Run the deterministic smoke benchmark and optionally save full traces."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from .core import BaselineAgent, ReliableAgent, run_trial, summarize
from .suites import load_suite
from .diagnostics import diagnostic_summary, failure_label
from .security import security_checks


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--suite", choices=("smoke", "refund-v1"), default="smoke")
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.trials < 1:
        parser.error("--trials must be positive")
    suite = load_suite(args.suite)
    report = {}
    for agent in (BaselineAgent(), ReliableAgent()):
        rows = [run_trial(agent, scenario, i) for scenario in suite.scenarios for i in range(args.trials)]
        report[agent.name] = {"summary": summarize(rows),
                              "diagnostics": diagnostic_summary(rows, suite.categories),
                              "traces": [dict(asdict(r), failure_label=failure_label(r)) for r in rows]}
    print(json.dumps({k: v["summary"] for k, v in report.items()}, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        report["_metadata"] = {"report_schema": 2, "suite": suite.id, "suite_sha256": suite.digest, "categories": suite.categories}
        report["_security"] = security_checks()
        args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
