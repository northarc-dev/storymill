"""Deterministic agent for tests and E2E runs without LLM cost.

STORYMILL_FAKE_VERDICT=approve|block sets what the reviewer says.
STORYMILL_FAKE_EARLIER is a JSON list of {id, status, reason}: the reviewer's
statuses for its earlier findings (default: none, so they all stay open).
"""

import json
import os
from pathlib import Path

FAKE_FILE = "storymill-fake.txt"


def main() -> None:
    role = os.environ["STORYMILL_ROLE"]
    out = Path(os.environ["STORYMILL_OUT"])
    if role == "review":
        if os.environ.get("STORYMILL_FAKE_VERDICT", "approve") == "block":
            findings = [
                {
                    "severity": "blocking",
                    "file": FAKE_FILE,
                    "line": 1,
                    "body": "Fake blocking finding.",
                }
            ]
        else:
            findings = []
        earlier = json.loads(os.environ.get("STORYMILL_FAKE_EARLIER") or "[]")
        result = {"earlier": earlier, "findings": findings}
    else:
        with open(FAKE_FILE, "a") as f:
            f.write(f"{role}\n")
        result = {"summary": f"Fake {role}: appended a line to {FAKE_FILE}."}
    (out / "result.json").write_text(json.dumps(result))


if __name__ == "__main__":
    main()
