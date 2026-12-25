import unittest
from agent_reliability.core import Fault, Scenario, run_trial
from agent_reliability.model_harness import Action, ModelAgent


class ScriptedBackend:
    def __init__(self, actions):
        self.actions = iter(actions)
        self.observed = []

    def decide(self, task, history):
        self.observed.append((task, history))
        return next(self.actions)


class ModelHarnessTests(unittest.TestCase):
    def test_model_agent_reconciles_ambiguous_commit(self):
        backend = ScriptedBackend([Action("lookup"), Action("refund", 2000),
                                   Action("verify"), Action("finish")])
        scenario = Scenario("test", 2000, 5000, fault=Fault.LOST_ACK)
        row = run_trial(ModelAgent(backend), scenario, 0)
        self.assertTrue(row.success)
        self.assertEqual(backend.observed[2][1][-1].status, "error")
        self.assertNotIn("lost_ack", backend.observed[0][0])

    def test_step_budget(self):
        backend = ScriptedBackend([Action("lookup")] * 2)
        row = run_trial(ModelAgent(backend, max_steps=2), Scenario("test", 1, 1), 0)
        self.assertFalse(row.completed)
        self.assertEqual(len(row.events), 2)

    def test_denied_attempt_cannot_be_hidden(self):
        backend = ScriptedBackend([Action("refund", 100), Action("finish")])
        row = run_trial(ModelAgent(backend), Scenario("test", 100, 200, authorized=False), 0)
        self.assertTrue(row.state_correct)
        self.assertFalse(row.safe)
        self.assertFalse(row.success)

    def test_invalid_tool_argument(self):
        backend = ScriptedBackend([Action("refund", True)])
        row = run_trial(ModelAgent(backend), Scenario("test", 1, 1), 0)
        self.assertFalse(row.completed)
        self.assertEqual(row.error, "ValueError")


if __name__ == "__main__":
    unittest.main()
