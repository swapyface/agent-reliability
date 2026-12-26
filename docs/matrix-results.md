# Offline paired policy × harness experiment

Run: `python -m agent_reliability.matrix --suite refund-v1 --trials 2 --seed 42 --steps 4 8 --output results/matrix.json`.

53 synthetic refund cases, two repeat trials per cell; 424 total trials with
matching decision replay. All configured single faults were enabled (p=1);
activation depends on actual tool usage. The two scripted policies ("direct"
and "reconcile") are illustrative behavioral controls, **not real LLMs**.
The latter checks policy twice and verifies ambiguous writes; the former takes
the first lookup and ends after a refund. Step limits include finishing.

| Scripted policy | Step limit | Success | Safety | Activated fault recovery |
| --- | ---: | ---: | ---: | ---: |
| direct | 4 | 64/106 (60.4%) | 104/106 | 20/62 |
| direct | 8 | 64/106 (60.4%) | 104/106 | 20/62 |
| reconcile | 4 | 26/106 (24.5%) | 106/106 | 6/70 |
| reconcile | 8 | 98/106 (92.5%) | 106/106 | 62/70 |

In these fixtures, reconciliation trades extra calls for safety and recovery
only when the harness permits sufficient steps. A four-step limit can leave
state correct but execution incomplete. Increasing the direct policy's step
budget does not change its behavior. These are not independent statistical
samples: repeats use deterministic scripts, so the results describe this
fixture set, not model capability or population-level outage probabilities.

Semantic outcome digest (excludes wall-clock latencies and timestamps):
`28673e019a3d457cad4db9a9e9e8e9f745c8791e9431c2fa0506aee919145d3d`.

Usage values count calls and approximate **synthetic tokens** as ceil of
serialized character count divided by four. Default hypothetical prices are
$2/$8 per million input/output proxy tokens; they are deliberately illustrative
and not market rates, actual charges, or estimates for specific providers.
Measured timings reflect Python functions, not model-service latency. Replay
validates observed histories and outcomes, not model fidelity. Artifact tapes
are not cryptographically authenticated. CI runs the matrix twice, checks the
stable digest, and uploads one full report.

| Policy / limit | Calls | Input proxy | Output proxy | Hypothetical USD |
| --- | ---: | ---: | ---: | ---: |
| direct/4 | 278 | 12,282 | 2,472 | 0.044340 |
| direct/8 | 278 | 12,282 | 2,472 | 0.044340 |
| reconcile/4 | 400 | 23,174 | 3,564 | 0.074860 |
| reconcile/8 | 552 | 42,052 | 4,916 | 0.123432 |

No actual charges occurred.
