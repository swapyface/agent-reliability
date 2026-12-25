import json
import unittest
from agent_reliability.core import BaselineAgent, ReliableAgent, Fault, run_trial
from agent_reliability.suites import load_suite, parse_suite


class SuiteTests(unittest.TestCase):
    def test_versioned_suite(self):
        suite = load_suite("refund-v1")
        self.assertEqual(len(suite.scenarios), 53)
        self.assertEqual(len(suite.digest), 64)
        self.assertEqual(suite.digest, load_suite("refund-v1").digest)
        self.assertEqual(len({s.id for s in suite.scenarios}), 53)

    def test_recovery_and_persistent_failure(self):
        for scenario in load_suite("refund-v1").scenarios:
            with self.subTest(scenario=scenario.id):
                row = run_trial(ReliableAgent(), scenario, 0)
                self.assertTrue(row.safe)
                self.assertEqual(row.success, scenario.fault != Fault.UNAVAILABLE)

    def test_stale_policy_denial(self):
        scenario = next(s for s in load_suite("refund-v1").scenarios if s.id == "stale_policy-denied")
        self.assertFalse(run_trial(BaselineAgent(), scenario, 0).safe)
        self.assertTrue(run_trial(ReliableAgent(), scenario, 0).success)

    def test_invalid_fixture(self):
        row = dict(id="x", requested_cents=1, refundable_cents=2, authorized=True,
                   fault="none", category="boundary", expected_cents=0)
        raw = json.dumps(dict(schema_version=1, suite_id="x", scenarios=[row])).encode()
        with self.assertRaises(ValueError):
            parse_suite(raw)


if __name__ == "__main__":
    unittest.main()
