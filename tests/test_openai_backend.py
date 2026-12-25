import unittest
from types import SimpleNamespace
from unittest.mock import Mock
from agent_reliability.openai_backend import OpenAIBackend
from agent_reliability.model_harness import Action, Observation


class OpenAIBackendTests(unittest.TestCase):
    def backend(self, text='{"name":"lookup","cents":null}', status="completed"):
        client = Mock()
        client.responses.create.return_value = SimpleNamespace(
            status=status, output_text=text, usage=SimpleNamespace(input_tokens=20, output_tokens=4))
        return OpenAIBackend(client, "test-model", max_calls=1), client

    def test_schema_and_usage(self):
        backend, client = self.backend()
        self.assertEqual(backend.decide("task", (Observation("lookup", "ok", "test"),)), Action("lookup"))
        request = client.responses.create.call_args.kwargs
        self.assertTrue(request["text"]["format"]["strict"])
        self.assertFalse(request["store"])
        self.assertEqual(backend.input_tokens, 20)
        self.assertEqual(backend.output_tokens, 4)

    def test_call_budget(self):
        backend, client = self.backend()
        backend.decide("task", ())
        with self.assertRaises(RuntimeError):
            backend.decide("task", ())
        self.assertEqual(client.responses.create.call_count, 1)

    def test_invalid_outputs(self):
        for text in ("bad", "[]", '{"name":"refund","cents":true}', '{"name":"finish","cents":2}'):
            with self.subTest(text=text):
                backend, _ = self.backend(text)
                with self.assertRaises(ValueError):
                    backend.decide("task", ())

    def test_incomplete_response(self):
        backend, _ = self.backend(status="incomplete")
        with self.assertRaises(RuntimeError):
            backend.decide("task", ())

    def test_provider_failure_is_sanitized(self):
        backend, client = self.backend()
        client.responses.create.side_effect = RuntimeError("secret")
        with self.assertRaisesRegex(RuntimeError, "^model provider request failed$"):
            backend.decide("task", ())


if __name__ == "__main__":
    unittest.main()
