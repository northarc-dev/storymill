import json
import os
import subprocess
from collections.abc import Callable
from functools import cache
from pathlib import Path
from urllib.parse import quote

import yaml

from storymill.core.model import (
    CiStatus,
    EarlierFinding,
    Event,
    IssueState,
    PrState,
    Reply,
    Verdict,
)

WRITE_PERMISSIONS = {"admin", "write"}  # the API reports maintain as write
CI_OK = {"success", "skipped", "neutral"}
# cancelled is left out: concurrency cancels superseded runs, so it is not red.
CI_RED = {"failure", "timed_out", "startup_failure", "action_required"}
LOG_CHARS = 20_000  # per workflow
VERDICTS: dict[str, Verdict] = {
    "APPROVED": "approved",
    "CHANGES_REQUESTED": "changes_requested",
}


def gh_api(*args: str):
    """Call `gh api`; auth comes from GH_TOKEN in the environment."""
    result = subprocess.run(
        ["gh", "api", *args], check=True, capture_output=True, text=True
    )
    return json.loads(result.stdout) if result.stdout else {}


def gh_list(path: str) -> list:
    pages = gh_api("--paginate", "--slurp", path)
    return [item for page in pages for item in page]


def parse_event(name: str, payload: dict) -> Event:
    sender = payload.get("sender", {}).get("login", "")
    if name == "issues" and payload.get("action") == "labeled":
        number = payload["issue"]["number"]
        return Event("issue_labeled", sender, number, label=payload["label"]["name"])
    if name == "pull_request":
        return Event("pr_updated", sender, payload["pull_request"]["number"])
    if name == "pull_request_review":
        return Event("review", sender, payload["pull_request"]["number"])
    if name == "issue_comment" and "pull_request" in payload["issue"]:
        number = payload["issue"]["number"]
        return Event("comment", sender, number, body=payload["comment"]["body"])
    if name == "workflow_run":
        prs = payload["workflow_run"].get("pull_requests") or []
        return Event("ci", sender, prs[0]["number"] if prs else None)
    return Event("other", sender)


def ci_workflows(checkout: Path) -> tuple[str, ...]:
    """The workflows that the running workflow waits for in its `workflow_run`
    trigger, as `checkout` has it. Empty: the repo has no CI."""
    # owner/repo/.github/workflows/storymill.yml@refs/heads/main
    workflow_ref = os.environ["GITHUB_WORKFLOW_REF"]
    path = checkout / workflow_ref.split("@")[0].split("/", 2)[2]
    if not path.exists():  # the PR that adds the workflow
        return ()
    # BaseLoader, because the others read the key `on` as True.
    triggers = yaml.load(path.read_text(), Loader=yaml.BaseLoader)["on"]
    if "workflow_run" not in triggers:
        return ()
    names = triggers["workflow_run"]["workflows"]
    return (names,) if isinstance(names, str) else tuple(names)


def latest_runs(runs: list[dict], workflows: tuple[str, ...]) -> dict[str, dict]:
    """Each configured workflow's last run. Runs come newest first, as the API
    returns them."""
    latest = {}
    for run in runs:
        if run["name"] in workflows:
            latest.setdefault(run["name"], run)
    return latest


def ci_status(runs: list[dict], workflows: tuple[str, ...]) -> CiStatus:
    if not workflows:
        return "none"
    latest = latest_runs(runs, workflows)
    status = "success"
    for name in workflows:
        run = latest.get(name)
        if run is None or run["status"] != "completed":
            status = "pending"
        elif run["conclusion"] in CI_RED:
            return "failure"
        elif run["conclusion"] not in CI_OK:
            status = "pending"
    return status


def latest_reviews_on(reviews: list[dict], head: str) -> dict[str, str]:
    """Each reviewer's last approve/request-changes on the head commit."""
    latest = {}
    for review in reviews:
        if (
            review["user"]  # null: deleted account
            and review["commit_id"] == head
            and review["state"] in ("APPROVED", "CHANGES_REQUESTED")
        ):
            latest[review["user"]["login"]] = review["state"]
    return latest


def parse_change_requests(
    reviews: list[dict],
    comments: list[dict],
    head: str,
    reviewer: str,
    can_write: Callable[[str], bool],
) -> list[str]:
    """What `reviewer` and write-access users who still request changes on the
    head wrote. `reviewer`'s inline comments are left out: they are earlier
    findings."""
    requesters = {
        user
        for user, state in latest_reviews_on(reviews, head).items()
        if state == "CHANGES_REQUESTED" and (user == reviewer or can_write(user))
    }
    requests = []
    for review in reviews:
        user = (review["user"] or {}).get("login")  # null: deleted account
        if (
            user not in requesters
            or review["state"] != "CHANGES_REQUESTED"
            or review["commit_id"] != head
        ):
            continue
        if review["body"]:
            requests.append(f"{user}: {review['body']}")
        if user == reviewer:
            continue
        for comment in comments:
            if comment["pull_request_review_id"] == review["id"]:
                line = comment.get("line") or comment.get("original_line")
                where = f"{comment['path']}:{line}" if line else comment["path"]
                requests.append(f"{user} on {where}: {comment['body']}")
    return requests


