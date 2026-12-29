"""Skills tell an agent how to work. A skill is a folder with a SKILL.md: a
built-in one next to this file (`storymill:<name>`), or one in the target repo."""

import shutil
from pathlib import Path

BUILTIN = Path(__file__).parent
BUILTIN_PREFIX = "storymill:"


class SkillNotFound(ValueError):
    pass


def find_skill(skill: str, repo_root: Path) -> Path:
    if skill.startswith(BUILTIN_PREFIX):
        root, name = BUILTIN, skill.removeprefix(BUILTIN_PREFIX)
    else:
        root, name = repo_root, skill
    root = root.resolve()
    folder = (root / name).resolve()
    if not folder.is_relative_to(root) or not (folder / "SKILL.md").is_file():
        raise SkillNotFound(f"no skill at {skill}")
    return folder


def copy_skills(skills: tuple[str, ...], repo_root: Path, target: Path) -> None:
    """Copy each skill to a numbered folder: the order is kept, and a repo's
    skill may have the same name as a built-in one."""
    for number, skill in enumerate(skills, 1):
        folder = find_skill(skill, repo_root)
        shutil.copytree(folder, target / f"{number:02}-{folder.name}")
