import argparse
import os
from pathlib import Path

from storymill.config import load_config
from storymill.core.model import Fix
from storymill.fix import fix
from storymill.forge.github import GitHubForge
from storymill.implement import implement


def push_url(repo: str) -> str:
    return f"https://x-access-token:{os.environ['GH_TOKEN']}@github.com/{repo}.git"


def cmd_implement(args: argparse.Namespace) -> None:
    forge = GitHubForge(args.repo, bot="")
    title, body = forge.read_issue(args.issue)
    branch, summary = implement(
        Path.cwd(), args.issue, title, body, args.harness, push_url(args.repo)
    )
    print(forge.open_pr(branch, title, f"{summary}\n\nCloses #{args.issue}"))


def cmd_fix(args: argparse.Namespace) -> None:
    # Read before the PR's branch is checked out: an agent could edit the config.
    config = load_config(Path.cwd())
    forge = GitHubForge(args.repo, args.bot, args.reviewer, config.ci_workflows)
    action = Fix(args.pr, args.reason, args.note)
    print(fix(Path.cwd(), action, forge, args.harness, push_url(args.repo)))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="storymill")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", required=True, help="owner/name")
    common.add_argument("--harness", default="fake")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser(
        "implement", parents=[common], help="implement an issue and open a PR"
    )
    p.add_argument("--issue", required=True, type=int)
    p.set_defaults(func=cmd_implement)
    p = commands.add_parser(
        "fix", parents=[common], help="run one fix round on an agent PR"
    )
    p.add_argument("--pr", required=True, type=int)
    p.add_argument("--reason", required=True, choices=["review", "ci", "command"])
    p.add_argument("--note", default="", help="text after /storymill fix")
    p.add_argument("--bot", required=True, help="writer App login, with [bot]")
    p.add_argument("--reviewer", required=True, help="reviewer App login, with [bot]")
    p.set_defaults(func=cmd_fix)
    args = parser.parse_args(argv)
    args.func(args)
    return 0
