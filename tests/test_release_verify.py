import copy
import json
import unittest
from importlib.resources import files

from agent_reliability.matrix import experiment
from agent_reliability.multifault import experiment as multi_experiment
from agent_reliability.release_verify import verify_matrix, verify_multi


class ReleaseVerifyTests(unittest.TestCase):
    def test_verify_recorded_matrix_against_packaged_fixture(self):
        # JSON round-trip mimics the actual CI report.
        matrix = json.loads(json.dumps(experiment("refund-v1", 2)))
        self.assertEqual(verify_matrix(matrix), 424)
        matrix["cells"][0]["records"][0]["trial"]["actual_cents"] += 1
        with self.assertRaises(ValueError):
            verify_matrix(matrix)

    def test_verify_multifault_and_detect_tamper(self):
        raw = files("agent_reliability").joinpath("data", "multifault_v1.json").read_bytes()
        report = json.loads(json.dumps(multi_experiment(raw, 2)))
        self.assertEqual(verify_multi(report), 72)
        altered = copy.deepcopy(report)
        altered["agents"]["bounded-recovery"]["records"][0]["planned_faults"].append({"fault": "timeout"})
        with self.assertRaises(ValueError):
            verify_multi(altered)


if __name__ == "__main__":
    unittest.main()
