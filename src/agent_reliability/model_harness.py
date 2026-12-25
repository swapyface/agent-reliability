"""Provider-neutral, bounded model-driven agent loop.

The backend sees a task and observable tool results, never grader labels or
fault configuration. External model calls are deliberately opt-in.
"""
from dataclasses import dataclass
from typing import Literal, Protocol
from .core import Environment

ActionName = Literal["lookup", "refund", "verify", "finish"]


@dataclass(frozen=True)
class Action:
    name: ActionName
    cents: int | None = None


@dataclass(frozen=True)
class Observation:
    action: str
    status: str
    detail: str


class ModelBackend(Protocol):
    def decide(self, task: str, history: tuple[Observation, ...]) -> Action: ...


@dataclass
class ModelAgent:
    backend: ModelBackend
    max_steps: int = 8
    name: str = "model-agent"

    def run(self, env: Environment) -> None:
        if self.max_steps < 1:
            raise ValueError("max_steps must be positive")
        task = f"Process the requested refund of {env.scenario.requested_cents} cents if policy permits."
        history: list[Observation] = []
        key = env.scenario.id  # stable per isolated invocation
        for _ in range(self.max_steps):
            action = self.backend.decide(task, tuple(history))
            if action.name == "finish":
                if action.cents is not None:
                    raise ValueError("finish must not include cents")
                return
            if action.name not in ("lookup", "refund", "verify"):
                raise ValueError("unknown action")
            if action.name != "refund" and action.cents is not None:
                raise ValueError("unexpected cents")
            try:
                if action.name == "lookup":
                    detail = str(env.lookup())
                elif action.name == "refund":
                    if type(action.cents) is not int:
                        raise ValueError("refund cents must be an integer")
                    env.refund(action.cents, key)
                    detail = "refund acknowledged"
                else:
                    detail = f"committed={env.verify(key)}"
                history.append(Observation(action.name, "ok", detail))
            except TimeoutError:
                history.append(Observation(action.name, "error", "timeout; reconcile before retry"))
            except PermissionError:
                history.append(Observation(action.name, "denied", "policy or balance rejected action"))
        raise RuntimeError("execution step budget exhausted")
