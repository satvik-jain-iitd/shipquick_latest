# Live roadmap (requirement, v0.5.0)

Every project has one live roadmap page from its first epic. The owner opens it at any time, on any device,
and sees where the project stands. Nobody edits it by hand.

## What the page shows (top to bottom, one vertical scroll)
1. **Vision**: one line, the end goal, in words a stranger understands.
2. **Delivered**: closed epics and stories, newest first, folded shut by default.
3. **Now**: stories with an open PR or the `doing` state.
4. **Next**: open stories in priority order.
5. **Board**: four columns, To do, Doing, Review, Done, one card per story.

## Where the words come from
- Each story's roadmap text is the first sentence under `## Business` in the issue (or a `**Business line:**` line).
- Plain words: tech terms are swapped for plain ones (CI = "the checks", PR = "change", migration = "database change").
  The Board keeps the story's own words.
- An epic is an issue labelled `epic`; a story is its sub-issue (`story` or `user-story`).

## How it runs (runtime rule: free, GitHub only, nothing on the Mac, no n8n)
Owner decision, 26 Oct 2026: a kit user may have no n8n and no server, so the roadmap runs on GitHub Actions alone (story #49).
- One reusable workflow, `.github/workflows/roadmap.yml` (`on: workflow_call`). A project calls it from a short file of its own.
  It asks GitHub for the project's issues and open pull requests, writes `ROADMAP.md` and keeps it on a branch called `roadmap`,
  so the history of `dev` stays clean. It makes no commit when the page did not change (the page has no clock inside).
- The token is the built-in `GITHUB_TOKEN`, so a project reads only itself. The calling job grants `contents: write`
  (to write the `roadmap` branch), `issues: read`, `pull-requests: read`, `checks: read` and `statuses: read` (the check state sets Doing or Review).
  No secret, no personal token.
- Settings live in the project: `roadmap.json` with `title` and `vision` (the vision is one line, in words a stranger understands). With no `roadmap.json` on the branch the job runs on, the page uses the repository name and says the vision is not set, and the log warns (story #698). A broken file still fails.
  ShipQuick holds no project names. A missing title or vision stops the run with a clear message.
- The HTML page shows days and times in one timezone: `timezone` in the project settings passed to `render.js` `page()` (an IANA name such
  as `Europe/Berlin`), default `Asia/Kolkata`. The timeline groups closed stories by that close day.
- Code: `roadmap/roadmap.js` writes the Markdown page, `roadmap/query.graphql` is the GitHub question, `roadmap/render.js` has the shared
  rules (plain words, columns, epics) and an HTML page for GitHub Pages. Tests: `node --test roadmap/*.test.js` and `tests/test_roadmap_workflow.py`.
- The page lists the titles of the repo's issues. In a private repo GitHub's own login guards the `roadmap` branch.
- Issues must close when their change is merged (`Closes #n` in the change, or `scripts/close_linked_issues.py` after a merge into dev). The page asks
  GitHub for open pull requests only, so a story whose change is merged but whose issue is still open goes back to To do.
- Limit: one GitHub page, the newest 100 issues. The page says so when a project passes it.

### A child project joins with one command
Run this from the root of the child project (ShipQuick is its submodule `knowledge/shipquick_latest`, at a release tag):
```
bash knowledge/shipquick_latest/scripts/adopt.sh . --ref v0.5.0
```
It copies or updates `.github/workflows/roadmap-call.yml` (pinned to that commit, with the CI name read from your `ci.yml`), a `roadmap.json` stub (your own is never overwritten),
`.gitattributes`, `.claude/commands/mode.md` and the pre-commit hooks, and prints what it did. A second run changes nothing. Then:
1. Write the vision line in `roadmap.json` (the stub says where).
2. Commit the files and merge them into the default branch (scheduled and issue runs only start from there). Open `ROADMAP.md` on the `roadmap` branch,
   and put that link in the README.
To move to a newer release: update the submodule, run the command again with the new `--ref`.
The ShipQuick checks compare with `origin/dev`. A project whose default branch is `main` runs them as `BASE=main bash knowledge/shipquick_latest/scripts/check_local.sh`; the base checks are skipped otherwise.

### Optional: an HTML page and a Cloudflare Pages address (story #84)
Owner decision, 26 Oct 2026: Cloudflare hosting is optional. Without the new inputs the workflow does exactly what it did in v0.6.0.
- `html: true` also writes `roadmap.html` (the full page from `roadmap/render.js`, in the `timezone` of `roadmap.json`) and keeps it on the
  `roadmap` branch beside `ROADMAP.md`. The HTML page shows the time it was made, so with `html` on every run makes one commit on that branch.
- `cloudflare_project` (the Pages project name) and `cloudflare_account_id`, plus the secret `CLOUDFLARE_API_TOKEN` (a token with Pages edit
  rights), publish that page to the project's own Cloudflare Pages address on every run. It deploys to the branch `main`, so make `main`
  the production branch of the Pages project. The deploy runs `npx --yes --ignore-scripts wrangler@<exact version> pages deploy`.
- No token: the deploy step prints a notice and the job stays green. A project name with no account id stops the job with an error line.
  A deploy that fails (a wrong token, a missing project) fails the job, so the run shows red.
- The caller passes only the one secret by name, never `secrets: inherit`. A caller job that publishes:
```
    uses: <owner>/shipquick_latest/.github/workflows/roadmap.yml@<SHA>
    with:
      shipquick_ref: <SHA>
      cloudflare_project: my-roadmap
      cloudflare_account_id: <account id>
    secrets:
      CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}
```

### Triggers
Issues (opened, edited, closed, reopened, labeled), a finished CI run (it runs on every pull request push, so Doing and Review stay current), a daily
timer, and a manual run. There is no pull request trigger: on a pull request the job would run that change's own unreviewed script with write rights.
Every trigger starts from the default branch, so the script that runs is reviewed code. A change shows on the page about a minute after the event.

## Done when
A new issue shows on the page within 5 minutes, and the link opens on the owner's phone.
