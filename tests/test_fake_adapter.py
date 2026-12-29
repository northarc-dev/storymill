import json

import pytest

from storymill.agents import run_agent
from storymill.results import EarlierStatus, FixResult, ImplementResult, ReviewResult

PROMPT = "Do the thing."


@pytest.mark.parametrize("result_type", [ImplementResult, FixResult])
def test_writer_roles_edit_the_checkout_and_summarize(tmp_path, result_type):
    result = run_agent("fake", result_type, tmp_path, PROMPT)
    assert (tmp_path / "storymill-fake.txt").read_text() == f"{result_type.role}\n"
    assert result.summary


def test_each_fix_adds_a_change(tmp_path):
    run_agent("fake", ImplementResult, tmp_path, PROMPT)
    run_agent("fake", FixResult, tmp_path, PROMPT)
    assert (tmp_path / "storymill-fake.txt").read_text() == "implement\nfix\n"


def test_reviewer_approves_by_default(tmp_path, monkeypatch):
    monkeypatch.delenv("STORYMILL_FAKE_VERDICT", raising=False)
    monkeypatch.delenv("STORYMILL_FAKE_EARLIER", raising=False)
    result = run_agent("fake", ReviewResult, tmp_path, PROMPT)
    assert result == ReviewResult(earlier=[], findings=[])


def test_reviewer_can_block(tmp_path, monkeypatch):
    monkeypatch.setenv("STORYMILL_FAKE_VERDICT", "block")
    result = run_agent("fake", ReviewResult, tmp_path, PROMPT)
    assert [f.severity for f in result.findings] == ["blocking"]


def test_reviewer_reports_earlier_statuses(tmp_path, monkeypatch):
    status = {"id": "T1", "status": "fixed", "reason": "Gone."}
    monkeypatch.setenv("STORYMILL_FAKE_EARLIER", json.dumps([status]))
    result = run_agent("fake", ReviewResult, tmp_path, PROMPT)
    assert result.earlier == [EarlierStatus(**status)]


def test_reviewer_leaves_checkout_untouched(tmp_path):
    run_agent("fake", ReviewResult, tmp_path, PROMPT)
    assert list(tmp_path.iterdir()) == []
