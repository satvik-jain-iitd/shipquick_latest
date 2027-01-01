#!/usr/bin/env bash
# The CI hygiene checks, run on this Mac before a push (rule 29, story #43). Same rules as .github/workflows/ci.yml.
# Usage: scripts/check_local.sh [check ...]
#   checks: sizes markers md-blocks rule-copies ui-docs ui-registry ui-topics ui-llms ui-proof ui-contracts ui-tokens ui-coverage workflow-security features-wiring commits commit-subjects pr-size frontend-design disable-comments design-tokens story intent-verify ac-trace tdd roadmap shortcuts graph-fresh flaky tests coverage secrets secrets-staged   (no argument = all but secrets-staged)
#   roadmap (story #81): `node --test roadmap/*.test.js`, the same line as ci.yml; skipped when node is missing
#   rule-copies (story #316): the kit CLAUDE.md carries its load-bearing rule phrases; a child is checked with check_rule_copies.py --child
#   design-tokens (story #133): no hex, rgb(), hsl() or font-family literal on an added web style line (check_design_literals.py); then stylelint on changed css per package root (run_stylelint_changed.sh), only when npx and a stylelint config exist
#   story (story #155): every `user-story` issue a commit message since $BASE links (Closes #n) must carry `Who does it:`; needs gh
#   tdd (story #319): the `## Red` section with the test path must be in a commit body before a push; CI reads the real PR body
#   tests (story #570): runs pytest on only the test files the change names (scripts/tests_for_change.py; "full suite" when a file is named by no test); python tests only; not in the default list
#   shortcuts (story #327): warn only, prints the count of shortcut:/ponytail: comments; runs after the checks when no argument is given
#   frontend-design (story #121): scans the commit messages since $BASE for "Design board:" / "no screen change" (a PR body is not there yet before a push)
#   BASE=dev   the branch to compare with (origin/$BASE); a check that needs it is skipped when it is missing. Not set: dev, or the caller's kit_branch when the branch descends from it (story #469)
#   secrets    the commits since origin/$BASE (push; the whole history when there is no origin/$BASE); secrets-staged only what is staged (commit, fast). Both need gitleaks: brew install gitleaks
#   markers    checks tracked files; an untracked file with a marker passes here, CI scans the whole checkout
# Wired into .pre-commit-config.yaml: the fast checks on commit, all of them on push.
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$(git rev-parse --show-toplevel)" || exit 2
GUESSED=0   # story #680: 1 = BASE came from history, not from the caller
if [ -z "${BASE:-}" ]; then
  BASE=dev
  # story #469: a rule-24 child cuts its bump branch from the kit branch; compare with that branch, not dev. An explicit BASE wins.
  # ponytail: counts commits ahead of each base; a branch whose merge history makes both counts equal keeps dev.
  if [ -f .github/workflows/shipquick-call.yml ]; then
    kit=$(python3 "$HERE/kit_branch.py" parse < .github/workflows/shipquick-call.yml) || { echo "FAIL kit-branch: $kit"; exit 2; }
    # the nearer base wins: the kit branch only when HEAD is fewer commits ahead of it than of origin/dev (a missing origin/dev is far)
    if [ -n "$kit" ] && git merge-base --is-ancestor "origin/$kit" HEAD 2>/dev/null; then
      ahead_kit=$(git rev-list --count "origin/$kit..HEAD"); ahead_dev=$(git rev-list --count "origin/dev..HEAD" 2>/dev/null || echo 999999999)
      if [ "$ahead_kit" -lt "$ahead_dev" ]; then
        BASE="$kit"; GUESSED=1; echo "base: origin/$kit (the kit branch this branch was cut from; set BASE to override)"
      fi
    fi
  fi
