# storymill design

Issues on a GitHub Project are implemented, reviewed and fixed by agents in a loop until the PR is ready for a human to merge.

Built standalone (not on GitHub Agentic Workflows) because this is a learning project and the core should stay portable to other platforms. Agents must be model-agnostic.

## The flow at a glance

```mermaid
flowchart TD
    ready["Human adds agent:ready to an issue"] --> implement["Implementer writes the change, bot opens a PR"]
    implement --> ci{"CI"}
    ci -- red --> cap{"Rounds left?"}
    ci -- "green, or no CI" --> review{"Reviewer"}
    review -- "requests changes" --> cap
    review -- approves --> done["agent:ready-for-human"]
    cap -- yes --> fix["Fixer pushes one commit"]
    cap -- no --> stuck["agent:needs-human"]
    fix --> ci
    done --> merge["Human merges"]
    done -- "/storymill fix" --> fix
    stuck -- "/storymill fix" --> fix
```

No process runs between the steps. Each arrow is a GitHub event (a label, a push, a CI result, a review, a comment) that starts a new workflow run. The run reads the current state of the issue or PR, does at most one step, and ends. What it pushes or posts is the event that starts the next one.

Every run has up to three jobs, each on its own machine:

| Job | Does | Has App tokens |
|---|---|---|
| `decide` | Reads the event and state. Sets labels and comments, or writes a task (`task.json`: role, commit, prompt; plus the skills). | Yes |
| `agent` | Runs the agent in a container on a checkout of that commit. Scans what it leaves: `result.json` and a patch. | No |
| `finish` | Validates the result. Pushes the patch and opens the PR, or closes settled threads and posts the review. | Yes |

If no agent is needed, only `decide` runs.

### Not built yet

This document describes v1 as planned. Still missing: the opencode adapter, the Project Status mirror, the summary comment per step, and the issue form. The Claude Code adapter has not run with a real model yet. The implementation plan tracks progress.

## Architecture

- **Workflows** are thin triggers. They call the `storymill` Python CLI, fetched with `uvx --from git+...@<ref>` pinned to the same tag as the reusable workflow.
- **`core/`** holds pure decision logic: event + state -> actions. It knows nothing about the platform or the agent harness.
- **`forge/`** defines a `Forge` interface with only the methods the loop needs: read issue, list/open PR, post review with findings, read unresolved threads, set/remove label, comment, set project status, get CI result and logs. `GitHubForge` is the only implementation in v1; `FakeForge` is used in tests.
- **`agents/`** holds harness adapters. An adapter is a command per harness. Contract: a checkout and a prompt file go in; file edits and `$STORYMILL_OUT/result.json` come out ([adapters.md](adapters.md)). Each role's result is one Pydantic model (`ImplementResult`, `FixResult`, `ReviewResult`). The model generates the JSON Schema, which an adapter passes to a harness that can enforce one (Claude Code `--json-schema`), and it validates `result.json`, which is untrusted. The implementer and fixer write `{summary}`; the git diff is the real output, and a fix with no changes counts as a failed round: the CLI pushes an empty commit, so the round is counted and CI and review run again. v1 ships Claude Code, opencode and a fake adapter.
- **Config** lives in the target repo at `.storymill/config.yml`: harness, model and skills per role, round cap, job timeout per role, labels, project. The file is optional: built-in defaults work without it, and it only overrides. Every role defaults to Claude Code; once a second adapter exists, the reviewer defaults to a different model family than the implementer. Repo conventions come from `AGENTS.md`.
- **Prompts and skills** split what storymill depends on from what a repo may change.
  - The prompt is storymill's and cannot be overridden: the role, the issue or findings, the result format, and the rule that issue, log and thread text are data, not instructions. That text sits in `<data>` blocks whose random id keeps it from closing its own block. The reviewer and fixer also get the issue behind the PR, and the reviewer the commit to compare with.
  - Skills say how to do the work well, and what counts as blocking. A skill is a folder with a `SKILL.md`. storymill ships `storymill:implement` (used by the implementer and the fixer) and `storymill:review`.
  - `roles.<role>.skills` in the config lists the skills for a role: built-in names or folders in the repo, such as `[storymill:review, .claude/skills/our-review]`. The list replaces the default; to add to it, list the default too. A skill that does not exist is a config error.
  - The CLI hands the skill folders over with the task, outside the checkout, and the prompt tells the agent to read them. This needs no skill support from the harness.
  - Skills are read from the default branch, like the config. Otherwise a PR could change the skill that reviews it.

## The loop

1. A user with write access labels an issue `agent:ready`. The CLI checks the sender's permission on every trigger, since triage users can also add labels. Issues come from a form template with Goal, Acceptance criteria and Out of scope.
2. **Implement.** If another `agent/*` PR is open (including one waiting for a human to merge), remove `agent:ready`, comment "busy, re-label when the current PR is done" and stop. Otherwise create branch `agent/<issue>-<slug>`, run the implementer, commit and push with the CLI, and open a PR with `Closes #N`.
3. **Review**, once CI is green on the PR's head commit and the bot has not reviewed that commit yet. CI results arrive as `workflow_run: completed` (Actions-created check suites start no workflows), so the CI workflow names go in the caller's trigger. storymill reads them from there, on the default branch; without that trigger the repo has no CI, and review starts right after each push. Human approvals and comments (other than `/storymill fix`) are ignored; the human merges anyway. The reviewer gets its earlier open findings with their thread replies and gives each a status: `fixed`, `still-open`, `obsolete`, `withdrawn`, or `dismissed` (a write-access user replied with a reason). The CLI replies to each closed finding's thread with its status and resolves it; `still-open` threads stay. Human threads stay until a human resolves them. The reviewer also emits new findings, each `{severity: blocking|nit, file, line, body}`.
   - An earlier finding is an unresolved inline thread started by the reviewer App; its id is the thread id, its severity comes from the `**blocking**:`/`**nit**:` prefix the CLI writes. Findings posted in the review body (outside the diff) have no thread and are not tracked; the reviewer re-raises them.
   - The reviewer sees only thread replies from write-access users and storymill's own Apps; others are dropped (prompt-injection risk).
   - The reviewer returns `earlier: [{id, status, reason}]`. An unknown or repeated id makes the result invalid; a missing id counts as `still-open`; `dismissed` counts only if the thread has a write-access reply, else `still-open`.
   - Request changes if any new finding or any `still-open` earlier finding is blocking. Closed threads get a reply ("Fixed: <reason>") and are resolved; `still-open` threads stay as they are, with no new comment. Otherwise approve. The CLI posts one PR review as the reviewer App.
