"""Data contracts. Everything read from disk is validated here."""

from collections.abc import Callable
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Frozen(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Contains(Frozen):
    kind: Literal["contains"]
    values: tuple[str, ...]


class NotContains(Frozen):
    kind: Literal["not_contains"]
    values: tuple[str, ...]


class JsonFields(Frozen):
    """The output must be a JSON object holding exactly these values."""

    kind: Literal["json_fields"]
    fields: dict[str, Any]


class ToolCalled(Frozen):
    """Expected tools, in order. An empty tuple means no tool may be called."""

    kind: Literal["tool_called"]
    names: tuple[str, ...]


class Rubric(Frozen):
    """Needs an LLM judge."""

    kind: Literal["rubric"]
    criteria: str


Check = Annotated[
    Contains | NotContains | JsonFields | ToolCalled | Rubric, Field(discriminator="kind")
]


class Case(Frozen):
    id: str
    input: str
    checks: tuple[Check, ...] = Field(min_length=1)


class Output(Frozen):
    """What the system under test returns for one input."""

    text: str
    tools: tuple[str, ...] = ()
    cost_usd: float = Field(default=0.0, ge=0)


class CaseResult(Frozen):
    id: str
    pass_rate: float
    failures: tuple[str, ...]


class Report(Frozen):
    runs: int
    pass_rate: float
    stdev: float
    p95_latency_ms: float
    cost_usd: float
    cases: tuple[CaseResult, ...]


Target = Callable[[str], Output]
"""The system under test."""

Judge = Callable[[str, str, str], bool]
"""(criteria, input, output) -> verdict."""
