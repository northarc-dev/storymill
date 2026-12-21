import pytest

from storymill.config import ConfigError, load_config, parse_config
from storymill.core.model import Config, Role


def write(tmp_path, text):
    (tmp_path / ".storymill").mkdir()
    (tmp_path / ".storymill" / "config.yml").write_text(text)


def test_missing_file_gives_defaults(tmp_path):
    assert load_config(tmp_path) == Config()


def test_empty_file_gives_defaults(tmp_path):
    write(tmp_path, "")
    assert load_config(tmp_path) == Config()


def test_defaults():
    config = Config()
    assert config.round_cap == 3
    assert config.ci_workflows == ()
    assert config.labels.ready == "agent:ready"
    assert set(config.roles) == {"implement", "review", "fix"}


def test_overrides_merge_with_defaults(tmp_path):
    write(
        tmp_path,
        """
round_cap: 5
ci:
  workflows: [ci, lint]
labels:
  ready: go
roles:
  review:
    model: some-model
    timeout_minutes: 10
project: Roadmap
""",
    )
    config = load_config(tmp_path)
    assert config.round_cap == 5
    assert config.ci_workflows == ("ci", "lint")
    assert config.labels.ready == "go"
    assert config.labels.needs_human == "agent:needs-human"
    assert config.roles["review"] == Role(model="some-model", timeout_minutes=10)
    assert config.roles["implement"] == Role()
    assert config.project == "Roadmap"


@pytest.mark.parametrize(
    "data",
    [
        [],
        {"round_cap": 0},
        {"round_cap": "3"},
        {"round_cap": True},
        {"rounds": 3},
        {"labels": {"ready": ""}},
        {"labels": {"done": "x"}},
        {"ci": {"workflows": "ci"}},
        {"ci": {"workflows": [""]}},
        {"roles": {"planner": {}}},
        {"roles": {"review": {"harness": "nope"}}},
        {"roles": {"review": {"timeout_minutes": 0}}},
        {"roles": {"review": {"timeout_minutes": 999}}},
        {"roles": {"review": {"temperature": 1}}},
        {"project": 5},
    ],
)
def test_invalid_config_is_rejected(data):
    with pytest.raises(ConfigError):
        parse_config(data)


def test_broken_yaml_names_the_file(tmp_path):
    write(tmp_path, "round_cap: [")
    with pytest.raises(ConfigError, match="config.yml"):
        load_config(tmp_path)
