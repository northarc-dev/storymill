import os
import subprocess
import tempfile
from pathlib import Path

import pytest

from storymill import agents
from storymill.git import git
from storymill.task import Task


def docker_runs():
    try:
        info = subprocess.run(["docker", "info"], check=False, capture_output=True)
    except FileNotFoundError:
        return False
    return info.returncode == 0


def pytest_collection_modifyitems(items):
    """Skip container tests on a machine without Docker, but never in CI."""
    marked = [item for item in items if item.get_closest_marker("docker")]
    if marked and "CI" not in os.environ and not docker_runs():
        for item in marked:
            item.add_marker(pytest.mark.skip(reason="Docker is not running"))


@pytest.fixture
def remote(tmp_path, monkeypatch):
    """A bare repo with one commit on main."""
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_NAME", "bot")
        monkeypatch.setenv(f"GIT_{role}_EMAIL", "bot@example.com")
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    seed = tmp_path / "seed"
    git(tmp_path, "clone", "-q", str(remote), str(seed))
    git(seed, "commit", "-q", "--allow-empty", "-m", "init")
    git(seed, "push", "-q", "origin", "main")
    return remote


@pytest.fixture
def checkout(tmp_path, remote):
    """Make a fresh checkout of a commit, as each workflow job does."""

    def create(sha):
        path = Path(tempfile.mkdtemp(dir=tmp_path))
        git(tmp_path, "clone", "-q", str(remote), str(path))
        git(path, "switch", "-q", "--detach", sha)
        return path

    return create


@pytest.fixture
def run_adapter(checkout, tmp_path, monkeypatch):
    """Run an adapter in a container on main; return its output folder and
    checkout."""

    def run(role, adapter, model="", skills=tmp_path / "no-skills"):
        monkeypatch.setitem(agents.ADAPTERS, "under-test", adapter)
        work, out = checkout("main"), tmp_path / "out"
        task = Task(
            role=role,
            number=7,
            title="Add thing",
            branch="agent/7-add-thing",
            sha=git(work, "rev-parse", "HEAD").strip(),
            harness="under-test",
            model=model,
            prompt="Do the thing.",
        )
        agents.run_agent(task, skills, work, out)
        return out, work

    return run
