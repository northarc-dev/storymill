from dataclasses import replace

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

CONFIG = Config()
READY, DONE, STUCK = "agent:ready", "agent:ready-for-human", "agent:needs-human"

LABELED = Event("issue_labeled", sender="alice", number=5, label=READY)
ISSUE = IssueState(number=5, sender_can_write=True, open_agent_prs=())

WAKE = Event("pr_updated", sender="bot", number=9)
PR = PrState(
    number=9,
    is_agent=True,
    labels=frozenset(),
    sender_can_write=False,
    ci="success",
    bot_review=None,
    human_changes_requested=False,
    fix_rounds=0,
)


def fix_comment(body):
    return Event("comment", sender="alice", number=9, body=body)


# Issues


def test_ready_label_starts_implementer():
    assert decide(LABELED, ISSUE, CONFIG) == [Implement(5)]


def test_ready_label_from_user_without_write_access_is_ignored():
    assert decide(LABELED, replace(ISSUE, sender_can_write=False), CONFIG) == []


def test_other_labels_are_ignored():
    assert decide(replace(LABELED, label="bug"), ISSUE, CONFIG) == []


def test_busy_removes_label_and_explains():
    actions = decide(LABELED, replace(ISSUE, open_agent_prs=(3,)), CONFIG)
    assert actions[0] == RemoveLabel(5, READY)
    assert isinstance(actions[1], Comment) and "#3" in actions[1].body
    assert len(actions) == 2


# PRs: the automatic loop


def test_green_ci_without_bot_review_starts_review():
    assert decide(WAKE, PR, CONFIG) == [Review(9)]


def test_repo_without_ci_reviews_right_away():
    assert decide(WAKE, replace(PR, ci="none"), CONFIG) == [Review(9)]


def test_pending_ci_waits():
    assert decide(WAKE, replace(PR, ci="pending"), CONFIG) == []


def test_bot_approval_hands_over_to_human():
    state = replace(PR, bot_review="approved")
    assert decide(WAKE, state, CONFIG) == [AddLabel(9, DONE)]


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"ci": "failure"}, "ci"),
        ({"bot_review": "changes_requested"}, "review"),
        ({"human_changes_requested": True}, "review"),
    ],
)
def test_fix_triggers(change, reason):
    assert decide(WAKE, replace(PR, **change), CONFIG) == [Fix(9, reason)]


def test_red_ci_is_fixed_before_review_feedback():
    state = replace(PR, ci="failure", bot_review="changes_requested")
    assert decide(WAKE, state, CONFIG) == [Fix(9, "ci")]


def test_last_round_under_cap_still_fixes():
    state = replace(PR, bot_review="changes_requested", fix_rounds=2)
    assert decide(WAKE, state, CONFIG) == [Fix(9, "review")]


def test_cap_reached_stops_for_a_human():
    state = replace(PR, ci="failure", fix_rounds=3)
    actions = decide(WAKE, state, CONFIG)
    assert actions[0] == AddLabel(9, STUCK)
    assert isinstance(actions[1], Comment) and "/storymill fix" in actions[1].body


def test_cap_comes_from_config():
    state = replace(PR, bot_review="changes_requested", fix_rounds=1)
    assert decide(WAKE, state, Config(round_cap=1))[0] == AddLabel(9, STUCK)


@pytest.mark.parametrize("label", [DONE, STUCK])
def test_finished_prs_are_left_alone(label):
    state = replace(PR, labels=frozenset({label}), ci="failure")
    assert decide(WAKE, state, CONFIG) == []


def test_non_agent_prs_are_ignored():
    assert decide(WAKE, replace(PR, is_agent=False), CONFIG) == []


# PRs: /storymill fix


def test_fix_command_passes_the_note():
    state = replace(PR, sender_can_write=True)
    actions = decide(fix_comment("/storymill fix rename the flag"), state, CONFIG)
    assert actions == [Fix(9, "command", "rename the flag")]


def test_fix_command_without_note():
    state = replace(PR, sender_can_write=True)
    assert decide(fix_comment("/storymill fix"), state, CONFIG) == [Fix(9, "command")]


def test_fix_command_reopens_a_stopped_pr_past_the_cap():
    state = replace(PR, sender_can_write=True, labels=frozenset({STUCK}), fix_rounds=3)
    actions = decide(fix_comment("/storymill fix try again"), state, CONFIG)
    assert actions == [RemoveLabel(9, STUCK), Fix(9, "command", "try again")]


def test_fix_command_from_untrusted_user_is_ignored():
    assert decide(fix_comment("/storymill fix rm -rf"), PR, CONFIG) == []


@pytest.mark.parametrize(
    "body", ["/storymill fixed it", "please /storymill fix", "looks good"]
)
def test_other_comments_do_not_start_a_fix(body):
    state = replace(PR, sender_can_write=True)
    assert decide(fix_comment(body), state, CONFIG) == []
