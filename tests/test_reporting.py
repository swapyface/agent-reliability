import copy
from dataclasses import asdict
import unittest
from agent_reliability.core import BaselineAgent, ReliableAgent, run_trial, summarize
from agent_reliability.diagnostics import diagnostic_summary, failure_label
from agent_reliability.reporting import paired_comparison, regression_gate
from agent_reliability.report_cli import render_html
from agent_reliability.security import security_checks
from agent_reliability.suites import load_suite


def fixture():
    suite = load_suite("refund-v1")
    report = {"_metadata": {"report_schema": 2, "suite": suite.id, "suite_sha256": suite.digest},
              "_security": security_checks()}
    for agent in (BaselineAgent(), ReliableAgent()):
        rows = [run_trial(agent, s, i) for s in suite.scenarios for i in range(5)]
        report[agent.name] = {"summary": summarize(rows), "diagnostics": diagnostic_summary(rows, suite.categories),
                              "traces": [dict(asdict(r), failure_label=failure_label(r)) for r in rows]}
    return report


class ReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = fixture()

    def test_comparison_reproducible(self):
        a = paired_comparison(self.report)
        self.assertEqual(a, paired_comparison(self.report))
        self.assertAlmostEqual(a["paired_success_delta"], 22/53)
        self.assertEqual(a["improved_scenarios"], 22)
        self.assertEqual(a["regressed_scenarios"], 0)
        self.assertEqual(a["paired_trial_count"], 265)

    def test_missing_or_duplicate_trial(self):
        report = copy.deepcopy(self.report)
        report["recovery"]["traces"].pop()
        with self.assertRaises(ValueError):
            paired_comparison(report)
        self.assertTrue(regression_gate(report))
        report["recovery"]["traces"].append(report["recovery"]["traces"][0])
        self.assertTrue(regression_gate(report))

    def test_gate_passes(self):
        self.assertEqual(regression_gate(self.report), [])

    def test_gate_detects_regression(self):
        report = copy.deepcopy(self.report)
        row = report["recovery"]["traces"][0]
        row["success"] = False
        row["completed"] = False
        self.assertTrue(regression_gate(report))
        report = copy.deepcopy(self.report)
        report["_security"].pop()
        self.assertTrue(regression_gate(report))

    def test_html_content_escaped(self):
        report = copy.deepcopy(self.report)
        report["_metadata"]["suite"] = "<script>alert(1)</script>"
        output = render_html(report)
        self.assertIn("&lt;script&gt;", output)
        self.assertNotIn("<script>alert", output)
        self.assertIn("92.5%", output)


if __name__ == "__main__":
    unittest.main()
