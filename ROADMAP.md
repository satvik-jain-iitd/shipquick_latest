# ShipQuick roadmap

_31 of 54 stories done. Written by the ShipQuick roadmap workflow from the issues and pull requests. Do not edit by hand. 37 stories still need plain words · Showing the newest 100 issues only._

## Vision

> ShipQuick is a ready-made kit and process that lets a small team build a web or mobile app fast, with AI helpers and people who check each other's work.

## Delivered

<details><summary><b>Other work</b> · 31 done</summary>

- Story SQ-the checks-005E: Release from the approved checkout and destination [#625](https://github.com/satvik-jain-iitd/shipquick_latest/issues/625)
- Story SQ-the checks-005D: Every required job ran on the right base [#624](https://github.com/satvik-jain-iitd/shipquick_latest/issues/624)
- Story SQ-the checks-005C: Merge gate uses the gate contract [#623](https://github.com/satvik-jain-iitd/shipquick_latest/issues/623)
- Story SQ-the checks-005B: Release uses the gate contract [#622](https://github.com/satvik-jain-iitd/shipquick_latest/issues/622)
- Story SQ-the checks-005A: One contract for the gate result [#621](https://github.com/satvik-jain-iitd/shipquick_latest/issues/621)
- Story SQ-the checks-008D: Use a reviewed scan policy and scan messages [#620](https://github.com/satvik-jain-iitd/shipquick_latest/issues/620)
- Story SQ-the checks-008C: Run the same scan in framework and child the checks [#619](https://github.com/satvik-jain-iitd/shipquick_latest/issues/619)
- Story SQ-the checks-008B: Install the scan beside pre-commit [#618](https://github.com/satvik-jain-iitd/shipquick_latest/issues/618)
- Story SQ-the checks-008A: The push scan reads every outgoing commit [#617](https://github.com/satvik-jain-iitd/shipquick_latest/issues/617)
- The branch protection of \`dev\` and \`main\` requires a check named exactly \`gate\`, and GitHub reads required checks by commit, not by pull request. [#601](https://github.com/satvik-jain-iitd/shipquick_latest/issues/601)
- Story #592 makes a pull request into a \`train/\` branch run light the checks. [#596](https://github.com/satvik-jain-iitd/shipquick_latest/issues/596)
- Today .github/workflows/ci.yml runs every job on every pull request: the full test suite \(job \`test\`\), two Android jobs and three iOS jobs on macos-15. [#592](https://github.com/satvik-jain-iitd/shipquick_latest/issues/592)
- Step 2 of 2. [#590](https://github.com/satvik-jain-iitd/shipquick_latest/issues/590)
- Today the jobs \`roles\` and \`intent-verify\` in .github/workflows/checks.yml check out the project \(the pull request's own tree\) and read \`project/.shipquick/roles.yml\` from it. [#589](https://github.com/satvik-jain-iitd/shipquick_latest/issues/589)
- Step 1 is merged \(story #568\): \`pr\_row\(pr, runs, issue\)\` in scripts/sprint\_metrics.py turns three dicts into one row. [#588](https://github.com/satvik-jain-iitd/shipquick_latest/issues/588)
- This re-cuts the workflow of closed change #566. [#587](https://github.com/satvik-jain-iitd/shipquick_latest/issues/587)
- Step 1 \(story #579, \`scripts/check\_coverage.py\`\) is merged: it judges two coverage reports. [#586](https://github.com/satvik-jain-iitd/shipquick_latest/issues/586)
- This re-cuts story #546. [#580](https://github.com/satvik-jain-iitd/shipquick_latest/issues/580)
- This re-cuts story #538. [#579](https://github.com/satvik-jain-iitd/shipquick_latest/issues/579)
- Closed change #557 put a graph job in every change's \`gate\`. [#578](https://github.com/satvik-jain-iitd/shipquick_latest/issues/578)
- Today the AC trace check \(scripts/check\_ac\_trace.py, docs/AC\_TRACE.md\) runs only as a step in the kit's own ci.yml. [#577](https://github.com/satvik-jain-iitd/shipquick_latest/issues/577)
- Today the intent gate \(ADR-021, scripts/check\_intent\_verify.py\) runs only as a step in the kit's own ci.yml. [#576](https://github.com/satvik-jain-iitd/shipquick_latest/issues/576)
- Story #498, part B \(epic #485, item 10\). [#570](https://github.com/satvik-jain-iitd/shipquick_latest/issues/570)
- Follow-up from the second review of train change #567. [#569](https://github.com/satvik-jain-iitd/shipquick_latest/issues/569)
- First step of the sprint numbers the owner asked for on 19 Nov 2026: time from story to change, time from change to merge, the checks runs and fails, review rounds. [#568](https://github.com/satvik-jain-iitd/shipquick_latest/issues/568)
- feat: flaky-test registry \(M5b\) [#540](https://github.com/satvik-jain-iitd/shipquick_latest/issues/540)
- feat: Graphify pin + freshness check \(M1a\) [#551](https://github.com/satvik-jain-iitd/shipquick_latest/issues/551)
- feat: AC traceability check \(M5d\) [#544](https://github.com/satvik-jain-iitd/shipquick_latest/issues/544)
- feat: intent-verification gate between QA and Dev \(ADR-021\) [#550](https://github.com/satvik-jain-iitd/shipquick_latest/issues/550)
- feat: story-size gate \(XS or S only\) + role model profiles \(ADR-020\) [#525](https://github.com/satvik-jain-iitd/shipquick_latest/issues/525)
- feat: Graphify wrapper subcommands \(M1b\) [#552](https://github.com/satvik-jain-iitd/shipquick_latest/issues/552)

</details>

## Now

Nothing is being built right now.

## Next

### Other work

- feat: Graphify the checks job \(M1c\) [#530](https://github.com/satvik-jain-iitd/shipquick_latest/issues/530)
- feat: test-impact manifest + selector \(M2\) [#532](https://github.com/satvik-jain-iitd/shipquick_latest/issues/532)
- feat: change tier selective the checks \(M3\) [#534](https://github.com/satvik-jain-iitd/shipquick_latest/issues/534)
- feat: nightly tier \(M4\) [#536](https://github.com/satvik-jain-iitd/shipquick_latest/issues/536)
- feat: coverage ratchet \(M5a\) [#538](https://github.com/satvik-jain-iitd/shipquick_latest/issues/538)
- feat: CODEOWNERS for critical paths \(M5c\) [#542](https://github.com/satvik-jain-iitd/shipquick_latest/issues/542)
- feat: child bump planner dry-run \(M6a\) [#546](https://github.com/satvik-jain-iitd/shipquick_latest/issues/546)
- feat: child-bump workflow \(dry-run, release-triggered, M6a\) [#548](https://github.com/satvik-jain-iitd/shipquick_latest/issues/548)
- Story #601 added a shell step that fails the gate when a base branch differs from \`dev\`, \`main\` or \`train/\` only by case. [#606](https://github.com/satvik-jain-iitd/shipquick_latest/issues/606)
- Story: SQ-SIM-D01 — Repair fresh pinned child bootstrap [#649](https://github.com/satvik-jain-iitd/shipquick_latest/issues/649)
- Story: SQ-SIM-A03 — Declare mandatory checks per target [#650](https://github.com/satvik-jain-iitd/shipquick_latest/issues/650)
- Story: SQ-SIM-A01 — Merge only the reviewed head [#651](https://github.com/satvik-jain-iitd/shipquick_latest/issues/651)
- Story: SQ-SIM-E06 — Prevent public exposure of live QA artifacts [#652](https://github.com/satvik-jain-iitd/shipquick_latest/issues/652)
- Story: SQ-SIM-A06 — Pin protected control inputs and owner decisions [#653](https://github.com/satvik-jain-iitd/shipquick_latest/issues/653)
- Story: SQ-SIM-A04 — Require both authentic gates on exact candidate [#654](https://github.com/satvik-jain-iitd/shipquick_latest/issues/654)
- Story: SQ-SIM-A02 — Enforce holds and refreshed target proof [#655](https://github.com/satvik-jain-iitd/shipquick_latest/issues/655)
- Story: SQ-SIM-D02 — Prove local scan and hook lifecycle in child [#656](https://github.com/satvik-jain-iitd/shipquick_latest/issues/656)
- Story: SQ-SIM-B01 — Specify approved replacement visual contract [#657](https://github.com/satvik-jain-iitd/shipquick_latest/issues/657)
- Story: SQ-SIM-B03 — Compare effective Rule-24 configuration by branch [#658](https://github.com/satvik-jain-iitd/shipquick_latest/issues/658)
- Story: SQ-SIM-A05 — Preflight repository enforcement without guesswork [#659](https://github.com/satvik-jain-iitd/shipquick_latest/issues/659)
- Story: SQ-SIM-A07 — Expand outgoing secret-scan test coverage [#660](https://github.com/satvik-jain-iitd/shipquick_latest/issues/660)
- Story: SQ-SIM-B04 — Produce non-destructive branch sync plan [#661](https://github.com/satvik-jain-iitd/shipquick_latest/issues/661)
- Story: SQ-SIM-C01 — Reconcile role and approval rules in one source [#662](https://github.com/satvik-jain-iitd/shipquick_latest/issues/662)

## Board

| To do | Doing | Review | Done |
| --- | --- | --- | --- |
| feat: Graphify CI job \(M1c\) [#530](https://github.com/satvik-jain-iitd/shipquick_latest/issues/530)<br><br>feat: test-impact manifest + selector \(M2\) [#532](https://github.com/satvik-jain-iitd/shipquick_latest/issues/532)<br><br>feat: PR tier selective CI \(M3\) [#534](https://github.com/satvik-jain-iitd/shipquick_latest/issues/534)<br><br>feat: nightly tier \(M4\) [#536](https://github.com/satvik-jain-iitd/shipquick_latest/issues/536)<br><br>feat: coverage ratchet \(M5a\) [#538](https://github.com/satvik-jain-iitd/shipquick_latest/issues/538)<br><br>feat: CODEOWNERS for critical paths \(M5c\) [#542](https://github.com/satvik-jain-iitd/shipquick_latest/issues/542)<br><br>feat: child bump planner dry-run \(M6a\) [#546](https://github.com/satvik-jain-iitd/shipquick_latest/issues/546)<br><br>feat: child-bump workflow \(dry-run, release-triggered, M6a\) [#548](https://github.com/satvik-jain-iitd/shipquick_latest/issues/548)<br><br>Story #601 added a shell step that fails the gate when a base branch differs from \`dev\`, \`main\` or \`train/\` only by case. [#606](https://github.com/satvik-jain-iitd/shipquick_latest/issues/606)<br><br>Story: SQ-SIM-D01 — Repair fresh pinned child bootstrap [#649](https://github.com/satvik-jain-iitd/shipquick_latest/issues/649)<br><br>Story: SQ-SIM-A03 — Declare mandatory checks per target [#650](https://github.com/satvik-jain-iitd/shipquick_latest/issues/650)<br><br>Story: SQ-SIM-A01 — Merge only the reviewed head [#651](https://github.com/satvik-jain-iitd/shipquick_latest/issues/651)<br><br>Story: SQ-SIM-E06 — Prevent public exposure of live QA artifacts [#652](https://github.com/satvik-jain-iitd/shipquick_latest/issues/652)<br><br>Story: SQ-SIM-A06 — Pin protected control inputs and owner decisions [#653](https://github.com/satvik-jain-iitd/shipquick_latest/issues/653)<br><br>Story: SQ-SIM-A04 — Require both authentic gates on exact candidate [#654](https://github.com/satvik-jain-iitd/shipquick_latest/issues/654)<br><br>Story: SQ-SIM-A02 — Enforce holds and refreshed target proof [#655](https://github.com/satvik-jain-iitd/shipquick_latest/issues/655)<br><br>Story: SQ-SIM-D02 — Prove local scan and hook lifecycle in child [#656](https://github.com/satvik-jain-iitd/shipquick_latest/issues/656)<br><br>Story: SQ-SIM-B01 — Specify approved replacement visual contract [#657](https://github.com/satvik-jain-iitd/shipquick_latest/issues/657)<br><br>Story: SQ-SIM-B03 — Compare effective Rule-24 configuration by branch [#658](https://github.com/satvik-jain-iitd/shipquick_latest/issues/658)<br><br>Story: SQ-SIM-A05 — Preflight repository enforcement without guesswork [#659](https://github.com/satvik-jain-iitd/shipquick_latest/issues/659)<br><br>Story: SQ-SIM-A07 — Expand outgoing secret-scan test coverage [#660](https://github.com/satvik-jain-iitd/shipquick_latest/issues/660)<br><br>Story: SQ-SIM-B04 — Produce non-destructive branch sync plan [#661](https://github.com/satvik-jain-iitd/shipquick_latest/issues/661)<br><br>Story: SQ-SIM-C01 — Reconcile role and approval rules in one source [#662](https://github.com/satvik-jain-iitd/shipquick_latest/issues/662) |  |  | feat: story-size gate \(XS or S only\) + role model profiles \(ADR-020\) [#525](https://github.com/satvik-jain-iitd/shipquick_latest/issues/525)<br><br>feat: flaky-test registry \(M5b\) [#540](https://github.com/satvik-jain-iitd/shipquick_latest/issues/540)<br><br>feat: AC traceability check \(M5d\) [#544](https://github.com/satvik-jain-iitd/shipquick_latest/issues/544)<br><br>feat: intent-verification gate between QA and Dev \(ADR-021\) [#550](https://github.com/satvik-jain-iitd/shipquick_latest/issues/550)<br><br>feat: Graphify pin + freshness check \(M1a\) [#551](https://github.com/satvik-jain-iitd/shipquick_latest/issues/551)<br><br>feat: Graphify wrapper subcommands \(M1b\) [#552](https://github.com/satvik-jain-iitd/shipquick_latest/issues/552)<br><br>First step of the sprint numbers the owner asked for on 19 Nov 2026: time from story to PR, time from PR to merge, CI runs and fails, review rounds. [#568](https://github.com/satvik-jain-iitd/shipquick_latest/issues/568)<br><br>Follow-up from the second review of train PR #567. [#569](https://github.com/satvik-jain-iitd/shipquick_latest/issues/569)<br><br>Story #498, part B \(epic #485, item 10\). [#570](https://github.com/satvik-jain-iitd/shipquick_latest/issues/570)<br><br>Today the intent gate \(ADR-021, scripts/check\_intent\_verify.py\) runs only as a step in the kit's own ci.yml. [#576](https://github.com/satvik-jain-iitd/shipquick_latest/issues/576)<br><br>Today the AC trace check \(scripts/check\_ac\_trace.py, docs/AC\_TRACE.md\) runs only as a step in the kit's own ci.yml. [#577](https://github.com/satvik-jain-iitd/shipquick_latest/issues/577)<br><br>Closed PR #557 put a graph job in every PR's \`gate\`. [#578](https://github.com/satvik-jain-iitd/shipquick_latest/issues/578)<br><br>This re-cuts story #538. [#579](https://github.com/satvik-jain-iitd/shipquick_latest/issues/579)<br><br>This re-cuts story #546. [#580](https://github.com/satvik-jain-iitd/shipquick_latest/issues/580)<br><br>Step 1 \(story #579, \`scripts/check\_coverage.py\`\) is merged: it judges two coverage reports. [#586](https://github.com/satvik-jain-iitd/shipquick_latest/issues/586)<br><br>This re-cuts the workflow of closed PR #566. [#587](https://github.com/satvik-jain-iitd/shipquick_latest/issues/587)<br><br>Step 1 is merged \(story #568\): \`pr\_row\(pr, runs, issue\)\` in scripts/sprint\_metrics.py turns three dicts into one row. [#588](https://github.com/satvik-jain-iitd/shipquick_latest/issues/588)<br><br>Today the jobs \`roles\` and \`intent-verify\` in .github/workflows/checks.yml check out the project \(the pull request's own tree\) and read \`project/.shipquick/roles.yml\` from it. [#589](https://github.com/satvik-jain-iitd/shipquick_latest/issues/589)<br><br>Step 2 of 2. [#590](https://github.com/satvik-jain-iitd/shipquick_latest/issues/590)<br><br>Today .github/workflows/ci.yml runs every job on every pull request: the full test suite \(job \`test\`\), two Android jobs and three iOS jobs on macos-15. [#592](https://github.com/satvik-jain-iitd/shipquick_latest/issues/592)<br><br>Story #592 makes a pull request into a \`train/\` branch run light CI. [#596](https://github.com/satvik-jain-iitd/shipquick_latest/issues/596)<br><br>The branch protection of \`dev\` and \`main\` requires a check named exactly \`gate\`, and GitHub reads required checks by commit, not by pull request. [#601](https://github.com/satvik-jain-iitd/shipquick_latest/issues/601)<br><br>Story SQ-CI-008A: The push scan reads every outgoing commit [#617](https://github.com/satvik-jain-iitd/shipquick_latest/issues/617)<br><br>Story SQ-CI-008B: Install the scan beside pre-commit [#618](https://github.com/satvik-jain-iitd/shipquick_latest/issues/618)<br><br>Story SQ-CI-008C: Run the same scan in framework and child CI [#619](https://github.com/satvik-jain-iitd/shipquick_latest/issues/619)<br><br>Story SQ-CI-008D: Use a reviewed scan policy and scan messages [#620](https://github.com/satvik-jain-iitd/shipquick_latest/issues/620)<br><br>Story SQ-CI-005A: One contract for the gate result [#621](https://github.com/satvik-jain-iitd/shipquick_latest/issues/621)<br><br>Story SQ-CI-005B: Release uses the gate contract [#622](https://github.com/satvik-jain-iitd/shipquick_latest/issues/622)<br><br>Story SQ-CI-005C: Merge gate uses the gate contract [#623](https://github.com/satvik-jain-iitd/shipquick_latest/issues/623)<br><br>Story SQ-CI-005D: Every required job ran on the right base [#624](https://github.com/satvik-jain-iitd/shipquick_latest/issues/624)<br><br>Story SQ-CI-005E: Release from the approved checkout and destination [#625](https://github.com/satvik-jain-iitd/shipquick_latest/issues/625) |
