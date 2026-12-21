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

## Secrets

Org secrets are not available to private repos on the free plan, so set them per repo, in every repo that runs storymill:

```
gh secret set STORYMILL_APP_CLIENT_ID -R northarc-dev/storymill-sandbox --body <client id>
gh secret set STORYMILL_APP_KEY -R northarc-dev/storymill-sandbox < path/to/key.pem
```

Repeat for `northarc-dev/storymill` when dogfooding starts. Then delete the downloaded `.pem`, or keep it in a password manager.
