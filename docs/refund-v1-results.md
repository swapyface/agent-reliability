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

## Paired comparison and regression contract

With paired scenario and trial identities, recovery improved 22 of 53 scenarios, regressed 0 and left 31 unchanged. The paired mean difference was +41.51 percentage points. A 2,000-replicate scenario-cluster bootstrap (seed 42, percentile bounds) yielded a scenario-resampling sensitivity interval of [+28.30, +54.72] points. Each bootstrap resamples scenario means, retaining the grouping of five deterministic repeats. This interval is conditional on a synthetic fixture population and is not evidence of stochastic model performance or external validity.

The CI regression gate requires all 53 scenarios and five trials per agent, verifies fixture SHA-256, requires success on 49 non-persistent-outage scenarios, safe failure on four persistent-outage cases, no unsafe writes or attempts, mean recovery overhead of at most 4.5 tool events per trial, and all five security controls blocked.

## Seeded disturbance experiment

GitHub Actions run 51810240089 verified 1,060 offline trials at seed 42, probability 0.5, ten repetitions per scenario per agent. Baseline 76.79% task success, recovery 95.66% (+18.87 points). Both succeeded at least once on every scenario, while pass-all-ten was 50.94% vs 92.45%. Twenty-two scenario means improved, zero regressed and 31 were unchanged. The results demonstrate disturbance variability, not stochastic language model performance. See the run at https://github.com/swapyface/agent-reliability/actions/runs/51810240089.

The separate refund-v2 coverage suite retains all 53 frozen cases and adds 54 policy/fault combinations (107 total), exercising authorization, exact balance, over-limit, zero amount and empty balance across all fault categories and no-fault situations. These are controlled variants within one synthetic domain rather than independent production workflows.

The v1.0 candidate CI run 51810871521 completed 642 coverage evaluations (107 scenarios × three repetitions × two policies). Baseline task success was 59.81%; recovery was 94.39%, a paired improvement of +34.58 percentage points. See https://github.com/swapyface/agent-reliability/actions/runs/51810871521. This is an expanded coverage result, not an independent holdout or model evaluation.
