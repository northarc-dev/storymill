import sys

import pytest

from storymill import agents
from storymill.git import git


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
