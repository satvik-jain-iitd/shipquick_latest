<!-- This body is the evidence record. Progress goes in a PR comment, not in this body: an edit starts the checks again. See docs/PR_RULES.md section 3. -->

## Issue

- Closes #(required, write `Closes #N`, CI fails without it; release:/chore: and Dependabot pull requests are exempt; GitHub auto-closes only when the base is the default branch)

## What Changed

-

## Scenarios Covered

-

## Red

- (the test file you saw fail first, for example `tests/test_widget.py::test_widget_rejects_empty`; a docs-only PR can skip this)

## Test Output

```
(paste pytest output here)
```

## Demo

- (gif or stdout)

## Decisions Made

- (ADR links)

## Ideas Noted

- (links to docs/ideas.md)

## Design (frontend PRs only; delete this section otherwise)

Design board: <name>
Approved: <date>
Render: <CI run link>
Board image: <link to the board picture, same scale as the render>
Measurements: <table: element, board value, app value, for x, y, width, height, padding, gap, font, colour>

## For the reviewer

```
To reviewer, from coder, re PR #N:
1.
Need from you:
```

## Checklist

- [ ] Issue linked with `Closes #N`
- [ ] If the base is not the default branch: close issue #N by hand after merge, with a comment linking this PR (`python3 scripts/close_linked_issues.py <pr>`)
- [ ] Tests written first and green
- [ ] Scenarios mapped to tests
- [ ] Docs updated in same PR
- [ ] Ponytail review done
- [ ] Commit messages follow Conventional Commits
- [ ] Milestone (D0-D6) and assignee set
- [ ] All merge gates pass (see `docs/PR_RULES.md`)
