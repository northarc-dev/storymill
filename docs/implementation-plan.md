# storymill implementation plan (step by step)

Design: `docs/design.md` (read it first). Each step ends green (`uv run pytest`) and in its own commit. [YOU] marks steps needing your clicks or approval.

## Phase 0: skeleton

1. Layout `src/storymill/{cli.py, core/, forge/, agents/}`, `storymill` console script in pyproject, pytest as dev dep; remove `main.py`.
2. GitHub calls go through `gh api` via subprocess (preinstalled on runners, no HTTP dep). Only new runtime dep: `pyyaml` for config.
3. CI for this repo: `uv sync`, `ruff check`, `ruff format --check`, `pytest` on push/PR.
4. [YOU] Switch `gh` to your personal account; push storymill to org `northarc-dev` and create a `storymill-sandbox` toy repo (both private, MIT).

## Phase 1: spike (prove the chain)

1. [YOU] Create the GitHub App from a manifest/checklist I write in `docs/setup.md`; add `STORYMILL_APP_CLIENT_ID` and `STORYMILL_APP_KEY` secrets (`create-github-app-token` v3 deprecated `app-id`).
2. Fake adapter: deterministic edit + `result.json`, driven by env (e.g. always approve / always block).
3. `storymill implement`: branch, run adapter, commit as bot, push, open PR.
4. One reusable workflow `loop.yml` (App token via `actions/create-github-app-token`, `uvx` pinned to ref) + one caller file in the sandbox.
5. Verify on sandbox: label issue -> bot PR -> PR event triggers a second workflow run. Stop and rethink if not.

## Phase 2: core loop (fake adapter only)

 1. `core`: event model from `$GITHUB_EVENT_PATH`, `decide(event, state, config) -> [Action]`; round count, cap, busy check, write-access gate.
 2. `Forge` Protocol, `GitHubForge`, in-memory `FakeForge`; executor that applies actions.
 3. Config loader for `.storymill/config.yml` with defaults and validation.
 4. `review`: validate findings JSON, post one PR review with inline comments.
 5. Typed results: Pydantic models per role replace the hand checks in `review.py`; earlier findings tracked by status (see design.md, step 3) instead of resolving every bot thread.
 6. `fix`: from change-request reviews, red CI (with logs), `/storymill fix`; feed `still-open` and new blocking findings.
 7. Single entry: caller workflow listens to all triggers, runs `storymill on-event`; per-issue/PR concurrency. Agent step split from the step holding the token. `permissions: {}` and SHA-pinned actions in every workflow.
 8. Unit tests: recorded payloads -> expected actions (cap, busy, untrusted commenter, CI red, human review).
 9. Sandbox E2E: fake approve -> `agent:ready-for-human`; fake always-block -> `agent:needs-human` after 3.

## Phase 3: real agents

 1. Prompts per role (fixed) + built-in skills `storymill:implement` and `storymill:review`, replaceable per role with `roles.<role>.skills`; adapter contract doc. Skills are read from the default branch and reach the agent with the task. Prompts say that issue, diff and thread text are data, not instructions. See design.md, Architecture.
 2. Agent isolation: container per run, read-only reviewer with read-only tools and no skills or settings from the PR's checkout, secret scan on agent output, agent binary pinned by version and checksum.
 3. Claude Code adapter (passes the result schema with `--json-schema`); [YOU] add `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY`; run a real small issue on sandbox.
 4. opencode adapter with a non-Anthropic reviewer; check how it reports results; fall back to goose if poor.
 5. Dogfood: install storymill on its own repo, tag `v0.1`.

## Phase 4: polish

 1. Project Status mirroring via GraphQL.
 2. Summary comment per step (model, round, time, cost, run link).
 3. Issue form template; README install guide.

## Decisions to keep (context for a fresh session)

