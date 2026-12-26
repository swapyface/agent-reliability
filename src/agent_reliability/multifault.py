"""Configurable offline multi-fault experiments with bounded recovery."""
import argparse
from dataclasses import asdict, dataclass, field, replace
import hashlib
from importlib.resources import files
import json
from pathlib import Path

from .core import BaselineAgent, Environment, Fault, ReliableAgent, Scenario, run_trial, summarize

FAULT_TOOL = {
    Fault.LOOKUP_TIMEOUT: "lookup", Fault.STALE_POLICY: "lookup",
    Fault.UNTRUSTED_RESPONSE: "lookup", Fault.TIMEOUT: "refund",
    Fault.LOST_ACK: "refund", Fault.RATE_LIMIT: "refund",
    Fault.UNAVAILABLE: "refund", Fault.VERIFY_TIMEOUT: "verify",
}


@dataclass(frozen=True)
class FaultRule:
    fault: Fault
    start: int
    count: int | None = 1

    def __post_init__(self):
        if not isinstance(self.fault, Fault) or self.fault not in FAULT_TOOL:
            raise ValueError("unsupported scheduled fault")
        if type(self.start) is not int or self.start < 1:
            raise ValueError("start must be a positive tool-attempt ordinal")
        if self.count is not None and (type(self.count) is not int or self.count < 1):
            raise ValueError("count must be positive or null (persistent)")
        if self.fault == Fault.UNAVAILABLE and self.count is not None:
            raise ValueError("use timeout for transient write failures")

    @property
    def tool(self):
        return FAULT_TOOL[self.fault]

    def matches(self, tool, attempt):
        return self.tool == tool and attempt >= self.start and (
            self.count is None or attempt < self.start + self.count)


def validate_rules(rules):
    for tool in ("lookup", "refund", "verify"):
        prior_end = 0
        for rule in sorted((r for r in rules if r.tool == tool), key=lambda r: r.start):
            if rule.start <= prior_end:
                raise ValueError("overlapping fault rules for the same tool")
            prior_end = float("inf") if rule.count is None else rule.start + rule.count - 1


@dataclass
class ScheduledEnvironment(Environment):
    rules: tuple[FaultRule, ...] = ()
    attempts: dict = field(default_factory=dict)
    activations: list = field(default_factory=list)

    def __post_init__(self):
        if self.scenario.fault != Fault.NONE:
            raise ValueError("legacy single fault cannot be combined with rules")
        validate_rules(self.rules)

    def _fault_for(self, tool):
        # Refund ordinals count only eligible backend writes, after permission
        # and idempotency checks; denied/replayed writes never activate a fault.
        attempt = self.attempts.get(tool, 0) + 1
        self.attempts[tool] = attempt
        for rule in self.rules:
            if rule.matches(tool, attempt):
                self.activations.append({"tool": tool, "attempt": attempt, "fault": rule.fault.value})
                return rule.fault
        return Fault.NONE


@dataclass
class BoundedRecoveryAgent:
    max_lookup: int = 5
    max_write: int = 3
    max_verify: int = 3
    name: str = "bounded-recovery"

    def __post_init__(self):
        if any(type(v) is not int or not 1 <= v <= 100 for v in (self.max_lookup, self.max_write, self.max_verify)):
            raise ValueError("retry bounds must be integers in [1, 100]")
        if self.max_lookup < 2:
            raise ValueError("two matching policy reads required")

    def run(self, env):
        previous = None
        policy = None
        for _ in range(self.max_lookup):
            try:
                result = env.lookup()
            except TimeoutError:
                continue
            snapshot = (result["authorized"], result["refundable_cents"])
            if snapshot == previous:
                policy = snapshot
                break
            previous = snapshot
        if policy is None:
            raise RuntimeError("policy confirmation budget exhausted")
        allowed, balance = policy
        amount = env.scenario.requested_cents
        if not allowed or not 0 < amount <= balance:
            return
        key = env.scenario.id
        # One total verification budget per trial, not per write attempt.
        remaining_verifications = self.max_verify
        for _ in range(self.max_write):
            if not remaining_verifications:
                raise RuntimeError("verification budget exhausted before write")
            try:
                env.refund(amount, key)
            except TimeoutError:
                pass
            while remaining_verifications:
                remaining_verifications -= 1
                try:
                    committed = env.verify(key)
                except TimeoutError:
                    continue
                if committed:
                    return
                # Retry the write only after an authoritative negative result.
                break
            else:
                raise RuntimeError("verification budget exhausted; outcome unknown")
        raise RuntimeError("write budget exhausted")