def commentable_lines(files: list[dict]) -> dict[str, set[int]]:
    """Lines on the new side of each file's diff hunks: the only lines an
    inline review comment may point at."""
    lines: dict[str, set[int]] = {}
    for file in files:
        seen = lines.setdefault(file["filename"], set())
        line = 0
        for row in (file.get("patch") or "").splitlines():
            if row.startswith("@@"):
                # @@ -a,b +c,d @@: the new side starts at line c
                line = int(row.split("+")[1].split(",")[0].split(" ")[0])
            elif row.startswith(("+", " ")):
                seen.add(line)
                line += 1
    return lines


def comment_login(comment: dict) -> str:
    """The author's login as REST spells it. GraphQL drops an App's [bot]
    suffix, which would let a user with the same name pass for the App."""
    author = comment.get("author") or {}  # null: deleted account
    suffix = "[bot]" if author.get("__typename") == "Bot" else ""
    return author.get("login", "") + suffix


def parse_earlier_findings(
    threads: list[dict],
    reviewer: str,
    apps: set[str],
    can_write: Callable[[str], bool],
) -> list[EarlierFinding]:
    """Unresolved threads that `reviewer` started. Replies from strangers are
    dropped: they are a prompt-injection risk."""
    can_write = cache(can_write)
    findings = []
    for thread in threads:
        comments = thread["comments"]["nodes"]
        if (
            thread["isResolved"]
            or not comments
            or comment_login(comments[0]) != reviewer
        ):
            continue
        text = comments[0]["body"]
        replies = []
        for comment in comments[1:]:
            login = comment_login(comment)
            trusted = bool(login) and login not in apps and can_write(login)
            if trusted or login in apps:
                replies.append(Reply(login, comment["body"], trusted))
        findings.append(
            EarlierFinding(
                id=thread["id"],
                # Without a known prefix, blocking is the safe reading.
                severity="nit" if text.startswith("**nit**:") else "blocking",
                file=thread["path"],
                line=thread["line"] or thread["originalLine"],
                body=text.removeprefix("**nit**:")
                .removeprefix("**blocking**:")
                .strip(),
                replies=tuple(replies),
            )
        )
    return findings


def is_open_agent_pr(pr: dict, repo: str) -> bool:
    head = pr["head"]
    # A fork could name its branch agent/*, so the repo must match too.
    same_repo = (head.get("repo") or {}).get("full_name") == repo
    is_open = pr["state"] == "open"
    return is_open and same_repo and head["ref"].startswith("agent/")


def fix_rounds(commits: list[dict], bot: str) -> int:
    by_bot = sum(1 for c in commits if (c.get("author") or {}).get("login") == bot)
    return max(by_bot - 1, 0)


