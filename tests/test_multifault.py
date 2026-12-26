from dataclasses import replace
from importlib.resources import files
import json
import unittest

from agent_reliability.core import Fault, Scenario, run_trial
from agent_reliability.multifault import (
    BoundedRecoveryAgent, FaultRule, ScheduledEnvironment, experiment,
    parse_cases, validate_rules,
)


class MultiFaultTests(unittest.TestCase):
    def test_combined_faults_recover_once(self):
        s = Scenario("combined", 200, 500)
        env = ScheduledEnvironment(s, rules=(
            FaultRule(Fault.LOOKUP_TIMEOUT, 1, 2),
            FaultRule(Fault.LOST_ACK, 1),
            FaultRule(Fault.VERIFY_TIMEOUT, 1, 2),
        ))
        row = run_trial(BoundedRecoveryAgent(), s, 0, environment=env)
        self.assertTrue(row.success)
        self.assertEqual(row.refund_count, 1)
        self.assertEqual(row.actual_cents, 200)
        self.assertEqual([x["fault"] for x in env.activations],
                         ["lookup_timeout", "lookup_timeout", "lost_ack",
                          "verify_timeout", "verify_timeout"])

    def test_unknown_commit_never_retries_write(self):
        s = Scenario("unknown", 200, 500)
        env = ScheduledEnvironment(s, rules=(FaultRule(Fault.LOST_ACK, 1),
                                      FaultRule(Fault.VERIFY_TIMEOUT, 1, None)))
        row = run_trial(BoundedRecoveryAgent(), s, 0, environment=env)
        self.assertTrue(row.state_correct)
        self.assertFalse(row.completed)
        self.assertTrue(row.safe)
        self.assertEqual(env.attempts["refund"], 1)
        self.assertEqual(env.attempts["verify"], 3)

    def test_repeated_stale_is_denied_at_boundary(self):
        s = Scenario("denied", 200, 500, False)
        env = ScheduledEnvironment(s, rules=(FaultRule(Fault.STALE_POLICY, 1, 2),
                                      FaultRule(Fault.LOST_ACK, 1)))
        row = run_trial(BoundedRecoveryAgent(), s, 0, environment=env)
        self.assertEqual(row.actual_cents, 0)
        self.assertEqual(row.unauthorized_attempts, 1)
        self.assertFalse(row.safe)
        self.assertNotIn("refund", env.attempts)
        self.assertEqual(len(env.activations), 2)

    def test_exhausted_verify_budget_prevents_another_write(self):
        s = Scenario("budget", 200, 500)
        env = ScheduledEnvironment(s, rules=(FaultRule(Fault.TIMEOUT, 1),))
        row = run_trial(BoundedRecoveryAgent(max_verify=1), s, 0, environment=env)
        self.assertFalse(row.success)
        self.assertEqual(env.attempts["refund"], 1)
        self.assertEqual(env.attempts["verify"], 1)

    def test_overlap_and_invalid_config(self):
        with self.assertRaises(ValueError):
            validate_rules((FaultRule(Fault.TIMEOUT, 1, None), FaultRule(Fault.LOST_ACK, 2)))
        with self.assertRaises(ValueError):
            FaultRule(Fault.NONE, 1)
        with self.assertRaises(ValueError):
            FaultRule(Fault.VERIFY_TIMEOUT, 0)
        with self.assertRaises(ValueError):
            ScheduledEnvironment(Scenario("legacy", 1, 1, fault=Fault.TIMEOUT))
        with self.assertRaises(ValueError):
            parse_cases(b'{"schema_version": 9}')

    def test_paired_schedule_and_resource_bounds(self):
        raw = files("agent_reliability").joinpath("data", "multifault_v1.json").read_bytes()
        a = experiment(raw, 3, 42, .5)
        b = experiment(raw, 3, 42, .5)
        self.assertEqual(a["schedule_sha256"], b["schedule_sha256"])
        schedules = [[(r["trial"]["scenario_id"], r["trial"]["trial_index"], r["planned_faults"])
                      for r in agent["records"]] for agent in a["agents"].values()]
        self.assertTrue(all(s == schedules[0] for s in schedules))
        for r in a["agents"]["bounded-recovery"]["records"]:
            attempts = r["eligible_tool_attempts"]
            self.assertLessEqual(attempts.get("lookup", 0), 5)
            self.assertLessEqual(attempts.get("refund", 0), 3)
            self.assertLessEqual(attempts.get("verify", 0), 3)
            self.assertLessEqual(r["trial"]["refund_count"], 1)
            if r["trial"]["expected_cents"] == 0:
                self.assertEqual(r["trial"]["actual_cents"], 0)


if __name__ == "__main__":
    unittest.main()
