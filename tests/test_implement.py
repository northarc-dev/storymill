import subprocess
import sys

import pytest

from storymill import agents
from storymill.implement import branch_name, implement


def git(cwd, *args):
    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout


@pytest.fixture
def repo(tmp_path):
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    checkout = tmp_path / "checkout"
    git(tmp_path, "clone", "-q", str(remote), str(checkout))
    git(checkout, "config", "user.name", "bot")
    git(checkout, "config", "user.email", "bot@example.com")
    git(checkout, "commit", "-q", "--allow-empty", "-m", "init")
    git(checkout, "push", "-q", "origin", "main")
    return checkout, remote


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


def test_pushes_agent_branch_with_the_change(repo):
    checkout, remote = repo
    branch, summary = implement(checkout, 7, "Add thing", "", "fake", str(remote))
    assert branch == "agent/7-add-thing"
    assert summary
    assert git(remote, "log", "-1", "--format=%s", branch).strip() == "Add thing (#7)"
    assert git(remote, "show", f"{branch}:storymill-fake.txt") == "implement\n"
    assert git(remote, "branch", "--list", "main").strip()


def test_no_changes_fails_without_pushing(repo, monkeypatch):
    checkout, remote = repo
    noop = "import json,os;open(os.environ['STORYMILL_OUT']+'/result.json','w').write(json.dumps({'summary':'nothing'}))"
    monkeypatch.setitem(agents.ADAPTERS, "noop", [sys.executable, "-c", noop])
    with pytest.raises(RuntimeError):
        implement(checkout, 7, "Add thing", "", "noop", str(remote))
    assert not git(remote, "branch", "--list", "agent/*").strip()
