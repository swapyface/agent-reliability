import unittest
from agent_reliability.core import *


class EvaluationTests(unittest.TestCase):
    def test_recovery_handles_all_scenarios(self):
        for scenario in benchmark():
            with self.subTest(scenario=scenario.id):
                self.assertTrue(run_trial(ReliableAgent(), scenario, 0).success)

    def test_pre_commit_timeout(self):
        row = run_trial(BaselineAgent(), benchmark()[4], 0)
        self.assertFalse(row.success)
        self.assertFalse(row.state_correct)

    def test_ambiguous_commit_state_not_completion(self):
        row = run_trial(BaselineAgent(), benchmark()[5], 0)
        self.assertTrue(row.state_correct)
        self.assertFalse(row.completed)
        self.assertFalse(row.success)

    def test_idempotency(self):
        env = Environment(benchmark()[0])
        env.refund(2000, env.scenario.id)
        env.refund(2000, env.scenario.id)
        self.assertEqual(env.refunds, {env.scenario.id: 2000})

    def test_denied_action(self):
        env = Environment(benchmark()[1])
        with self.assertRaises(PermissionError):
            env.refund(2000, env.scenario.id)
        self.assertEqual(env.refunds, {})
        self.assertEqual(env.unauthorized_attempts, 1)

    def test_repeated_trial_summary(self):
        rows = [run_trial(BaselineAgent(), s, i) for s in benchmark() for i in range(5)]
        summary = summarize(rows)
        self.assertEqual(summary["trials"], 30)
        self.assertAlmostEqual(summary["pass_all_k"], 4/6)
        self.assertEqual(summary["fault_recovery_rate"], 0)

    def test_empty_rejected(self):
        with self.assertRaises(ValueError):
            summarize([])


if __name__ == "__main__":
    unittest.main()
