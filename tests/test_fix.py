import subprocess
import sys

import pytest
from fake_forge import FakeForge

from storymill import agents
from storymill.core.model import EarlierFinding, Fix, Reply
from storymill.fix import build_prompt, fix
from storymill.implement import git, implement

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


def test_pushes_one_commit_on_top_of_the_pr(pr):
    checkout, remote = pr
    forge = FakeForge(branches={9: BRANCH})
    assert fix(checkout, Fix(9, "review"), forge, "fake", str(remote))
    assert subjects(remote) == ["Fix round (review)", "Add thing (#7)"]
    assert git(remote, "show", f"{BRANCH}:storymill-fake.txt") == "implement\nfix\n"


def test_fix_without_changes_still_adds_a_commit(pr, monkeypatch):
    checkout, remote = pr
    noop = "import os;open(os.environ['STORYMILL_OUT']+'/result.json','w').write('{\"summary\":\"Stuck.\"}')"
    monkeypatch.setitem(agents.ADAPTERS, "noop", [sys.executable, "-c", noop])
    forge = FakeForge(branches={9: BRANCH})
    assert fix(checkout, Fix(9, "ci"), forge, "noop", str(remote)) == "Stuck."
    assert subjects(remote) == ["Fix round (ci): no changes", "Add thing (#7)"]
    assert not git(remote, "diff", f"{BRANCH}~", BRANCH)


def test_never_pushes_outside_agent_branches(pr):
    checkout, remote = pr
    before = git(remote, "rev-parse", "main")
    with pytest.raises(ValueError):
        fix(
            checkout, Fix(9, "ci"), FakeForge(branches={9: "main"}), "fake", str(remote)
        )
    assert git(remote, "rev-parse", "main") == before


def test_does_not_overwrite_a_push_made_during_the_fix(pr, monkeypatch):
    checkout, remote = pr
    # The agent run stands in for the time in which a human pushes.
    human = (
        "import os,subprocess as s;"
        f"s.run(['git','-C',{str(remote)!r},'update-ref','refs/heads/{BRANCH}','main'],check=True);"
        "open('x','w').close();"
        "open(os.environ['STORYMILL_OUT']+'/result.json','w').write('{\"summary\":\"Done.\"}')"
    )
    monkeypatch.setitem(agents.ADAPTERS, "race", [sys.executable, "-c", human])
    git(checkout, "commit", "-q", "--allow-empty", "-m", "Human")
    git(checkout, "push", "-q", str(remote), "HEAD:main")
    with pytest.raises(subprocess.CalledProcessError):
        fix(
            checkout, Fix(9, "ci"), FakeForge(branches={9: BRANCH}), "race", str(remote)
        )
    assert subjects(remote) == []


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
