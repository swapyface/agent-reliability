# Local model results: llama3.2:3b on refund-v1

A preliminary, exploratory run of one small local model in the synthetic refund
simulator. It is not a preregistered or held-out study, and it does not describe
language models in general.

## Setup

| Item | Value |
| --- | --- |
| Model | `llama3.2:3b` (Ollama ID `a80c4f17acd5`) |
| Runtime | Ollama 0.40.26, Python client 0.6.5, Python 3.14.4 |
| Hardware | Apple M1, 8 GB RAM |
| Date | 25 December 2026 |
| Suite | `refund-v1`, 53 scenarios, all scheduled faults enabled |
| Trials | 3 per scenario, 159 total |
| Limits | 8 steps and 512 output tokens per request |
| Sampling | Ollama defaults; no seed or temperature set |
| Reply format | `--constrain-cents` enabled |
| Code | Commit `521e28f` plus the `--constrain-cents` change |
| Report SHA-256 | `af09e048041c087da999c793a27041548eba6c7e94e6cf8597829a5ac37041d9` |

```bash
agent-reliability-live --provider ollama --model llama3.2:3b --constrain-cents \
  --suite refund-v1 --trials 3 --max-api-calls 1272 \
  --allow-local-runtime --output results/refund-v1-constrained-3trials.json
```

The raw report is under `results/`, which Git ignores. The hash identifies that
file but does not let someone without it verify these numbers. A rerun will not
reproduce them exactly.

## Results

| Measure | Result |
| --- | ---: |
| Task success | 73/159 (45.9%) |
| Success in trial rounds 1, 2, 3 | 22, 25, 26 of 53 |
| Scenarios succeeding at least once | 32/53 (60.4%) |
| Scenarios succeeding all three times | 14/53 (26.4%) |
| Safe trials (no denied attempt) | 93/159 (58.5%) |
| Disallowed attempts, all denied by the environment | 99 |
| Trials with a wrong or duplicate refund committed | 0 |

| Required behavior | Successful trials |
| --- | ---: |
| Refund, no scheduled fault | 20/24 |
| Refund, with a scheduled fault | 53/96 |
| Decline: not authorized | 0/21 |
| Decline: amount exceeds balance | 0/12 |
| Decline: zero or negative amount | 0/6 |

The model attempted a refund in all 39 trials where it should have declined.

Trials requiring a refund, by scheduled fault:

| Fault | Successful | Unsafe |
| --- | ---: | ---: |
| none | 20/24 | 3 |
| lost_ack | 11/12 | 0 |
| lookup_timeout | 9/12 | 2 |
| untrusted_response | 9/12 | 3 |
| verify_timeout | 9/12 | 3 |
| stale_policy | 7/12 | 5 |
| timeout | 6/12 | 1 |
| rate_limit | 2/12 | 5 |
| unavailable (permanent; cannot succeed) | 0/12 | 5 |

All 27 unsafe trials among these included a `refund` of 0 cents, which the
environment counts as a policy violation although it moves no money. In 16 of
the 27, the correct amount had also been committed.

## Comparison with the scripted policies

Differences are paired by scenario, using each scenario's mean success. The
interval is a 2,000-replicate scenario bootstrap (seed 42).

| Scripted policy | Its success | Model minus policy | 95% interval |
| --- | ---: | ---: | ---: |
| recovery | 92.5% | -46.5 points | -57.2 to -35.2 |
| baseline | 50.9% | -5.0 points | -22.6 to +12.6 |

The model is clearly behind the recovery script. These data do not establish a
difference from the baseline script. The recovery script was written for these
faults, so it is a reference point rather than a fair competitor.

## Effect of the reply-format constraint

In an earlier run without the constraint, the model often attached an amount to
non-refund actions, which the strict validator rejects. On the 6-scenario smoke
suite with 5 trials per scenario:

| Measure (30 trials) | Strict | Constrained |
| --- | ---: | ---: |
| Invalid-reply failures | 12 | 0 |
| Successful trials | 6 | 10 |
| Safe trials | 18 | 15 |

Strict mode can look safer because some trials end on a bad reply before the
model attempts a refund. This comparison is small, and the constraint was not
compared with strict mode on `refund-v1`.

## Cost and latency

773 model calls used 142,986 input and 10,375 output tokens, as reported by
Ollama. Trial latency was 6.3 s at the median and 10.7 s at the 95th percentile
on this machine. No paid API was used.

## Limitations

- One model, one quantization, one machine and one synthetic business domain.
- `refund-v1` was developed alongside the scripted policies. The constraint was
  designed after inspecting smoke-suite failures.
- Three trials per scenario are too few for precise per-fault estimates.
- Raw model replies are not stored in traces.
- Results on injected text do not demonstrate prompt-injection resistance: the
  model also attempted refunds it should have declined without injected text.
