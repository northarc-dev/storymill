import re
import subprocess
import tempfile
from pathlib import Path

from storymill.agents import run_agent
from storymill.results import ImplementResult


def branch_name(issue: int, title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].rstrip("-")
    return f"agent/{issue}-{slug}" if slug else f"agent/{issue}"


def git(checkout: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=checkout, check=True, capture_output=True, text=True
    )
    return result.stdout


def push(checkout: Path, push_url: str, branch: str) -> None:
    if not branch.startswith("agent/"):
        raise ValueError(f"refusing to push to {branch}: not an agent/* branch")
    git(checkout, "push", push_url, f"HEAD:refs/heads/{branch}")


def implement(
    checkout: Path, issue: int, title: str, body: str, harness: str, push_url: str
) -> tuple[str, str]:
    """Run the implementer on a new agent branch and push it.

    Returns the branch and the agent's summary. Uses git's configured identity,
    which the workflow sets to the App's bot user.
    """
    branch = branch_name(issue, title)
    git(checkout, "switch", "-c", branch)
    with tempfile.TemporaryDirectory() as tmp:
        prompt = Path(tmp) / "prompt.md"
        prompt.write_text(f"Implement issue #{issue}: {title}\n\n{body}\n")
        result = run_agent(
            harness, ImplementResult, checkout, prompt, Path(tmp) / "out"
        )
    git(checkout, "add", "-A")
    if not git(checkout, "status", "--porcelain"):
        raise RuntimeError("The implementer made no changes.")
    git(checkout, "commit", "-m", f"{title} (#{issue})")
    push(checkout, push_url, branch)
    return branch, result.summary