fi
# story #680: TARGET is what the branch will merge into, empty when BASE was only guessed, so no exemption rests on a guess.
TARGET="$BASE"; [ "$GUESSED" = 0 ] || TARGET=""
MARKERS='^(<<<<<<< |=======$|>>>>>>> )'
CONVENTIONAL='^(feat|fix|docs|design|test|chore|refactor|style|perf|ci|build|release)(\(.+\))?: .+'
failed=0

have_base() { git rev-parse --verify -q "origin/$BASE" >/dev/null || { echo "skip $1: no origin/$BASE here"; return 1; }; }
# Files changed since the branch left $BASE (committed, staged or edited). Renames do not count.
changed() { git diff --name-status -M "$(git merge-base "origin/$BASE" HEAD)" | awk -F'\t' '$1 !~ /^R/ {print $2}'; }
report() { if [ "$2" -eq 0 ]; then echo "ok   $1"; else echo "FAIL $1"; failed=1; fi; }

check_sizes() {
  have_base sizes || return 0
  local f large=""
  while IFS= read -r f; do
    [ -f "$f" ] && [ "$(wc -c < "$f")" -gt 512000 ] && large="$large $f"
  done < <(changed)
  [ -n "$large" ] && echo "Changed files over 500KB:$large"
  [ -z "$large" ]; report sizes $?
}
check_markers() {
  if git grep -nE "$MARKERS" -- '*.py' '*.ts' '*.tsx' '*.md'; then
    echo "Merge conflict markers found"; report markers 1
  else
    report markers 0
  fi
}
check_md_blocks() { python3 "$HERE/check_md_blocks.py"; report md-blocks $?; }
check_rule_copies() { python3 "$HERE/check_rule_copies.py"; report rule-copies $?; }   # story #316
check_ui_registry() { [ -f ui/registry.json ] || return 0; python3 "$HERE/check_component_request.py"; report ui-registry $?; }   # story #186
check_ui_docs() { [ -d ui/components ] || return 0; python3 "$HERE/check_ui_docs.py" --root ui/components; report ui-docs $?; }   # story #182
check_ui_topics() { [ -d ui/integration ] || return 0; python3 "$HERE/ui_topics.py" --check; report ui-topics $?; }   # story #183
check_ui_llms() { [ -d ui/components ] || return 0; python3 "$HERE/ui_mcp.py" llms --check; report ui-llms $?; }   # story #190
check_ui_tokens() { [ -f design/tokens.json ] || return 0; python3 "$HERE/emit_tokens.py" --check; report ui-tokens $?; }   # story #184
check_ui_proof() { [ -d ui/components ] || return 0; python3 "$HERE/ui_proof.py" --check; report ui-proof $?; }   # story #217
check_ui_contracts() { [ -d ui/components ] || return 0; python3 "$HERE/emit_contracts.py" --check; report ui-contracts $?; }   # story #222
check_ui_coverage() { [ -d ui/components ] || return 0; python3 "$HERE/check_ui_coverage.py" --strict-api; report ui-coverage $?; }   # stories #216, #231; web part skips without ui/tool/node_modules
check_features_wiring() { [ -f "$HERE/../.github/workflows/checks.yml" ] || return 0;   # the workflow the script reads sits in the kit, not in the cwd
  python3 "$HERE/check_features_wiring.py"; report features-wiring $?; }   # story #422
