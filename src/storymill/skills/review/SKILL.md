---
name: review
description: How to review a pull request, what to report, and what counts as blocking.
---

# Review a pull request

## Understand first

- Read the issue. Its acceptance criteria decide whether the change is complete.
- Read the whole diff, then the code around it: callers, tests and similar code. Most real bugs are where the change meets code that did not change.

## What to look for, in this order

1. **Does it do what the issue asks?** Check each acceptance criterion. Also look for changes nobody asked for.
2. **Is it correct?** Edge cases, empty and invalid input, error paths, concurrency, broken callers.
3. **Is it safe?** Input that is not validated, leaked secrets, missing permission checks, lost data.
4. **Is it tested?** New behaviour needs a test that would fail without the change.
5. **Is it simple?** Duplication, dead code, or something the codebase already has.

## Blocking or nit

- **blocking**: merging it would cause harm. A bug, a security problem, a missed acceptance criterion, a broken caller, or risky new behaviour without a test.
- **nit**: worth improving, but fine to merge as it is.
- When you hesitate between the two, choose nit. Every blocking finding costs a fix round.
- Do not report what a formatter or linter would catch, personal taste, or problems that were there before.

## Write findings that can be acted on

- Check each finding against the code before you report it. Leave out what you cannot support.
- One problem per finding, on the line where it happens.
- Say what goes wrong and when ("an empty list raises IndexError here"), then what would fix it.
- Report every blocking problem now, not one per round.
- No findings is a good result. Do not invent any.

## Earlier findings

- Check the current code, not the commit message, before you call something fixed.
- If a reply shows that you were wrong, withdraw the finding.
