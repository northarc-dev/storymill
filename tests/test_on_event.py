from dataclasses import replace

import pytest
from fake_forge import FakeForge

from storymill.core.model import (
    Config,
    EarlierFinding,
    Event,
    IssueState,
    PrState,
    Role,
)
from storymill.on_event import branch_name, on_event

LABELED = Event("issue_labeled", "alice", 5, label="agent:ready")
WAKE = Event("pr_updated", "bot", 9)
HEAD = ("agent/5-x", "headsha")


PR = PrState(
    number=9,
    is_agent=True,
    labels=frozenset(),
    sender_can_write=False,
    ci="none",
    bot_review=None,
    human_changes_requested=False,
    fix_rounds=0,
)


def test_ready_issue_starts_the_implementer_from_the_base():
    forge = FakeForge(issues={5: IssueState(5, True, ())})
    task = on_event(LABELED, forge, Config(), "basesha")
    assert task and (task.role, task.number, task.sha) == ("implement", 5, "basesha")
    assert task.branch == "agent/5-issue-5"
    assert "Issue 5" in task.prompt


def test_unreviewed_pr_starts_the_reviewer_on_its_head():
    finding = EarlierFinding("T1", "nit", "a.py", 3, "Naming.")
    forge = FakeForge(prs={9: PR}, heads={9: HEAD}, earlier=[finding])
    task = on_event(WAKE, forge, Config(), "basesha")
    assert task and (task.role, task.number, task.sha) == ("review", 9, "headsha")
    assert task.earlier == (finding,)
    assert "Naming." in task.prompt
    assert "Issue 5" in task.prompt and "basesha" in task.prompt


def test_requested_changes_start_the_fixer_on_its_head():
    state = replace(PR, bot_review="changes_requested")
    forge = FakeForge(prs={9: state}, heads={9: HEAD}, requests=["bob: Split."])
    task = on_event(WAKE, forge, Config(), "basesha")
    assert task and (task.role, task.branch, task.sha) == ("fix", *HEAD)
    assert "Split." in task.prompt and "Issue 5" in task.prompt


def test_agent_branch_without_an_issue_number_still_works():
    forge = FakeForge(prs={9: PR}, heads={9: ("agent/by-hand", "headsha")})
    task = on_event(WAKE, forge, Config(), "basesha")
    assert task and task.role == "review"


def test_approved_pr_is_labeled_without_an_agent():
    forge = FakeForge(prs={9: replace(PR, bot_review="approved")})
    assert on_event(WAKE, forge, Config(), "basesha") is None
    assert forge.labels == {9: {"agent:ready-for-human"}}


def test_event_about_no_issue_or_pr_does_nothing():
    assert on_event(Event("ci", "bot"), FakeForge(), Config(), "basesha") is None


def test_each_role_uses_its_own_harness_and_model():
    config = Config(roles={"review": Role(harness="other", model="m")})
    forge = FakeForge(prs={9: PR}, heads={9: HEAD})
    task = on_event(WAKE, forge, config, "basesha")
    assert task and (task.harness, task.model) == ("other", "m")


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("Add a login page", "agent/7-add-a-login-page"),
        ("Fix: crash on `--help`!", "agent/7-fix-crash-on-help"),
        ("!!!", "agent/7"),
        ("x" * 39 + " yyyy", "agent/7-" + "x" * 39),
    ],
)
def test_branch_name(title, expected):
    assert branch_name(7, title) == expected
