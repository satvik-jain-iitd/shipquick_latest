# Modes: how much the agents do alone

The owner picks one mode per project. The mode is one word (`manual`, `semi` or `auto`), kept one of two
places (`scripts/mode.sh get` reads in this order, story #140):
1. `.shipquick/mode` in the repo, when it exists. Tracked by git, listed in `scripts/protected_paths.txt`:
   changing it needs a PR touching a protected path, so only the owner's own merge can flip it, never an
   agent's `Bash` call. This is the only way to set the mode once this file exists.
2. Else, the old `$(git rev-parse --git-common-dir)/shipquick-mode`: one word, every worktree of the repo
   shares it, git does not track it.

Agents only read it: `scripts/mode.sh get` (in a child project: `knowledge/shipquick_latest/scripts/mode.sh get`), at session start. `/mode` shows it.
**Only the owner sets it.** Before `.shipquick/mode` exists, the agent asks the owner, and the owner sets it
by typing `! bash scripts/mode.sh set <word>` himself (a `!` line is his own shell input, never an agent's tool
call); `mode.sh set` refuses outright once `.shipquick/mode` exists, and tells the owner to edit that file and
open a PR instead. An agent never runs `set`: if it could set auto, it could merge through the gate on its own.

`.shipquick/roles.yml` (story #140) names which GitHub accounts may be `coder`, `reviewer` and `owner` for the
project. The table below is per role, not per session: any account listed as `coder` may code, any account
listed as `reviewer` may review and approve, and the same account can never do both on one pull request.

This table is the one source for who reviews and who merges. Every other rule file agrees with it or points to it. A mode that is not set or cannot be read is treated as manual: no agent merges.

| Mode | Who codes | Who reviews | Who merges | What still stops for the owner |
|---|---|---|---|---|
| Manual | a coder account | the owner | the owner | everything: the agents code and open pull requests |
| Semi | a coder account | a reviewer account (not the author) approves | the owner | the merge |
| Auto | a coder account | a reviewer account (not the author) approves | a reviewer account, with `scripts/review_merge.sh` only; this includes dev to main (owner yes, 27 Oct 2026) | money, secrets, and posts or messages to people |

One account listed as both the only `coder` and the only `reviewer` can never run Auto (`mode.sh set auto`
refuses it): with one account playing both roles, the gate's "approver is not the author" check can never
pass, so Auto would just stop on every pull request. Manual and Semi still work; the owner reviews by hand.

### Maker and checker are different sessions (ADR-011, story #139)

Two agent sessions on one machine can see both accounts. So the account check alone cannot tell
who built a pull request. The session check closes that gap. It is opt-in.

1. Add the session names to `.shipquick/roles.yml` (a protected path, so the owner merges it):
   `coder_sessions:` and `reviewer_sessions:`, one name per line, from `docs/TEAM_ROSTER.md`.
   One name may never appear twice; `roles.py` refuses the file.
2. Each session takes its role once: `SHIPQUICK_SESSION=<name> source scripts/role.sh coder`
   (or `reviewer`). This saves the name for that worktree.
3. Install the hook once: `pre-commit install --hook-type prepare-commit-msg`. It adds
   `Built-by: <session>` to every commit (`scripts/session_trailer.sh`).
4. The approving review says `Reviewed-by: <session>` (a teammate block header `from <session>` counts).

Then the `roles` CI job fails a commit with no coder session, and `scripts/review_merge.sh`
refuses an approval that names no session, a session that is not a reviewer, or a session that
built any commit on the pull request. A reviewer that has to fix something hands the review to
the other session.

The limit: the trailer is self-declared. It stops the accident (a reviewer builds, then approves
its own work without noticing). It does not stop a session that types another session's name on
purpose. The stronger setup, not a gate: give each session only its own `gh` login, so it cannot
borrow the other account's token.

## The merge gate (Auto only)
`scripts/review_merge.sh <pr> [owner/repo]` is the only way an agent merges. It refuses, and says which rule, unless all of these hold:
1. The mode is `auto`.
2. The pull request is open, not a draft, and has no conflicts.
3. `satvik-jain-iitd` approved the latest commit. An approval of an older commit, or a later request for changes, does not count. The merge is bound to that commit (`--match-head-commit`, story #651): a push after the checks makes the merge fail, and the new commit needs its own review and CI.
4. No review thread is unresolved. There is no `do-not-merge` or `hold` label, no account's latest verdict is a change request, and the head is not behind its base branch (story #655). If the compare cannot be read, the gate refuses. The base can still move between this check and the merge: only a strict branch rule or a merge queue closes that gap.
5. Every check is `SUCCESS` (`SKIPPED` and `NEUTRAL` count as passed, the way GitHub counts them). No checks at all is a refusal.
6. The body has `Closes #n` (or Fixes, Resolves), by the same rule as CI. Release, sync (`chore:`) and Dependabot pull requests are exempt.
7. **(story #131)** A check named exactly `gate` (ShipQuick) or `shipquick-checks / gate` (a child calling the reusable workflow) exists and is itself `SUCCESS`. Rule 5's generic loop cannot be trusted alone: a PR that deletes a job from its own caller never produces a *bad* result for that job, it simply has none — so the gate's own existence is checked too.
8. **(story #131)** The PR touches no path in `scripts/protected_paths.txt` (CI config, lint baselines, path lists a check reads its own rules from). Any such PR is refused outright, "protected path, owner merges" — a check's rules can never be loosened by the PR that check is judging. **(story #180, ADR-013)** The one way through: the approving review on the head records `Second review: <who, findings>` (a fresh reviewer agent) and `Owner yes: <YYYY-MM-DD> "<his words>"`. Lines in the PR body do not count. **(story #689, ADR-026)** When the base branch names `owner_approver` in roles.yml, his approving review on the head takes the place of the `Owner yes:` line. A PR touching `.shipquick/*` (mode, roles, freeze) is always the owner's own merge.

Then it runs `gh pr merge` with the method `--squash` when the base branch requires linear history, or the one given by `--method squash|rebase|merge` (the flag wins), and `--merge` otherwise, with the review account's own token, and right after it closes the story issues the PR links, with `scripts/close_linked_issues.py <pr> --yes` (GitHub does that only for a merge into `main`). So the roadmap updates at merge time. If the merge worked but the closing failed, the gate exits 4 and prints the command to run. It never changes the active `gh` account. In Semi or Manual the script refuses with "mode is semi" or "mode is manual".
An agent in Auto mode never merges with any other command. The owner turns Auto on himself, with `! bash scripts/mode.sh set auto`.

**Known limit.** The gate cannot tell the two sessions apart. That the session which wrote a pull request does not approve it rests on rule 30 (the author never reviews their own PR), not on code. Dependabot, `release:` and `chore:` pull requests carry no `Closes #n`: the gate uses the same rule as CI (`scripts/check_closes.py`), which exempts them, so they can merge in Auto.

**Dev to main in Auto** (owner, 27 Oct 2026: "why do I need to merge if it is auto"): the coder opens the dev to main PR, the reviewer approves and merges it with the gate. The dev to main PR title starts with `release:`, so `scripts/check_closes.py` and `scripts/review_merge.sh` do not demand a `Closes #n` line. In manual and semi the owner still merges main. The owner confirmed this line (owner yes, 27 Oct 2026).

## When the owner's yes is needed (story #664)

Sort the diff before the review starts. A diff is **protected** when it touches a path in `scripts/protected_paths.txt`. It is **owner-only** when it touches `.shipquick/*` (mode, roles, freeze). Everything else is **routine**. A release, money, secrets and messages to people stay with the owner in every case.

| Diff | Mode | What the owner does |
|---|---|---|
| Routine | Manual or Semi | the owner merges |
| Routine | Auto | no owner step and no relayed message |
| Protected | Manual or Semi | the owner merges |
| Protected | Auto | one yes for this diff, written in the approving review with its date |
| Owner-only | Manual or Semi | the owner merges |
| Owner-only | Auto | the owner merges |

- Ask for the yes once, early, and name the pull request and the protected files.
- The yes covers that diff only. A new commit needs a new approval and a new yes.
- A mode or a file list that is unclear is treated as Manual.
- Known limit: the gate reads the yes from the reviewer's review. It cannot prove the owner said it (story #689).

## What Auto never does alone
Spend money, touch secrets, and post or send messages to people (LinkedIn, email, chat). Those stop for the owner in every mode.
