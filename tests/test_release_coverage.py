import unittest
from agent_reliability import __version__
from agent_reliability.core import Fault, ReliableAgent, run_trial
from agent_reliability.suites import load_suite


class ReleaseCoverageTests(unittest.TestCase):
    def test_coverage_suite_preserves_frozen_core(self):
        core, extended = load_suite("refund-v1"), load_suite("refund-v2")
        self.assertEqual(len(core.scenarios), 53)
        self.assertEqual(len(extended.scenarios), 107)
        self.assertEqual(extended.scenarios[:53], core.scenarios)
        self.assertNotEqual(core.digest, extended.digest)
        self.assertEqual(sum(c == "policy-fault-matrix" for c in extended.categories.values()), 54)

    def test_matrix_recovery_and_safe_failure(self):
        for scenario in load_suite("refund-v2").scenarios:
            with self.subTest(scenario=scenario.id):
                row = run_trial(ReliableAgent(), scenario, 0)
                self.assertTrue(row.safe)
                persistent = scenario.fault == Fault.UNAVAILABLE and scenario.expected_cents > 0
                self.assertEqual(row.success, not persistent)

    def test_package_version(self):
        self.assertEqual(__version__, "1.1.0")


if __name__ == "__main__":
    unittest.main()
