from storymill.core.model import EarlierFinding, Fix
from storymill.forge import Forge


def implement_prompt(issue: int, title: str, body: str) -> str:
    return f"Implement issue #{issue}: {title}\n\n{body}\n"


def review_prompt(
    pr: int, title: str, body: str, earlier: tuple[EarlierFinding, ...]
) -> str:
    prompt = f"Review pull request #{pr}: {title}\n\n{body}\n"
    if earlier:
        findings = "\n".join(_render(f) for f in earlier)
        prompt += f"\nYour earlier findings that are still open:\n{findings}\n"
    return prompt


def fix_prompt(action: Fix, forge: Forge) -> str:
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
    heading = f"- [{finding.id}] {finding.severity}, {where}: {finding.body}"
    return "\n".join([heading, *replies])
