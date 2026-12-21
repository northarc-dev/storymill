import json
import subprocess


def gh_api(*args: str) -> dict:
    """Call `gh api`; auth comes from GH_TOKEN in the environment."""
    result = subprocess.run(
        ["gh", "api", *args], check=True, capture_output=True, text=True
    )
    return json.loads(result.stdout) if result.stdout else {}
