import subprocess
from pathlib import Path


def git(checkout: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", *args], cwd=checkout, check=True, capture_output=True, text=True
    )
    return result.stdout


def push(checkout: Path, push_url: str, branch: str) -> None:
    if not branch.startswith("agent/"):
        raise ValueError(f"refusing to push to {branch}: not an agent/* branch")
    git(checkout, "push", push_url, f"HEAD:refs/heads/{branch}")
