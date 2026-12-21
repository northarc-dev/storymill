import pytest

from storymill.core.model import Event
from storymill.forge.github import (
    ci_status,
    commentable_lines,
    fix_rounds,
    is_agent_pr,
    latest_reviews_on,
    own_open_threads,
    parse_event,
)

BOT = "northarc-storymill[bot]"
ALICE = {"login": "alice"}


# parse_event


def test_issue_labeled():
    payload = {
        "action": "labeled",
        "sender": ALICE,
        "issue": {"number": 5},
        "label": {"name": "agent:ready"},
    }
    assert parse_event("issues", payload) == Event(
        "issue_labeled", "alice", 5, label="agent:ready"
    )


def test_issue_unlabeled_is_other():
    payload = {"action": "unlabeled", "sender": ALICE, "issue": {"number": 5}}
    assert parse_event("issues", payload).kind == "other"


@pytest.mark.parametrize(
    ("name", "kind"),
    [("pull_request", "pr_updated"), ("pull_request_review", "review")],
)
def test_pr_events(name, kind):
    payload = {"sender": ALICE, "pull_request": {"number": 9}}
    assert parse_event(name, payload) == Event(kind, "alice", 9)


def test_comment_on_pr():
    payload = {
        "sender": ALICE,
        "issue": {"number": 9, "pull_request": {}},
        "comment": {"body": "/storymill fix x"},
    }
    assert parse_event("issue_comment", payload) == Event(
        "comment", "alice", 9, body="/storymill fix x"
    )


def test_comment_on_plain_issue_is_other():
    payload = {"sender": ALICE, "issue": {"number": 5}, "comment": {"body": "hi"}}
    assert parse_event("issue_comment", payload).kind == "other"


def test_workflow_run_points_at_its_pr():
    payload = {"sender": ALICE, "workflow_run": {"pull_requests": [{"number": 9}]}}
    assert parse_event("workflow_run", payload) == Event("ci", "alice", 9)


def test_workflow_run_without_pr_has_no_number():
    payload = {"sender": ALICE, "workflow_run": {"pull_requests": []}}
    assert parse_event("workflow_run", payload).number is None


# ci_status


def run(name, status="completed", conclusion="success"):
    return {"name": name, "status": status, "conclusion": conclusion}


def test_no_ci_configured():
    assert ci_status([run("ci", conclusion="failure")], ()) == "none"


def test_all_green():
    assert ci_status([run("ci"), run("lint")], ("ci", "lint")) == "success"


def test_missing_run_is_pending():
    assert ci_status([run("ci")], ("ci", "lint")) == "pending"


def test_in_progress_is_pending():
    assert ci_status([run("ci", status="in_progress", conclusion=None)], ("ci",)) == (
        "pending"
    )


def test_any_red_is_failure_even_while_others_run():
    runs = [
        run("ci", status="queued", conclusion=None),
        run("lint", conclusion="failure"),
    ]
    assert ci_status(runs, ("ci", "lint")) == "failure"


def test_newest_run_wins_after_a_rerun():
    assert ci_status([run("ci"), run("ci", conclusion="failure")], ("ci",)) == "success"


def test_cancelled_is_not_red():
    assert ci_status([run("ci", conclusion="cancelled")], ("ci",)) == "pending"


def test_unconfigured_workflows_are_ignored():
    assert ci_status([run("ci"), run("deploy", conclusion="failure")], ("ci",)) == (
        "success"
    )


# latest_reviews_on


def review(user, state, commit="head"):
    return {"user": {"login": user}, "state": state, "commit_id": commit}


def test_last_verdict_on_head_per_reviewer():
    reviews = [
        review("alice", "CHANGES_REQUESTED"),
        review("alice", "APPROVED"),
        review(BOT, "CHANGES_REQUESTED", commit="old"),
        review(BOT, "COMMENTED"),
    ]
    assert latest_reviews_on(reviews, "head") == {"alice": "APPROVED"}


# fix_rounds


def commit(login):
    return {"author": {"login": login} if login else None}


@pytest.mark.parametrize(
    ("authors", "rounds"),
    [
        ([], 0),
        ([BOT], 0),
        ([BOT, BOT, BOT], 2),
        ([BOT, "alice", BOT], 1),
        ([BOT, None], 0),  # commit with an email GitHub cannot map to a user
    ],
)
def test_fix_rounds(authors, rounds):
    assert fix_rounds([commit(a) for a in authors], BOT) == rounds


# is_agent_pr


def pr(ref, repo):
    return {"head": {"ref": ref, "repo": {"full_name": repo} if repo else None}}


@pytest.mark.parametrize(
    ("ref", "repo", "expected"),
    [
        ("agent/5-x", "o/r", True),
        ("feature/x", "o/r", False),
        ("agent/5-x", "stranger/r", False),
        ("agent/5-x", None, False),  # fork that was deleted
    ],
)
def test_is_agent_pr(ref, repo, expected):
    assert is_agent_pr(pr(ref, repo), "o/r") is expected


# commentable_lines


def test_commentable_lines_follow_the_new_side_of_hunks():
    patch = (
        "@@ -1,3 +1,4 @@\n"
        " keep\n"  # 1
        "-gone\n"
        "+new\n"  # 2
        "+new\n"  # 3
        " keep\n"  # 4
        "@@ -20,2 +21,2 @@ def f():\n"
        " x\n"  # 21
        "+y\n"  # 22
        "\\ No newline at end of file"
    )
    files = [{"filename": "a.py", "patch": patch}, {"filename": "img.png"}]
    assert commentable_lines(files) == {"a.py": {1, 2, 3, 4, 21, 22}, "img.png": set()}


def test_single_line_hunk_header():
    files = [{"filename": "a.py", "patch": "@@ -0,0 +1 @@\n+only"}]
    assert commentable_lines(files) == {"a.py": {1}}


# own_open_threads


def thread(id, author, resolved=False):
    nodes = [{"author": {"login": author} if author else None}] if author != "" else []
    return {"id": id, "isResolved": resolved, "comments": {"nodes": nodes}}


def test_own_open_threads():
    threads = [
        thread("mine", "northarc-storymill-reviewer"),
        thread("done", "northarc-storymill-reviewer", resolved=True),
        thread("human", "alice"),
        thread("ghost", None),  # deleted account
        thread("empty", ""),
    ]
    assert own_open_threads(threads, "northarc-storymill-reviewer[bot]") == ["mine"]
