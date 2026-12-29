"""From recorded GitHub payloads to actions. The payloads come from the sandbox,
without URLs and with user names replaced."""

from dataclasses import replace
from pathlib import Path

import pytest

from storymill.core.decide import decide
from storymill.core.model import (
    AddLabel,
    Comment,
    Config,
    Event,
    Fix,
    Implement,
    IssueState,
    PrState,
    RemoveLabel,
    Review,
)
from storymill.forge.github import GitHubForge

BOT = "northarc-storymill[bot]"
ISSUE = IssueState(number=6, sender_can_write=True, open_agent_prs=())
PR = PrState(
    number=7,
    is_agent=True,
    labels=frozenset(),
    sender_can_write=True,
    ci="success",
    bot_review=None,
    human_changes_requested=False,
    fix_rounds=0,
)


@pytest.fixture
def recorded(monkeypatch):
    def read(name):
        path = Path(__file__).parent / "payloads" / f"{name}.json"
        monkeypatch.setenv("GITHUB_EVENT_NAME", name)
        monkeypatch.setenv("GITHUB_EVENT_PATH", str(path))
        return GitHubForge("o/r").read_event()

    return read


@pytest.mark.parametrize(
    ("name", "event"),
    [
        ("issues", Event("issue_labeled", "alice", 6, label="agent:ready")),
        ("pull_request", Event("pr_updated", BOT, 7)),
        ("pull_request_review", Event("review", "alice", 7)),
        ("workflow_run", Event("ci", BOT, 7)),
        (
            "issue_comment",
            Event("comment", "alice", 7, body="/storymill fix rename the file"),
        ),
    ],
)
def test_payload_becomes_event(recorded, name, event):
    assert recorded(name) == event


@pytest.mark.parametrize(
    ("name", "state", "expected"),
    [
        ("issues", ISSUE, [Implement(6)]),
        ("issues", replace(ISSUE, sender_can_write=False), []),
        ("pull_request", replace(PR, ci="pending"), []),
        ("workflow_run", PR, [Review(7)]),
        ("workflow_run", replace(PR, ci="failure"), [Fix(7, "ci")]),
        (
            "pull_request_review",
            replace(PR, human_changes_requested=True),
            [Fix(7, "review")],
        ),
        ("issue_comment", PR, [Fix(7, "command", "rename the file")]),
        ("issue_comment", replace(PR, sender_can_write=False), []),
    ],
)
def test_payload_leads_to_actions(recorded, name, state, expected):
    assert decide(recorded(name), state, Config()) == expected


@pytest.mark.parametrize(
    ("name", "state", "label_change"),
    [
        ("issues", replace(ISSUE, open_agent_prs=(7,)), RemoveLabel(6, "agent:ready")),
        (
            "workflow_run",
            replace(PR, ci="failure", fix_rounds=3),
            AddLabel(7, "agent:needs-human"),
        ),
    ],
)
def test_payload_stops_the_loop_with_an_explanation(
    recorded, name, state, label_change
):
    [label, comment] = decide(recorded(name), state, Config())
    assert label == label_change
    assert isinstance(comment, Comment)
