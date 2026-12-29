from dataclasses import dataclass, field

from storymill.core.model import EarlierFinding, Event, IssueState, PrState


@dataclass
class FakeForge:
    """In-memory Forge: preset event and states, records every write."""

    event: Event = field(default_factory=lambda: Event("other", ""))
    issues: dict[int, IssueState] = field(default_factory=dict)
    prs: dict[int, PrState] = field(default_factory=dict)
    labels: dict[int, set[str]] = field(default_factory=dict)
    comments: dict[int, list[str]] = field(default_factory=dict)
    diff_lines: dict[str, set[int]] = field(default_factory=dict)
    earlier: list[EarlierFinding] = field(default_factory=list)
    closed_threads: dict[str, str] = field(default_factory=dict)  # id -> reply
    heads: dict[int, tuple[str, str]] = field(default_factory=dict)
    requests: list[str] = field(default_factory=list)
    ci_logs: str = ""
    opened: list[tuple[str, str, str]] = field(default_factory=list)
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
        self.opened.append((branch, title, body))
        return f"https://example.test/pr/{branch}"

    def agent_head(self, pr: int) -> tuple[str, str]:
        return self.heads[pr]

    def change_requests(self, pr: int) -> list[str]:
        return self.requests

    def failed_ci_logs(self, pr: int) -> str:
        return self.ci_logs

    def add_label(self, number: int, label: str) -> None:
        self.labels.setdefault(number, set()).add(label)

    def remove_label(self, number: int, label: str) -> None:
        self.labels.get(number, set()).discard(label)

    def comment(self, number: int, body: str) -> None:
        self.comments.setdefault(number, []).append(body)

    def commentable_lines(self, pr: int) -> dict[str, set[int]]:
        return self.diff_lines

    def earlier_findings(self, pr: int) -> list[EarlierFinding]:
        return [f for f in self.earlier if f.id not in self.closed_threads]

    def close_thread(self, thread_id: str, reply: str) -> None:
        self.closed_threads[thread_id] = reply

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
