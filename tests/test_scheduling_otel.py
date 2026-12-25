from dataclasses import asdict
import unittest
from agent_reliability.core import BaselineAgent, Fault, run_trial
from agent_reliability.diagnostics import failure_label
from agent_reliability.suites import load_suite
from agent_reliability.scheduling import schedule
from agent_reliability.otel_export import to_otlp
from agent_reliability.reporting import paired_comparison


class ScheduleTests(unittest.TestCase):
    def test_reproducible_paired_schedule(self):
        suite = load_suite("refund-v1")
        a, digest_a = schedule(suite.scenarios, 10, 42, 0.5)
        b, digest_b = schedule(suite.scenarios, 10, 42, 0.5)
        self.assertEqual(a, b)
        self.assertEqual(digest_a, digest_b)
        self.assertNotEqual(digest_a, schedule(suite.scenarios, 10, 43, 0.5)[1])
        self.assertTrue(any(s.fault != Fault.NONE for s, _ in a))
        self.assertTrue(any(s.fault == Fault.NONE for s, _ in a))

    def test_extremes(self):
        suite = load_suite("refund-v1")
        self.assertTrue(all(s.fault == Fault.NONE for s, _ in schedule(suite.scenarios, 1, 42, 0)[0]))
        self.assertEqual([s for s, _ in schedule(suite.scenarios, 1, 42, 1)[0]], list(suite.scenarios))
        for p in (-1, 2, float("nan")):
            with self.assertRaises(ValueError):
                schedule(suite.scenarios, 1, 42, p)

    def test_otlp_measured_timestamps(self):
        scenario = load_suite("smoke").scenarios[0]
        trial = run_trial(BaselineAgent(), scenario, 0)
        row = dict(asdict(trial), failure_label=failure_label(trial))
        report = {"_metadata": {"run_id": "test-run", "suite": "smoke"},
                  "baseline": {"traces": [row]}}
        output = to_otlp(report)
        span = output["resourceSpans"][0]["scopeSpans"][0]["spans"][0]
        self.assertEqual(len(span["traceId"]), 32)
        self.assertEqual(len(span["spanId"]), 16)
        self.assertGreater(int(span["startTimeUnixNano"]), 0)
        for event in span["events"]:
            self.assertLessEqual(int(span["startTimeUnixNano"]), int(event["timeUnixNano"]))
            self.assertLessEqual(int(event["timeUnixNano"]), int(span["endTimeUnixNano"]))
        self.assertEqual(span["status"]["code"], 1)
        self.assertNotIn("detail", str(output))

    def test_paired_comparison_rejects_different_faults(self):
        s = load_suite("smoke").scenarios[0]
        a = asdict(run_trial(BaselineAgent(), s, 0))
        b = dict(a, agent="recovery", fault="timeout")
        with self.assertRaisesRegex(ValueError, "identical scheduled faults"):
            paired_comparison({"baseline": {"traces": [a]}, "recovery": {"traces": [b]}})


if __name__ == "__main__":
    unittest.main()
