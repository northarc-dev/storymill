import sys
import tempfile
from pathlib import Path

import pytest

from storymill import agents
from storymill.git import git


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
def scripted_agent(monkeypatch):
    """Register a harness that runs `code` in the checkout; return its name."""

    def register(code=""):
        write_result = (
            "import os, pathlib\n"
            "out = pathlib.Path(os.environ['STORYMILL_OUT'])\n"
            "(out / 'result.json').write_text('{\"summary\": \"Scripted.\"}')\n"
        )
        command = [sys.executable, "-c", write_result + code]
        monkeypatch.setitem(agents.ADAPTERS, "scripted", command)
        return "scripted"

    return register
