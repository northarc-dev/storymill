import argparse
import os
from pathlib import Path

from storymill.forge.github import gh_api
from storymill.implement import implement


def cmd_implement(args: argparse.Namespace) -> None:
    repo = args.repo
    issue = gh_api(f"repos/{repo}/issues/{args.issue}")
    push_url = f"https://x-access-token:{os.environ['GH_TOKEN']}@github.com/{repo}.git"
    branch, summary = implement(
        Path.cwd(),
        args.issue,
        issue["title"],
        issue["body"] or "",
        args.harness,
        push_url,
    )
    base = gh_api(f"repos/{repo}")["default_branch"]
    pr = gh_api(
        f"repos/{repo}/pulls",
        "-f",
        f"title={issue['title']}",
        "-f",
        f"head={branch}",
        "-f",
        f"base={base}",
        "-f",
        f"body={summary}\n\nCloses #{args.issue}",
    )
    print(pr["html_url"])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="storymill")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser("implement", help="implement an issue and open a PR")
    p.add_argument("--repo", required=True, help="owner/name")
    p.add_argument("--issue", required=True, type=int)
    p.add_argument("--harness", default="fake")
    p.set_defaults(func=cmd_implement)
    args = parser.parse_args(argv)
    args.func(args)
    return 0
