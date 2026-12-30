import json
import subprocess
import tempfile
from pathlib import Path

import pytest
from fake_forge import FakeForge

from storymill.agents import PATCH, RESULT
from storymill.core.model import EarlierFinding
from storymill.finish import finish
from storymill.git import git, write_patch
from storymill.task import Task

BRANCH = "agent/7-add-thing"


def subjects(remote):
    return git(remote, "log", "--format=%s", f"main..{BRANCH}").splitlines()


def add_line(checkout):
    with open(checkout / "a.txt", "a") as f:
        f.write("line\n")


def nothing(checkout):
    pass


@pytest.fixture
def run(remote, checkout, tmp_path):
    """Finish a task in which the agent did `edit`; return the forge."""

    def run(role, edit=add_line, branch=BRANCH, start="main", result=None, earlier=()):
        task = Task(
            role=role,
            number=7,
            title="Add thing",
            branch=branch,
            sha=git(remote, "rev-parse", start).strip(),
            harness="fake",
            model="",
            prompt="Do the thing.",
            earlier=earlier,
        )
        agents_checkout = checkout(task.sha)
        edit(agents_checkout)
        out = Path(tempfile.mkdtemp(dir=tmp_path))
        write_patch(agents_checkout / ".git", agents_checkout, task.sha, out / PATCH)
        (out / RESULT).write_text(json.dumps(result or {"summary": "Done."}))
        forge = FakeForge()
        finish(task, out, checkout(task.sha), forge, str(remote))
        return forge

    return run


def test_implement_pushes_the_change_and_opens_a_pr(remote, run):
    [(branch, title, body)] = run("implement").opened
    assert (branch, title) == (BRANCH, "Add thing")
    assert "Done." in body and "Closes #7" in body
    assert subjects(remote) == ["Add thing (#7)"]
    assert git(remote, "show", f"{BRANCH}:a.txt") == "line\n"


def test_implement_without_changes_fails_without_pushing(remote, run):
    with pytest.raises(RuntimeError):
        run("implement", nothing)
    assert not git(remote, "branch", "--list", "agent/*").strip()


def test_fix_pushes_one_commit_on_top_of_the_pr(remote, run):
    run("implement")
    assert run("fix", start=BRANCH).opened == []
    assert subjects(remote) == ["Add thing", "Add thing (#7)"]
    assert git(remote, "show", f"{BRANCH}:a.txt") == "line\nline\n"


def test_fix_without_changes_still_adds_a_commit(remote, run):
    run("implement")
    run("fix", nothing, start=BRANCH)
    assert subjects(remote) == ["Add thing: no changes", "Add thing (#7)"]
    assert not git(remote, "diff", f"{BRANCH}~", BRANCH)


def test_binary_crlf_and_deleted_files_survive_the_handover(remote, run):
    content = {"crlf.txt": b"a\r\nb\r\n", "latin1.txt": b"caf\xe9\n", "bin": b"\0\xff"}

    def edit(checkout):
        (checkout / "a.txt").unlink()
        for name, data in content.items():
            (checkout / name).write_bytes(data)

    run("implement")
    run("fix", edit, start=BRANCH)
    assert git(remote, "ls-tree", "--name-only", BRANCH).split() == sorted(content)
    for name, data in content.items():
        shown = subprocess.run(
            ["git", "show", f"{BRANCH}:{name}"],
            cwd=remote,
            check=True,
            capture_output=True,
        )
        assert shown.stdout == data


def test_commits_made_by_the_agent_become_one_commit(remote, run):
    def commit(checkout):
        add_line(checkout)
        git(checkout, "add", "-A")
        git(checkout, "commit", "-qm", "sneaky")

    run("implement", commit)
    assert subjects(remote) == ["Add thing (#7)"]
    assert git(remote, "show", f"{BRANCH}:a.txt") == "line\n"


def test_hooks_planted_by_the_agent_never_run(run, tmp_path):
    marker = tmp_path / "hook-ran"

    def plant(checkout):
        add_line(checkout)
        for name in ("pre-commit", "pre-push"):
            hook = checkout / ".git" / "hooks" / name
            hook.write_text(f"#!/bin/sh\ntouch {marker}\n")
            hook.chmod(0o755)

    run("implement", plant)
    assert not marker.exists()


def test_never_pushes_outside_agent_branches(remote, run):
    before = git(remote, "rev-parse", "main")
    with pytest.raises(ValueError):
        run("fix", branch="main")
    assert git(remote, "rev-parse", "main") == before


def test_does_not_overwrite_a_push_made_during_the_fix(remote, run):
    def push_as_human(checkout):
        git(checkout, "commit", "-q", "--allow-empty", "-m", "Human")
        git(checkout, "push", "-q", str(remote), f"HEAD:{BRANCH}")
        add_line(checkout)

    run("implement")
    with pytest.raises(subprocess.CalledProcessError):
        run("fix", push_as_human, start=BRANCH)
    assert subjects(remote) == ["Human", "Add thing (#7)"]


def test_review_closes_settled_threads_and_pushes_nothing(remote, run):
    status = {"id": "T1", "status": "fixed", "reason": "Gone."}
    finding = EarlierFinding("T1", "blocking", "a.py", 3, "Bug.")
    before = git(remote, "for-each-ref")
    result = {"earlier": [status], "findings": []}
    forge = run("review", nothing, result=result, earlier=(finding,))
    assert forge.closed_threads == {"T1": "Fixed: Gone."}
    assert git(remote, "for-each-ref") == before
