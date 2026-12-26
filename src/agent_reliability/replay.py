"""Strict, offline decision recording and replay for synthetic/mock experiments."""
from dataclasses import asdict, dataclass, field
from decimal import Decimal
import hashlib
import json
import math
import time
from .action_contract import parse_action, task_payload
from .model_harness import Action, ModelBackend, Observation


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate tape JSON field")
        result[key] = value
    return result


def _reject_constant(value):
    raise ValueError("nonfinite tape JSON value")


class BudgetExceeded(RuntimeError):
    """An action was withheld because the configured experiment budget was exhausted."""


class ReplayMismatch(RuntimeError):
    """Recorded input or tape length did not match execution."""


@dataclass(frozen=True)
class Usage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    elapsed_ms: float = 0.0
    known_tokens: bool = True

    def plus(self, other: "Usage") -> "Usage":
        return Usage(self.calls + other.calls, self.input_tokens + other.input_tokens,
                     self.output_tokens + other.output_tokens, self.elapsed_ms + other.elapsed_ms,
                     self.known_tokens and other.known_tokens)


@dataclass(frozen=True)
class Price:
    """Explicit hypothetical USD per million tokens. Never fetched from a provider."""
    input_per_million: str
    output_per_million: str

    def __post_init__(self):
        for amount in (self.input_per_million, self.output_per_million):
            value = Decimal(amount)
            if not value.is_finite() or value < 0:
                raise ValueError("rates must be finite and nonnegative")

    def estimate(self, usage: Usage) -> Decimal | None:
        if not usage.known_tokens:
            return None
        return (Decimal(self.input_per_million) * usage.input_tokens
                + Decimal(self.output_per_million) * usage.output_tokens) / 1_000_000


@dataclass(frozen=True)
class Budget:
    max_calls: int = 8
    max_input_tokens: int | None = None
    max_output_tokens: int | None = None
    max_elapsed_ms: float | None = None
    max_estimated_usd: str | None = None

    def __post_init__(self):
        if type(self.max_calls) is not int or self.max_calls < 1:
            raise ValueError("positive call budget required")
        for value in (self.max_input_tokens, self.max_output_tokens):
            if value is not None and (type(value) is not int or value < 0):
                raise ValueError("token budgets must be nonnegative integers")
        if self.max_elapsed_ms is not None and (
            not math.isfinite(self.max_elapsed_ms) or self.max_elapsed_ms < 0
        ):
            raise ValueError("elapsed budget must be finite and nonnegative")
        if self.max_estimated_usd is not None:
            cost = Decimal(self.max_estimated_usd)
            if not cost.is_finite() or cost < 0:
                raise ValueError("cost budget must be finite and nonnegative")

    def check(self, usage: Usage, price: Price | None, before_call=False):
        if usage.calls > self.max_calls or (before_call and usage.calls >= self.max_calls):
            raise BudgetExceeded("call budget exhausted")
        if not usage.known_tokens and any(v is not None for v in (
            self.max_input_tokens, self.max_output_tokens, self.max_estimated_usd
        )):
            raise BudgetExceeded("usage unknown; token/cost budget cannot be verified")
        if self.max_input_tokens is not None and usage.input_tokens > self.max_input_tokens:
            raise BudgetExceeded("input token budget exceeded")
        if self.max_output_tokens is not None and usage.output_tokens > self.max_output_tokens:
            raise BudgetExceeded("output token budget exceeded")
        if self.max_elapsed_ms is not None and usage.elapsed_ms > self.max_elapsed_ms:
            raise BudgetExceeded("elapsed budget exceeded")
        if self.max_estimated_usd is not None:
            estimate = price.estimate(usage) if price else None
            if estimate is None or estimate > Decimal(self.max_estimated_usd):
                raise BudgetExceeded("estimated cost unavailable or exceeds budget")


def fingerprint(task: str, history: tuple[Observation, ...]) -> str:
    return hashlib.sha256(task_payload(task, history).encode()).hexdigest()


@dataclass(frozen=True)
class DecisionRecord:
    input_sha256: str
    action: dict | None
    error: str | None
    usage: Usage


