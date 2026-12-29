"""Turn an agent run's output into pushes and forge writes. Expects a fresh
checkout of the task's commit: the agent's own checkout may hold planted hooks."""

from pathlib import Path

from storymill.agents import PATCH, RESULT
from storymill.forge import Forge
from storymill.git import git, push
from storymill.results import FixResult, ImplementResult, ReviewResult
from storymill.review import close_settled
from storymill.task import Task


def finish(task: Task, out: Path, checkout: Path, forge: Forge, push_url: str) -> None:
    result = (out / RESULT).read_bytes()
    match task.role:
        case "implement":
            summary = ImplementResult.model_validate_json(result).summary
            if not _apply_patch(checkout, out / PATCH):
                raise RuntimeError("The implementer made no changes.")
            git(checkout, "commit", "-m", f"{task.title} (#{task.number})")
            push(checkout, push_url, task.branch)
            forge.open_pr(
                task.branch, task.title, f"{summary}\n\nCloses #{task.number}"
            )
        case "fix":
            FixResult.model_validate_json(result)
            changed = _apply_patch(checkout, out / PATCH)
            message = task.title if changed else f"{task.title}: no changes"
            # Rounds are counted from commits, so a round without changes needs
            # one too.
            git(checkout, "commit", "--allow-empty", "-m", message)
            push(checkout, push_url, task.branch)
        case "review":
            close_settled(forge, ReviewResult.model_validate_json(result), task.earlier)


def _apply_patch(checkout: Path, patch: Path) -> bool:
    if not patch.stat().st_size:
        return False
    git(checkout, "apply", "--index", str(patch.resolve()))
    return True
