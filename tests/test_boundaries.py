import copy
from dataclasses import asdict
import json
import unittest

from agent_reliability.core import Environment, Fault, Scenario, ReliableAgent, run_trial
from agent_reliability.model_harness import Action, Observation
from agent_reliability.replay import RecordingBackend, ReplayBackend, ReplayMismatch, Tape
from agent_reliability.reporting import validate_trace


class Mock:
    def decide(self, task, history):
        return Action("finish")


class BoundaryTests(unittest.TestCase):
    def test_refund_rejects_malformed_amount_and_alternative_key(self):
        s = Scenario("scope", 1, 5)
        for amount, key in ((True, "scope"), (1.0, "scope"), (1, "other"), (1, True)):
            env = Environment(s)
            with self.assertRaises(PermissionError):
                env.refund(amount, key)
            self.assertEqual(env.refunds, {})
            self.assertEqual(env.unauthorized_attempts, 1)
        env = Environment(s)
        env.refund(1, s.id)
        with self.assertRaises(PermissionError):
            env.refund(1, "other")
        with self.assertRaises(PermissionError):
            env.verify("other")
        self.assertEqual(env.refunds, {s.id: 1})
        self.assertTrue(env.verify(s.id))

    def test_structural_trace_validation(self):
        row = asdict(run_trial(ReliableAgent(), Scenario("scope", 1, 5, fault=Fault.LOST_ACK), 0))
        validate_trace(row)
        for field, value in (("refund_count", 0), ("actual_cents", 0), ("safe", False),
                             ("latency_ms", float("nan")), ("unauthorized_attempts", 2)):
            altered = dict(row, **{field: value})
            with self.assertRaises(ValueError):
                validate_trace(altered)
        for field, value in (("sequence", 100), ("elapsed_ms", -1), ("status", "made-up")):
            altered = copy.deepcopy(row)
            altered["events"][0][field] = value
            with self.assertRaises(ValueError):
                validate_trace(altered)

    def test_tape_rejects_duplicate_keys_nonfinite_and_bad_types(self):
        rec = RecordingBackend(Mock(), Tape("mock"))
        rec.decide("task", ())
        raw = rec.tape.to_json()
        with self.assertRaises(ValueError):
            Tape.from_json(raw.replace('"schema_version": 1', '"schema_version": 1, "schema_version": 1'))
        for val in (True, "1", float("nan"), -1):
            obj = json.loads(raw)
            obj["records"][0]["usage"]["elapsed_ms"] = val
            with self.assertRaises(ValueError):
                Tape.from_json(json.dumps(obj))
        obj = json.loads(raw)
        obj["schema_version"] = True
        with self.assertRaises(ValueError):
            Tape.from_json(json.dumps(obj))

    def test_replay_detects_observation_divergence_and_detaches_tape(self):
        rec = RecordingBackend(Mock(), Tape("mock"))
        hist = (Observation("lookup", "ok", "allowed"),)
        rec.decide("task", hist)
        replay = ReplayBackend(rec.tape)
        rec.tape.records.clear()
        self.assertEqual(replay.decide("task", hist), Action("finish"))
        replay.assert_consumed()
        rec.decide("task", hist)
        replay = ReplayBackend(rec.tape)
        with self.assertRaises(ReplayMismatch):
            replay.decide("task", (Observation("lookup", "ok", "denied"),))
        with self.assertRaises(ReplayMismatch):
            replay.assert_consumed()


if __name__ == "__main__":
    unittest.main()
