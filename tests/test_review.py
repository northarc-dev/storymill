import pytest
from fake_forge import FakeForge

from storymill.core.model import EarlierFinding, Reply
from storymill.results import EarlierStatus, Finding, ReviewResult
from storymill.review import InvalidReview, build_review, close_settled, post_review


def new(severity="blocking", file="a.py", line=3, body="Bug."):
    return Finding(severity=severity, file=file, line=line, body=body)


def old(id="T1", severity="blocking", *replies):
    return EarlierFinding(id, severity, "a.py", 3, "Old bug.", replies)


def status(status, id="T1"):
    return EarlierStatus(id=id, status=status, reason="Because.")


def review(earlier, statuses=(), findings=()):
    """Close threads and post a review; return its event and the closed threads."""
    forge = FakeForge(diff_lines=DIFF)
    result = ReviewResult(earlier=list(statuses), findings=list(findings))
    close_settled(forge, result, earlier)
    event = post_review(forge, 9, "abc", result, earlier)
    assert [(r["pr"], r["commit"], r["event"]) for r in forge.reviews] == [
        (9, "abc", event)
    ]
    return event, forge.closed_threads


DIFF = {"a.py": {3, 4}}


def test_blocking_finding_requests_changes_inline():
    event, body, comments = build_review([new("blocking", "a.py", 3, "Bug.")], DIFF, [])
    assert event == "REQUEST_CHANGES"
    assert "Changes requested" in body
    assert comments == [
        {"path": "a.py", "line": 3, "side": "RIGHT", "body": "**blocking**: Bug."}
    ]


def test_only_nits_approve():
    event, body, comments = build_review([new("nit", "a.py", 4, "Name.")], DIFF, [])
    assert event == "APPROVE"
    assert "Approved" in body
    assert len(comments) == 1


def test_no_findings_approve():
    assert build_review([], DIFF, [])[0] == "APPROVE"


@pytest.mark.parametrize(("file", "line"), [("a.py", 99), ("other.py", 3)])
def test_findings_outside_the_diff_go_in_the_body(file, line):
    event, body, comments = build_review(
        [new("blocking", file, line, "Bug.")], DIFF, []
    )
    assert event == "REQUEST_CHANGES"
    assert comments == []
    assert f"`{file}:{line}`" in body and "Bug." in body


@pytest.mark.parametrize("closing", ["fixed", "obsolete", "withdrawn"])
def test_closed_finding_gets_a_reply_and_stops_blocking(closing):
    assert review([old()], [status(closing)]) == (
        "APPROVE",
        {"T1": f"{closing.capitalize()}: Because."},
    )


@pytest.mark.parametrize("statuses", [[], [status("still-open")]])
def test_open_blocking_finding_keeps_blocking_without_a_reply(statuses):
    assert review([old()], statuses) == ("REQUEST_CHANGES", {})


def test_open_nit_does_not_block():
    assert review([old(severity="nit")]) == ("APPROVE", {})


def test_new_blocking_finding_blocks_after_the_old_one_is_fixed():
    event, closed = review([old()], [status("fixed")], [new()])
    assert event == "REQUEST_CHANGES" and list(closed) == ["T1"]


def test_each_finding_is_settled_on_its_own():
    event, closed = review([old("T1"), old("T2")], [status("fixed", "T1")])
    assert event == "REQUEST_CHANGES" and list(closed) == ["T1"]


def test_dismissal_counts_when_a_writer_replied():
    finding = old("T1", "blocking", Reply("alice", "Intended.", can_write=True))
    assert review([finding], [status("dismissed")]) == (
        "APPROVE",
        {"T1": "Dismissed: Because."},
    )


@pytest.mark.parametrize(
    "replies", [[], [Reply("northarc-storymill[bot]", "No.", can_write=False)]]
)
def test_dismissal_without_a_writer_reply_stays_open(replies):
    finding = old("T1", "blocking", *replies)
    assert review([finding], [status("dismissed")]) == ("REQUEST_CHANGES", {})


@pytest.mark.parametrize(
    "statuses",
    [
        [status("fixed"), status("fixed", "made-up")],
        [status("fixed"), status("still-open")],  # contradicts itself
    ],
)
def test_invalid_statuses_write_nothing(statuses):
    forge = FakeForge(diff_lines=DIFF)
    result = ReviewResult(earlier=statuses, findings=[])
    with pytest.raises(InvalidReview):
        close_settled(forge, result, [old()])
    with pytest.raises(InvalidReview):
        post_review(forge, 9, "abc", result, [old()])
    assert forge.reviews == [] and forge.closed_threads == {}
