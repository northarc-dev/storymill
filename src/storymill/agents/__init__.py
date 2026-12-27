"""Harness adapters: a checkout and a prompt file go in; file edits and
$STORYMILL_OUT/result.json come out."""

import os
import subprocess
import sys
from pathlib import Path

from storymill.results import RoleResult

ADAPTERS = {
    "fake": [sys.executable, "-m", "storymill.agents.fake"],
}


def run_agent[R: RoleResult](
    harness: str, result_type: type[R], checkout: Path, prompt: Path, out: Path
) -> R:
    out.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        "STORYMILL_ROLE": result_type.role,
        "STORYMILL_PROMPT": str(prompt),
        "STORYMILL_OUT": str(out),
    }
    subprocess.run(ADAPTERS[harness], cwd=checkout, env=env, check=True)
    return result_type.model_validate_json((out / "result.json").read_bytes())