check_timeouts() { [ -d .github/workflows ] || return 0; python3 "$HERE/check_timeouts.py" .github/workflows; report timeouts $?; }
check_commit_subjects() {   # story #446: the same rule as CI's commit-subjects job
  have_base commit-subjects || return 0
  python3 "$HERE/check_commit_subjects.py" --base "origin/$BASE"; report commit-subjects $?
}
check_commits() {
  have_base commits || return 0
  local bad
  bad=$(git log "origin/$BASE..HEAD" --pretty=%s | grep -v '^Merge ' | grep -vE "$CONVENTIONAL")
  [ -n "$bad" ] && { echo "Non-conventional commits found:"; echo "$bad"; }
  [ -z "$bad" ]; report commits $?
}
check_pr_size() {
  have_base pr-size || return 0
  local branch n
  branch="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || true)"
  if [ "$TARGET" = main ]; then
    case "$branch" in
      release/*) echo "skip pr-size: a release branch into main aggregates already-reviewed dev commits, not new review surface"; report pr-size 0; return 0 ;;
    esac
  fi
  # story #219: recorded reference images in the protected folder ui/ios/ShipQuickUITests/__Snapshots__/ are looked at, not read;
  # anchored to that folder so a __Snapshots__/ folder anywhere else still counts (#375 review)
  n=$(changed | grep -vE '^ui/ios/ShipQuickUITests/__Snapshots__/.*\.png$' | wc -l | tr -d ' ')
  echo "Counted files: $n (max 50, renames and ui/ios/ShipQuickUITests/__Snapshots__/*.png reference images ignored)"
  [ "$n" -le 50 ]; report pr-size $?
}
check_frontend_design() {
  have_base frontend-design || return 0
  local tmp rc
  tmp="$(mktemp)"
  git log "origin/$BASE..HEAD" --format=%B > "$tmp"
  local ref="origin/$BASE"
  [ -n "$TARGET" ] || ref=$(git rev-parse "$ref")   # a guessed base goes in as a commit, so its name gives no skip
  bash "$HERE/check_frontend_design.sh" --body-file "$tmp" --base "$ref" --repo .
  rc=$?
  rm -f "$tmp"
  report frontend-design "$rc"
}
check_disable_comments() {
  have_base disable-comments || return 0
  local tmp rc
  tmp="$(mktemp)"
  git log "origin/$BASE..HEAD" --format=%B > "$tmp"
  python3 "$HERE/check_disable_comments.py" --base "origin/$BASE" --body-file "$tmp"
  rc=$?
  rm -f "$tmp"
  report disable-comments "$rc"
}
check_story() {
  have_base story || return 0
  command -v gh >/dev/null || { echo "skip story: gh is not installed"; return 0; }
  gh auth status >/dev/null 2>&1 || { echo "skip story: gh is not logged in (gh auth login); CI still checks it"; return 0; }
  local tmp rc
  tmp="$(mktemp)"
  git log "origin/$BASE..HEAD" --format=%B > "$tmp"
  python3 "$HERE/check_story.py" --pr-body-file "$tmp"
  rc=$?
  rm -f "$tmp"
  report story "$rc"
}
check_graph_fresh() {
  [ -f graphify-out/graph.json ] || { echo "skip graph-fresh: no graphify-out/graph.json (run python3 scripts/graphify_kit.py build)"; return 0; }
  # warn only, like shortcuts: HEAD moves after every commit, so a hard fail here would fail every push. CI may use --require.
  local out
  out="$(python3 "$HERE/check_graph_fresh.py" --require 2>&1)" \
    && echo "ok   graph-fresh" \
    || echo "warn graph-fresh: $(printf '%s' "$out" | grep -v '^graph NOT fresh' | tr '\n' ';')"
}
check_workflow_security() { python3 "$HERE/check_workflow_security.py"; report workflow-security $?; }   # story #325
check_design_tokens() {   # story #133: the same two steps as the design-tokens CI job
  have_base design-tokens || return 0
  python3 "$HERE/check_design_literals.py" --base "origin/$BASE"
  report design-tokens $?
  bash "$HERE/run_stylelint_changed.sh" "origin/$BASE"
  report stylelint $?
}
check_tdd() {   # story #319 (A15): the commit log stands in for the PR body before a push; CI reads the real body
  have_base tdd || return 0
  local tmp rc
  tmp="$(mktemp)"
  git log "origin/$BASE..HEAD" --format=%B > "$tmp"
  python3 "$HERE/check_tdd.py" --body-file "$tmp" --base "origin/$BASE" --base-branch "$TARGET" --head-branch "$(git rev-parse --abbrev-ref HEAD)"
  rc=$?
  rm -f "$tmp"
  report tdd "$rc"
}
check_story_size() {
  have_base story || return 0
  command -v gh >/dev/null || { echo "skip story-size: gh is not installed"; return 0; }
  gh auth status >/dev/null 2>&1 || { echo "skip story-size: gh is not logged in (gh auth login); CI still checks it"; return 0; }
  local tmp rc
  tmp="$(mktemp)"
  git log "origin/$BASE..HEAD" --format=%B > "$tmp"
  python3 "$HERE/check_story_size.py" --pr-body-file "$tmp"
  rc=$?
  rm -f "$tmp"
  report story-size "$rc"
}
check_intent_verify() {
  have_base intent-verify || return 0
  command -v gh >/dev/null || { echo "skip intent-verify: gh is not installed"; return 0; }
  gh auth status >/dev/null 2>&1 || { echo "skip intent-verify: gh is not logged in (gh auth login); CI still checks it"; return 0; }
  local tmp rc
  tmp="$(mktemp)"
  git log "origin/$BASE..HEAD" --format=%B > "$tmp"
  # locally there is no PR yet: a PR_AUTHOR already set in the environment wins, else the author of this branch is the
  # logged-in gh login (the same proof rule as CI, ADR-021)
  local author
  author="$(printf '%s' "${PR_AUTHOR:-}" | sed 's/^[[:space:]]*//;s/[[:space:]]*$//')"
  [ -n "$author" ] || author="$(gh api user --jq .login 2>/dev/null || true)"
  PR_AUTHOR="$author" python3 "$HERE/check_intent_verify.py" --pr-body-file "$tmp" \
    --reviewers "$(python3 "$HERE/roles.py" get reviewer 2>/dev/null || true)"
  rc=$?
  rm -f "$tmp"
  report intent-verify "$rc"
}
check_ac_trace() {   # #544: every AC id of each linked story maps to a real test in THIS repo's tree (never the kit's)
  have_base ac-trace || return 0
  command -v gh >/dev/null || { echo "skip ac-trace: gh is not installed"; return 0; }
  gh auth status >/dev/null 2>&1 || { echo "skip ac-trace: gh is not logged in (gh auth login); CI still checks it"; return 0; }
  local tmp rc root
  tmp="$(mktemp)"
  git log "origin/$BASE..HEAD" --format=%B > "$tmp"
  root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
  python3 "$HERE/check_ac_trace.py" --pr-body-file "$tmp" --root "$root"
  rc=$?
  rm -f "$tmp"
  report ac-trace "$rc"
}
check_secrets() {
  # SQ-CI-008: inside a push, judge what the push adds, not origin/$BASE..HEAD (BASE plays no part here)
  if [ -n "${PRE_COMMIT_TO_REF:-}" ]; then
    # story SQ-CI-008B: pre-commit passes the first ref only; without our pre-push hook the other refs go unread
    local hooks; hooks=$(git rev-parse --git-path hooks)
    local have want
    have=$(sed -n 's/^# scan-version: //p' "$hooks/shipquick-push-scan.sh" 2>/dev/null)
    want=$(sed -n 's/^# scan-version: //p' "$HERE/check_secrets_push.sh")
    # pre-commit skips a legacy hook that is not executable; an older installed copy lacks checks this branch expects
    if ! grep -qsF shipquick-push-scan "$hooks/pre-push.legacy" || [ ! -x "$hooks/pre-push.legacy" ] || [ "${have:-0}" -lt "${want:-1}" ]; then
      echo "secrets: the push scan is missing or old; run: bash $HERE/check_secrets_install.sh"; report secrets 1; return
    fi
    printf '%s %s %s %s\n' "${PRE_COMMIT_LOCAL_BRANCH:-HEAD}" "$PRE_COMMIT_TO_REF" "${PRE_COMMIT_REMOTE_BRANCH:-?}" "$PRE_COMMIT_FROM_REF" \
      | bash "$HERE/check_secrets_push.sh" "${PRE_COMMIT_REMOTE_NAME:-origin}" "${PRE_COMMIT_REMOTE_URL:-}"
    report secrets $?; return
  fi
  echo "note secrets: a preflight by hand reads origin/$BASE..HEAD; a real push is judged on the refs it pushes"
  command -v gitleaks >/dev/null || { echo "skip secrets: gitleaks is not installed (brew install gitleaks)"; return 0; }
  # story #454: a push is judged on the commits it adds. History below origin/$BASE was already pushed; an old finding there is not this push's.
  local range=()
  git rev-parse --verify -q "origin/$BASE" >/dev/null && range=(--log-opts "origin/$BASE..HEAD")
  gitleaks git --no-banner --no-color --redact --verbose ${range[@]+"${range[@]}"} .
  report secrets $?
}
check_secrets_staged() {
  command -v gitleaks >/dev/null || { echo "skip secrets-staged: gitleaks is not installed (brew install gitleaks)"; return 0; }
  gitleaks git --pre-commit --staged --no-banner --no-color --redact --verbose .
  report secrets-staged $?
}

