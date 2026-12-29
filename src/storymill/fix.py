import tempfile
from pathlib import Path

from storymill.agents import run_agent
from storymill.core.model import EarlierFinding, Fix
from storymill.forge import Forge
from storymill.implement import git, push
from storymill.results import FixResult


def build_prompt(action: Fix, forge: Forge) -> str:
    """What the fixer needs for this trigger. A command gets everything open,
    since it may follow a stop for red CI as well as for a review."""
    parts = [f"Fix pull request #{action.pr}."]
    if action.note:
        parts.append(f"Request from a maintainer:\n{action.note}")
    if action.reason != "review" and (logs := forge.failed_ci_logs(action.pr)):
        parts.append(f"CI failed:\n{logs}")
    if action.reason != "ci":
        findings = [
            _render(f)
            for f in forge.earlier_findings(action.pr)
            if f.severity == "blocking"
        ]
        if findings:
            parts.append("Open review findings:\n" + "\n".join(findings))
        if requests := forge.change_requests(action.pr):
            parts.append("Change requests:\n" + "\n\n".join(requests))
    return "\n\n".join(parts) + "\n"


def _render(finding: EarlierFinding) -> str:
    where = f"{finding.file}:{finding.line}" if finding.line else finding.file
    replies = [f"  - {r.author} replied: {r.body}" for r in finding.replies]
    return "\n".join([f"- {where}: {finding.body}", *replies])


def fix(checkout: Path, action: Fix, forge: Forge, harness: str, push_url: str) -> str:
    """Run the fixer on the PR's branch and push one commit; return its summary.

    A fix without changes pushes an empty commit: rounds are counted from
    commits, so the failed round still counts, and CI and review run again.
    """
    branch = forge.agent_branch(action.pr)
    text = build_prompt(action, forge)
    git(checkout, "fetch", push_url, f"refs/heads/{branch}")
    git(checkout, "switch", "-C", branch, "FETCH_HEAD")
    with tempfile.TemporaryDirectory() as tmp:
        prompt = Path(tmp) / "prompt.md"
        prompt.write_text(text)
        result = run_agent(harness, FixResult, checkout, prompt, Path(tmp) / "out")
    git(checkout, "add", "-A")
    message = f"Fix round ({action.reason})"
    if not git(checkout, "status", "--porcelain"):
        message += ": no changes"
    git(checkout, "commit", "--allow-empty", "-m", message)
    push(checkout, push_url, branch)
    return result.summary
