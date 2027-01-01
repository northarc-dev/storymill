import json
import subprocess

GITLEAKS = (
    "ghcr.io/gitleaks/gitleaks:v8.30.1@sha256:"
    "c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"
)
# gitleaks' own rules know Claude API keys, but not subscription tokens.
CONFIG = """
[extend]
useDefault = true

[[rules]]
id = "claude-oauth-token"
regex = '''sk-ant-oat[0-9]{2}-[A-Za-z0-9_-]{20,}'''
keywords = ["sk-ant-oat"]
"""
FOUND = 42


class SecretFound(ValueError):
    pass


def scan(result: bytes, patch: bytes) -> None:
    """Raise if the result or a line the patch adds looks like it has a secret.
    Other lines were in the repo before."""
    added = [line for line in patch.split(b"\n") if line.startswith(b"+")]
    process = subprocess.run(
        [
            *("docker", "run", "--rm", "-i", "--network", "none"),
            *("-e", f"GITLEAKS_CONFIG_TOML={CONFIG}", GITLEAKS, "stdin"),
            *("--redact", "--no-banner", "--log-level", "error"),
            "--ignore-gitleaks-allow",  # the agent could write that comment
            *("--exit-code", str(FOUND)),
            *("--report-format", "json", "--report-path", "-"),
        ],
        input=b"\n".join([result, *added]),
        check=False,
        stdout=subprocess.PIPE,
    )
    if process.returncode == FOUND:
        rules = sorted({leak["RuleID"] for leak in json.loads(process.stdout)})
        raise SecretFound(f"the agent's output matches: {', '.join(rules)}")
    process.check_returncode()
