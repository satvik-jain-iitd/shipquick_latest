# Team Protocol: Teammate Blocks

One short block, one fixed shape, for every handoff between teammates.
It works for any team: humans, Claude Code sessions, OpenCode agents, n8n bots.
Any number of roles. Any kind of work.

The canonical text lives in the global skill `~/.claude/skills/team-protocol/SKILL.md`.
This file is the copy that ships with ShipQuick. Sync by full copy, never by partial edit.

## Roles

The roles live in `docs/TEAM_ROSTER.md`. One row per role: name, who, account, what it writes, who it talks to.
A project with more roles adds rows. The rule below never changes.

## The relay

Sessions on the same Mac send blocks to each other directly (`SendMessage`, rules 19 and 27). The owner relays a block only when the sessions cannot reach each other. A relayed block is pasted unchanged; if the owner disagrees, he replies to the author.

Who merges, and what stops for the owner, follows the mode: `docs/MODES.md`.

## The unit of work

A unit of work is anything one teammate finishes that another must act on or know about.
A PR. A review. A deploy. A research doc. An n8n workflow. A content draft.

## The rule

When you finish a unit of work, end your reply with **one fenced block per other teammate**.
Not one block for all. One each. A teammate with nothing to do still gets a one-line block.

The shape:

```
To <role>, from <role>, re <ref>:
1. <what my work changes for you, or what you do next>
2. <next step>
Need from you: <one thing>.
```

- `<role>` is a lowercase name from the roster.
- `<ref>` is any stable handle: `PR #33`, `issue #35`, `workflow lead-engine-v3`, `docs/research/x.md`.
- Numbered imperatives. Under 120 words. English always.
- Last line is `Need from you: ...` or `Nothing needed from you.`
- Facts only. No secrets, no tokens, no pasted keys.

Lines for the owner in Romanized Hindi (3 at most) go in chat above the block, never inside it.
A machine checks the block, so the shape has to be exact.

A review (the finding shape, the verdict and the `Not checked:` line) follows `docs/REVIEW_SHAPE.md`.

## Blocks to the owner

The owner's action order is the critical path.
A block to the owner is an ordered to-do. It never makes the owner guess.

Every numbered line starts with one of three time words:

- `Now:` do this before anything else, this instant.
- `After <event>:` do this only once the named event has happened. The event is a block that arrived, a CI result, or a sha.
- `Not yet:` do not do this. The line says what to wait for.

Every block to the owner has exactly one `Merge:` line, between the numbered lines and the last line:

- `Merge: now, PR #38 (reviewer approved on <sha>).`
- `Merge: not yet, wait for the reviewer's approve block.`
- `Merge: nothing to merge.`

Relays are explicit steps: `Now: paste the block below to reviewer.`
A block to the owner that says "merge" without `Now:` or `Not yet:` is a bad block. The check fails it.

## The PR loop for the owner

This loop is for manual and semi mode. In auto mode the reviewer merges (`docs/MODES.md`) and the owner has no step, except on a protected path.

**The owner merges exactly once, right after the reviewer's approve block.
Every block before that says `Merge: not yet`.**

| Step | Who sends a block to the owner | Owner does, in this order | Merge? |
|---|---|---|---|
| 1 | coder: PR opened | Now: paste the coder's block to reviewer. | Not yet |
| 2 | reviewer: comment review (fixes needed) | Now: paste the reviewer's block to coder. | Not yet |
| 3 | coder: fixes pushed, threads answered | Now: paste the coder's block to reviewer. | Not yet |
| 4 | reviewer: approve review | Now: merge the PR. After the merge: paste the reviewer's block to coder with the merge sha. | **Now, once** |
| 5 | coder: next story started | Now: say yes to close the linked issues (`scripts/close_linked_issues.py`). | Nothing |

Steps 2 and 3 repeat until the reviewer approves. Step 4 happens once per PR.

## Where the blocks live

Chat is not the record.

With a PR:

