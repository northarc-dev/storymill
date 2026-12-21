from dataclasses import dataclass, field

from storymill.core.model import Event, IssueState, PrState


@dataclass
class FakeForge:
    """In-memory Forge: preset event and states, records every write."""

    event: Event | None = None
    issues: dict[int, IssueState] = field(default_factory=dict)
    prs: dict[int, PrState] = field(default_factory=dict)
    labels: dict[int, set[str]] = field(default_factory=dict)
    comments: dict[int, list[str]] = field(default_factory=dict)
    diff_lines: dict[str, set[int]] = field(default_factory=dict)
    open_threads: int = 0  # the reviewer's unresolved threads
    reviews: list[dict] = field(default_factory=list)

    def read_event(self) -> Event:
        return self.event

    def issue_state(self, number: int, sender: str) -> IssueState:
        return self.issues[number]

    def pr_state(self, number: int, sender: str) -> PrState:
        return self.prs[number]

    def read_issue(self, number: int) -> tuple[str, str]:
        return f"Issue {number}", ""

    def open_pr(self, branch: str, title: str, body: str) -> str:
        return f"https://example.test/pr/{branch}"

    def add_label(self, number: int, label: str) -> None:
        self.labels.setdefault(number, set()).add(label)

    def remove_label(self, number: int, label: str) -> None:
        self.labels.get(number, set()).discard(label)

    def comment(self, number: int, body: str) -> None:
        self.comments.setdefault(number, []).append(body)

    def commentable_lines(self, pr: int) -> dict[str, set[int]]:
        return self.diff_lines

    def resolve_own_threads(self, pr: int) -> None:
        self.open_threads = 0

    def post_review(
        self, pr: int, commit: str, event: str, body: str, comments: list[dict]
    ) -> None:
        self.reviews.append(
            {
                "pr": pr,
                "commit": commit,
                "event": event,
                "body": body,
                "comments": comments,
            }
        )
