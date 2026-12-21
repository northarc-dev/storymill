"""Harness adapters: a checkout and a prompt file go in; file edits and
$STORYMILL_OUT/result.json come out."""

import json
import os
import subprocess
import sys
from pathlib import Path

ADAPTERS = {
    "fake": [sys.executable, "-m", "storymill.agents.fake"],
}


def run_agent(harness: str, role: str, checkout: Path, prompt: Path, out: Path) -> dict:
    out.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        "STORYMILL_ROLE": role,
        "STORYMILL_PROMPT": str(prompt),
        "STORYMILL_OUT": str(out),
    }
    subprocess.run(ADAPTERS[harness], cwd=checkout, env=env, check=True)
    return json.loads((out / "result.json").read_text())
