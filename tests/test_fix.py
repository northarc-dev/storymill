import subprocess

import pytest
from fake_forge import FakeForge

from storymill.core.model import EarlierFinding, Fix, Reply
from storymill.fix import build_prompt, fix
from storymill.git import git
from storymill.implement import implement

BRANCH = "agent/7-add-thing"


@pytest.fixture
def pr(repo):
    """An agent PR #9 whose branch is pushed, with the checkout back on main."""
    checkout, remote = repo
    implement(checkout, 7, "Add thing", "", "fake", str(remote))
    git(checkout, "switch", "-q", "main")
    git(checkout, "branch", "-q", "-D", BRANCH)
    return checkout, remote


def subjects(remote):
    return git(remote, "log", "--format=%s", f"main..{BRANCH}").splitlines()


def run_fix(pr, harness="fake", branch=BRANCH, reason="ci"):
    checkout, remote = pr
    forge = FakeForge(branches={9: branch})
    return fix(checkout, Fix(9, reason), forge, harness, str(remote))


def test_pushes_one_commit_on_top_of_the_pr(pr):
    _, remote = pr
    assert run_fix(pr, reason="review")
    assert subjects(remote) == ["Fix round (review)", "Add thing (#7)"]
    assert git(remote, "show", f"{BRANCH}:storymill-fake.txt") == "implement\nfix\n"


def test_fix_without_changes_still_adds_a_commit(pr, scripted_agent):
    _, remote = pr
    run_fix(pr, scripted_agent())
    assert subjects(remote) == ["Fix round (ci): no changes", "Add thing (#7)"]
    assert not git(remote, "diff", f"{BRANCH}~", BRANCH)


def test_never_pushes_outside_agent_branches(pr):
    _, remote = pr
    before = git(remote, "rev-parse", "main")
    with pytest.raises(ValueError):
        run_fix(pr, branch="main")
    assert git(remote, "rev-parse", "main") == before


def test_does_not_overwrite_a_push_made_during_the_fix(pr, scripted_agent):
    _, remote = pr
    push_as_human = (
        "import subprocess\n"
        "def git(*args): subprocess.run(['git', *args], check=True)\n"
        "git('commit', '--allow-empty', '-m', 'Human')\n"
        f"git('push', {str(remote)!r}, 'HEAD:{BRANCH}')\n"
        "git('reset', '--hard', 'HEAD~')\n"
    )
    with pytest.raises(subprocess.CalledProcessError):
        run_fix(pr, scripted_agent(push_as_human))
    assert subjects(remote) == ["Human", "Add thing (#7)"]


FORGE = FakeForge(
    earlier=[
        EarlierFinding(
            "T1", "blocking", "a.py", 3, "Leaks.", (Reply("alice", "Agreed.", True),)
        ),
        EarlierFinding("T2", "nit", "a.py", 4, "Naming."),
    ],
    requests=["bob: Split this."],
    ci_logs="ci: failure\nassert 1 == 2",
)


@pytest.mark.parametrize(
    ("action", "has_logs", "has_review"),
    [
        (Fix(9, "ci"), True, False),
        (Fix(9, "review"), False, True),
        (Fix(9, "command", "Use a set."), True, True),
    ],
)
def test_prompt_fits_the_trigger(action, has_logs, has_review):
    prompt = build_prompt(action, FORGE)
    assert ("assert 1 == 2" in prompt) is has_logs
    for text in ("a.py:3", "Leaks.", "Agreed.", "Split this."):
        assert (text in prompt) is has_review
    assert action.note in prompt
    assert "Naming." not in prompt  # nits are not the fixer's job
