# Setup

## GitHub App

One App acts for every agent. Its tokens, unlike `GITHUB_TOKEN`, start other workflows, and it can write the org Project board.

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

## Reviewer App

GitHub refuses approve and request-changes from a PR's author, and the writer App authors every agent PR. A second App posts the reviews.

1. Open this link while signed in as an owner of `northarc-dev`:

   https://github.com/organizations/northarc-dev/settings/apps/new?name=northarc-storymill-reviewer&url=https%3A%2F%2Fgithub.com%2Fnortharc-dev%2Fstorymill&public=false&webhook_active=false&contents=read&pull_requests=write

2. Check the form: webhook inactive; Contents read only; Pull requests read and write; Metadata read only; nothing else; installable only on this account.
3. Create it, note its Client ID, generate a private key, and install it on the same repos as the writer App.

## Secrets

Org secrets are not available to private repos on the free plan, so set them per repo, in every repo that runs storymill:

```
gh secret set STORYMILL_APP_CLIENT_ID -R northarc-dev/storymill-sandbox --body <client id>
gh secret set STORYMILL_APP_KEY -R northarc-dev/storymill-sandbox < path/to/key.pem
gh secret set STORYMILL_REVIEWER_CLIENT_ID -R northarc-dev/storymill-sandbox --body <reviewer client id>
gh secret set STORYMILL_REVIEWER_KEY -R northarc-dev/storymill-sandbox < path/to/reviewer-key.pem
```

Repeat for `northarc-dev/storymill` when dogfooding starts. Then delete the downloaded `.pem` files, or keep them in a password manager.

## Caller workflow

Add this as `.github/workflows/storymill.yml` on the default branch of the target repo. If the repo has CI, uncomment `workflow_run` and list the same workflow names as in `ci.workflows` in `.storymill/config.yml`.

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