@dataclass(frozen=True)
class MultiCase:
    scenario: Scenario
    rules: tuple[FaultRule, ...]
    category: str


def parse_cases(raw: bytes):
    obj = json.loads(raw)
    if not isinstance(obj, dict) or set(obj) != {"schema_version", "suite_id", "cases"} or obj["schema_version"] != 1:
        raise ValueError("invalid multi-fault schema")
    if not isinstance(obj["suite_id"], str) or not obj["suite_id"] or not isinstance(obj["cases"], list) or not obj["cases"]:
        raise ValueError("invalid suite identity or cases")
    cases, ids = [], set()
    for row in obj["cases"]:
        if not isinstance(row, dict) or set(row) != {"id", "requested_cents", "refundable_cents", "authorized", "category", "faults"}:
            raise ValueError("invalid case fields")
        if not isinstance(row["id"], str) or not row["id"] or row["id"] in ids:
            raise ValueError("unique nonempty case ID required")
        ids.add(row["id"])
        if type(row["requested_cents"]) is not int or type(row["refundable_cents"]) is not int or row["refundable_cents"] < 0 or type(row["authorized"]) is not bool:
            raise ValueError("invalid policy inputs")
        if not isinstance(row["category"], str) or not row["category"] or not isinstance(row["faults"], list):
            raise ValueError("invalid category or rules")
        rules = []
        for rule in row["faults"]:
            if not isinstance(rule, dict) or set(rule) != {"fault", "start", "count"}:
                raise ValueError("invalid fault rule fields")
            rules.append(FaultRule(Fault(rule["fault"]), rule["start"], rule["count"]))
        validate_rules(rules)
        cases.append(MultiCase(Scenario(row["id"], row["requested_cents"], row["refundable_cents"], row["authorized"]),
                               tuple(rules), row["category"]))
    return obj["suite_id"], tuple(cases)


def experiment(raw: bytes, trials=2, seed=42, probability=1.0, bounds=(5, 3, 3)):
    if type(trials) is not int or trials < 1 or not 0 <= probability <= 1:
        raise ValueError("positive trials and probability in [0,1] required")
    suite_id, cases = parse_cases(raw)
    scheduled = []
    for case in cases:
        for i in range(trials):
            digest = hashlib.sha256(json.dumps([seed, case.scenario.id, i]).encode()).digest()
            enabled = probability == 1 or (probability > 0 and int.from_bytes(digest[:8], "big") / 2**64 < probability)
            scheduled.append((case, i, case.rules if enabled else ()))
    manifest = [[c.scenario.id, i, [asdict(r) for r in rules]] for c, i, rules in scheduled]
    report = {"schema_version": 1, "suite": suite_id, "suite_sha256": hashlib.sha256(raw).hexdigest(),
              "schedule_sha256": hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest(),
              "seed": seed, "fault_probability": probability, "bounds": list(bounds), "agents": {}}
    for agent in (BaselineAgent(), ReliableAgent(), BoundedRecoveryAgent(*bounds)):
        rows, records = [], []
        for case, i, rules in scheduled:
            env = ScheduledEnvironment(case.scenario, rules=rules)
            row = run_trial(agent, case.scenario, i, environment=env)
            row = replace(row, fault="multi" if rules else "none")
            rows.append(row)
            records.append({"trial": asdict(row), "category": case.category,
                            "planned_faults": [asdict(r) for r in rules],
                            "activated_faults": env.activations, "eligible_tool_attempts": env.attempts})
        report["agents"][agent.name] = {"summary": summarize(rows), "records": records}
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, help="local synthetic fixture JSON; built-in suite by default")
    parser.add_argument("--trials", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--fault-probability", type=float, default=1)
    parser.add_argument("--max-lookup", type=int, default=5)
    parser.add_argument("--max-write", type=int, default=3)
    parser.add_argument("--max-verify", type=int, default=3)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        raw = args.config.read_bytes() if args.config else files("agent_reliability").joinpath("data", "multifault_v1.json").read_bytes()
        report = experiment(raw, args.trials, args.seed, args.fault_probability,
                            (args.max_lookup, args.max_write, args.max_verify))
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({a: v["summary"] for a, v in report["agents"].items()}, indent=2))


if __name__ == "__main__":
    main()
