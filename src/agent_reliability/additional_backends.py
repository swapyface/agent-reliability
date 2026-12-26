"""Optional Anthropic and local Ollama adapters; zero requests on import."""
from dataclasses import dataclass
from typing import Any
from .action_contract import (ACTION_SCHEMA, CONSTRAINED_ACTION_SCHEMA, INSTRUCTIONS, parse_action,
                              parse_json_action, task_payload)
from .model_harness import Action, Observation


@dataclass
class BudgetedBackend:
    client: Any
    model: str
    max_output_tokens: int = 512
    max_calls: int = 8
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    def _consume_call(self):
        if min(self.max_output_tokens, self.max_calls) < 1:
            raise ValueError("positive model budgets required")
        if self.calls >= self.max_calls:
            raise RuntimeError("model call budget exhausted")
        self.calls += 1


@dataclass
class AnthropicBackend(BudgetedBackend):
    def decide(self, task: str, history: tuple[Observation, ...]) -> Action:
        self._consume_call()
        try:
            response = self.client.messages.create(
                model=self.model, max_tokens=self.max_output_tokens, system=INSTRUCTIONS,
                messages=[{"role": "user", "content": task_payload(task, history)}],
                tools=[{"name": "agent_action", "description": "Propose one simulated agent action",
                        "input_schema": ACTION_SCHEMA}],
                tool_choice={"type": "tool", "name": "agent_action", "disable_parallel_tool_use": True},
            )
        except Exception as exc:
            raise RuntimeError("model provider request failed") from exc
        usage = getattr(response, "usage", None)
        self.input_tokens += getattr(usage, "input_tokens", 0) or 0
        self.output_tokens += getattr(usage, "output_tokens", 0) or 0
        if getattr(response, "stop_reason", None) != "tool_use":
            raise RuntimeError("model response incomplete or missing action")
        blocks = [block for block in (getattr(response, "content", None) or []) if getattr(block, "type", None) == "tool_use"]
        if len(blocks) != 1 or getattr(blocks[0], "name", None) != "agent_action":
            raise ValueError("expected exactly one agent action")
        return parse_action(getattr(blocks[0], "input", None))


@dataclass
class OllamaBackend(BudgetedBackend):
    constrain_cents: bool = False

    def decide(self, task: str, history: tuple[Observation, ...]) -> Action:
        if "cloud" in self.model.lower():
            raise ValueError("select a locally hosted model, not a cloud-tagged model")
        self._consume_call()
        try:
            response = self.client.chat(
                model=self.model,
                messages=[{"role": "system", "content": INSTRUCTIONS},
                          {"role": "user", "content": task_payload(task, history)}],
                format=CONSTRAINED_ACTION_SCHEMA if self.constrain_cents else ACTION_SCHEMA, stream=False,
                options={"num_predict": self.max_output_tokens},
            )
        except Exception as exc:
            raise RuntimeError("model provider request failed") from exc
        self.input_tokens += getattr(response, "prompt_eval_count", 0) or 0
        self.output_tokens += getattr(response, "eval_count", 0) or 0
        if not getattr(response, "done", False) or getattr(response, "done_reason", None) == "length":
            raise RuntimeError("model response incomplete")
        return parse_json_action(getattr(getattr(response, "message", None), "content", None))