class GitHubForge:
    def __init__(
        self,
        repo: str,
        bot: str = "",
        reviewer: str = "",
        ci_workflows: tuple[str, ...] = (),
    ):
        self.repo = repo
        self.bot = bot  # the writer App's user, e.g. northarc-storymill[bot]
        self.reviewer = reviewer  # the reviewer App's user
        self.ci_workflows = ci_workflows

    def _api(self, path: str, *args: str):
        return gh_api(f"repos/{self.repo}/{path}", *args)

    def _reviews(self, pr: int) -> list[dict]:
        return gh_list(f"repos/{self.repo}/pulls/{pr}/reviews?per_page=100")

    def _runs(self, head: str) -> list[dict]:
        return self._api(f"actions/runs?head_sha={head}&per_page=100")["workflow_runs"]

    def can_write(self, user: str) -> bool:
        if user in (self.bot, self.reviewer):
            return False
        try:
            perm = self._api(f"collaborators/{quote(user)}/permission")
        except subprocess.CalledProcessError:
            return False  # fail closed: unknown users are untrusted
        return perm.get("permission") in WRITE_PERMISSIONS

    def read_event(self) -> Event:
        with open(os.environ["GITHUB_EVENT_PATH"]) as f:
            return parse_event(os.environ["GITHUB_EVENT_NAME"], json.load(f))

    def issue_state(self, number: int, sender: str) -> IssueState:
        prs = gh_list(f"repos/{self.repo}/pulls?state=open&per_page=100")
        agent_prs = tuple(pr["number"] for pr in prs if is_open_agent_pr(pr, self.repo))
        return IssueState(number, self.can_write(sender), agent_prs)

    def pr_state(self, number: int, sender: str) -> PrState:
        pr = self._api(f"pulls/{number}")
        head = pr["head"]["sha"]
        reviews = latest_reviews_on(self._reviews(number), head)
        commits = gh_list(f"repos/{self.repo}/pulls/{number}/commits?per_page=100")
        return PrState(
            number=number,
            is_agent=is_open_agent_pr(pr, self.repo),
            labels=frozenset(label["name"] for label in pr["labels"]),
            sender_can_write=self.can_write(sender),
            ci=ci_status(self._runs(head), self.ci_workflows),
            bot_review=VERDICTS.get(reviews.get(self.reviewer, "")),
            human_changes_requested=any(
                state == "CHANGES_REQUESTED" and self.can_write(user)
                for user, state in reviews.items()
                if user != self.reviewer
            ),
            fix_rounds=fix_rounds(commits, self.bot),
        )

    def read_issue(self, number: int) -> tuple[str, str]:
        issue = self._api(f"issues/{number}")
        return issue["title"], issue["body"] or ""

    def open_pr(self, branch: str, title: str, body: str) -> str:
        base = gh_api(f"repos/{self.repo}")["default_branch"]
        pr = self._api(
            "pulls",
            *("-f", f"title={title}", "-f", f"head={branch}"),
            *("-f", f"base={base}", "-f", f"body={body}"),
        )
        return pr["html_url"]

    def agent_head(self, pr: int) -> tuple[str, str]:
        """The PR's branch and head commit."""
        data = self._api(f"pulls/{pr}")
        if not is_open_agent_pr(data, self.repo):
            raise ValueError(f"#{pr} is not an open agent PR of {self.repo}")
        return data["head"]["ref"], data["head"]["sha"]

    def change_requests(self, pr: int) -> list[str]:
        head = self._api(f"pulls/{pr}")["head"]["sha"]
        reviews = self._reviews(pr)
        comments = gh_list(f"repos/{self.repo}/pulls/{pr}/comments?per_page=100")
        return parse_change_requests(
            reviews, comments, head, self.reviewer, self.can_write
        )

    def failed_ci_logs(self, pr: int) -> str:
        head = self._api(f"pulls/{pr}")["head"]["sha"]
        latest = latest_runs(self._runs(head), self.ci_workflows)
        # shortcut: the end of the log only, so the last failed jobs win; cut
        # per job if fixers miss the cause.
        return "\n\n".join(
            f"{name}: {run['conclusion']}\n{self._failed_log(run['id'])[-LOG_CHARS:]}"
            for name, run in latest.items()
            if run["conclusion"] in CI_RED
        )

    def _failed_log(self, run_id: int) -> str:
        try:
            return subprocess.run(
                ["gh", "run", "view", str(run_id), "-R", self.repo, "--log-failed"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
        except subprocess.CalledProcessError as e:
            if "log not found" in e.stderr:  # a run without jobs has no log
                return "(no logs)"
            raise

    def add_label(self, number: int, label: str) -> None:
        self._api(f"issues/{number}/labels", "-f", f"labels[]={label}")

    def remove_label(self, number: int, label: str) -> None:
        try:
            self._api(f"issues/{number}/labels/{quote(label)}", "-X", "DELETE")
        except subprocess.CalledProcessError as e:
            if "HTTP 404" not in e.stderr:  # 404: already gone, which is fine
                raise

    def comment(self, number: int, body: str) -> None:
        self._api(f"issues/{number}/comments", "-f", f"body={body}")

    def commentable_lines(self, pr: int) -> dict[str, set[int]]:
        return commentable_lines(
            gh_list(f"repos/{self.repo}/pulls/{pr}/files?per_page=100")
        )

    def earlier_findings(self, pr: int) -> list[EarlierFinding]:
        owner, name = self.repo.split("/")
        # shortcut: first 100 comments per thread; paginate if threads get longer.
        pages = gh_api(
            *("graphql", "--paginate", "--slurp"),
            *("-f", f"owner={owner}", "-f", f"name={name}", "-F", f"pr={pr}"),
            "-f",
            "query=query($owner: String!, $name: String!, $pr: Int!,"
            " $endCursor: String) {"
            " repository(owner: $owner, name: $name) { pullRequest(number: $pr) {"
            " reviewThreads(first: 100, after: $endCursor) {"
            " pageInfo { hasNextPage endCursor }"
            " nodes { id isResolved path line originalLine comments(first: 100) {"
            " nodes { body author { login __typename } } } } } } } }",
        )
        threads = [
            thread
            for page in pages
            for thread in page["data"]["repository"]["pullRequest"]["reviewThreads"][
                "nodes"
            ]
        ]
        return parse_earlier_findings(
            threads, self.reviewer, {self.bot, self.reviewer}, self.can_write
        )

    def close_thread(self, thread_id: str, reply: str) -> None:
        gh_api(
            "graphql",
            *("-f", f"id={thread_id}", "-f", f"body={reply}"),
            "-f",
            "query=mutation($id: ID!, $body: String!) {"
            " addPullRequestReviewThreadReply(input:"
            " {pullRequestReviewThreadId: $id, body: $body}) { comment { id } }"
            " resolveReviewThread(input: {threadId: $id}) { thread { id } } }",
        )

    def post_review(
        self, pr: int, commit: str, event: str, body: str, comments: list[dict]
    ) -> None:
        payload = {
            "commit_id": commit,
            "event": event,
            "body": body,
            "comments": comments,
        }
        subprocess.run(
            ["gh", "api", f"repos/{self.repo}/pulls/{pr}/reviews", "--input", "-"],
            input=json.dumps(payload),
            check=True,
            capture_output=True,
            text=True,
        )
