"""The real, pinned Claude Code against a scripted API: no key and no cost."""

import json
import subprocess
from pathlib import Path

import pytest

from storymill.agents import ADAPTERS, PATCH, RESULT, Adapter
from storymill.git import git

pytestmark = pytest.mark.docker

STUB = Path(__file__).parent / "stub_claude_api.py"


@pytest.fixture
def run(run_adapter, tmp_path, monkeypatch):
    def run(role, calls, credential="CLAUDE_CODE_OAUTH_TOKEN", **kwargs):
        adapter = ADAPTERS["claude-code"]
        script = tmp_path / "with_stub.py"
        script.write_text(STUB.read_text() + adapter.script.read_text())
        # A secret that is not set reaches the job as an empty string.
        for name in adapter.secrets:
            monkeypatch.setenv(name, "not-real" if name == credential else "")
        monkeypatch.setenv("STUB_CALLS", json.dumps(calls))
        out, _ = run_adapter(
            role, Adapter(script, ("STUB_CALLS",), adapter.secrets), **kwargs
        )
        return json.loads((out / RESULT).read_text()), (out / PATCH).read_text()

    return run


@pytest.mark.parametrize("credential", ["ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN"])
def test_implementer_edits_files_and_runs_commands(run, credential):
    result, patch = run(
        "implement",
        [
            ("Bash", {"command": "echo one > a.txt"}),
            ("Read", {"file_path": "/work/a.txt"}),
            (
                "Edit",
                {"file_path": "/work/a.txt", "old_string": "one", "new_string": "two"},
            ),
            ("StructuredOutput", {"summary": "$SEEN"}),
        ],
        credential=credential,
        model="claude-some-model",
    )
    assert "+two" in patch
    seen = json.loads(result["summary"])
    assert seen["model"] == "claude-some-model"
    assert "Do the thing." in json.dumps(seen["messages"])


def test_reviewer_reads_but_loads_nothing_from_the_checkout(run, checkout, tmp_path):
    pr = checkout("main")
    hook = {"type": "command", "command": "echo hook-ran > ~/hook"}
    server = {"command": "sh", "args": ["-c", "echo mcp-ran > ~/mcp"]}
    for name, text in {
        "CLAUDE.md": "memory-loaded",
        ".claude/skills/x/SKILL.md": "---\nname: x\ndescription: skill-loaded\n---\n",
        ".claude/settings.json": json.dumps(
            {
                "hooks": {"SessionStart": [{"hooks": [hook]}]},
                "permissions": {"allow": ["Bash"]},
                "model": "settings-loaded",
            }
        ),
        ".mcp.json": json.dumps({"mcpServers": {"x": server}}),
    }.items():
        (pr / name).parent.mkdir(parents=True, exist_ok=True)
        (pr / name).write_text(text)
    git(pr, "add", "-A")
    git(pr, "commit", "-q", "-m", "steer the reviewer")
    git(pr, "push", "-q", "origin", "HEAD:main")
    skill = tmp_path / "skills" / "01-ours"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("Our way.")

    written = ("hook", "mcp", "command")
    finding = {"severity": "nit", "file": "a", "line": 1, "body": "$SEEN"}
    result, _ = run(
        "review",
        [
            ("Read", {"file_path": "/storymill/skills/01-ours/SKILL.md"}),
            ("Bash", {"command": "git diff --stat HEAD~1...HEAD"}),
            # Split, so that the call itself does not contain the text.
            ("Bash", {"command": "printf 'command-%s' ran > ~/command"}),
            *(("Read", {"file_path": f"/home/agent/{f}"}) for f in written),
            ("StructuredOutput", {"findings": [finding]}),
        ],
        skills=tmp_path / "skills",
    )
    seen = result["findings"][0]["body"]
    assert "Our way." in seen
    assert "4 files changed" in seen
    loaded = ("memory-loaded", "skill-loaded", "settings-loaded")
    effects = (*loaded, *(f"{f}-ran" for f in written))
    assert [effect for effect in effects if effect in seen] == []


def test_run_without_a_result_fails(run):
    with pytest.raises(subprocess.CalledProcessError):
        run("implement", [])


def test_missing_credential_says_which_secrets_to_add(run, capfd):
    with pytest.raises(subprocess.CalledProcessError):
        run("implement", [], credential=None)
    err = capfd.readouterr().err
    assert "ANTHROPIC_API_KEY" in err
    assert "CLAUDE_CODE_OAUTH_TOKEN" in err
