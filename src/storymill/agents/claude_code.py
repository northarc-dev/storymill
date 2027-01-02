"""Run Claude Code without anyone to ask, and without the checkout's settings."""

import hashlib
import json
import os
import platform
import subprocess
import sys
import urllib.request
from pathlib import Path

VERSION = "2.1.352"
RELEASES = "https://downloads.claude.ai/claude-code-releases"
# From manifest.json of the release.
BUILDS = {
    "x86_64": (
        "linux-x64",
        "8bc94a846d365351c589c3e249b3c15de0f4fa7b17e32b903ad137d9cfdfa2fa",
    ),
    "aarch64": (
        "linux-arm64",
        "c8cb45c2b0d99c8ff8c8d5c82bee3164a367da500de74635afb656278edf8588",
    ),
}
MAX_TURNS = 200
CREDENTIALS = ("ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN")


def install(target: Path) -> None:
    build, checksum = BUILDS[platform.machine()]
    urllib.request.urlretrieve(f"{RELEASES}/{VERSION}/{build}/claude", target)
    with target.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != checksum:
            sys.exit("The Claude Code download does not match its checksum.")
    target.chmod(0o755)


def command(claude: Path) -> list[str]:
    args = [
        *(str(claude), "--print", "--output-format", "json"),
        *("--json-schema", Path(os.environ["STORYMILL_SCHEMA"]).read_text()),
        *("--max-turns", str(MAX_TURNS), "--no-session-persistence"),
        # Together these keep out CLAUDE.md, skills, hooks, settings and MCP
        # servers from the checkout. --bare would too, but it ignores
        # CLAUDE_CODE_OAUTH_TOKEN.
        *("--safe-mode", "--setting-sources", "", "--strict-mcp-config"),
    ]
    if model := os.environ["STORYMILL_MODEL"]:
        args += ["--model", model]
    if os.environ["STORYMILL_ROLE"] == "review":
        # In dontAsk mode Bash runs only commands Claude Code knows to be
        # read-only, such as git diff. Skills are outside the checkout, so Read
        # needs to be allowed.
        args += ["--tools", "Bash,Read", "--allowedTools", "Read"]
        args += ["--permission-mode", "dontAsk"]
    else:
        args += ["--tools", "Bash,Edit,Read,Write"]
        args += ["--permission-mode", "bypassPermissions"]
    return args


def main() -> None:
    if not any(map(os.getenv, CREDENTIALS)):
        sys.exit(f"Add one of these as a repo secret: {', '.join(CREDENTIALS)}.")
    claude = Path.home() / "claude"
    install(claude)
    with open(os.environ["STORYMILL_PROMPT"]) as prompt:
        process = subprocess.run(
            command(claude),
            env={**os.environ, "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1"},
            stdin=prompt,
            stdout=subprocess.PIPE,
            check=False,
        )
    if not process.stdout:
        sys.exit(f"Claude Code stopped with exit code {process.returncode}.")
    run = json.loads(process.stdout)
    # Not `result` or `errors`: they can hold the agent's text, and this is logged.
    for key in ("subtype", "api_error_status", "num_turns", "total_cost_usd"):
        print(f"{key}: {run.get(key)}")
    # A run that never gave a result still counts as a success to Claude Code.
    if process.returncode or run["is_error"] or "structured_output" not in run:
        sys.exit("Claude Code gave no result.")
    result = Path(os.environ["STORYMILL_OUT"], "result.json")
    result.write_text(json.dumps(run["structured_output"]))


if __name__ == "__main__":
    main()
