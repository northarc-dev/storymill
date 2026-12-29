import pytest

from storymill.implement import git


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
