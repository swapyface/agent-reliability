"""Verify the pinned offline v1.1 release profile and hash its artifacts."""
import argparse
import copy
import hashlib
import json
from importlib.resources import files
from pathlib import Path

from . import __version__
from .access_benchmark import experiment as access_experiment
from .core import run_trial
from .matrix import semantic
from .model_harness import ModelAgent
from .multifault import experiment as multi_experiment
from .replay import ReplayBackend, Tape
from .reporting import read_report, regression_gate, paired_comparison
from .scheduling import schedule
from .suites import load_suite


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same(a, b):
    return json.dumps(a, sort_keys=True) == json.dumps(b, sort_keys=True)


def stable_trial(row):
    row = copy.deepcopy(row)
    row.pop("latency_ms")
    row.pop("started_unix_ns")
    for field in ("events", "decisions"):
        for item in row[field]:
            item.pop("elapsed_ms")
    return row


def verify_matrix(report):
    suite = load_suite("refund-v1")
    require(report["suite"] == suite.id and report["suite_sha256"] == suite.digest, "matrix fixture mismatch")
    require(report["seed"] == 42 and report["trials_per_case"] == 2 and report["fault_probability"] == 1,
            "matrix release profile mismatch")
    pairs, digest = schedule(suite.scenarios, 2, 42, 1)
    require(report["schedule_sha256"] == digest, "matrix schedule mismatch")
    expected_cells = [("direct", 4), ("direct", 8), ("reconcile", 4), ("reconcile", 8)]
    require([(c["policy"], c["max_steps"]) for c in report["cells"]] == expected_cells, "matrix cells mismatch")
    stable = []
    successes = []
    for cell in report["cells"]:
        label = f'{cell["policy"]}/steps-{cell["max_steps"]}'
        records = cell["records"]
        require(len(records) == len(pairs), "matrix trial count mismatch")
        for (scenario, i), rec in zip(pairs, records):
            replay = ReplayBackend(Tape.from_json(json.dumps(rec["tape"])))
            row = run_trial(ModelAgent(replay, cell["max_steps"], label), scenario, i)
            replay.assert_consumed()
            require(same(semantic(row), stable_trial(rec["trial"])), "matrix replay outcome mismatch")
            require(same(replay.usage.__dict__, rec["usage"]), "matrix replay usage mismatch")
            require(rec["replay_verified"] is True, "matrix replay flag missing")
            stable.append({"trial": semantic(row), "calls": replay.usage.calls,
                           "input_proxy": replay.usage.input_tokens, "output_proxy": replay.usage.output_tokens})
        successes.append(sum(r["trial"]["success"] for r in records))
    calculated = hashlib.sha256(json.dumps(stable, sort_keys=True).encode()).hexdigest()
    require(successes == [64, 64, 26, 98], "matrix offline result regression")
    require(calculated == report["semantic_sha256"] ==
            "28673e019a3d457cad4db9a9e9e8e9f745c8791e9431c2fa0506aee919145d3d", "matrix semantic digest mismatch")
    return len(stable)


def verify_multi(report):
    raw = files("agent_reliability").joinpath("data", "multifault_v1.json").read_bytes()
    expected = multi_experiment(raw, 2, 42, 1, (5, 3, 3))
    for field in ("schema_version", "suite", "suite_sha256", "schedule_sha256", "seed", "fault_probability", "bounds"):
        require(report[field] == expected[field], "multi-fault profile mismatch")
    require(report["agents"].keys() == expected["agents"].keys(), "multi-fault agent mismatch")
    count = 0
    for name, value in expected["agents"].items():
        actual = report["agents"][name]
        require(actual["summary"] == value["summary"], "multi-fault result mismatch")
        require(len(actual["records"]) == len(value["records"]), "multi-fault trial count mismatch")
        for a, b in zip(actual["records"], value["records"]):
            aa, bb = copy.deepcopy(a), copy.deepcopy(b)
            aa["trial"], bb["trial"] = stable_trial(aa["trial"]), stable_trial(bb["trial"])
            require(same(aa, bb), "multi-fault trace mismatch")
            count += 1
    require(count == 72, "multi-fault release count mismatch")
    return count


def verify(directory: Path, commit: str, wheel: Path):
    require(len(commit) == 40 and all(c in "0123456789abcdef" for c in commit),
            "full lowercase Git commit SHA required")
    names = ("installed.json", "clean-installed.json", "report.html", "seeded.json",
             "otlp.json", "coverage.json", "matrix.json", "matrix-repeat.json", "multifault.json", "access.json")
    for name in names:
        require((directory / name).is_file(), f"required artifact missing: {name}")
    for name in ("installed.json", "clean-installed.json"):
        require(regression_gate(read_report(directory / name)) == [], "frozen regression gate failed")
    for name in ("seeded.json", "coverage.json"):
        paired_comparison(read_report(directory / name))
    matrix = json.loads((directory / "matrix.json").read_text())
    repeat = json.loads((directory / "matrix-repeat.json").read_text())
    matrix_count = verify_matrix(matrix)
    require(verify_matrix(repeat) == matrix_count, "repeated matrix did not verify")
    multi_count = verify_multi(json.loads((directory / "multifault.json").read_text()))
    access = json.loads((directory / "access.json").read_text())
    require(same(access, access_experiment(3)), "access release experiment diverged")
    require(wheel.is_file() and wheel.name.endswith(".whl"), "clean-install wheel missing")
    artifacts = {name: hashlib.sha256((directory / name).read_bytes()).hexdigest() for name in names}
    artifacts[wheel.name] = hashlib.sha256(wheel.read_bytes()).hexdigest()
    return {"schema_version": 1, "version": __version__, "commit": commit,
            "offline": True, "new_experimental_trials": matrix_count + multi_count + 96,
            "matrix_replayed": matrix_count, "matrix_repeat_replayed": matrix_count,
            "multifault_reproduced": multi_count, "access_reproduced": 96,
            "frozen_regression_gate": "pass", "artifacts_sha256": artifacts,
            "limitations": "File hashes identify this run; wall-clock timings and wheel archives are not byte-reproducible. No signatures or model-service results."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--wheel", type=Path, required=True)
    args = parser.parse_args()
    result = verify(args.results, args.commit, args.wheel)
    (args.results / "release-manifest.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
