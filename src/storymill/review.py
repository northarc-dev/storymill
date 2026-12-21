"""Turn the reviewer's result.json into one PR review."""

from dataclasses import dataclass

from storymill.forge import Forge

SEVERITIES = ("blocking", "nit")


class InvalidReview(ValueError):
    pass


@dataclass(frozen=True)
class Finding:
    severity: str
    file: str
    line: int
    body: str


def parse_findings(result: dict) -> list[Finding]:
    """Validate agent output: it is untrusted, so reject anything malformed.
    The verdict field is ignored; it follows from the findings."""
    findings = result.get("findings") if isinstance(result, dict) else None
    if not isinstance(findings, list):
        raise InvalidReview("result.json needs a findings list")
    parsed = []
    for i, f in enumerate(findings):
        if not (
            isinstance(f, dict)
            and f.get("severity") in SEVERITIES
            and isinstance(f.get("file"), str)
            and f["file"]
            and type(f.get("line")) is int
            and f["line"] >= 1
            and isinstance(f.get("body"), str)
            and f["body"].strip()
        ):
            raise InvalidReview(f"finding {i} is malformed: {f!r}")
        parsed.append(Finding(f["severity"], f["file"], f["line"], f["body"]))
    return parsed


def build_review(
    findings: list[Finding], commentable: dict[str, set[int]]
) -> tuple[str, str, list[dict]]:
    """Return (event, body, inline comments). Findings on lines outside the
    diff go in the body, since GitHub rejects the whole review otherwise."""
    blocking = any(f.severity == "blocking" for f in findings)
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


def post_review(forge: Forge, pr: int, commit: str, result: dict) -> str:
    """Resolve the reviewer's earlier threads, then post the new review.
    The reviewer raises again whatever is still wrong. Returns the event."""
    event, body, comments = build_review(
        parse_findings(result), forge.commentable_lines(pr)
    )
    forge.resolve_own_threads(pr)
    forge.post_review(pr, commit, event, body, comments)
    return event
