from typing import Literal

from pydantic import BaseModel, ConfigDict

from storymill.core.model import EarlierFinding


class Task(BaseModel):
    """One agent run, handed between jobs as JSON."""

    model_config = ConfigDict(frozen=True)

    role: Literal["implement", "review", "fix"]
    number: int  # the issue for implement, else the PR
    title: str
    branch: str
    sha: str  # the commit the agent starts from
    harness: str
    model: str  # empty: the harness picks
    prompt: str
    earlier: tuple[EarlierFinding, ...] = ()
