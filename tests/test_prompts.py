import pytest
from fake_forge import FakeForge

from storymill.core.model import EarlierFinding, Fix, Reply
from storymill.prompts import fix_prompt, review_prompt

BLOCKING = EarlierFinding(
    "T1", "blocking", "a.py", 3, "Leaks.", (Reply("alice", "Agreed.", True),)
)
NIT = EarlierFinding("T2", "nit", "a.py", None, "Naming.")
FORGE = FakeForge(
    earlier=[BLOCKING, NIT],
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
def test_fix_prompt_fits_the_trigger(action, has_logs, has_review):
    prompt = fix_prompt(action, FORGE)
    assert ("assert 1 == 2" in prompt) is has_logs
    for text in ("a.py:3", "Leaks.", "Agreed.", "Split this."):
        assert (text in prompt) is has_review
    assert action.note in prompt
    assert "Naming." not in prompt  # nits are not the fixer's job


def test_reviewer_gets_every_earlier_finding_with_its_id():
    prompt = review_prompt(9, "Add thing", "Closes #7", (BLOCKING, NIT))
    for text in ("Add thing", "Closes #7", "T1", "Leaks.", "Agreed.", "T2", "Naming."):
        assert text in prompt
