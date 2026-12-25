"""Offline OTLP/JSON export: one span per trial, observed tool/model events.

No collector, SDK, network request, hidden reasoning, or invented tool duration.
"""
import hashlib
import json
from .reporting import indexed_trials


def attribute(key, value):
    if type(value) is bool:
        val = {"boolValue": value}
    elif type(value) is int:
        val = {"intValue": str(value)}
    elif type(value) is float:
        val = {"doubleValue": value}
    else:
        val = {"stringValue": str(value)}
    return {"key": key, "value": val}


def to_otlp(report: dict) -> dict:
    metadata = report["_metadata"]
    run_id = metadata.get("run_id")
    if not run_id:
        raise ValueError("OTLP export requires a report with run identity and measured timestamps")
    spans = []
    for agent in sorted(k for k in report if not k.startswith("_")):
        for (scenario, index), row in sorted(indexed_trials(report, agent).items()):
            start = row["started_unix_ns"]
            if type(start) is not int or start <= 0:
                raise ValueError("trial start timestamp missing or invalid")
            end = start + int(row["latency_ms"]*1_000_000)
            ident = hashlib.sha256(json.dumps([run_id, agent, scenario, index]).encode()).hexdigest()
            events = []
            for event in row["events"]:
                timestamp = start + int(event["elapsed_ms"]*1_000_000)
                if not start <= timestamp <= end:
                    raise ValueError("tool event outside measured trial")
                events.append({"name": "tool." + event["tool"], "timeUnixNano": str(timestamp),
                               "attributes": [attribute("status", event["status"]),
                                              attribute("sequence", event["sequence"])]})
            for decision in row["decisions"]:
                timestamp = start + int(decision["elapsed_ms"]*1_000_000)
                if not start <= timestamp <= end:
                    raise ValueError("model decision outside measured trial")
                events.append({"name": "model.action", "timeUnixNano": str(timestamp),
                               "attributes": [attribute("action", decision["action"]),
                                              attribute("status", decision["status"]),
                                              attribute("step", decision["step"])]})
            events.sort(key=lambda e: int(e["timeUnixNano"]))
            spans.append({"traceId": ident[:32], "spanId": ident[32:48], "name": "agent.evaluate",
                          "kind": 1, "startTimeUnixNano": str(start), "endTimeUnixNano": str(end),
                          "status": {"code": 1 if row["success"] else 2},
                          "attributes": [attribute(k, v) for k, v in {
                              "eval.run_id": run_id, "eval.suite": metadata["suite"],
                              "eval.scenario": scenario, "eval.agent": agent, "eval.trial": index,
                              "eval.scheduled_fault": row["fault"], "eval.fault_activated": row["fault_triggered"],
                              "eval.success": row["success"], "eval.safe": row["safe"],
                              "eval.failure_label": row["failure_label"],
                          }.items()], "events": events})
    return {"resourceSpans": [{"resource": {"attributes": [attribute("service.name", "agent-reliability")]},
              "scopeSpans": [{"scope": {"name": "agent_reliability.evaluation"}, "spans": spans}]}]}
