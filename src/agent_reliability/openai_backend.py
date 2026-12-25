"""Opt-in OpenAI Responses adapter. No SDK import or external call by default."""
from dataclasses import dataclass
from typing import Any
from .model_harness import Action, Observation

from .action_contract import ACTION_SCHEMA, INSTRUCTIONS, parse_json_action, task_payload


@dataclass
class OpenAIBackend:
    client: Any
    model: str
    max_output_tokens: int = 512
    max_calls: int = 8
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0

    def decide(self, task: str, history: tuple[Observation, ...]) -> Action:
        if self.max_calls < 1 or self.max_output_tokens < 1:
            raise ValueError("positive model budgets required")
        if self.calls >= self.max_calls:
            raise RuntimeError("model call budget exhausted")
        self.calls += 1
        try:
            response = self.client.responses.create(
                model=self.model,
                instructions=INSTRUCTIONS,
                input=task_payload(task, history),
                max_output_tokens=self.max_output_tokens,
                store=False,
                text={"format": {"type": "json_schema", "name": "agent_action",
                                 "strict": True, "schema": ACTION_SCHEMA}},
            )
        except Exception as exc:
            # Do not include provider payloads, credentials or request contents in traces.
            raise RuntimeError("model provider request failed") from exc
        usage = getattr(response, "usage", None)
        self.input_tokens += getattr(usage, "input_tokens", 0) or 0
        self.output_tokens += getattr(usage, "output_tokens", 0) or 0
        if getattr(response, "status", None) != "completed":
            raise RuntimeError("model response incomplete")
        return parse_json_action(getattr(response, "output_text", None))
