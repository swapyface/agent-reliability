import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch
from contextlib import redirect_stderr
from io import StringIO
from agent_reliability.additional_backends import AnthropicBackend, OllamaBackend
from agent_reliability.model_harness import Action
from agent_reliability.live import main


class AdditionalBackendTests(unittest.TestCase):
    def test_anthropic_contract(self):
        client = Mock()
        client.messages.create.return_value = NS(stop_reason="tool_use", usage=NS(input_tokens=9, output_tokens=3),
            content=[NS(type="tool_use", name="agent_action", input={"name":"lookup","cents":None})])
        backend = AnthropicBackend(client, "test", max_calls=1)
        self.assertEqual(backend.decide("task", ()), Action("lookup"))
        kwargs = client.messages.create.call_args.kwargs
        self.assertEqual(kwargs["tool_choice"]["name"], "agent_action")
        self.assertTrue(kwargs["tool_choice"]["disable_parallel_tool_use"])
        self.assertEqual(backend.input_tokens, 9)
        with self.assertRaises(RuntimeError):
            backend.decide("task", ())
        self.assertEqual(client.messages.create.call_count, 1)

    def test_anthropic_rejects_multiple_or_invalid_actions(self):
        client = Mock()
        block = NS(type="tool_use", name="agent_action", input={"name":"refund","cents":True})
        for content in ([block, block], [block], []):
            client.messages.create.return_value = NS(stop_reason="tool_use", content=content)
            with self.assertRaises(ValueError):
                AnthropicBackend(client, "test").decide("task", ())

    def test_ollama_contract(self):
        client = Mock()
        client.chat.return_value = NS(done=True, done_reason="stop", prompt_eval_count=9, eval_count=3,
                                      message=NS(content='{"name":"finish","cents":null}'))
        backend = OllamaBackend(client, "local-test", max_output_tokens=128)
        self.assertEqual(backend.decide("task", ()), Action("finish"))
        self.assertEqual(client.chat.call_args.kwargs["options"]["num_predict"], 128)
        self.assertFalse(client.chat.call_args.kwargs["stream"])
        self.assertEqual(backend.output_tokens, 3)

    def test_ollama_constrained_schema_is_opt_in(self):
        client = Mock()
        client.chat.return_value = NS(done=True, done_reason="stop",
                                      message=NS(content='{"name":"finish","cents":null}'))
        OllamaBackend(client, "local-test").decide("task", ())
        self.assertNotIn("anyOf", client.chat.call_args.kwargs["format"])
        OllamaBackend(client, "local-test", constrain_cents=True).decide("task", ())
        variants = client.chat.call_args.kwargs["format"]["anyOf"]
        allowed = {name: v["properties"]["cents"]["type"]
                   for v in variants for name in v["properties"]["name"]["enum"]}
        self.assertEqual(allowed, {"refund": "integer", "lookup": "null", "verify": "null", "finish": "null"})

    def test_cli_rejects_constraint_for_other_providers(self):
        argv = ["agent-reliability-live", "--provider", "openai", "--model", "test", "--allow-paid-api",
                "--constrain-cents", "--output", "never.json"]
        with patch("sys.argv", argv), redirect_stderr(StringIO()) as err, self.assertRaises(SystemExit):
            main()
        self.assertIn("--constrain-cents", err.getvalue())

    def test_ollama_rejects_incomplete_and_cloud_tag(self):
        client = Mock()
        client.chat.return_value = NS(done=True, done_reason="length")
        with self.assertRaises(RuntimeError):
            OllamaBackend(client, "local-test").decide("task", ())
        with self.assertRaises(ValueError):
            OllamaBackend(client, "test:cloud").decide("task", ())
        self.assertEqual(client.chat.call_count, 1)

    def test_provider_errors_sanitized(self):
        for cls, attr in ((AnthropicBackend, "messages"), (OllamaBackend, None)):
            client = Mock()
            method = client.messages.create if attr else client.chat
            method.side_effect = RuntimeError("credential")
            with self.assertRaisesRegex(RuntimeError, "^model provider request failed$"):
                cls(client, "test").decide("task", ())

    def test_cli_requires_explicit_runtime_permission(self):
        for provider in ("openai", "anthropic", "ollama"):
            argv = ["agent-reliability-live", "--provider", provider, "--model", "test", "--output", "never.json"]
            with patch("sys.argv", argv), redirect_stderr(StringIO()), self.assertRaises(SystemExit) as ctx:
                main()
            self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
