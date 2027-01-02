"""Run a coding agent in a container. docs/adapters.md is the contract between
storymill and an adapter."""

import json
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from storymill.agents import claude_code
from storymill.git import write_patch
from storymill.prompts import agent_prompt
from storymill.results import RESULTS
from storymill.task import Task

IMAGE = (
    "node:24-trixie@sha256:"
    "d1ad65ef0c4244223de9fb5fb5752cf756231585484fd1de67e1d66e156ca4c5"
)


@dataclass(frozen=True)
class Adapter:
    script: Path  # run with the image's python3, so standard library only
    # The only variables passed on from the job:
    env: tuple[str, ...] = ()
    secrets: tuple[str, ...] = ()  # must not show up in the agent's output


ADAPTERS = {
    "claude-code": Adapter(
        Path(__file__).parent / "claude_code.py",
        secrets=claude_code.CREDENTIALS,
    ),
    "fake": Adapter(
        Path(__file__).parent / "fake.py",
        env=("STORYMILL_FAKE_VERDICT", "STORYMILL_FAKE_EARLIER"),
    ),
}
RESULT = "result.json"
PATCH = "changes.patch"


def run_agent(task: Task, skills: Path, checkout: Path, out: Path) -> None:
    """Leave the agent's result and a patch of its edits in `out`. `skills` holds
    the skill folders."""
    adapter = ADAPTERS[task.harness]
    names = sorted(skill.name for skill in skills.glob("*"))
    inside = Path("/storymill")
    with tempfile.TemporaryDirectory() as tmp:
        prompt = Path(tmp, "prompt.md")
        prompt.write_text(agent_prompt(task, [inside / "skills" / n for n in names]))
        schema = Path(tmp, "schema.json")
        schema.write_text(json.dumps(RESULTS[task.role].model_json_schema()))
        # The agent can change .git, and git runs commands named in its config.
        git_dir = Path(tmp, "git")
        shutil.copytree(checkout / ".git", git_dir, symlinks=True)
        agent_out, home = Path(tmp, "out"), Path(tmp, "home")
        agent_out.mkdir()
        home.mkdir()

        read_only = {
            prompt: inside / "prompt.md",
            schema: inside / "schema.json",
            adapter.script: inside / "adapter.py",
        }
        writable = {agent_out: inside / "out", home: Path("/home/agent")}
        if names:
            read_only[skills] = inside / "skills"
        (read_only if task.role == "review" else writable)[checkout] = Path("/work")
        env = {
            "HOME": "/home/agent",
            "STORYMILL_ROLE": task.role,
            "STORYMILL_MODEL": task.model,
            "STORYMILL_PROMPT": str(inside / "prompt.md"),
            "STORYMILL_SCHEMA": str(inside / "schema.json"),
            "STORYMILL_OUT": str(inside / "out"),
        }
        subprocess.run(
            [
                *("docker", "run", "--rm", "--init", "--workdir", "/work"),
                *("--user", f"{os.getuid()}:{os.getgid()}"),
                *("--cap-drop", "ALL", "--security-opt", "no-new-privileges"),
                *_mounts(read_only, ",readonly"),
                *_mounts(writable, ""),
                *(
                    arg
                    for name, value in env.items()
                    for arg in ("-e", f"{name}={value}")
                ),
                # Without a value docker reads it from its own environment, which
                # keeps secrets off the command line.
                *(
                    arg
                    for name in adapter.env + adapter.secrets
                    for arg in ("-e", name)
                ),
                *(IMAGE, "python3", str(inside / "adapter.py")),
            ],
            check=True,
        )
        result = agent_out / RESULT
        if result.is_symlink():  # it would be read here, outside the container
            raise ValueError(f"{RESULT} is a symlink")
        out.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(result, out / RESULT)
        write_patch(git_dir, checkout, task.sha, out / PATCH)


def _mounts(paths: dict[Path, Path], options: str) -> list[str]:
    return [
        arg
        for source, target in paths.items()
        for arg in (
            "--mount",
            f"type=bind,source={source.resolve()},target={target}{options}",
        )
    ]
