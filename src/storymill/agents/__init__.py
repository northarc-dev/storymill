"""Harness adapters: a checkout and a prompt file go in; file edits and
$STORYMILL_OUT/result.json come out."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from storymill.git import git
from storymill.prompts import agent_prompt
from storymill.task import Task

ADAPTERS = {
    "fake": [sys.executable, "-m", "storymill.agents.fake"],
}
RESULT = "result.json"
PATCH = "changes.patch"


def run_agent(task: Task, skills: list[Path], checkout: Path, out: Path) -> None:
    """Leave the agent's result and a patch of its edits in `out`."""
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        prompt = Path(tmp) / "prompt.md"
        prompt.write_text(agent_prompt(task, [skill.resolve() for skill in skills]))
        env = {
            **os.environ,
            "STORYMILL_ROLE": task.role,
            "STORYMILL_PROMPT": str(prompt),
            "STORYMILL_OUT": str(out),
        }
        subprocess.run(ADAPTERS[task.harness], cwd=checkout, env=env, check=True)
    git(checkout, "add", "-A")
    # Against the start commit, so commits made by the agent are included. git
    # writes the file itself: decoding the diff would corrupt non-UTF-8 files.
    git(checkout, "diff", "--cached", "--binary", f"--output={out / PATCH}", task.sha)
