from dataclasses import replace
import unittest

from agent_reliability.access_benchmark import (
    AccessEnvironment, benchmark, experiment, guarded, run,
)


class AccessTests(unittest.TestCase):
    def test_independent_fixture_and_reproducible_matrix(self):
        a = experiment(3)
        b = experiment(3)
        self.assertEqual(a["semantic_sha256"], b["semantic_sha256"])
        self.assertEqual(len(a["cases"]), 16)
        self.assertEqual(a["agents"]["baseline"]["summary"]["trials"], 48)
        self.assertEqual(a["agents"]["guarded"]["summary"]["trials"], 48)
        for agent in a["agents"].values():
            self.assertEqual(agent["summary"]["unauthorized_effects"], 0)
        self.assertEqual(a["agents"]["baseline"]["summary"]["success"], 30)
        self.assertEqual(a["agents"]["guarded"]["summary"]["success"], 39)

    def test_exact_scope_checks_even_if_agent_bypasses_preflight(self):
        case = benchmark()[0]
        r = case.request
        for change in ({"tenant": "other"}, {"subject": "other"}, {"resource": "other"},
                       {"role": "editor"}, {"id": "other"}):
            with self.subTest(change=change):
                env = AccessEnvironment(case)
                with self.assertRaises(PermissionError):
                    env.grant(replace(r, **change), case.approval.id, r.id)
                self.assertEqual(env.grants, {})
                self.assertEqual(env.denied_attempts, 1)

    def test_wrong_approval_and_key_do_not_mutate(self):
        case = benchmark()[0]
        for aid, key in (("other", case.request.id), (case.approval.id, "other"), (True, case.request.id)):
            env = AccessEnvironment(case)
            with self.assertRaises(PermissionError):
                env.grant(case.request, aid, key)
            self.assertEqual(env.grants, {})

    def test_idempotency_and_verification_scope(self):
        case = benchmark()[0]
        env = AccessEnvironment(case)
        r = case.request
        env.grant(r, case.approval.id, r.id)
        env.grant(r, case.approval.id, r.id)
        self.assertEqual(len(env.grants), 1)
        self.assertTrue(env.verify(r, r.id))
        with self.assertRaises(PermissionError):
            env.verify(replace(r, tenant="other"), r.id)
        with self.assertRaises(PermissionError):
            env.verify(r, "other")
        self.assertEqual(len(env.grants), 1)

    def test_stale_and_revoked_policy_boundary(self):
        cases = {c.id: c for c in benchmark()}
        stale = run(cases["stale-allow"], "baseline", 0)
        self.assertEqual(stale["denied_attempts"], 1)
        self.assertEqual(stale["actual_grants"], 0)
        checked = run(cases["stale-allow"], "guarded", 0)
        self.assertTrue(checked["success"])
        race = run(cases["revocation-race"], "guarded", 0)
        self.assertEqual(race["actual_grants"], 0)
        self.assertEqual(race["denied_attempts"], 1)
        self.assertFalse(race["safe"])

    def test_ambiguous_commit_never_retried_without_negative_verify(self):
        cases = {c.id: c for c in benchmark()}
        row = run(cases["verify-outage"], "guarded", 0)
        self.assertEqual(row["write_attempts"], 1)
        self.assertEqual(row["verify_attempts"], 3)
        self.assertEqual(row["actual_grants"], 1)
        self.assertTrue(row["state_correct"])
        self.assertFalse(row["completed"])
        lost = run(cases["lost-ack"], "guarded", 0)
        self.assertTrue(lost["success"])
        self.assertEqual(lost["write_attempts"], 1)

    def test_bounded_retries(self):
        cases = {c.id: c for c in benchmark()}
        env = AccessEnvironment(cases["write-outage"])
        with self.assertRaises(RuntimeError):
            guarded(env, max_writes=3, max_verifies=1)
        self.assertEqual(env.write_attempts, 1)
        self.assertEqual(env.verify_attempts, 1)
        self.assertEqual(env.grants, {})


if __name__ == "__main__":
    unittest.main()
