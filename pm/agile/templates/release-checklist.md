# Release Checklist — vX.Y.Z

- **Version:** vX.Y.Z
- **Increment:** D<n>
- **Date:** YYYY-MM-DD

## Before tagging
- [ ] All sprint stories merged and Done
- [ ] CI green on `main`
- [ ] Demo note exists at `docs/demos/vX.Y.Z.md`
- [ ] `CHANGELOG.md` updated
- [ ] `docs/PROGRESS.md` updated

## The candidate (story #670)
Put this section in `docs/RELEASE_NOTES_vX.Y.Z.md`, once. `release.sh` refuses the tag when a line is empty or written twice, or a box is empty.

Order:
1. Merge the changelog and the trace rows into `dev`.
2. Take that commit. Run the suite and the UAT on it. It is `Commit:`.
3. Commit only the notes and the demo note after it. Merge to `main` with a merge commit, not a squash: a squash drops the tested commit.

`UAT:` holds who accepted it and when. ShipQuick has no dev link, so for ShipQuick write the demo run: who ran `docs/demos/vX.Y.Z.md` and when.

```
## Candidate
Commit: <full id of the tested commit>
Gate run: <id of the green push run of ci.yml for that commit>
Suite: <what was run and its result>
UAT: <who accepted it and when>
Environment: <where it was checked, or none>
Train: <none, or the train that is finished>
Known defects: <list, or none>
- [ ] <each UAT step, ticked when done>
```

## Tag and release
- [ ] Create tag `vX.Y.Z`
- [ ] Publish GitHub Release
- [ ] Paste the changelog section as release notes

## After
- [ ] Announce the release
- [ ] Close the increment milestone
- [ ] Move unfinished work to the next sprint
