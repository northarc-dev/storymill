import json
import subprocess

GITLEAKS = (
    "ghcr.io/gitleaks/gitleaks:v8.30.1@sha256:"
    "c00b6bd0aeb3071cbcb79009cb16a60dd9e0a7c60e2be9ab65d25e6bc8abbb7f"
)
FOUND = 42


class SecretFound(ValueError):
    pass


def scan(result: bytes, patch: bytes, known: dict[str, str]) -> None:
    """Raise if the result or a line the patch adds has one of the `known` secrets,
    given by name, or looks like it has another. Other lines were in the repo
    before."""
    added = [line for line in patch.split(b"\n") if line.startswith(b"+")]
    output = b"\n".join([result, *added])
    for name, value in known.items():
        if value and value.encode() in output:
            raise SecretFound(f"the agent's output contains {name}")
    process = subprocess.run(
        [
            *("docker", "run", "--rm", "-i", "--network", "none", GITLEAKS, "stdin"),
            *("--redact", "--no-banner", "--log-level", "error"),
            "--ignore-gitleaks-allow",  # the agent could write that comment
            *("--exit-code", str(FOUND)),
            *("--report-format", "json", "--report-path", "-"),
        ],
        input=output,
        check=False,
        stdout=subprocess.PIPE,
    )
    if process.returncode == FOUND:
        rules = sorted({leak["RuleID"] for leak in json.loads(process.stdout)})
        raise SecretFound(f"the agent's output matches: {', '.join(rules)}")
    process.check_returncode()
