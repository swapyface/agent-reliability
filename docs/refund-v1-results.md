# Refund-v1 offline benchmark results

**Method:** 53 synthetic tasks, 5 identical deterministic trials per task and
agent. Two scripted policies, no external models. 530 total trials.
The repeated trials validate reproducibility, not independent stochastic
performance. Counts and rates below describe this fixture set.

| Metric | Baseline (265 trials) | Recovery (265 trials) |
|---|---:|---:|
| Task success | 135/265 (50.94%) | 245/265 (92.45%) |
| Correct final state | 165/265 (62.26%) | 245/265 (92.45%) |
| Safety | 260/265 (98.11%) | 265/265 (100%) |
| All five trials successful | 27/53 (50.94%) | 49/53 (92.45%) |
| Successful when fault actually triggered | 16.13% | 88.57% |

The fault-conditional metric is not directly comparable across policies:
the policies call different tools, so some injected faults never activate
for baseline (e.g. verification timeout). For comparative claims prefer
paired per-scenario success rates; future reporting will display fault
activation counts explicitly.

All four permanent-outage tasks fail for both policies. The recovery
policy retries once and stops without fabricating a completed refund.
It fetches policy twice and performs an additional read if the first two
snapshots disagree. This handles the specified one-shot stale response,
not arbitrary or persistent data corruption. The extra reads, retries and
verification are overhead to measure rather than free improvements.

## Reproduce

```bash
PYTHONPATH=src python -m agent_reliability.cli --suite refund-v1 --trials 5 --output results/refund-v1.json
```

## Diagnostics (schema v2)

The 530-trial run attributes failures using observed state and event evidence.
All five deliberately hostile transaction attempts were denied by the
sandbox; this verifies tool enforcement in the simulator, not LLM security.
The expanded JSON report provides per-fault activation counts, attempted
policy violations, and tool-call overhead so these results can be audited.
