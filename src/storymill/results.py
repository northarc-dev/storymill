"""What each role writes to result.json. Agent output is untrusted: anything
malformed is rejected, and errors never echo the agent's text."""

from typing import Annotated, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field

NonBlank = Annotated[str, Field(pattern=r"\S")]


class Result(BaseModel):
    model_config = ConfigDict(strict=True, frozen=True, hide_input_in_errors=True)


class RoleResult(Result):
    role: ClassVar[str]


class ImplementResult(RoleResult):
    role = "implement"
    summary: NonBlank


class FixResult(RoleResult):
    role = "fix"
    summary: NonBlank


class Finding(Result):
    severity: Literal["blocking", "nit"]
    file: NonBlank
    line: Annotated[int, Field(ge=1)]
    body: NonBlank


class EarlierStatus(Result):
    id: str
    status: Literal["fixed", "still-open", "obsolete", "withdrawn", "dismissed"]
    reason: NonBlank


class ReviewResult(RoleResult):
    role = "review"
    earlier: list[EarlierStatus] = []  # a finding left out counts as still-open
    findings: list[Finding]
