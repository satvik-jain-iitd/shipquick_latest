# ShipQuick v0.16.0 (1 Jan 2027)

A security maintenance release. It makes the secret scan, the gate check and the release script fail closed.

## Versioning exception

This release has breaking changes and is still a minor version. `pm/agile/RELEASE_GUIDE.md` says a breaking change is a major version. The product owner approved a one-time pre-1.0 exception for v0.16.0 on 1 Jan 2027.

## What changed

- The push scan reads every outgoing commit, commit messages too, and stops when it cannot finish (stories #617, #620).
- The push scan installs beside pre-commit (#618). The same scan runs in the framework's CI and in a child's CI (#619).
- The merge gate and the release script read one trusted gate result, not a check name (#621, #622, #623).
- A merge checks that every required job ran on the right base (#624).
- A release runs only from the approved checkout and repository (#625).

## What breaks for you on the bump

- A push stops when the push scan is not installed, is old, or `gitleaks` is missing.
- A secret exception (`.gitleaksignore`, `.gitleaks.toml`) counts only after it is merged: into the default branch for a local push, into the PR base for CI.
- `gitleaks:allow` comments no longer count.
- A secret in a commit message or tag message stops the push.
- Children get a new `secret-scan` CI job with no off switch.
- A PR that changes a workflow file cannot be merged by `review_merge.sh`. The owner merges it.
- `release.sh` needs `.shipquick/release-repo`, a clean checkout of `main`, notes with a `## Rollback` section, and a demo note.
- `release.sh` needs `origin` to fetch from and push to only the approved repository. `RELEASE_REPO` no longer works.
- A merge is refused when a required CI job was skipped.
- A scan policy may not use `extend.path` or `extend.url`. A custom policy needs Python 3.11 or newer.

## What a child does after the bump

1. Run `bash knowledge/shipquick_latest/scripts/adopt.sh . --ref v0.16.0` and commit the result.
2. Install `gitleaks` on each machine that pushes.
3. See `docs/ADOPTION.md`.

## Rollback

In a child: run `bash knowledge/shipquick_latest/scripts/adopt.sh . --ref v0.15.0`. Then, in the git hooks folder, delete `pre-push.legacy` and `shipquick-push-scan.sh`. Rename `pre-push.own` back to `pre-push.legacy` if it exists.
In the framework: revert the change with a new PR and tag a new patch version. Never move a published tag.
