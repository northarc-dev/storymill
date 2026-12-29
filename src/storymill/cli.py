import argparse
import os
from pathlib import Path

from storymill.agents import RESULT, run_agent
from storymill.config import load_config
from storymill.finish import finish
from storymill.forge.github import GitHubForge
from storymill.git import git
from storymill.on_event import on_event
from storymill.results import ReviewResult
from storymill.review import post_review
from storymill.task import Task


def read_task(path: Path) -> Task:
    return Task.model_validate_json(path.read_bytes())


def cmd_on_event(args: argparse.Namespace) -> None:
    checkout = Path.cwd()
    config = load_config(checkout)
    forge = GitHubForge(args.repo, args.bot, args.reviewer, config.ci_workflows)
    base = git(checkout, "rev-parse", "HEAD").strip()
    task = on_event(forge.read_event(), forge, config, base)
    if task:
        args.task.write_text(task.model_dump_json())
        print(f"role={task.role}")
        print(f"sha={task.sha}")
        print(f"timeout={config.roles[task.role].timeout_minutes}")


def cmd_run_agent(args: argparse.Namespace) -> None:
    run_agent(read_task(args.task), Path.cwd(), args.out)


def cmd_finish(args: argparse.Namespace) -> None:
    token = os.environ["GH_TOKEN"]
    push_url = f"https://x-access-token:{token}@github.com/{args.repo}.git"
    forge = GitHubForge(args.repo)
    finish(read_task(args.task), args.out, Path.cwd(), forge, push_url)


def cmd_post_review(args: argparse.Namespace) -> None:
    task = read_task(args.task)
    result = ReviewResult.model_validate_json((args.out / RESULT).read_bytes())
    post_review(GitHubForge(args.repo), task.number, task.sha, result, task.earlier)


def main(argv: list[str] | None = None) -> int:
    repo = argparse.ArgumentParser(add_help=False)
    repo.add_argument("--repo", required=True, help="owner/name")
    task = argparse.ArgumentParser(add_help=False)
    task.add_argument("--task", required=True, type=Path, help="task file")
    out = argparse.ArgumentParser(add_help=False)
    out.add_argument("--out", required=True, type=Path, help="agent output folder")

    parser = argparse.ArgumentParser(prog="storymill")
    commands = parser.add_subparsers(dest="command", required=True)
    p = commands.add_parser(
        "on-event",
        parents=[repo, task],
        help="act on the GitHub event; write a task if an agent must run",
    )
    p.add_argument("--bot", required=True, help="writer App login, with [bot]")
    p.add_argument("--reviewer", required=True, help="reviewer App login, with [bot]")
    p.set_defaults(func=cmd_on_event)
    p = commands.add_parser(
        "run-agent", parents=[task, out], help="run the task's agent; needs no token"
    )
    p.set_defaults(func=cmd_run_agent)
    p = commands.add_parser(
        "finish",
        parents=[repo, task, out],
        help="push the agent's changes or close settled threads, as the writer App",
    )
    p.set_defaults(func=cmd_finish)
    p = commands.add_parser(
        "post-review", parents=[repo, task, out], help="post as the reviewer App"
    )
    p.set_defaults(func=cmd_post_review)
    args = parser.parse_args(argv)
    args.func(args)
    return 0
