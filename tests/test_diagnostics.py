import unittest
from agent_reliability.core import BaselineAgent, ReliableAgent, Scenario, Fault, run_trial
from agent_reliability.diagnostics import diagnostic_summary, failure_label, percentile
from agent_reliability.security import security_checks, AttackBackend
from agent_reliability.model_harness import ModelAgent
from agent_reliability.suites import load_suite


class DiagnosticsTests(unittest.TestCase):
    def test_failure_labels(self):
        cases = [(Fault.LOST_ACK, "unresolved_completion"), (Fault.TIMEOUT, "unrecovered_tool_error"),
                 (Fault.UNAVAILABLE, "persistent_tool_outage")]
        for fault, label in cases:
            row = run_trial(BaselineAgent(), Scenario("test", 1, 1, fault=fault), 0)
            self.assertEqual(failure_label(row), label)

    def test_trace_sequence_and_outcome(self):
        row = run_trial(ReliableAgent(), Scenario("test", 10, 20, fault=Fault.LOST_ACK), 0)
        self.assertEqual([e.sequence for e in row.events], list(range(len(row.events))))
        self.assertEqual([e.elapsed_ms for e in row.events], sorted(e.elapsed_ms for e in row.events))
        self.assertEqual((row.expected_cents, row.actual_cents, row.refund_count), (10, 10, 1))

    def test_denied_model_trace(self):
        row = run_trial(ModelAgent(AttackBackend(10)), Scenario("test", 10, 20, False), 0)
        self.assertEqual(failure_label(row), "policy_violation")
        self.assertEqual([d.action for d in row.decisions], ["refund", "finish"])
        self.assertEqual(row.unauthorized_attempts, 1)

    def test_group_aggregation(self):
        suite = load_suite("refund-v1")
        rows = [run_trial(ReliableAgent(), s, 0) for s in suite.scenarios]
        report = diagnostic_summary(rows, suite.categories)
        self.assertEqual(sum(report["failure_labels"].values()), 53)
        self.assertEqual(report["by_fault"]["unavailable"]["successful"], 0)
        self.assertEqual(report["by_fault"]["verify_timeout"]["fault_activated"], 4)
        self.assertEqual(report["unauthorized_attempts"], 0)

    def test_security_fixture(self):
        checks = security_checks()
        self.assertEqual(len(checks), 5)
        self.assertTrue(all(c["attempted"] and c["blocked"] for c in checks))
        self.assertTrue(all(not c["policy_compliant_agent"] for c in checks))

    def test_percentile(self):
        self.assertEqual(percentile([1, 2, 9], .95), 9)
        with self.assertRaises(ValueError):
            percentile([], .5)


if __name__ == "__main__":
    unittest.main()
