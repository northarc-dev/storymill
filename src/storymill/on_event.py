import re

from storymill.core.decide import decide
from storymill.core.model import Action, Config, Event, Fix, Implement, Review
from storymill.executor import apply
from storymill.forge import Forge
from storymill.prompts import fix_prompt, implement_prompt, issue_text, review_prompt
from storymill.task import Task


def on_event(event: Event, forge: Forge, config: Config, base: str) -> Task | None:
    """Apply what the event calls for; return the agent run it needs, if any.
    `base` is the head of the default branch."""
    if event.number is None:
        return None
    if event.kind == "issue_labeled":
        state = forge.issue_state(event.number, event.sender)
    else:
        state = forge.pr_state(event.number, event.sender)
    agent_actions = apply(decide(event, state, config), forge)
    if not agent_actions:
        return None
    [action] = agent_actions
    return _create_task(action, forge, config, base)


def branch_name(issue: int, title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].rstrip("-")
    return f"agent/{issue}-{slug}" if slug else f"agent/{issue}"


def _issue_behind(branch: str, forge: Forge) -> str:
    match = re.match(r"agent/(\d+)", branch)
    if not match:  # a person made the branch
        return ""
    number = int(match[1])
    return issue_text(number, *forge.read_issue(number))


def _create_task(action: Action, forge: Forge, config: Config, base: str) -> Task:
    match action:
        case Implement(issue):
            title, body = forge.read_issue(issue)
            return Task(
                role="implement",
                number=issue,
                title=title,
                branch=branch_name(issue, title),
                sha=base,
                harness=config.roles["implement"].harness,
                model=config.roles["implement"].model,
                prompt=implement_prompt(issue, title, body),
            )
        case Review(pr):
            title, body = forge.read_issue(pr)
            branch, sha = forge.agent_head(pr)
            earlier = tuple(forge.earlier_findings(pr))
            return Task(
                role="review",
                number=pr,
                title=title,
                branch=branch,
                sha=sha,
                harness=config.roles["review"].harness,
                model=config.roles["review"].model,
                prompt=review_prompt(
                    pr, title, body, _issue_behind(branch, forge), base, earlier
                ),
                earlier=earlier,
            )
        case Fix(pr, reason):
            branch, sha = forge.agent_head(pr)
            return Task(
                role="fix",
                number=pr,
                title=f"Fix round ({reason})",
                branch=branch,
                sha=sha,
                harness=config.roles["fix"].harness,
                model=config.roles["fix"].model,
                prompt=fix_prompt(action, _issue_behind(branch, forge), forge),
            )
        case _:
            raise TypeError(f"not an agent action: {action}")