- The coder's block to the reviewer goes in the PR body under `## For the reviewer`. CI checks it.
- The reviewer's block to the coder is the review body (the approve or comment review).
  On a frontend PR with `docs/screens.txt` configured, the approval also says `Render: <board> -- matches` (story #153).
- Any other block is a PR or issue comment.
- The owner relays by link when the block is already on GitHub, and by paste when it is not.

Without GitHub (an n8n project, a content project):

- The owner's chat is the record.
- The sender adds one row to `docs/process-trace.md`. The Step column holds the block's header line.

## The check

`python3 scripts/check_block.py [file]` reads a block (stdin if no file) and prints `Block OK`,
or one reason and exit 1: `empty block`, `bad header`, `no numbered line`, `bad last line`,
`owner line without a time word`, `owner block needs one Merge: line`, `over 120 words`, `looks like a secret`. Run it before you post. CI runs it on every PR body.

## Examples

A PR (coder to reviewer):

```
To reviewer, from coder, re PR #33:
1. New script scripts/close_linked_issues.py with a fake-gh test, 8 of 8 green.
2. Rule written into PR_RULES section 6, the PR template, and ADR-003.
Need from you: review 33.
```

A PR, step 4 (reviewer to owner):

```
To owner, from reviewer, re PR #38:
1. Now: merge PR #38 (approved on ea9ddf9, CI green, no open threads).
2. After the merge: paste the block below this one to coder.
3. Not yet: close #35 and #37; wait for the coder's block, then say yes once.
Merge: now, PR #38.
Need from you: the merge sha.
```

An n8n workflow (builder to owner, no GitHub):

```
To owner, from builder, re workflow lead-engine-v3:
1. Now: send one test lead through the form and check the Telegram alert.
2. After the alert looks right: turn dry_run off in Config.
Merge: nothing to merge.
Need from you: the test lead.
```

A content draft (writer to editor):

```
To editor, from writer, re docs/drafts/kirana-growth-story.md:
1. Draft 2 is ready, 900 words, grade 6.
2. Check the three claims marked [source?] against the research table.
Need from you: the edited draft or a comment per claim.
```

## Intent-verification gate (ADR-021)

QA and Dev run on different models: QA on a larger reasoning model, Dev on a faster implementation model.
A fast model can misread a QA delegation and start coding the wrong thing. To stop that:

1. Before Dev starts any work QA delegated, Dev sends a say-back: what it understood, its planned approach, and an explicit question ("am I doing this right?").
2. Dev does not code until QA replies "confirmed" (or corrects).
3. QA records the confirmation as a comment on the story issue: `Intent verified by QA: <YYYY-MM-DD>`, from a login on the reviewer list (`scripts/roles.py get reviewer`) that is not the PR author. The PR body does not count.
4. `scripts/check_intent_verify.py` fails a dev PR (linked to a user-story issue created on or after 2026-11-19) that has no such comment.

The check runs in the kit's CI, and through checks.yml (job `intent-verify`) in a child's CI too, from the child's own copy of the kit. The comment is an audit line, not a signature. The reviewer list decides who may confirm. A confirmation from the PR author never passes. A login with write access can still edit a comment after QA posts it, and a QA that confirms without reading the say-back passes; the date and the say-back in the session make a false line easy to spot later.

## How a child project inherits this

See `docs/PLAN.md`, section D2. Short version: bump the submodule, copy rule 19 into your own
`CLAUDE.md`, copy and fill `docs/TEAM_ROSTER.md`, copy the `team-block` job into your CI.
One command does the file work: `bash knowledge/shipquick_latest/scripts/adopt.sh . --ref <tag>` (`scripts/adopt.sh`). It adds `.gitattributes` (the `merge=union` lines for the append-only logs of rule 23), the roadmap caller, a `roadmap.json` stub, the `/mode` command and the pre-commit hooks, and never overwrites your own `roadmap.json`. A branch made before `.gitattributes` exists conflicts on its first `git merge origin/<default>`; for that one merge put the same lines in `.git/info/attributes`, merge, then delete that file (`pm/agile/templates/sprint-lanes.md`).
