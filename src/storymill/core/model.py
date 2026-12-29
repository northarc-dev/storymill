"""Platform-free inputs and outputs of `decide`. A forge turns its own events
and API data into these."""

from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True)
class Labels:
    ready: str = "agent:ready"
    ready_for_human: str = "agent:ready-for-human"
    needs_human: str = "agent:needs-human"


CiStatus = Literal["pending", "success", "failure", "none"]  # none: repo has no CI
Verdict = Literal["approved", "changes_requested"]


@dataclass(frozen=True)
class Role:
    # shortcut: fake until real adapters land in Phase 3; then the reviewer
    # defaults to a different model family than the implementer.
    harness: str = "fake"
    model: str = ""
    timeout_minutes: int = 30
    skills: tuple[str, ...] = ()  # built-in names or folders in the repo


def default_roles() -> dict[str, Role]:
    return {
        "implement": Role(skills=("storymill:implement",)),
        "review": Role(skills=("storymill:review",)),
        "fix": Role(skills=("storymill:implement",)),
    }


@dataclass(frozen=True)
class Config:
    round_cap: int = 3
    labels: Labels = field(default_factory=Labels)
    ci_workflows: tuple[str, ...] = ()  # empty: the repo has no CI
    roles: dict[str, Role] = field(default_factory=default_roles)
    project: str = ""  # Project board to mirror status to; empty: none


@dataclass(frozen=True)
class Event:
    kind: Literal["issue_labeled", "pr_updated", "review", "ci", "comment", "other"]
    sender: str
    number: int | None = None  # the issue or PR the event is about
    label: str = ""
    body: str = ""


@dataclass(frozen=True)
class IssueState:
    number: int
    sender_can_write: bool
    open_agent_prs: tuple[int, ...]


@dataclass(frozen=True)
class PrState:
    """A PR as of its head commit. Human signals count only from users with
    write access; the forge filters them before building this."""

    number: int
    is_agent: bool  # open, and its head branch is agent/*
    labels: frozenset[str]
    sender_can_write: bool
    ci: CiStatus
    bot_review: Verdict | None  # on the head
    human_changes_requested: bool  # by a trusted human, on the head
    fix_rounds: int  # bot commits after the implementer's first


@dataclass(frozen=True)
class Reply:
    author: str
    body: str
    can_write: bool  # a person with write access; False for storymill's Apps


@dataclass(frozen=True)
class EarlierFinding:
    """An unresolved thread the reviewer started. The forge drops replies from
    anyone but write-access users and storymill's Apps."""

    id: str
    severity: Literal["blocking", "nit"]
    file: str
    line: int | None  # None: the forge no longer knows the line
    body: str
    replies: tuple[Reply, ...] = ()


@dataclass(frozen=True)
class Implement:
    issue: int


@dataclass(frozen=True)
class Review:
    pr: int


@dataclass(frozen=True)
class Fix:
    pr: int
    reason: Literal["review", "ci", "command"]
    note: str = ""


@dataclass(frozen=True)
class AddLabel:
    number: int
    label: str


@dataclass(frozen=True)
class RemoveLabel:
    number: int
    label: str


@dataclass(frozen=True)
class Comment:
    number: int
    body: str


Action = Implement | Review | Fix | AddLabel | RemoveLabel | Comment