check_roadmap() {   # story #81: the roadmap's node:test files, the same command as ci.yml; todo tests (stories #82, #83) do not fail the run
  command -v node >/dev/null || { echo "skip roadmap: node is not installed"; return 0; }
  node --test roadmap/*.test.js
  report roadmap $?
}
check_flaky() {   # #540: the flaky-test registry of THIS repo (a missing file passes: a child has none); never the kit's own file
  local root
  root="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
  python3 "$HERE/check_flaky.py" --file "$root/.shipquick/flaky-tests.json"
  report flaky $?
}
check_tests() {   # story #570: not in the default list; the picked files are printed, then pytest runs on them
  local out rc=0 l
  local -a picked=()
  out="$(python3 "$HERE/tests_for_change.py" --base "$BASE")" || rc=$?
  [ "$rc" -eq 3 ] && { echo "skip tests: no python test files in this repo"; return 0; }
  [ "$rc" -eq 0 ] || { echo "FAIL tests: $out"; failed=1; return; }
  printf '%s\n' "$out" | grep '^full suite' || true
  while IFS= read -r l; do picked+=("$l"); done < <(printf '%s\n' "$out" | grep '^tests/')
  [ "${#picked[@]}" -gt 0 ] || { echo "ok   tests: no test file to run"; return 0; }
  echo "tests picked:"; printf '%s\n' "${picked[@]}"
  python3 -m pytest -q "${picked[@]}"; report tests $?
}
check_coverage() {   # story #586: not in the default list; judges two reports it is given, runs no tests and no coverage
  local list rc=0 out
  [ -n "${COVERAGE_BASE:-}" ] && [ -f "$COVERAGE_BASE" ] || { echo "FAIL coverage: COVERAGE_BASE is not set or the file is missing"; failed=1; return; }
  [ -n "${COVERAGE_CURRENT:-}" ] && [ -f "$COVERAGE_CURRENT" ] || { echo "FAIL coverage: COVERAGE_CURRENT is not set or the file is missing"; failed=1; return; }
  list="$(mktemp)" || { echo "FAIL coverage: cannot make a temp file"; failed=1; return; }
  if git diff --name-only --diff-filter=d "origin/$BASE...HEAD" > "$list" 2>/dev/null; then
    python3 "$HERE/check_coverage.py" --baseline "$COVERAGE_BASE" --current "$COVERAGE_CURRENT" --changed "$list" || rc=$?
    report coverage "$rc"
  else
    echo "FAIL coverage: cannot read the changed files (no origin/$BASE?)"; failed=1
  fi
  rm -f "$list"
}
check_shortcuts() {   # story #327: warn only, never sets failed
  echo "warn shortcuts: $(python3 "$HERE/check_shortcuts.py" 2>&1 | tail -1)"
}
# story #423: the feature flags (scripts/features.py) switch a check off. Off prints `skipped: <id> is off`, the same words CI's
# features job prints. A broken features file fails the run: an error is never read as "on". The file is the project's own, here.
feature_of() {   # feature_of <check> -- the feature id that switches the check, or nothing when it has none
  case "$1" in
    rule-copies) echo rule-copies ;;
    commit-subjects) echo commit-subjects ;;
    disable-comments) echo disable-comments ;;
    design-tokens) echo design-tokens ;;
    frontend-design) echo frontend-design ;;
    story) echo story ;;
    intent-verify) echo intent-verify ;;
    ac-trace) echo ac-trace ;;
    roadmap) echo roadmap ;;
    graph-fresh) echo graph-fresh ;;
    tests) echo tests-for-change ;;
    coverage) echo coverage ;;
    ui-registry) echo component-registry ;;
  esac
}
feature_skip() {   # feature_skip <check>: returns 0 when the check must be skipped, 1 to run it, 2 when the features file is broken
  local id out rc=0
  id="$(feature_of "$1")"; [ -n "$id" ] || return 1
  out="$(python3 "$HERE/features.py" get "$id" 2>&1)" || rc=$?
  case "$rc" in
    0) return 1 ;;
    1) echo "skipped: $id is off"; return 0 ;;
    *) echo "FAIL features: $out"; failed=1; return 2 ;;
  esac
}
checks=("$@")
[ $# -eq 0 ] && checks=(sizes markers md-blocks rule-copies ui-docs ui-registry ui-topics ui-llms ui-proof ui-contracts ui-tokens ui-coverage timeouts features-wiring commits commit-subjects pr-size frontend-design disable-comments design-tokens story intent-verify ac-trace tdd roadmap workflow-security graph-fresh flaky secrets)
for c in "${checks[@]}"; do
  feature_skip "$c" && continue
  [ $? -eq 2 ] && continue
  case "$c" in
    sizes|markers|commits|secrets) "check_$c" ;;
    md-blocks) check_md_blocks ;;
    rule-copies) check_rule_copies ;;
    commit-subjects) check_commit_subjects ;;
    ui-docs) check_ui_docs ;;
    ui-registry) check_ui_registry ;;
    ui-topics) check_ui_topics ;;
    ui-llms) check_ui_llms ;;
    ui-proof) check_ui_proof ;;
    ui-contracts) check_ui_contracts ;;
    ui-tokens) check_ui_tokens ;;
    ui-coverage) check_ui_coverage ;;
    timeouts) check_timeouts ;;
    features-wiring) check_features_wiring ;;
    secrets-staged) check_secrets_staged ;;
    pr-size) check_pr_size ;;
    frontend-design) check_frontend_design ;;
    disable-comments) check_disable_comments ;;
    design-tokens) check_design_tokens ;;
    story) check_story ;;
    graph-fresh) check_graph_fresh ;;
    intent-verify) check_intent_verify ;;
    ac-trace) check_ac_trace ;;
    story-size) check_story_size ;;
    shortcuts) check_shortcuts ;;
    tests) check_tests ;;
    coverage) check_coverage ;;
    workflow-security) check_workflow_security ;;
    tdd) check_tdd ;;
    roadmap) check_roadmap ;;
    flaky) check_flaky ;;
    *) echo "unknown check: $c (sizes markers md-blocks rule-copies ui-docs ui-registry ui-topics ui-llms ui-proof ui-contracts ui-tokens ui-coverage workflow-security timeouts features-wiring commits commit-subjects pr-size frontend-design disable-comments design-tokens story intent-verify ac-trace tdd roadmap shortcuts graph-fresh flaky tests coverage secrets secrets-staged)"; exit 2 ;;
  esac
done
[ $# -eq 0 ] && check_shortcuts
[ "$failed" -eq 0 ] && echo "check_local: all passed"
exit "$failed"
