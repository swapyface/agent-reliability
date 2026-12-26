from dataclasses import dataclass
from decimal import Decimal
import json
import unittest
from agent_reliability.core import Fault, Scenario, run_trial
from agent_reliability.model_harness import Action, ModelAgent, Observation
from agent_reliability.replay import (
    Budget, BudgetExceeded, Price, RecordingBackend, ReplayBackend, ReplayMismatch, Tape, Usage
)


@dataclass
class MockBackend:
    input_tokens: int = 0
    output_tokens: int = 0

    def decide(self, task, history):
        self.input_tokens += 20
        self.output_tokens += 5
        actions = [Action("lookup"), Action("refund", 200), Action("verify"), Action("finish")]
        return actions[len(history)]


class ReplayTests(unittest.TestCase):
    def test_record_replay_roundtrip(self):
        s = Scenario("test", 200, 500, fault=Fault.LOST_ACK)
        recorder = RecordingBackend(MockBackend(), Tape("mock"))
        original = run_trial(ModelAgent(recorder), s, 0)
        tape = Tape.from_json(recorder.tape.to_json())
        replay = ReplayBackend(tape)
        repeated = run_trial(ModelAgent(replay), s, 0)
        replay.assert_consumed()
        self.assertEqual(original.success, repeated.success)
        self.assertTrue(original.success)
        self.assertEqual([(e.tool,e.status,e.detail) for e in original.events],
                         [(e.tool,e.status,e.detail) for e in repeated.events])
        self.assertEqual(recorder.usage, replay.usage)
        self.assertEqual(recorder.usage.input_tokens, 80)
        self.assertNotIn("timeout; reconcile", tape.to_json())

    def test_mismatch_and_unconsumed(self):
        recorder = RecordingBackend(MockBackend(), Tape("synthetic"))
        recorder.decide("task", ())
        replay = ReplayBackend(recorder.tape)
        with self.assertRaises(ReplayMismatch):
            replay.decide("different task", ())
        with self.assertRaises(ReplayMismatch):
            replay.assert_consumed()
        replay = ReplayBackend(recorder.tape)
        replay.decide("task", ())
        replay.assert_consumed()
        with self.assertRaises(ReplayMismatch):
            replay.decide("task", ())
        with self.assertRaises(ReplayMismatch):
            replay.assert_consumed()

    def test_budget_withholds_action_and_replays_failure(self):
        recorder = RecordingBackend(MockBackend(), Tape("mock"), Budget(max_output_tokens=4))
        with self.assertRaises(BudgetExceeded):
            recorder.decide("task", ())
        self.assertEqual(recorder.usage.output_tokens, 5)
        replay = ReplayBackend(Tape.from_json(recorder.tape.to_json()))
        with self.assertRaises(BudgetExceeded):
            replay.decide("task", ())
        replay.assert_consumed()

    def test_call_budget_prevents_second_invocation(self):
        backend = MockBackend()
        recorder = RecordingBackend(backend, Tape("mock"), Budget(max_calls=1))
        recorder.decide("task", ())
        with self.assertRaises(BudgetExceeded):
            recorder.decide("task", ())
        self.assertEqual(backend.input_tokens, 20)
        replay = ReplayBackend(Tape.from_json(recorder.tape.to_json()))
        replay.decide("task", ())
        with self.assertRaises(BudgetExceeded):
            replay.decide("task", ())
        replay.assert_consumed()
        self.assertEqual(recorder.usage, replay.usage)

    def test_explicit_cost_estimates(self):
        price = Price("2.00", "8.00")
        self.assertEqual(price.estimate(Usage(1, 1000, 500)), Decimal("0.006"))
        self.assertIsNone(price.estimate(Usage(known_tokens=False)))
        recorder = RecordingBackend(MockBackend(), Tape("mock"),
                                    Budget(max_estimated_usd="0.00001"), price)
        with self.assertRaises(BudgetExceeded):
            recorder.decide("task", ())

    def test_tape_validation(self):
        with self.assertRaises(ValueError):
            Tape("live")
        tape = Tape("mock")
        obj = json.loads(tape.to_json())
        obj["schema_version"] = 9
        with self.assertRaises(ValueError):
            Tape.from_json(json.dumps(obj))


if __name__ == "__main__":
    unittest.main()

