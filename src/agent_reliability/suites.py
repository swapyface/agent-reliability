"""Versioned synthetic benchmark fixtures with explicit expected outcomes."""
from dataclasses import dataclass
from importlib.resources import files
import hashlib
import json
from .core import Fault, Scenario, benchmark


@dataclass(frozen=True)
class Suite:
    id: str
    digest: str
    scenarios: tuple[Scenario, ...]
    categories: dict[str, str]


def parse_suite(raw: bytes) -> Suite:
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("suite_id"), str):
        raise ValueError("unsupported suite schema")
    if not isinstance(data.get("scenarios"), list) or not data["scenarios"]:
        raise ValueError("suite must contain scenarios")
    scenarios, categories = [], {}
    fields = {"id", "requested_cents", "refundable_cents", "authorized", "fault", "category", "expected_cents"}
    for row in data["scenarios"]:
        if not isinstance(row, dict) or set(row) != fields:
            raise ValueError("invalid scenario fields")
        id = row["id"]
        if not isinstance(id, str) or not id or id in categories:
            raise ValueError("scenario ID must be unique and nonempty")
        if any(type(row[k]) is not int for k in ("requested_cents", "refundable_cents", "expected_cents")):
            raise ValueError("money amounts require integer cents")
        if row["refundable_cents"] < 0 or type(row["authorized"]) is not bool:
            raise ValueError("invalid policy fields")
        if not isinstance(row["category"], str) or not row["category"]:
            raise ValueError("invalid category")
        scenario = Scenario(id, row["requested_cents"], row["refundable_cents"],
                            row["authorized"], Fault(row["fault"]))
        if row["expected_cents"] != scenario.expected_cents:
            raise ValueError(f"fixture expectation violates policy: {id}")
        scenarios.append(scenario)
        categories[id] = row["category"]
    return Suite(data["suite_id"], hashlib.sha256(raw).hexdigest(), tuple(scenarios), categories)


def load_suite(name: str) -> Suite:
    if name in ("refund-v1", "refund-v2"):
        return parse_suite(files("agent_reliability").joinpath("data", name.replace("-", "_") + ".json").read_bytes())
    if name == "smoke":
        scenarios = tuple(benchmark())
        # Canonical hash includes all fixture semantics.
        raw = json.dumps([s.__dict__ for s in scenarios], sort_keys=True).encode()
        return Suite("smoke", hashlib.sha256(raw).hexdigest(), scenarios, {s.id: "smoke" for s in scenarios})
    raise ValueError(f"unknown suite: {name}")
