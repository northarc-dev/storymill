# storymill implementation plan (step by step)

Design: `docs/design.md` (read it first). Each step ends green (`uv run pytest`) and in its own commit. [YOU] marks steps needing your clicks or approval.

## Phase 0: skeleton
1. Layout `src/storymill/{cli.py, core/, forge/, agents/}`, `storymill` console script in pyproject, pytest as dev dep; remove `main.py`.
2. GitHub calls go through `gh api` via subprocess (preinstalled on runners, no HTTP dep). Only new runtime dep: `pyyaml` for config.
3. CI for this repo: `uv sync`, `ruff check`, `ruff format --check`, `pytest` on push/PR.
4. [YOU] Switch `gh` to your personal account; push storymill to org `northarc-dev` and create a `storymill-sandbox` toy repo (both private, MIT).

## Phase 1: spike (prove the chain)
5. [YOU] Create the GitHub App from a manifest/checklist I write in `docs/setup.md`; add `STORYMILL_APP_CLIENT_ID` and `STORYMILL_APP_KEY` secrets (`create-github-app-token` v3 deprecated `app-id`).
6. Fake adapter: deterministic edit + `result.json`, driven by env (e.g. always approve / always block).
7. `storymill implement`: branch, run adapter, commit as bot, push, open PR.
8. One reusable workflow `loop.yml` (App token via `actions/create-github-app-token`, `uvx` pinned to ref) + one caller file in the sandbox.
9. Verify on sandbox: label issue -> bot PR -> PR event triggers a second workflow run. Stop and rethink if not.

## Phase 2: core loop (fake adapter only)
10. `core`: event model from `$GITHUB_EVENT_PATH`, `decide(event, state, config) -> [Action]`; round count, cap, busy check, write-access gate.
11. `Forge` Protocol, `GitHubForge`, in-memory `FakeForge`; executor that applies actions.
12. Config loader for `.storymill/config.yml` with defaults and validation.
13. `review`: validate findings JSON, post one PR review with inline comments.
14. `fix`: from change-request reviews, red CI (with logs), `/storymill fix`; feed unresolved blocking threads.
15. Single entry: caller workflow listens to all triggers, runs `storymill on-event`; per-issue/PR concurrency.
16. Unit tests: recorded payloads -> expected actions (cap, busy, untrusted commenter, CI red, human review).
17. Sandbox E2E: fake approve -> `agent:ready-for-human`; fake always-block -> `agent:needs-human` after 3.

## Phase 3: real agents
18. Default prompts per role + adapter contract doc; prompt overrides from target repo.
19. Claude Code adapter; [YOU] add `ANTHROPIC_API_KEY`; run a real small issue on sandbox.
20. opencode adapter with a non-Anthropic reviewer; check how it reports results; fall back to goose if poor.
21. Dogfood: install storymill on its own repo, tag `v0.1`.

## Phase 4: polish
22. Project Status mirroring via GraphQL.
23. Summary comment per step (model, round, time, cost, run link).
24. Issue form template; README install guide.

## Decisions to keep (context for a fresh session)
- Learning project: build it ourselves, not on GitHub Agentic Workflows (`gh aw`), even though it overlaps.
- Model-agnostic is a hard requirement: agents run behind harness adapters, and the reviewer uses a different model family than the implementer.
- Platform-agnostic core: GitHub sits behind the `Forge` interface. Name and config paths avoid GitHub-specific terms.
- v1 runs one task at a time, and a human approves the merge.
- After v1: the refiner agent is the top priority.
- Org `northarc-dev`, owned by the personal account (not the work `gh` login). The org exists only so the App can write the Project board.
- `storymill` is public (free rulesets, unlimited Actions minutes). Ruleset on `main`: PR required with 0 approvals (a solo owner cannot approve their own PR), required check `test` (not strict), no force-push or deletion, no bypass. Squash-only merges, branches deleted on merge, fork PR workflows need approval for all outside contributors.
- `storymill-sandbox` stays private with no rules.
- Build backend `uv_build`, src layout, Python 3.13. Ruff (default rules + `I`) and pytest in one CI job.
- Phase 0 commits go to local `main`, pushed at step 4; PRs after that.
- Sandbox caller uses `@main` for workflow and `uvx` until `v0.1`, then pinned tags.
- Decisions on the loop itself (state-driven `on-event`, permission check on every trigger, cap counts every fixer run, no CI = green, bot resolves its own threads, `{summary}` results, config optional, `agent/*` push guard, per-role timeouts) live in `design.md`.
- Reviewer is a second App, `northarc-storymill-reviewer` (see design.md, Security).
- Deferred to Phase 3: reviewer model family, opencode vs goose.

## Progress
Check off steps here as they land, so the next session knows where to resume.
- [x] Phase 0 (steps 1-4): layout, deps, CI, org `northarc-dev` with `storymill` (public, ruleset on `main`) and private `storymill-sandbox`
- [x] Phase 1 (steps 5-9): App `northarc-storymill` installed on both repos, fake adapter, `storymill implement`, reusable `loop.yml`. Spike passed 2026-12-21: label -> bot PR -> the PR's `opened` event started a second run.
