import json

import pytest

from storymill.agents import run_agent
from storymill.results import EarlierStatus, FixResult, ImplementResult, ReviewResult


@pytest.fixture
def workspace(tmp_path):
    checkout = tmp_path / "checkout"
    checkout.mkdir()
    prompt = tmp_path / "prompt.md"
    prompt.write_text("Do the thing.")
    return checkout, prompt, tmp_path / "out"


@pytest.mark.parametrize("result_type", [ImplementResult, FixResult])
def test_writer_roles_edit_the_checkout_and_summarize(workspace, result_type):
    checkout, prompt, out = workspace
    result = run_agent("fake", result_type, checkout, prompt, out)
    assert (checkout / "storymill-fake.txt").read_text() == f"{result_type.role}\n"
    assert result.summary


def test_each_fix_adds_a_change(workspace):
    checkout, prompt, out = workspace
    run_agent("fake", ImplementResult, checkout, prompt, out)
    run_agent("fake", FixResult, checkout, prompt, out)
    assert (checkout / "storymill-fake.txt").read_text() == "implement\nfix\n"


def test_reviewer_approves_by_default(workspace, monkeypatch):
    monkeypatch.delenv("STORYMILL_FAKE_VERDICT", raising=False)
    monkeypatch.delenv("STORYMILL_FAKE_EARLIER", raising=False)
    result = run_agent("fake", ReviewResult, *workspace)
    assert result == ReviewResult(earlier=[], findings=[])


def test_reviewer_can_block(workspace, monkeypatch):
    monkeypatch.setenv("STORYMILL_FAKE_VERDICT", "block")
    result = run_agent("fake", ReviewResult, *workspace)
    assert [f.severity for f in result.findings] == ["blocking"]


def test_reviewer_reports_earlier_statuses(workspace, monkeypatch):
    status = {"id": "T1", "status": "fixed", "reason": "Gone."}
    monkeypatch.setenv("STORYMILL_FAKE_EARLIER", json.dumps([status]))
    result = run_agent("fake", ReviewResult, *workspace)
    assert result.earlier == [EarlierStatus(**status)]


def test_reviewer_leaves_checkout_untouched(workspace):
    checkout, prompt, out = workspace
    run_agent("fake", ReviewResult, checkout, prompt, out)
    assert list(checkout.iterdir()) == []
