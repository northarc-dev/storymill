from collections.abc import Sequence

from storymill.core.model import Action, AddLabel, Comment, RemoveLabel
from storymill.forge import Forge


def apply(actions: Sequence[Action], forge: Forge) -> list[Action]:
    """Apply the forge actions; return the agent actions (Implement, Review,
    Fix) for the caller to run in a step without the forge token."""
    agent_actions = []
    for action in actions:
        match action:
            case AddLabel(number, label):
                forge.add_label(number, label)
            case RemoveLabel(number, label):
                forge.remove_label(number, label)
            case Comment(number, body):
                forge.comment(number, body)
            case _:
                agent_actions.append(action)
    return agent_actions
