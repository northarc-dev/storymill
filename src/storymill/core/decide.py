"""event + state -> actions. State-driven: the event only says what woke us
up, so a dropped event loses nothing; the next one sees the same state."""

from storymill.core.model import (
    Action,
    AddLabel,
    Comment,
    Config,
    Event,
    Fix,
    Implement,
    IssueState,
    PrState,
    RemoveLabel,
    Review,
)

FIX_COMMAND = "/storymill fix"


def decide(event: Event, state: IssueState | PrState, config: Config) -> list[Action]:
    if isinstance(state, IssueState):
        return _decide_issue(event, state, config)
    return _decide_pr(event, state, config)


def _decide_issue(event: Event, state: IssueState, config: Config) -> list[Action]:
    ready = config.labels.ready
    if (
        event.kind != "issue_labeled"
        or event.label != ready
        or not state.sender_can_write
    ):
        return []
    if state.open_agent_prs:
        pr = state.open_agent_prs[0]
        return [
            RemoveLabel(state.number, ready),
            Comment(
                state.number,
                f"Busy with #{pr}. Add `{ready}` again once it is merged or closed.",
            ),
        ]
    return [Implement(state.number)]


def _decide_pr(event: Event, state: PrState, config: Config) -> list[Action]:
    labels = config.labels
    if not state.is_agent:
        return []
    if event.kind == "comment":
        command = event.body.strip()
        if not state.sender_can_write or not _is_fix_command(command):
            return []
        # An explicit human request beats the cap; it still counts as a round.
        return [
            *(RemoveLabel(state.number, label) for label in _terminal(state, config)),
            Fix(state.number, "command", command[len(FIX_COMMAND) :].strip()),
        ]
    if _terminal(state, config):
        return []
    if state.ci == "failure":
        return _fix_or_stop(state, "ci", config)
    if state.human_changes_requested or state.bot_review == "changes_requested":
        return _fix_or_stop(state, "review", config)
    if state.bot_review == "approved":
        return [AddLabel(state.number, labels.ready_for_human)]
    if state.ci in ("success", "none"):
        return [Review(state.number)]
    return []


def _is_fix_command(text: str) -> bool:
    return text == FIX_COMMAND or text.startswith(FIX_COMMAND + " ")


def _terminal(state: PrState, config: Config) -> list[str]:
    done = (config.labels.ready_for_human, config.labels.needs_human)
    return [label for label in done if label in state.labels]


def _fix_or_stop(state: PrState, reason, config: Config) -> list[Action]:
    if state.fix_rounds >= config.round_cap:
        return [
            AddLabel(state.number, config.labels.needs_human),
            Comment(
                state.number,
                f"Stopped after {state.fix_rounds} fix rounds. "
                f"Comment `{FIX_COMMAND} <note>` to run one more.",
            ),
        ]
    return [Fix(state.number, reason)]
