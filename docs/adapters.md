# Writing a harness adapter

An adapter runs one coding agent (Claude Code, opencode, ...) for storymill. It is a Python script, listed under a name in `ADAPTERS` in `src/storymill/agents/__init__.py` with the environment variables it needs: `secrets`, such as an API key, and `env` for the rest. Each also has to be passed to the run-agent step in `.github/workflows/loop.yml`. A repo picks it with `roles.<role>.harness` in its config. `agents/fake.py` is the smallest example, `agents/claude_code.py` a real one.

The script runs inside the agent's container with the image's `python3`, so it can only use the standard library.

## What the adapter gets

The working directory is a git checkout of the commit to work on, read-only for the reviewer. Besides the variables listed for the adapter, only these are set:

| Variable | Value |
|---|---|
| `STORYMILL_ROLE` | `implement`, `review` or `fix` |
| `STORYMILL_PROMPT` | Path of the prompt file. It is complete: rules, role, skills to read, task and result format. Pass it on unchanged. |
| `STORYMILL_SCHEMA` | Path of the JSON Schema for the result, the same as in the prompt |
| `STORYMILL_MODEL` | `roles.<role>.model` from the config; empty means the harness picks |
| `STORYMILL_OUT` | Folder for the result, outside the checkout |
| `HOME` | An empty folder the agent may write to |

The prompt names the skill files by absolute path, outside the checkout. The harness must be allowed to read them.

## What the adapter leaves behind

- **`$STORYMILL_OUT/result.json`**: the JSON object the prompt asks for. The agent ends its answer with it, so the adapter saves it; the reviewer cannot write files itself. The models are in `src/storymill/results.py`. If the harness can enforce a JSON Schema, give it `$STORYMILL_SCHEMA`.
- **Edits in the checkout**, for `implement` and `fix`. storymill turns them into one commit, so the agent does not have to commit. A reviewer cannot edit.
- **Exit code 0.** Anything else fails the run, and nothing is pushed or posted.

storymill treats all of it as untrusted: it scans it for the adapter's `secrets` and anything else that looks like a secret, validates the result, and applies the edits to a fresh checkout in another job.

## What the adapter must ensure

- The agent never waits for input: nobody is there to answer.
- What the script prints ends up in the workflow log, which is public in a public repo and is not scanned. Print progress, not the agent's text.
- The agent's binary is pinned to a version and checksum.
- For `review`, the agent has read-only tools and loads no skills, settings or instructions from the checkout. The checkout is the PR under review, so its author could otherwise steer the reviewer.
- It lists no secret other than the provider's credentials, and lists those under `secrets`: the scan looks for their exact values.

## Claude Code

`harness: claude-code` needs `CLAUDE_CODE_OAUTH_TOKEN` (a Claude subscription) or `ANTHROPIC_API_KEY`; with both, Claude Code uses the API key. To move to another version, change `VERSION` and the checksums in `agents/claude_code.py`: they are in `https://downloads.claude.ai/claude-code-releases/<version>/manifest.json`, which is [signed](https://code.claude.com/docs/en/setup). `tests/test_claude_code.py` runs the pinned version against a scripted API, so it shows whether a new version still keeps the checkout's settings out.

The agent can read whichever credential is used: both are in the environment of other processes in its container, and it has internet access. [setup.md](setup.md#2-add-the-secrets) says how to limit the damage.
