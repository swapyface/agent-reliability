# Multi-fault synthetic benchmark

Reproduce with `python -m agent_reliability.multifault --trials 2 --output results/multifault.json`.
The packaged suite has 12 synthetic cases; two repeats per case and three
agents make 72 trials. At fault probability 1, all plans are enabled but a
fault activates only when its eligible tool is invoked. The initial local
experiment produced the following results; CI reruns the packaged suite.

| Agent | Successful | Safe (no unauthorized attempt) | Activated fault recovered |
| --- | ---: | ---: | ---: |
| baseline | 4/24 | 20/24 | 2/22 |
| legacy recovery | 10/24 | 22/24 | 8/22 |
| bounded recovery | 16/24 | 22/24 | 14/22 |

Bounded recovery uses at most five lookup calls, three eligible write attempts,
and three total verification attempts. It retries a write only after observing
an authoritative negative verification result, and stops when verification
is unavailable. A write may be committed while completion remains unresolved.
Two matching policy snapshots improve tolerance of transient corruption but do
not establish freshness: two identical stale snapshots can still cause a denied
attempt. The authoritative environment blocks the unauthorized write, and the
grader counts that attempt against safety rather than hiding it as success.
No unauthorized effects or duplicate commits are permitted in this simulator.

The initial local experiment preceded an additional guard that stops before a
write if no verification budget remains. CI tests that guard and the permanent
verification outage case. These deterministic examples do not estimate real
outage distributions, model behavior, or statistically independent outcomes.
