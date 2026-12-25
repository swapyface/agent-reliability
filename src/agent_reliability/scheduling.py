"""Deterministic paired fault scheduling, independent of agent execution."""
from dataclasses import replace
import hashlib
import json
import math
from .core import Fault, Scenario


def schedule(scenarios: tuple[Scenario, ...], trials: int, seed: int, probability: float):
    """Return (scenario instances, stable schedule digest) keyed by task and trial.

    Probability selects whether the configured fault is enabled for a trial;
    actual activation still depends on whether the corresponding tool is used.
    This is a synthetic disturbance model, not a production outage estimate.
    """
    if trials < 1 or not math.isfinite(probability) or not 0 <= probability <= 1:
        raise ValueError("positive trial count and probability in [0, 1] required")
    result, manifest = [], []
    for scenario in scenarios:
        for i in range(trials):
            key = json.dumps([seed, scenario.id, i], separators=(",", ":")).encode()
            u = int.from_bytes(hashlib.sha256(key).digest()[:8], "big") / 2**64
            enabled = probability == 1 or (probability > 0 and u < probability)
            sampled = replace(scenario, fault=scenario.fault if enabled else Fault.NONE)
            result.append((sampled, i))
            manifest.append([scenario.id, i, scenario.fault.value, sampled.fault.value])
    digest = hashlib.sha256(json.dumps(manifest, separators=(",", ":")).encode()).hexdigest()
    return result, digest
