import argparse
import os
from pathlib import Path

from storymill.forge.github import GitHubForge
from storymill.implement import implement


def cmd_implement(args: argparse.Namespace) -> None:
    forge = GitHubForge(args.repo, bot="")
    title, body = forge.read_issue(args.issue)
    push_url = (
        f"https://x-access-token:{os.environ['GH_TOKEN']}@github.com/{args.repo}.git"
    )
    branch, summary = implement(
        Path.cwd(), args.issue, title, body, args.harness, push_url
    )
    print(forge.open_pr(branch, title, f"{summary}\n\nCloses #{args.issue}"))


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
