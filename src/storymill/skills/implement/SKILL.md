---
name: implement
description: How to make a change in a repo you do not know, from an issue or from review findings and CI logs.
---

# Implement a change

## Understand first

- Read the whole task. List what must be true when you are done: each acceptance criterion, finding or failing check.
- Read the code you will touch, its callers and its tests before you edit anything.
- Look for something in the codebase that already does part of the job, and use it.
- If the task is unclear, choose the reading that fits the code best and say so in your summary.

## Make the smallest complete change

- Do what the task asks and nothing more. Leave unrelated code, formatting and dependencies alone.
- Follow the style, structure and naming around you.
- Fix the cause, not the symptom. When a shared function is wrong, check its other callers.
- Keep input validation, error handling and security checks.
- Update what your change makes wrong: callers, tests, documentation.
- Comment only what the code cannot say itself.

## Prove it

- Add or update tests for the new behaviour and its edge cases. Test what the code does, not how.
- Run the project's own checks (tests, linter, type checker). Find the commands in its documentation or CI configuration.
- Never make a check pass by weakening it: no skipped tests, loosened assertions or silenced warnings.
- If something still fails, or you could not run it, say so in your summary.

## When you fix findings or CI

- Handle every finding. If one is wrong, leave the code as it is and explain why in your summary.
- For a failing check, reproduce it first when you can, and read the first error rather than the last.
- Look for the same mistake elsewhere in the change.