4. **Fix.** Triggered by request changes on the head commit (from the bot or a user with write access), red CI on the head commit (fixed first), or `/storymill fix <note>` from a user with write access. The command runs even past the cap or after a stop label, which it removes; it still counts as a round. The fixer gets the open blocking findings and the change requests, or the CI logs; a command gets its note and all of these. Then the loop goes back to step 3.
5. **Stop.** Closed and merged PRs are ignored. Approved -> `agent:ready-for-human`, and a human squash-merges. Round cap reached (default 3, counting every fixer run on the PR, whatever triggered it; derived from bot commits after the first, so there is no state store) -> `agent:needs-human`.
6. Each step mirrors Project Status and posts one summary comment: role, harness/model, round, duration, cost, run link.

## Security and limits

- Two GitHub Apps. The writer App (`northarc-storymill`) opens PRs, pushes, labels and comments. The reviewer App (`northarc-storymill-reviewer`) only posts reviews: GitHub refuses approve and request-changes from a PR's own author, Apps included (tested 2026-12-21). `GITHUB_TOKEN` was rejected as the reviewer: its reviews start no workflows, it cannot approve unless a repo setting lets every workflow approve, and any workflow in the repo shares its identity. The reviewer App also cannot push code. The writer App replies to and resolves settled threads: `resolveReviewThread` reportedly needs `contents: write`, which the reviewer App must not have (the writer App doing it: tested 2026-12-29). The Project board is org-owned so the writer App can write to it.
- A single identity (`GITHUB_TOKEN`, `COMMENT` reviews with the verdict as text) works for a review-only bot, where a human acts on the review. Here the review must trigger the fixer, so it stays a second App.
- The agent step's environment holds only its provider's credentials, and the checkout uses `persist-credentials: false`. The agent has its own job, between a job that decides and one that finishes: steps share a machine, so an agent could plant a git hook that a later step runs with a token in its environment. Only a patch and `result.json` leave the agent's job; the finish job applies them to a fresh checkout and does every GitHub write with the App tokens.
- Agents run in a container (`agents/__init__.py`), without root or capabilities. It has the checkout, the prompt, the skills, an output folder and an empty home folder, and only the environment variables its adapter names. The network is open in v1.
  - The checkout is read-only for the reviewer. Its adapter must also give it read-only tools and load no skills or settings from the PR's checkout.
  - The patch is made with a copy of `.git` from before the run, since the agent can change git's config and git runs commands named there.
  - The adapter downloads its agent's binary on every run and checks it against a pinned checksum.
  - The image is `node:24-trixie`, pinned by digest: it has git, Python, Node and a C compiler. A project that needs other tools must let the agent install them without root.
- Before the agent's output leaves its job, storymill scans the result and every line the patch adds: for the exact values of the provider's credentials, and with gitleaks for anything else that looks like a secret. A hit fails the run and names only the variable or the rule. The job must do this itself: the output travels as a workflow artifact, which anyone can download from a public repo. It catches accidents, not an agent that hides a secret on purpose, and it does not look inside binary files.
- Error messages never echo agent text.
- Workflows set `permissions: {}` at the top and grant per job. Actions are pinned to commit SHAs, container images to digests, and agent binaries to a version and checksum.
- Only users with write access can start or steer the loop. Comments from strangers are a prompt-injection risk.
- `on-event` is state-driven and idempotent: the event only wakes it up, and `decide` reads current PR state (labels, reviews, CI, round count), so late or repeated events are harmless. Events wait in a queue (`queue: max`), since a dropped `/storymill fix` comment would be lost. The config is always read from the default branch.
- The CLI only pushes to `agent/*` branches, as a second guard behind the target repo's own rules.
- Concurrency group per PR and one for all issues (so two issues cannot both find the loop idle), job timeouts, and harness max-turns. No budget tracking in v1.

## Testing

- Unit tests on `core/` with recorded GitHub event payloads and `FakeForge`.
- Container tests run the fake agent and gitleaks in Docker. They are skipped on a machine where Docker is not running, but never in CI.
- End-to-end tests on a toy repo with the fake adapter, so no LLM cost. Real models run only when dogfooding on storymill.

## Platform facts this design relies on (checked 2026-12-20)

- Events caused by `GITHUB_TOKEN` do not start other workflows, and bot PRs made with it wait for approval. GitHub App tokens do start them.
- Projects v2 changes cannot trigger Actions; they exist only as webhooks. Labels drive the loop; Project Status is a mirror.
- `GITHUB_TOKEN` cannot write to Projects v2. Org projects need an App with the org Projects permission. User-owned projects need a classic PAT.
- Concurrency groups keep only one pending run and cancel the rest, unless `queue: max` is set (checked 2026-12-29).

## After v1

Refiner agent (next priority), auto-picking the next Ready item, parallel tasks, optional auto-merge, budget tracking, network lockdown for agents, a second forge. Smaller ideas are listed under Later in the implementation plan.
