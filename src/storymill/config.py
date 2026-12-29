"""Load .storymill/config.yml. The file is optional and only overrides."""

from dataclasses import fields, replace
from pathlib import Path

import yaml

from storymill.agents import ADAPTERS
from storymill.core.model import Config, Labels, Role
from storymill.skills import SkillNotFound, find_skill

CONFIG_PATH = Path(".storymill/config.yml")


class ConfigError(ValueError):
    pass


def load_config(repo_root: Path) -> Config:
    path = repo_root / CONFIG_PATH
    if not path.exists():
        return Config()
    try:
        data = yaml.safe_load(path.read_text()) or {}
    except yaml.YAMLError as e:
        raise ConfigError(f"{CONFIG_PATH}: {e}") from e
    config = parse_config(data)
    for name, role in config.roles.items():
        for skill in role.skills:
            try:
                find_skill(skill, repo_root)
            except SkillNotFound as e:
                raise ConfigError(f"roles.{name}.skills: {e}") from e
    return config


def parse_config(data: dict) -> Config:
    _expect(data, dict, "config")
    _known(data, {"round_cap", "labels", "ci", "roles", "project"}, "config")
    config = Config()
    if "round_cap" in data:
        cap = data["round_cap"]
        if type(cap) is not int or cap < 1:
            raise ConfigError("round_cap must be a whole number of at least 1")
        config = replace(config, round_cap=cap)
    if "labels" in data:
        config = replace(config, labels=_strings(data["labels"], Labels(), "labels"))
    if "ci" in data:
        ci = data["ci"]
        _expect(ci, dict, "ci")
        _known(ci, {"workflows"}, "ci")
        workflows = ci.get("workflows") or []
        if not isinstance(workflows, list) or not all(
            isinstance(w, str) and w for w in workflows
        ):
            raise ConfigError("ci.workflows must be a list of workflow names")
        config = replace(config, ci_workflows=tuple(workflows))
    if "roles" in data:
        roles = data["roles"]
        _expect(roles, dict, "roles")
        _known(roles, set(config.roles), "roles")
        merged = dict(config.roles)
        for name, role in roles.items():
            merged[name] = _role(role, merged[name], f"roles.{name}")
        config = replace(config, roles=merged)
    if "project" in data:
        if not isinstance(data["project"], str):
            raise ConfigError("project must be a string")
        config = replace(config, project=data["project"])
    return config


def _role(data, default: Role, where: str) -> Role:
    _expect(data, dict, where)
    _known(data, {"harness", "model", "timeout_minutes", "skills"}, where)
    timeout = data.get("timeout_minutes", default.timeout_minutes)
    if type(timeout) is not int or not 1 <= timeout <= 360:
        raise ConfigError(f"{where}.timeout_minutes must be 1 to 360")
    skills = data.get("skills", list(default.skills))
    if not isinstance(skills, list) or not all(
        isinstance(s, str) and s for s in skills
    ):
        raise ConfigError(f"{where}.skills must be a list of skills")
    strings = {k: v for k, v in data.items() if k in ("harness", "model")}
    role = _strings(strings, default, where)
    if role.harness not in ADAPTERS:
        raise ConfigError(
            f"{where}.harness must be one of {', '.join(sorted(ADAPTERS))}"
        )
    return replace(role, timeout_minutes=timeout, skills=tuple(skills))


def _strings(data, default, where: str):
    _expect(data, dict, where)
    names = {f.name for f in fields(default) if f.type is str or f.type == "str"}
    _known(data, names, where)
    for key, value in data.items():
        if not isinstance(value, str) or not value:
            raise ConfigError(f"{where}.{key} must be a non-empty string")
    return replace(default, **data)


def _expect(value, kind: type, where: str) -> None:
    if not isinstance(value, kind):
        raise ConfigError(f"{where} must be a mapping")


def _known(data: dict, allowed: set[str], where: str) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ConfigError(f"{where}: unknown keys {', '.join(unknown)}")
