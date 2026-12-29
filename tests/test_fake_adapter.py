import json

import pytest

from storymill.agents import RESULT, run_agent
from storymill.git import git
from storymill.results import EarlierStatus, ReviewResult
from storymill.task import Task


@pytest.fixture
def review(remote, checkout, tmp_path):
    def review():
        task = Task(
            role="review",
            number=9,
            title="Add thing",
            branch="agent/7-add-thing",
            sha=git(remote, "rev-parse", "main").strip(),
            harness="fake",
            prompt="Review it.",
        )
        run_agent(task, [], checkout(task.sha), tmp_path / "out")
        result = (tmp_path / "out" / RESULT).read_bytes()
        return ReviewResult.model_validate_json(result)

    return review


def test_reviewer_approves_by_default(review, monkeypatch):
    monkeypatch.delenv("STORYMILL_FAKE_VERDICT", raising=False)
    monkeypatch.delenv("STORYMILL_FAKE_EARLIER", raising=False)
    assert review() == ReviewResult(earlier=[], findings=[])


def test_reviewer_can_block(review, monkeypatch):
    monkeypatch.setenv("STORYMILL_FAKE_VERDICT", "block")
    assert [f.severity for f in review().findings] == ["blocking"]


def test_reviewer_reports_earlier_statuses(review, monkeypatch):
    status = {"id": "T1", "status": "fixed", "reason": "Gone."}
    monkeypatch.setenv("STORYMILL_FAKE_EARLIER", json.dumps([status]))
    assert review().earlier == [EarlierStatus(**status)]
