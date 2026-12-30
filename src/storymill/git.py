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


def write_patch(git_dir: Path, checkout: Path, base: str, patch: Path) -> None:
    """Write all changes in `checkout` since the commit `base`, committed or not."""
    where = (f"--git-dir={git_dir.resolve()}", f"--work-tree={checkout.resolve()}")
    git(checkout, *where, "add", "-A")
    # git writes the file itself: decoding the diff would corrupt non-UTF-8 files.
    output = f"--output={patch.resolve()}"
    git(checkout, *where, "diff", "--cached", "--binary", output, base)
