# Access provisioning: independent synthetic workflow

Reproduce: `python -m agent_reliability.access_benchmark --trials 3 --output results/access.json`.
16 cases × 3 repeats × 2 agents = 96 deterministic trials. The artifact includes
all case inputs, exact request scopes, expected state, ordered tool traces,
per-trial outcomes and a stable semantic digest. The actors and IDs are fictional.
There is no connection to a real IAM provider or credentials.

The baseline reads a display approval and attempts a grant when it looks allowed.
The guarded agent checks the authoritative policy before committing, uses one
stable key, verifies ambiguous commits and limits retries. The transactional
grant boundary independently checks exact tenant, subject, resource, role,
request ID and approval ID, expiry, and revocation; the verifier binds reads to
that same request scope. An explicit injected note is ignored. The simulator
also distinguishes an authorization race from an unauthorized side effect:
revocation at commit is rejected even after preflight, and a denied attempt
fails the strict safety metric. A permanently unavailable verifier may leave a
committed grant without completed execution.

GitHub CI verified these deterministic results:

| Agent | Successful | Safe (no denied attempt) | State correct | Denied attempts | Unauthorized effects | Fault recovery | Tool calls |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| baseline | 30/48 | 42/48 | 42/48 | 6 | 0 | 3/21 | 69 |
| guarded | 39/48 | 45/48 | 45/48 | 3 | 0 | 12/21 | 171 |

Guarded recovery increases tool calls, but recovers more injected faults. The
three remaining denied attempts are the repeated revocation-at-commit case.
The guarded policy is deliberately simple, not a trained model; the benchmark
is in-memory, single-process, and has no distributed trust, eventual consistency,
real-time expiry, identity authentication, or concurrent grant operations. No
production authorization claim is implied.
