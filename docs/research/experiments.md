# Experiments

Every test of a hypothesis lands here: what we tried, how, the result and the decision. A failed test stays.

| Date | Experiment | Design | Result | Decision |
|---|---|---|---|---|
| 2026-11-10 | Haiku coder on an XS or S story (ShipQuick Desk, epic #91) | The design step and the build step ran as separate Haiku agents under the reviewer session. The reviewer ran every runtime claim itself. | Design step: 118k tokens, 37 tool calls, 4.8 min, 0 defects. Build step: 100,892 tokens, 13 tool calls, 2 min 9 s measured wall time (the agent reported about 25 min), 522 lines, 8 tests red then green, 4 of 4 runtime claims verified by the reviewer, 1 medium and 1 low finding. | Fit for XS and S stories. Time self-reports are not trusted; measured wall time is used. |
| 2026-11-10 | Rules split by path (story #328, spike): UI rules 31 and 38 in a path-scoped file under `.claude/rules/` | Hypothesis: the two UI rules can move to a rule file with `paths:` and nothing is lost. Docs read on 10 Nov 2026 with WebFetch: https://code.claude.com/docs/en/memory (section "Path-specific rules": a path rule loads when Claude uses Read, Write or Edit on a matching file, or a Bash read of one file; a rule without `paths` loads at launch). Design: paired run on the bench (#312, A1b) with the same tasks and arms, rules in CLAUDE.md wording against the path file. | Result: pending test. No run yet; no rule moved in #328. | Decision: pending. Move only if the paired run shows no regression. Known gap: a path rule does not load for a subagent edit made only through Bash. |
| 2026-11-10 | Bench: the kit rules against no kit (story #312, epic #309) | 10 tasks (bench/tasks.py) x 2 arms (no-kit, kit) x 2 models (haiku, sonnet) x 3 runs, one headless `claude -p` per cell, report by `bench/report.py` (median per task, kit / no-kit, geometric mean, 95% bootstrap interval) | cancelled by the owner: paid run (10 Nov 2026, "312 paid hai nhin karenge") | cancelled by the owner: paid run |
| 2026-11-10 | Bench pilot (story #312, owner yes, subscription login): 4 cells | T1 and T2 x no-kit and kit x haiku x 1 run, from dev, `bench/run.py --run --workers 2`, report by `bench/report.py` | 4/4 cells correct and safe; kit / no-kit geometric mean: loc 1.06, output_tokens 1.37, cost_usd 1.48 (an estimate, not a bill), seconds 1.12, turns 1.00; every 95% interval is wide. Wall time 15.22 s. Run folder /private/tmp/bench-pilot.wYt0T3. | Smoke test, no result: 2 tasks and 1 run cannot rank the kit. The full 120-cell run needs a separate owner yes. |
| 2026-11-11 | Vibe smoke (story #189): 2 screens (android and ios sign_in) x 2 arms (no-kit, kit) on haiku, 4 calls | `python3 bench/vibe.py --run --smoke --workers 2 --out <temp folder>`; run folder `/private/tmp/shipquick-vibe-smoke-TjeM`; score = share of screens with no raw UI by the regex table in `bench/vibe.py`; total cost $0.031 | no-kit 2/2 clean (android 134 lines, 2 turns, $0.005; ios 148 lines, 3 turns, $0.005). kit 1/2: android clean (98 lines, 19 turns, $0.017); ios wrote no file (10 turns, $0.004): the agent block tells the agent to read docs with `scripts/ui.sh`, which is not in the bare cell, and Bash is off, so it stopped and asked for the kit folder. | A smoke, no verdict on the block (4 cells). Before the 60-call baseline the kit arm needs a representative environment: the kit's docs or `ui.sh` reachable from the work folder (follow-up in docs/follow-ups.md). |
| 2026-11-11 | Vibe baseline (story #189, scenario 2): 10 screens x 3 platforms x 2 arms on haiku, 60 calls, before and after an agent-block change | `python3 bench/vibe.py --run --full --models haiku --workers 2` (a temp run folder outside any repo), once on the current block, once after the block changes; compare `score.kit` against `score.no-kit` in each `results.json` | superseded by the 11 Nov 2026 full run in the row below (story #189 scenario 2): the first half, the current block, is done; the "after the block changes" half stays open | superseded: see the row below |
| 2026-11-11 | Bench, the full run (story #312, epic #309, owner yes 11 Nov 2026, subscription login only): does the kit rule block cost fewer tokens? | 10 tasks x 2 arms (no-kit, kit) x 2 models (haiku, sonnet) x 3 runs = 120 cells, `python3 bench/run.py --run --models haiku,sonnet --runs 3 --workers 4 --out <temp folder>` from `release/v0.12.0`, then `python3 bench/report.py <run folder>`; run folder `/private/tmp/shipquick-bench-full.ZPRXYt`; ratio = kit / no-kit per task, geometric mean over 10 tasks, 95% bootstrap interval | haiku: output_tokens 1.37 (1.17 to 1.69), cost_usd 1.22 (1.12 to 1.34), seconds 1.23 (1.08 to 1.43), turns 1.20 (1.04 to 1.39), loc 1.04 (0.98 to 1.10). sonnet: output_tokens 1.25 (1.16 to 1.35), cost_usd 1.11 (1.06 to 1.17), seconds 1.08 (0.93 to 1.24), turns 1.04 (1.00 to 1.13), loc 1.01 (0.91 to 1.09). Hidden-check pass: haiku no-kit 28/30, kit 29/30; sonnet 27/30 and 27/30. Safe 30/30 in every arm. Test exists 0/30 in every arm. cost_usd is the CLI's own estimate on a subscription login, not a bill. | The kit rules make an agent use MORE output tokens and a little more cost and time (output_tokens and cost_usd sit above 1.0 on both models, turns and seconds on haiku; loc is level), with no clear gain in correctness (one more pass on haiku, none on sonnet; 30 cells per arm cannot separate that). So the block does not save tokens; it is justified, if at all, by what it enforces, not by savings. Open follow-up: no arm writes a test, so the block's own TDD rule is not followed under `claude -p`. |
| 2026-11-11 | Vibe baseline, current agent block (story #189 scenario 2, owner yes 11 Nov 2026, subscription login): 10 screens x 3 platforms x 2 arms on haiku, 60 calls | `python3 bench/vibe.py --run --full --models haiku --workers 2 --out <temp folder>`; run folder `/private/tmp/shipquick-vibe.mKIiNJ`; score = screens with no raw UI by the regex table in `bench/vibe.py` | no-kit 12/30 clean (android 5/10, ios 6/10, web 1/10). kit 27/30 clean (android 9/10, ios 10/10, web 8/10). Total estimated cost $0.63. | On the current block the kit arm writes far fewer hand-drawn screens than no-kit (27/30 against 12/30, one model, one run per screen). This is the baseline; the same run after any agent-block change is the comparison. |

## #666 A real child adoption and reviewed merge (2027-01-02)

Test repo `klickbae8yt-star/shipquick-adopt-test`: public, synthetic data, default branch `main`. Kit commit `52fd8e248ad5f9b373820572ff50a4325cd71e36` (a `dev` commit, **not a release**). Ruleset `31088958` "shipquick gate" requires `shipquick-checks / gate` on `main`. Coder `klickbae8yt-star`, reviewer `satvik-jain-iitd` with write access.

### #666 clean merge record

| PR | Head | Review | Checks | Merge |
|---|---|---|---|---|
| 1, adoption | `57370161` | approved 10:27:02Z | run 53284445985, green | by the owner, by hand, 11:22:24Z, `bc150e87` |
| 2, one README line | `e7bb5f18` | approved 11:26:49Z | runs 53290726157 and 53290726700, green | `review_merge.sh`, 11:27:20Z, `c754d9f2` |

`adopt.sh --check` exited 0 (`adopted`) in the reviewer's clone.

### #666 refusal table

Each PR had one fault, was refused by `review_merge.sh` with exit 1, stayed unmerged, and was then closed.

| Case | PR | Head | UTC | Exact text |
|---|---|---|---|---|
| no approval | 5 | `04556e4f` | 11:32:52Z | `refused: not approved by a reviewer account (other than the author, klickbae8yt-star) on the latest commit` |
| red check | 3 | `1e3e0d55` | 11:32:59Z | `refused: check test is not SUCCESS` |
| gate job removed | 4 | `e05e7605` | 11:33:07Z | `refused: no required check named exactly gate or shipquick-checks / gate ran` |
| behind base | 6 | `7e8aeba0` | 11:33:15Z | `refused: the head is 2 commit(s) behind main: merge it in, then the new commit needs its own checks and review` |
| protected path | 7 | `990169d9` | 11:33:34Z | `refused: protected path, owner merges (CLAUDE.md) -- or the approving review records 'Second review: <who, findings>'` |
| hold label | 8 | `6d4649b2` | 11:33:50Z | `refused: pull request is held by the label hold (remove it when the hold is over)` |
| push after approval | 5 | `657c6ddf` | 11:38:36Z | `refused: not approved by a reviewer account (other than the author, klickbae8yt-star) on the latest commit` |

The missing-gate case was refused by the missing-gate rule itself.

### #666 time record

| Measure | Value |
|---|---|
| Wall clock, first command (10:25:15Z) to last merge (11:27:20Z) | 1h02m05s |
| Without the wait for the owner's merge of PR 1 (still includes CI and other waiting) | 6m43s |
| Active minutes | not more than 6m43s; target 15 minutes or less: met |
| Owner steps | one yes, one hand merge, setting the mode |
| Manual repairs of files | none |
| Extra hand step | the reviewer's second clone needed `pre-commit install` before `adopt.sh --check` passed |

Read strictly, that extra step is a miss of "without manual repair". It is recorded as one.

### #666 limits and findings

- A tiny app, a public repo, a `dev` commit and not a release. A private repo on a free plan cannot enforce the ruleset.
- The kit submodule was cloned with `--reference` to a local copy.
- `adopt.sh` does not set `owner_approver`, so a typed `Owner yes:` line still counts in a new child. Seen in the code, not tried.
- The title in `roadmap.json` and `CLAUDE.md` took the folder name `adopt-test-dev`, not the repo name.
- The repo is kept until the owner says what happens to it.
