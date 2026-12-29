"""Turn the reviewer's result into one PR review and settle its earlier findings."""

from collections.abc import Sequence

from storymill.core.model import EarlierFinding
from storymill.forge import Forge
from storymill.results import EarlierStatus, Finding, ReviewResult


class InvalidReview(ValueError):
    pass


def settle_earlier(
    earlier: Sequence[EarlierFinding], statuses: list[EarlierStatus]
) -> tuple[dict[str, str], list[EarlierFinding]]:
    """Return (thread id -> closing reply, findings that are still open)."""
    by_id = {s.id: s for s in statuses}
    if len(by_id) != len(statuses):
        raise InvalidReview("an earlier finding has more than one status")
    if not by_id.keys() <= {f.id for f in earlier}:
        raise InvalidReview("a status has an unknown finding id")
    closed, still_open = {}, []
    for finding in earlier:
        status = by_id.get(finding.id)
        if (
            status is None
            or status.status == "still-open"
            # Only a person with write access may dismiss a finding.
            or status.status == "dismissed"
            and not any(reply.can_write for reply in finding.replies)
        ):
            still_open.append(finding)
        else:
            closed[finding.id] = f"{status.status.capitalize()}: {status.reason}"
    return closed, still_open


def build_review(
    findings: list[Finding],
    commentable: dict[str, set[int]],
    still_open: list[EarlierFinding],
) -> tuple[str, str, list[dict]]:
    """Return (event, body, inline comments). Findings on lines outside the
    diff go in the body, since GitHub rejects the whole review otherwise."""
    blocking = any(f.severity == "blocking" for f in [*findings, *still_open])
    event = "REQUEST_CHANGES" if blocking else "APPROVE"
    heading = "Changes requested" if blocking else "Approved"
    comments, outside = [], []
    for f in findings:
        text = f"**{f.severity}**: {f.body}"
        if f.line in commentable.get(f.file, set()):
            comments.append(
                {"path": f.file, "line": f.line, "side": "RIGHT", "body": text}
            )
        else:
            outside.append(f"- `{f.file}:{f.line}` {text}")
    body = f"**storymill review: {heading}**"
    if outside:
        body += "\n\nOn lines outside the diff:\n" + "\n".join(outside)
    return event, body, comments


def close_settled(
    forge: Forge, result: ReviewResult, earlier: Sequence[EarlierFinding]
) -> None:
    """Close the settled threads. Run it before post_review and with the writer
    App's token: GitHub lets only tokens that can push resolve threads."""
    closed, _ = settle_earlier(earlier, result.earlier)
    for thread_id, reply in closed.items():
        forge.close_thread(thread_id, reply)


def post_review(
    forge: Forge,
    pr: int,
    commit: str,
    result: ReviewResult,
    earlier: Sequence[EarlierFinding],
) -> str:
    """Post the review with the reviewer App's token. `earlier` is what the
    reviewer was given. Returns the event."""
    _, still_open = settle_earlier(earlier, result.earlier)
    event, body, comments = build_review(
        result.findings, forge.commentable_lines(pr), still_open
    )
    forge.post_review(pr, commit, event, body, comments)
    return event