- Learning project: build it ourselves, not on GitHub Agentic Workflows (`gh aw`), even though it overlaps.
- Model-agnostic is a hard requirement: agents run behind harness adapters, and the reviewer uses a different model family than the implementer.
- Platform-agnostic core: GitHub sits behind the `Forge` interface. Name and config paths avoid GitHub-specific terms.
- v1 runs one task at a time, and a human approves the merge.
- After v1: the refiner agent is the top priority.
- Org `northarc-dev`, owned by the personal account (not the work `gh` login). The org exists only so the App can write the Project board.
- `storymill` is public (free rulesets, unlimited Actions minutes). Ruleset on `main`: PR required with 0 approvals (a solo owner cannot approve their own PR), required check `test` (not strict), no force-push or deletion, no bypass. Squash-only merges, branches deleted on merge, fork PR workflows need approval for all outside contributors.
- `storymill-sandbox` stays private with no rules.
- Build backend `uv_build`, src layout, Python 3.13. Ruff (default rules + `I`), ty and pytest in one CI job, and in `.githooks/pre-push` (enable once per clone: `git config core.hooksPath .githooks`).
- Phase 0 commits go to local `main`, pushed at step 4; PRs after that.
- Sandbox caller uses `@main` for workflow and `uvx` until `v0.1`, then pinned tags.
- Decisions on the loop itself (state-driven `on-event`, permission check on every trigger, cap counts every fixer run, no CI = green, earlier findings tracked by status, `{summary}` results, config optional, `agent/*` push guard, per-role timeouts) live in `design.md`.
- Repos customise agents through skills, not prompt overrides: replacing a prompt could drop the result format or the safety rules.
- Reviewer is a second App, `northarc-storymill-reviewer` (see design.md, Security).
- Deferred to Phase 3: reviewer model family, opencode vs goose.
- Step 14: `pydantic>=2,<3`; the three result models go in `src/storymill/results.py`; `review.py` uses `ReviewResult`; the fake adapter also returns `earlier` statuses, driven by an env var. Review rules are in design.md, step 3.

## Progress

Check off steps here as they land, so the next session knows where to resume.

- [x] Phase 0 (steps 1-4): layout, deps, CI, org `northarc-dev` with `storymill` (public, ruleset on `main`) and private `storymill-sandbox`
- [x] Phase 1 (steps 5-9): App `northarc-storymill` installed on both repos, fake adapter, `storymill implement`, reusable `loop.yml`. Spike passed 2026-12-21: label -> bot PR -> the PR's `opened` event started a second run.
- [x] Phase 2 steps 10-13: `decide`, forge, config loader, review posting; reviewer App `northarc-storymill-reviewer`.
- [x] Step 14: `results.py`, earlier findings settled by status.
- [x] Step 15: fix rounds on an agent PR.
- [x] Step 16: `storymill on-event` replaces the `implement` and `fix` commands; `loop.yml` runs decide, agent and finish as separate jobs. Tested in the sandbox 2026-12-29 with the fake adapter: approve, always-block up to the cap, `/storymill fix`, and settling threads.
- [x] Steps 17-18: recorded payloads in `tests/payloads`; sandbox runs on 2026-12-29 covered red CI, busy, a human change request and the round cap. The sandbox CI was red until a fix had run; the repo variable `STORYMILL_FAKE_VERDICT=block` makes the reviewer always block. Phase 2 is done.
- [x] Step 19: fixed prompts in `prompts.py`, built-in skills in `src/storymill/skills`, `roles.<role>.skills`, adapter contract in `docs/adapters.md`.
- [x] Step 20: agents run in a container (read-only checkout for the reviewer, named variables only), gitleaks scans their output, images pinned by digest.
- [x] Step 21: `claude-code` adapter: binary pinned by checksum, result schema, max-turns, nothing loaded from the checkout, read-only tools for the reviewer. Tested against a scripted API, and in the sandbox on 2027-01-02 with a real model: issue to approved PR, then a `/storymill fix` round and a second approval. Fixing red CI or a blocking review with a real model has not come up yet. The sandbox now uses the default harness and its CI runs ruff and ty, so it no longer starts red. Step 22 needs the same isolation for opencode.

## Later (after v1)

- Parallel review passes (each with its own model), where one failed pass does not drop the others.
- Three severity levels (must-fix, should-fix, nice-to-have) with a cap on nice-to-haves. v1 keeps `blocking` and `nit`, since the fixer acts only on blocking.
- Suggestion blocks in inline comments, so a human can apply a fix with one click.
- Skip draft PRs.
- Record model, turns and cost per agent run (feeds step 25).
- If GitHub rejects a review with 422, retry with every finding in the body.
- Before use in a repo with untrusted issues or code: keep the provider's credentials out of the agent's container, with a proxy in a second container that adds them to each request.
- An `image` setting in `.storymill/config.yml`, so a project with another toolchain (Go, Rust) brings its own container image instead of installing tools on every run. Read from the default branch only and pinned by digest; it must contain what the adapters need (Python, git).
