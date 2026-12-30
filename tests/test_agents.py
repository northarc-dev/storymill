import json

import pytest

from storymill import agents
from storymill.agents import PATCH, RESULT, Adapter, run_agent
from storymill.git import git
from storymill.results import EarlierStatus, ReviewResult
from storymill.task import Task

pytestmark = pytest.mark.docker


@pytest.fixture
def run(remote, checkout, tmp_path, monkeypatch):
    """Run an adapter in a container; return its output folder and checkout."""

    def run(role, script=None, env=(), skills=tmp_path / "no-skills"):
        if script:
            path = tmp_path / "scripted.py"
            path.write_text(
                "import os, pathlib, subprocess\n"
                "out = pathlib.Path(os.environ['STORYMILL_OUT'])\n"
                "(out / 'result.json').write_text('{}')\n" + script
            )
            monkeypatch.setitem(agents.ADAPTERS, "scripted", Adapter(path, env))
        task = Task(
            role=role,
            number=7,
            title="Add thing",
            branch="agent/7-add-thing",
            sha=git(remote, "rev-parse", "main").strip(),
            harness="scripted" if script else "fake",
            prompt="Do the thing.",
        )
        work, out = checkout(task.sha), tmp_path / "out"
        run_agent(task, skills, work, out)
        return out, work

    return run


def review(run):
    out, _ = run("review")
    return ReviewResult.model_validate_json((out / RESULT).read_bytes())


def test_fake_implementer_edits_a_file(run):
    out, _ = run("implement")
    assert json.loads((out / RESULT).read_text())["summary"]
    assert "+implement" in (out / PATCH).read_text()


def test_fake_reviewer_approves_by_default(run, monkeypatch):
    monkeypatch.delenv("STORYMILL_FAKE_VERDICT", raising=False)
    monkeypatch.delenv("STORYMILL_FAKE_EARLIER", raising=False)
    assert review(run) == ReviewResult(earlier=[], findings=[])


def test_fake_reviewer_does_what_its_variables_say(run, monkeypatch):
    status = {"id": "T1", "status": "fixed", "reason": "Gone."}
    monkeypatch.setenv("STORYMILL_FAKE_VERDICT", "block")
    monkeypatch.setenv("STORYMILL_FAKE_EARLIER", json.dumps([status]))
    result = review(run)
    assert [f.severity for f in result.findings] == ["blocking"]
    assert result.earlier == [EarlierStatus(**status)]


def test_reviewer_cannot_write_to_the_checkout(run):
    script = """
for path in ("new.txt", ".git/hooks/pre-commit"):
    try:
        pathlib.Path(path).write_text("x")
    except OSError:
        continue
    raise SystemExit(f"wrote {path}")
"""
    out, work = run("review", script)
    assert not (work / "new.txt").exists()
    assert not (out / PATCH).read_bytes()


def test_agent_sees_only_the_variables_its_adapter_names(run, monkeypatch):
    monkeypatch.setenv("NAMED", "yes")
    monkeypatch.setenv("GH_TOKEN", "secret")
    script = (
        "(out / 'result.json').write_text(__import__('json').dumps(dict(os.environ)))"
    )
    out, _ = run("implement", script, env=("NAMED",))
    seen = json.loads((out / RESULT).read_text())
    assert seen["NAMED"] == "yes"
    assert "GH_TOKEN" not in seen


def test_agent_can_read_the_prompt_and_its_skills(run, tmp_path):
    skill = tmp_path / "skills" / "01-ours"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text("Our way.")
    script = """
prompt = pathlib.Path(os.environ["STORYMILL_PROMPT"]).read_text()
assert "Do the thing." in prompt
[path] = [w for w in prompt.split() if w.endswith("SKILL.md")]
assert pathlib.Path(path).read_text() == "Our way."
"""
    run("review", script, skills=tmp_path / "skills")


def test_git_config_set_by_the_agent_never_runs_outside(run, tmp_path):
    marker = tmp_path / "ran-outside"
    script = f"""
pathlib.Path("a").write_text("a")
pathlib.Path(".gitattributes").write_text("* filter=evil")
subprocess.run(["git", "config", "filter.evil.clean", "touch {marker}; cat"], check=True)
subprocess.run(["git", "config", "core.fsmonitor", "touch {marker}; false"], check=True)
"""
    out, _ = run("implement", script)
    assert not marker.exists()
    assert "+a" in (out / PATCH).read_text()


def test_result_must_not_link_to_a_file_outside(run):
    script = """
(out / "result.json").unlink()
(out / "result.json").symlink_to("/etc/passwd")
"""
    with pytest.raises(ValueError, match="symlink"):
        run("implement", script)
