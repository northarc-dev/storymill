import subprocess

import pytest
from fake_forge import FakeForge

from storymill.agents import run_agent
from storymill.core.model import EarlierFinding
from storymill.finish import finish
from storymill.git import git
from storymill.task import Task

BRANCH = "agent/7-add-thing"


def subjects(remote):
    return git(remote, "log", "--format=%s", f"main..{BRANCH}").splitlines()


@pytest.fixture
def run(remote, checkout, tmp_path):
    """Run a task from agent to finish in separate checkouts; return the forge."""

    def run(role, harness="fake", branch=BRANCH, start="main", earlier=()):
        task = Task(
            role=role,
            number=7,
            title="Add thing",
            branch=branch,
            sha=git(remote, "rev-parse", start).strip(),
            harness=harness,
            prompt="Do the thing.",
            earlier=earlier,
        )
        out = tmp_path / "out"
        run_agent(task, [], checkout(task.sha), out)
        forge = FakeForge()
        finish(task, out, checkout(task.sha), forge, str(remote))
        return forge

    return run


def test_implement_pushes_the_change_and_opens_a_pr(remote, run):
    [(branch, title, body)] = run("implement").opened
    assert (branch, title) == (BRANCH, "Add thing")
    assert "Closes #7" in body
    assert subjects(remote) == ["Add thing (#7)"]
    assert git(remote, "show", f"{BRANCH}:storymill-fake.txt") == "implement\n"


def test_implement_without_changes_fails_without_pushing(remote, run, scripted_agent):
    with pytest.raises(RuntimeError):
        run("implement", scripted_agent())
    assert not git(remote, "branch", "--list", "agent/*").strip()


def test_fix_pushes_one_commit_on_top_of_the_pr(remote, run):
    run("implement")
    assert run("fix", start=BRANCH).opened == []
    assert subjects(remote) == ["Add thing", "Add thing (#7)"]
    assert git(remote, "show", f"{BRANCH}:storymill-fake.txt") == "implement\nfix\n"


def test_fix_without_changes_still_adds_a_commit(remote, run, scripted_agent):
    run("implement")
    run("fix", scripted_agent(), start=BRANCH)
    assert subjects(remote) == ["Add thing: no changes", "Add thing (#7)"]
    assert not git(remote, "diff", f"{BRANCH}~", BRANCH)


def test_binary_crlf_and_deleted_files_survive_the_handover(
    remote, run, scripted_agent
):
    content = {"crlf.txt": b"a\r\nb\r\n", "latin1.txt": b"caf\xe9\n", "bin": b"\0\xff"}
    write = f"for n, b in {content!r}.items(): pathlib.Path(n).write_bytes(b)\n"
    run("implement")
    run("fix", scripted_agent(write + "os.remove('storymill-fake.txt')"), start=BRANCH)
    files = git(remote, "ls-tree", "--name-only", BRANCH).split()
    assert files == sorted(content)
    for name, data in content.items():
        shown = subprocess.run(
            ["git", "show", f"{BRANCH}:{name}"],
            cwd=remote,
            check=True,
            capture_output=True,
        )
        assert shown.stdout == data


def test_commits_made_by_the_agent_become_one_commit(remote, run, scripted_agent):
    commit = (
        "import subprocess\n"
        "pathlib.Path('a').write_text('a')\n"
        "subprocess.run('git add a && git commit -qm sneaky', shell=True, check=True)\n"
    )
    run("implement", scripted_agent(commit))
    assert subjects(remote) == ["Add thing (#7)"]
    assert git(remote, "show", f"{BRANCH}:a") == "a"


def test_hooks_planted_by_the_agent_never_run(run, scripted_agent, tmp_path):
    marker = tmp_path / "hook-ran"
    plant = (
        "pathlib.Path('a').write_text('a')\n"
        "for name in ('pre-commit', 'pre-push'):\n"
        "    hook = pathlib.Path('.git/hooks', name)\n"
        f"    hook.write_text('#!/bin/sh\\ntouch {marker}\\n')\n"
        "    hook.chmod(0o755)\n"
    )
    run("implement", scripted_agent(plant))
    assert not marker.exists()


def test_never_pushes_outside_agent_branches(remote, run):
    before = git(remote, "rev-parse", "main")
    with pytest.raises(ValueError):
        run("fix", branch="main")
    assert git(remote, "rev-parse", "main") == before


def test_does_not_overwrite_a_push_made_during_the_fix(remote, run, scripted_agent):
    run("implement")
    push_as_human = (
        "import subprocess\n"
        "def git(*args): subprocess.run(['git', *args], check=True)\n"
        "git('commit', '--allow-empty', '-m', 'Human')\n"
        f"git('push', {str(remote)!r}, 'HEAD:{BRANCH}')\n"
    )
    with pytest.raises(subprocess.CalledProcessError):
        run("fix", scripted_agent(push_as_human), start=BRANCH)
    assert subjects(remote) == ["Human", "Add thing (#7)"]


def test_review_closes_settled_threads_and_pushes_nothing(remote, run, monkeypatch):
    status = '[{"id": "T1", "status": "fixed", "reason": "Gone."}]'
    monkeypatch.setenv("STORYMILL_FAKE_EARLIER", status)
    finding = EarlierFinding("T1", "blocking", "a.py", 3, "Bug.")
    before = git(remote, "for-each-ref")
    assert run("review", earlier=(finding,)).closed_threads == {"T1": "Fixed: Gone."}
    assert git(remote, "for-each-ref") == before
