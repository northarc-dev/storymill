import subprocess

import pytest

from storymill.agents import ADAPTERS, Adapter
from storymill.cli import TASK, main
from storymill.git import git
from storymill.secret_scan import SecretFound
from storymill.task import Task


def test_console_script_shows_help():
    result = subprocess.run(
        ["storymill", "--help"], check=True, capture_output=True, text=True
    )
    assert "storymill" in result.stdout


def test_command_is_required():
    with pytest.raises(SystemExit) as exc:
        main([])
    assert exc.value.code == 2


@pytest.mark.docker
def test_run_agent_stops_when_the_agent_leaks_its_secret(
    checkout, tmp_path, monkeypatch
):
    script = tmp_path / "leak.py"
    script.write_text(
        "import os, pathlib\n"
        "pathlib.Path('leak').write_text(os.environ['SOME_KEY'])\n"
        "pathlib.Path(os.environ['STORYMILL_OUT'], 'result.json').write_text('{}')\n"
    )
    monkeypatch.setitem(ADAPTERS, "leaky", Adapter(script, secrets=("SOME_KEY",)))
    monkeypatch.setenv("SOME_KEY", "plain-words")
    work = checkout("main")
    task = Task(
        role="implement",
        number=7,
        title="Add thing",
        branch="agent/7-add-thing",
        sha=git(work, "rev-parse", "HEAD").strip(),
        harness="leaky",
        model="",
        prompt="Do the thing.",
    )
    (tmp_path / "task").mkdir()
    (tmp_path / "task" / TASK).write_text(task.model_dump_json())
    monkeypatch.chdir(work)
    with pytest.raises(SecretFound, match="SOME_KEY"):
        main(
            [
                "run-agent",
                "--task",
                f"{tmp_path / 'task'}",
                "--out",
                f"{tmp_path / 'out'}",
            ]
        )
