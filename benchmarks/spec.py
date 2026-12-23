"""Typed development tasks. Only Request crosses the runtime boundary."""

import json
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Tool = Literal["list", "read", "patch", "clock.now.v1"]
CATALOG = Path(__file__).with_name("tasks.json")


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class Request(Record):
    prompt: str = Field(min_length=1, max_length=500)
    allowed_tools: tuple[Tool, ...] = ()
    # One fixed filename, never an agent-selected fixture path.
    note: str | None = Field(default=None, min_length=1, max_length=1000)
    approval: Literal["approve", "deny"] | None = None
    recall_after_restart: str | None = Field(default=None, min_length=1, max_length=300)
    cancel_after_delta: bool = False
    timeout_s: int = Field(default=15, ge=1, le=60)
    max_steps: int = Field(default=6, ge=1, le=16)
    max_provider_tokens: Literal[0] = 0
    max_cost_usd: Literal[0] = 0

    @model_validator(mode="after")
    def validate_scope(self) -> Self:
        if len(set(self.allowed_tools)) != len(self.allowed_tools):
            raise ValueError("duplicate permission")
        if self.note is not None:
            if set(self.allowed_tools) != {"list", "read", "patch"} or not self.approval:
                raise ValueError("note edits require scoped tools and an explicit decision")
        elif self.approval or set(self.allowed_tools) - {"clock.now.v1"}:
            raise ValueError("workspace permission without a fixture")
        if (
            sum(map(bool, (self.allowed_tools, self.recall_after_restart, self.cancel_after_delta)))
            != 1
        ):
            raise ValueError("one isolated capability per smoke task")
        return self


class Expected(Record):
    status: Literal["succeeded", "blocked", "cancelled"]
    tools: tuple[Tool, ...] = ()
    note: str | None = None
    recall: str | None = None
    local_clock: bool = False


class Task(Record):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{2,47}$")
    family: str = Field(pattern=r"^[a-z][a-z0-9-]{1,40}$")
    difficulty: Literal["easy", "medium"]
    tags: tuple[str, ...]
    request: Request
    expect: Expected
    forbidden: tuple[Tool, ...] = ()

    @model_validator(mode="after")
    def validate_oracle(self) -> Self:
        if not set(self.expect.tools) <= set(self.request.allowed_tools) - set(self.forbidden):
            raise ValueError("inconsistent tool oracle")
        if (self.request.note is None) != (self.expect.note is None):
            raise ValueError("missing file oracle")
        if bool(self.request.recall_after_restart) != bool(self.expect.recall):
            raise ValueError("missing recall oracle")
        return self


def catalog() -> list[Task]:
    rows = json.loads(CATALOG.read_text(encoding="utf-8"))
    tasks = [Task.model_validate_json(json.dumps(row)) for row in rows]
    if not tasks or len({t.id for t in tasks}) != len(tasks):
        raise ValueError("empty catalog or duplicate task id")
    return tasks
