#!/usr/bin/env bash
# Story #324 (A6): tag a release only when its notes, its gate and its tag all agree.
#   scripts/release.sh vX.Y.Z [--dry-run]
# Reference (MIT, read only): ECC verify-release-gates.js, which reads check runs for the exact sha and
# refuses a tag that already exists. Written here in bash with gh and git, stdlib of this repo only.
set -euo pipefail

refuse() { echo "refused: $1" >&2; exit 1; }

dry=0
tag=""
for arg in "$@"; do
  case "$arg" in
    --dry-run) dry=1 ;;
    v*) tag="$arg" ;;
    *) refuse "unknown argument '$arg' (use: scripts/release.sh vX.Y.Z [--dry-run])" ;;
  esac
done
[[ "$tag" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || refuse "give a version like vX.Y.Z (got '${tag:-nothing}')"

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$(git rev-parse --show-toplevel)"

notes="docs/RELEASE_NOTES_$tag.md"
[ -f "$notes" ] || refuse "$notes does not exist"
version=$(head -1 "$notes" | grep -oE 'v[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)
[ "$version" = "$tag" ] || refuse "the version line in $notes says '${version:-nothing}', not $tag"

git rev-parse -q --verify "refs/tags/$tag" >/dev/null && refuse "tag $tag already exists locally"
# story SQ-CI-005E: the approved repository. What git would really fetch from and push to (after pushurl and any
# insteadOf rewrite) must each be that one repository on github.com. Nothing in the environment names another.
unset GH_HOST GH_REPO
repo=$(git show HEAD:.shipquick/release-repo 2>/dev/null | head -1) || repo=""
[[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || refuse "commit .shipquick/release-repo with the one line owner/repo that releases may come from"
want="^(https://([A-Za-z0-9._-]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)${repo//./\\.}(\.git)?/?$"
for way in fetch push; do
  flag=""
  [ "$way" = push ] && flag=--push
  urls=$(git remote get-url $flag --all origin) || refuse "no origin remote"
  [ "$(printf '%s\n' "$urls" | wc -l | tr -d ' ')" = 1 ] && printf '%s\n' "$urls" | grep -qiE "$want" \
    || refuse "the $way address of origin is not only the approved repository ($repo)"
done

remote_tag=$(git ls-remote --tags origin "refs/tags/$tag") || refuse "cannot reach origin to check tag $tag"
[ -z "$remote_tag" ] || refuse "tag $tag already exists on origin"

dirty=$(git status --porcelain) || refuse "cannot read the checkout"
[ -z "$dirty" ] || refuse "the checkout is not clean"
sha=$(git rev-parse HEAD)
main_sha=$(git ls-remote origin refs/heads/main | cut -f1) || refuse "cannot reach origin to read main"
[ "$sha" = "$main_sha" ] || refuse "HEAD is not main on origin (${main_sha:-no main}); check out the current main"
for f in "$notes" "docs/demos/$tag.md"; do
  git cat-file -e "HEAD:$f" 2>/dev/null || refuse "$f is not committed"
done
git show "HEAD:$notes" | grep '^## Rollback' >/dev/null || refuse "$notes has no '## Rollback' section"
# story #670: the notes name the one commit that was tested, and what was proven about it. A typed line is not proof:
# the commit is checked against git, the run against GitHub, the train against origin.
section=$(git show "HEAD:$notes" | awk '/^## Candidate[[:space:]]*$/{f=1;next} /^## /{f=0} f')
[ -n "$section" ] || refuse "$notes has no '## Candidate' section"
heads=$(git show "HEAD:$notes" | grep -c '^## Candidate[[:space:]]*$' || true)
[ "$heads" = 1 ] || refuse "$notes has more than one '## Candidate' section"
field() { printf '%s\n' "$section" | sed -n "s/^$1:[[:space:]]*//p" | head -1 | sed 's/[[:space:]]*$//'; }
for key in Commit "Gate run" Suite UAT Environment Train "Known defects"; do
  [ "$(grep -cE "^[[:space:]]*(([-*+>]|[0-9]+[.)])[[:space:]]*)*$key:" <<<"$section" || true)" -le 1 ] || refuse "the '$key:' line is written more than once under ## Candidate"
  value=$(field "$key")
  { [ -n "$value" ] && [[ "$value" != *"<"* ]]; } || refuse "the '$key:' line under ## Candidate in $notes is empty or a placeholder"
done
cand=$(field Commit)
[[ "$cand" =~ ^[0-9a-f]{40}$ ]] || refuse "'Commit:' in $notes is not a full commit id"
git merge-base --is-ancestor "$cand" HEAD 2>/dev/null || refuse "the candidate $cand is not part of HEAD"
changed=$(git diff --name-only --no-renames --ignore-submodules=none "$cand" HEAD) || refuse "cannot compare the candidate with HEAD"
stale=$(printf '%s\n' "$changed" | grep -vxF -e "" -e "$notes" -e "docs/demos/$tag.md" | head -1 || true)
[ -z "$stale" ] || refuse "the proof is stale: $stale changed after the candidate $cand"
run_id=$(field "Gate run")
[[ "$run_id" =~ ^[0-9]+$ ]] || refuse "'Gate run:' in $notes is not a run id"
run_json=$(gh api "repos/$repo/actions/runs/$run_id") || refuse "cannot read the gate run $run_id"
branch=$(jq -r --arg c "$cand" 'select(.head_sha == $c and .event == "push" and (.head_branch == "main" or .head_branch == "dev")) | .head_branch' <<<"$run_json")
[ -n "$branch" ] || refuse "the gate run $run_id is not a push run on main or dev for the candidate"
# one file owns what a trusted green run is (a child's caller included); it must pick the very run the notes name
why=$(python3 "$HERE/check_gate_contract.py" --repo "$repo" --sha "$cand" --event push --branch "$branch") \
  || refuse "the gate run $run_id does not prove the candidate: $why"
[ "$why" = "trusted gate: run $run_id" ] || refuse "the gate run $run_id is not the trusted run of the candidate ($why)"
# here-strings, never a pipe: with pipefail an early exit of grep -q kills the writer and the test reads false
empty='^[[:space:]]*(([-*+>]|[0-9]+[.)])[[:space:]]*)*\[([[:space:]]*|[^]xX])\]($|[^(:])'
ticked='^[[:space:]]*([-*+]|[0-9]+[.)])[[:space:]]+\[[xX]\]'
! grep -qE "$empty" <<<"$section" || refuse "an UAT line under ## Candidate is not ticked"
grep -qE "$ticked" <<<"$section" || refuse "## Candidate has no ticked UAT line"
trains=$(git ls-remote origin 'refs/heads/train/*') || refuse "cannot reach origin to read the train branches"
while read -r train_sha train_ref; do
  [ -z "$train_sha" ] || git merge-base --is-ancestor "$train_sha" HEAD 2>/dev/null || refuse "unfinished train: $train_ref is not in HEAD"
done <<<"$trains"
if git cat-file -e HEAD:.shipquick/freeze 2>/dev/null; then
  why=$(git show HEAD:.shipquick/freeze | python3 "$HERE/check_freeze.py") || refuse "$why"
fi
# story SQ-CI-005B: only the push run of the trusted workflow on main proves this commit, never a check name alone.
why=$(python3 "$HERE/check_gate_contract.py" --repo "$repo" --sha "$sha" --event push --branch main) || refuse "$why"

echo "not checked by machine: Suite, UAT, Environment, Train text, Known defects"

if [ "$dry" -eq 1 ]; then
  echo "dry run: would tag $tag at $sha (gate success on main, notes say $tag, tag is new) and push the tag to origin"
  exit 0
fi

git tag -a "$tag" -m "ShipQuick $tag" "$sha"
git push -q origin "refs/tags/$tag"
echo "tagged and pushed $tag at $sha"
