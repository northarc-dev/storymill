"""Deterministic agent for tests and E2E runs without LLM cost.

STORYMILL_FAKE_VERDICT=approve|block sets what the reviewer says.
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
            result = {
                "verdict": "request_changes",
                "findings": [
                    {
                        "severity": "blocking",
                        "file": FAKE_FILE,
                        "line": 1,
                        "body": "Fake blocking finding.",
                    }
                ],
            }
        else:
            result = {"verdict": "approve", "findings": []}
    else:
        with open(FAKE_FILE, "a") as f:
            f.write(f"{role}\n")
        result = {"summary": f"Fake {role}: appended a line to {FAKE_FILE}."}
    (out / "result.json").write_text(json.dumps(result))


if __name__ == "__main__":
    main()
