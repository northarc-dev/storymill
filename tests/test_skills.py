import pytest

from storymill.skills import SkillNotFound, copy_skills, find_skill


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    for name in ("repo/skills/review", "outside"):
        folder = tmp_path / name
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text(f"From {name}.")
    (repo / "skills" / "review" / "checklist.md").write_text("Check.")
    (repo / "skills" / "empty").mkdir()
    (repo / "skills" / "link").symlink_to(tmp_path / "outside")
    return repo


@pytest.mark.parametrize("skill", ["storymill:implement", "storymill:review"])
def test_builtin_skills_exist(repo, skill):
    assert (find_skill(skill, repo) / "SKILL.md").read_text()


@pytest.mark.parametrize(
    "skill",
    [
        "skills/missing",
        "skills/empty",  # no SKILL.md
        "storymill:missing",
        "storymill:skills/review",
        "../outside",
        "skills/link",  # leads out of the repo
    ],
)
def test_unknown_skills_are_rejected(repo, skill):
    with pytest.raises(SkillNotFound):
        find_skill(skill, repo)


def test_absolute_path_outside_the_repo_is_rejected(repo, tmp_path):
    with pytest.raises(SkillNotFound):
        find_skill(str(tmp_path / "outside"), repo)


def test_copies_whole_skills_in_order_even_with_equal_names(repo, tmp_path):
    target = tmp_path / "target"
    copy_skills(("storymill:review", "skills/review"), repo, target)
    builtin, ours = sorted(target.iterdir())
    assert (builtin / "SKILL.md").read_text() != (ours / "SKILL.md").read_text()
    assert (ours / "SKILL.md").read_text() == "From repo/skills/review."
    assert (ours / "checklist.md").read_text() == "Check."
