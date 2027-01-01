# Setup

Two parts: create the two GitHub Apps once per org, then add storymill to each repo. How the loop works is in [design.md](design.md#the-flow-at-a-glance).

By default storymill runs a fake agent: it appends a line to `storymill-fake.txt` and approves its own work, which shows the loop at no cost. For real work, set `harness: claude-code` for each role.

## Create the Apps (once per org)

Already done for `northarc-dev`. The Apps can only be installed there, so another org needs its own two. Any names work, since storymill reads them from the App tokens.

### Writer App

This App opens PRs, pushes, labels and comments. Its tokens, unlike `GITHUB_TOKEN`, start other workflows, and it can write the org Project board.

1. Open this link while signed in as an owner of `northarc-dev`. It prefills the form:

   https://github.com/organizations/northarc-dev/settings/apps/new?name=northarc-storymill&url=https%3A%2F%2Fgithub.com%2Fnortharc-dev%2Fstorymill&public=false&webhook_active=false&contents=write&pull_requests=write&issues=write&checks=read&statuses=read&actions=read&organization_projects=write

2. Check the form before you create it:
   - Webhook: inactive. Workflows react to events, so the App needs no server.
   - Repository permissions: Contents, Pull requests and Issues read and write; Checks, Commit statuses and Actions read only; Metadata read only (always on).
   - Organization permissions: Projects read and write.
   - Workflows: no access. Agents must not be able to edit workflow files.
   - Where can it be installed: only on this account.
3. Create the App. Note its Client ID on the next page (not the App ID).
4. Under "Private keys", generate a key. A `.pem` file downloads.
5. Under "Install App", install it on `northarc-dev` with "Only select repositories": `storymill` and `storymill-sandbox`.

### Reviewer App

GitHub refuses approve and request-changes from a PR's author, and the writer App authors every agent PR. A second App posts the reviews.

1. Open this link while signed in as an owner of `northarc-dev`:

   https://github.com/organizations/northarc-dev/settings/apps/new?name=northarc-storymill-reviewer&url=https%3A%2F%2Fgithub.com%2Fnortharc-dev%2Fstorymill&public=false&webhook_active=false&contents=read&pull_requests=write

2. Check the form: webhook inactive; Contents read only; Pull requests read and write; Metadata read only; nothing else; installable only on this account.
3. Create it, note its Client ID, generate a private key, and install it on the same repos as the writer App.

## Add storymill to a repo

You need admin access to the repo, and it must be in the org that owns the Apps.

### 1. Install both Apps on the repo

In the org settings, under "GitHub Apps", configure each App and add the repo to its selected repositories.

### 2. Add the secrets

Org secrets are not available to private repos on the free plan, so set them per repo. Each App has a Client ID on its settings page and a private key (`.pem`):

```
REPO=northarc-dev/<repo>
gh secret set STORYMILL_APP_CLIENT_ID -R $REPO --body <writer client id>
gh secret set STORYMILL_APP_KEY -R $REPO < path/to/writer-key.pem
gh secret set STORYMILL_REVIEWER_CLIENT_ID -R $REPO --body <reviewer client id>
gh secret set STORYMILL_REVIEWER_KEY -R $REPO < path/to/reviewer-key.pem
```

For `harness: claude-code`, also add one of these. Each command asks for the value:

```
gh secret set CLAUDE_CODE_OAUTH_TOKEN -R $REPO # Claude subscription: a token from `claude setup-token`
gh secret set ANTHROPIC_API_KEY -R $REPO # or pay per use: a key from the Claude Console
```

If both are set, the API key is used. The two can have different default models, so set `model` in the config if it matters.

The agent can read this secret, and a malicious issue, file or package could make it send the secret away:

- Use the subscription token only in private repos where you trust everyone who can write issues, comments and code. It works for a year and uses up the limits of the person who made it.
- Use a separate API key with a low spend limit.

Keep the `.pem` files in a password manager, not on disk: the next repo needs them too. A lost key can be replaced on the App's settings page.

### 3. Create the start label

```
gh label create agent:ready -R $REPO --description "Start the storymill loop"
```

GitHub creates the two result labels, `agent:ready-for-human` and `agent:needs-human`, the first time storymill uses them.

### 4. Add the workflow

Add this as `.github/workflows/storymill.yml` on the default branch. If the repo has CI, uncomment `workflow_run` and list the names of the CI workflows (their `name:`, not the file name).

```yaml
name: storymill
on:
  issues:
    types: [labeled]
  issue_comment:
    types: [created]
  pull_request:
    types: [opened, reopened, synchronize]
  pull_request_review:
    types: [submitted]
  # workflow_run:
  #   workflows: [ci]
  #   types: [completed]

permissions: {}

jobs:
  storymill:
    uses: northarc-dev/storymill/.github/workflows/loop.yml@main
    permissions:
      contents: read
    secrets: inherit
```

### 5. Add the config (only if the repo has CI, or to change a default)

Add `.storymill/config.yml` on the default branch. Every key is optional. These are the defaults, except `ci.workflows`, which is empty by default:

```yaml
ci:
  workflows: [ci] # the same names as under workflow_run
round_cap: 3 # fix rounds before the loop stops for a human
labels:
  ready: agent:ready
  ready_for_human: agent:ready-for-human
  needs_human: agent:needs-human
roles: # implement, review and fix take the same keys
  review:
    harness: fake # or claude-code
    # model: a model name; without it the harness picks
    timeout_minutes: 30
    skills: [storymill:review] # implement and fix use storymill:implement
```

- List only workflows that run on every push to a PR. storymill waits for all of them, so one that is skipped by a path filter blocks the review.
- Without `ci.workflows`, storymill does not look at CI and reviews right after each push.

#### Use your own skills

A skill is a folder with a `SKILL.md` that tells an agent how to work: what to check in a review, what counts as blocking, how your tests are written. storymill's own are in [`src/storymill/skills`](../src/storymill/skills). List the ones a role should use, by path from the root of your repo:

```yaml
roles:
  review:
    skills: [storymill:review, .claude/skills/our-review]
```

- Your list replaces the default. Keep `storymill:review` in it, as above, to add to the default instead.
- Later changes to a skill count once they are on the default branch.
- A path without a `SKILL.md` stops every run with an error, so a typo cannot go unnoticed.
- Scripts in a skill lose their executable bit; call them through their interpreter, such as `bash check.sh`.

### 6. Try it

1. Create an issue and add the label `agent:ready`. You need write access; the label does nothing from anyone else.
2. After a minute or two, a PR from the writer App appears on a branch named `agent/<issue>-<title>`.
3. The reviewer App reviews it, and the PR ends with one of the two result labels.

## Use it

| You want to | Do this |
|---|---|
| Start work on an issue | Add `agent:ready` to it |
| Ask for a change | Request changes in a review, while the PR has no result label |
| Ask for a change on a PR with a result label | Comment `/storymill fix <what to change>` |
| Disagree with a finding | Reply in its thread with the reason. A reply starts nothing by itself; the reviewer reads it at the next review and can dismiss the finding |
| Accept the work | Squash-merge the PR; storymill never merges |
| Stop the loop | Close the PR |

## When something looks stuck

- **Nothing happened after the label:** look for a `storymill` run in the Actions tab. No run means the workflow is not on the default branch. A run that did nothing usually means the person who added the label has no write access.
- **"Busy with #N" on the issue:** storymill works on one PR at a time. Merge or close that PR, then add the label again.
- **The PR is never reviewed:** a workflow in `ci.workflows` has not completed on the last commit, its name does not match, or `workflow_run` is missing from the caller.
- **A run failed:** the error is only in the Actions log; nothing is posted on the issue or PR yet. Re-run it from there.
- **Starting an issue again after closing its PR:** delete the old `agent/...` branch first, since storymill never overwrites a branch.
