"""Harness adapters: a checkout and a prompt file go in; file edits and
$STORYMILL_OUT/result.json come out."""

import os
import subprocess
import sys
import tempfile
from pathlib import Path

from storymill.results import RoleResult

ADAPTERS = {
    "fake": [sys.executable, "-m", "storymill.agents.fake"],
}


def run_agent[R: RoleResult](
    harness: str, result_type: type[R], checkout: Path, prompt: str
) -> R:
    with tempfile.TemporaryDirectory() as tmp:
        prompt_file = Path(tmp) / "prompt.md"
        prompt_file.write_text(prompt)
        out = Path(tmp) / "out"
        out.mkdir()
        env = {
            **os.environ,
            "STORYMILL_ROLE": result_type.role,
            "STORYMILL_PROMPT": str(prompt_file),
            "STORYMILL_OUT": str(out),
        }
        subprocess.run(ADAPTERS[harness], cwd=checkout, env=env, check=True)
        return result_type.model_validate_json((out / "result.json").read_bytes())
