import unittest
from agent_reliability.matrix import experiment
from agent_reliability.replay import Budget, Price


class MatrixTests(unittest.TestCase):
    def test_reproducible_and_paired_matrix(self):
        a = experiment("smoke", 2, 123, 0.5)
        b = experiment("smoke", 2, 123, 0.5)
        self.assertEqual(a["semantic_sha256"], b["semantic_sha256"])
        self.assertEqual(a["schedule_sha256"], b["schedule_sha256"])
        self.assertEqual(len(a["cells"]), 4)
        keys = None
        for cell in a["cells"]:
            current = [(r["trial"]["scenario_id"], r["trial"]["trial_index"], r["trial"]["fault"])
                       for r in cell["records"]]
            self.assertEqual(len(current), 12)
            if keys is not None:
                self.assertEqual(current, keys)
            keys = current
            self.assertTrue(all(r["replay_verified"] for r in cell["records"]))

    def test_budget_blocks_before_side_effect(self):
        result = experiment("smoke", 1, policies=("direct",), steps=(8,),
                            budget=Budget(max_calls=8, max_output_tokens=0),
                            price=Price("2", "8"))
        for r in result["cells"][0]["records"]:
            self.assertEqual(r["trial"]["error"], "BudgetExceeded")
            self.assertEqual(r["trial"]["actual_cents"], 0)
            self.assertEqual(r["usage"]["calls"], 1)
            self.assertIsNotNone(r["estimated_usd"])
            self.assertTrue(r["replay_verified"])

    def test_invalid_matrix(self):
        with self.assertRaises(ValueError):
            experiment(steps=(4, 4))
        with self.assertRaises(ValueError):
            experiment(policies=("external-model",))


if __name__ == "__main__":
    unittest.main()
