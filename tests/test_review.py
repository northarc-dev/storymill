import pytest
from fake_forge import FakeForge

from storymill.review import (
    Finding,
    InvalidReview,
    build_review,
    parse_findings,
    post_review,
)


def finding(severity="blocking", file="a.py", line=3, body="Bug."):
    return {"severity": severity, "file": file, "line": line, "body": body}


def test_parses_findings():
    result = {"verdict": "approve", "findings": [finding(), finding("nit")]}
    assert parse_findings(result) == [
        Finding("blocking", "a.py", 3, "Bug."),
        Finding("nit", "a.py", 3, "Bug."),
    ]


def test_no_findings_is_valid():
    assert parse_findings({"findings": []}) == []


@pytest.mark.parametrize(
    "result",
    [
        [],
        {},
        {"findings": "none"},
        {"findings": ["bug"]},
        {"findings": [finding(severity="major")]},
        {"findings": [finding(file="")]},
        {"findings": [finding(line=0)]},
        {"findings": [finding(line="3")]},
        {"findings": [finding(line=True)]},
        {"findings": [finding(body="  ")]},
    ],
)
def test_rejects_malformed_output(result):
    with pytest.raises(InvalidReview):
        parse_findings(result)


DIFF = {"a.py": {3, 4}}


def test_blocking_finding_requests_changes_inline():
    event, body, comments = build_review([Finding("blocking", "a.py", 3, "Bug.")], DIFF)
    assert event == "REQUEST_CHANGES"
    assert "Changes requested" in body
    assert comments == [
        {"path": "a.py", "line": 3, "side": "RIGHT", "body": "**blocking**: Bug."}
    ]


def test_only_nits_approve():
    event, body, comments = build_review([Finding("nit", "a.py", 4, "Name.")], DIFF)
    assert event == "APPROVE"
    assert "Approved" in body
    assert len(comments) == 1


def test_no_findings_approve():
    assert build_review([], DIFF)[0] == "APPROVE"


@pytest.mark.parametrize(("file", "line"), [("a.py", 99), ("other.py", 3)])
def test_findings_outside_the_diff_go_in_the_body(file, line):
    event, body, comments = build_review(
        [Finding("blocking", file, line, "Bug.")], DIFF
    )
    assert event == "REQUEST_CHANGES"
    assert comments == []
    assert f"`{file}:{line}`" in body and "Bug." in body


def test_post_review_resolves_old_threads_and_posts_once():
    forge = FakeForge(diff_lines=DIFF, open_threads=2)
    event = post_review(forge, 9, "abc", {"findings": [finding()]})
    assert event == "REQUEST_CHANGES"
    assert forge.open_threads == 0
    assert [(r["pr"], r["commit"], r["event"]) for r in forge.reviews] == [
        (9, "abc", "REQUEST_CHANGES")
    ]


def test_invalid_output_posts_nothing():
    forge = FakeForge(diff_lines=DIFF, open_threads=2)
    with pytest.raises(InvalidReview):
        post_review(forge, 9, "abc", {"findings": [finding(line=-1)]})
    assert forge.reviews == [] and forge.open_threads == 2
