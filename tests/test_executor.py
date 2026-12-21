from fake_forge import FakeForge

from storymill.core.model import AddLabel, Comment, Fix, Implement, RemoveLabel
from storymill.executor import apply


def test_forge_actions_are_applied_and_agent_actions_returned():
    forge = FakeForge(labels={5: {"agent:ready"}})
    actions = [
        RemoveLabel(5, "agent:ready"),
        AddLabel(9, "agent:needs-human"),
        Comment(9, "Stopped."),
        Fix(9, "ci"),
    ]
    assert apply(actions, forge) == [Fix(9, "ci")]
    assert forge.labels == {5: set(), 9: {"agent:needs-human"}}
    assert forge.comments == {9: ["Stopped."]}


def test_agent_only_actions_touch_nothing():
    forge = FakeForge()
    assert apply([Implement(5)], forge) == [Implement(5)]
    assert forge.labels == {} and forge.comments == {}