@dataclass
class Tape:
    source: str
    records: list[DecisionRecord] = field(default_factory=list)

    def __post_init__(self):
        if self.source not in ("synthetic", "mock"):
            raise ValueError("only synthetic or mocked recording is supported")

    def to_json(self) -> str:
        return json.dumps({"schema_version": 1, "source": self.source,
                           "records": [asdict(r) for r in self.records]}, sort_keys=True, allow_nan=False)

    @classmethod
    def from_json(cls, raw: str) -> "Tape":
        obj = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        if not isinstance(obj, dict) or set(obj) != {"schema_version", "source", "records"} or type(obj["schema_version"]) is not int or obj["schema_version"] != 1:
            raise ValueError("invalid tape schema")
        tape = cls(obj["source"])
        if not isinstance(obj["records"], list):
            raise ValueError("invalid records")
        for r in obj["records"]:
            if not isinstance(r, dict) or set(r) != {"input_sha256", "action", "error", "usage"}:
                raise ValueError("invalid record")
            digest = r["input_sha256"]
            if not isinstance(digest, str) or len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
                raise ValueError("invalid input digest")
            if (r["action"] is None) == (r["error"] is None):
                raise ValueError("exactly one action or error required")
            if r["action"] is not None:
                parse_action(r["action"])
            if r["error"] not in (None, "ValueError", "RuntimeError", "TimeoutError", "BudgetExceeded"):
                raise ValueError("invalid recorded error")
            if not isinstance(r["usage"], dict) or set(r["usage"]) != set(asdict(Usage())):
                raise ValueError("invalid usage fields")
            usage = Usage(**r["usage"])
            if (type(usage.calls) is not int or usage.calls not in (0, 1)
                or (usage.calls == 0 and (r["error"] != "BudgetExceeded" or usage != Usage())) or type(usage.known_tokens) is not bool
                or any(type(v) is not int or v < 0 for v in (usage.input_tokens, usage.output_tokens))
                or type(usage.elapsed_ms) not in (int, float) or not math.isfinite(usage.elapsed_ms) or usage.elapsed_ms < 0
                or (not usage.known_tokens and (usage.input_tokens or usage.output_tokens))):
                raise ValueError("invalid usage")
            tape.records.append(DecisionRecord(digest, r["action"], r["error"], usage))
        return tape


def _tokens(backend):
    values = (getattr(backend, "input_tokens", None), getattr(backend, "output_tokens", None))
    return values if all(type(v) is int and v >= 0 for v in values) else None


@dataclass
class RecordingBackend:
    backend: ModelBackend
    tape: Tape
    budget: Budget = field(default_factory=Budget)
    price: Price | None = None
    usage: Usage = field(default_factory=Usage)

    def decide(self, task: str, history: tuple[Observation, ...]) -> Action:
        try:
            self.budget.check(self.usage, self.price, before_call=True)
        except BudgetExceeded:
            self.tape.records.append(DecisionRecord(fingerprint(task, history), None, "BudgetExceeded", Usage()))
            _raise_recorded("BudgetExceeded")
        before = _tokens(self.backend)
        start = time.perf_counter()
        action = None
        error = None
        try:
            result = self.backend.decide(task, history)
            if not isinstance(result, Action):
                raise ValueError("invalid action")
            action = asdict(parse_action(asdict(result)))
        except (ValueError, RuntimeError, TimeoutError) as exc:
            error = "TimeoutError" if isinstance(exc, TimeoutError) else "ValueError" if isinstance(exc, ValueError) else "RuntimeError"
        after = _tokens(self.backend)
        known = before is not None and after is not None and all(x >= y for x, y in zip(after, before))
        usage = Usage(1, after[0]-before[0] if known else 0, after[1]-before[1] if known else 0,
                      (time.perf_counter()-start)*1000, known)
        self.usage = self.usage.plus(usage)
        try:
            self.budget.check(self.usage, self.price)
        except BudgetExceeded:
            action, error = None, "BudgetExceeded"
        self.tape.records.append(DecisionRecord(fingerprint(task, history), action, error, usage))
        if error:
            _raise_recorded(error)
        return parse_action(action)


def _raise_recorded(error: str):
    cls = {"ValueError": ValueError, "RuntimeError": RuntimeError,
           "TimeoutError": TimeoutError, "BudgetExceeded": BudgetExceeded}[error]
    raise cls("recorded backend failure")


@dataclass
class ReplayBackend:
    tape: Tape
    position: int = 0
    mismatch: bool = field(default=False, init=False)
    usage: Usage = field(default_factory=Usage)

    def __post_init__(self):
        # Validate and detach from caller-owned mutable tape objects.
        self.tape = Tape.from_json(self.tape.to_json())
        if self.position != 0 or self.usage != Usage():
            raise ValueError("replay must start from an unused tape")

    def decide(self, task: str, history: tuple[Observation, ...]) -> Action:
        if self.mismatch or self.position >= len(self.tape.records):
            self.mismatch = True
            raise ReplayMismatch("decision tape exhausted")
        record = self.tape.records[self.position]
        if record.input_sha256 != fingerprint(task, history):
            self.mismatch = True
            raise ReplayMismatch("decision input differs from recorded history")
        self.position += 1
        self.usage = self.usage.plus(record.usage)
        if record.error:
            _raise_recorded(record.error)
        return parse_action(record.action)

    def assert_consumed(self):
        if self.mismatch or self.position != len(self.tape.records):
            raise ReplayMismatch("decision tape has unused records")

