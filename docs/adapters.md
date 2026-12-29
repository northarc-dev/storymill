# Writing a harness adapter

An adapter runs one coding agent (Claude Code, opencode, ...) for storymill. It is a command listed under a name in `ADAPTERS` in `src/storymill/agents/__init__.py`. A repo picks it with `roles.<role>.harness` in its config. `agents/fake.py` is the smallest example.

## What the adapter gets

It starts in a git checkout of the commit to work on, with these environment variables:

| Variable | Value |
|---|---|
| `STORYMILL_ROLE` | `implement`, `review` or `fix` |
| `STORYMILL_PROMPT` | Path of the prompt file. It is complete: rules, role, skills to read, task and result format. Pass it on unchanged. |
| `STORYMILL_OUT` | Folder for the result, outside the checkout |

The prompt names the skill files by absolute path, outside the checkout. The harness must be allowed to read them.

## What the adapter leaves behind

- **`$STORYMILL_OUT/result.json`**: the JSON object the prompt asks for. The agent ends its answer with it, so the adapter saves it; the reviewer cannot write files itself. The models are in `src/storymill/results.py`. If the harness can enforce a JSON Schema, use it.
- **Edits in the checkout**, for `implement` and `fix`. storymill turns them into one commit, so the agent does not have to commit. Edits by a reviewer are thrown away.
- **Exit code 0.** Anything else fails the run, and nothing is pushed or posted.

storymill treats all of it as untrusted: it validates the result, and applies the edits to a fresh checkout in another job.

## What the adapter must ensure

- The agent never waits for input: nobody is there to answer.
- For `review`, the agent has read-only tools and loads no skills, settings or instructions from the checkout. The checkout is the PR under review, so its author could otherwise steer the reviewer.
- No secret other than the provider's API key reaches the agent.
