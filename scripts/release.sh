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
remote_tag=$(git ls-remote --tags origin "refs/tags/$tag") || refuse "cannot reach origin to check tag $tag"
[ -z "$remote_tag" ] || refuse "tag $tag already exists on origin"

repo=${RELEASE_REPO:-}
if [ -z "$repo" ]; then
  url=$(git remote get-url origin) || refuse "no origin remote"
  repo=$(printf '%s\n' "$url" | sed -E 's#^(https?://([^@/]+@)?github\.com/|git@github\.com:)##; s#\.git$##')
fi
[[ "$repo" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || refuse "cannot read owner/repo from origin ('$repo')"

# story SQ-CI-005E: the approved repository, a clean checkout of what main on origin holds, and committed release files.
approved=$(git show HEAD:.shipquick/release-repo 2>/dev/null | head -1) || approved=""
[ -n "$approved" ] || refuse "commit .shipquick/release-repo with the one line owner/repo that releases may come from"
[ "$repo" = "$approved" ] || refuse "$repo is not the approved repository ($approved)"
origin_url=$(git remote get-url origin) || refuse "no origin remote"
case "$origin_url" in
  *github.com*) printf '%s\n' "$origin_url" | grep -qiE "github\.com[:/]$approved(\.git)?/?$" || refuse "origin is not the approved repository ($approved)" ;;
esac
dirty=$(git status --porcelain) || refuse "cannot read the checkout"
[ -z "$dirty" ] || refuse "the checkout is not clean"
sha=$(git rev-parse HEAD)
main_sha=$(git ls-remote origin refs/heads/main | cut -f1) || refuse "cannot reach origin to read main"
[ "$sha" = "$main_sha" ] || refuse "HEAD is not main on origin (${main_sha:-no main}); check out the current main"
for f in "$notes" "docs/demos/$tag.md"; do
  git cat-file -e "HEAD:$f" 2>/dev/null || refuse "$f is not committed"
done
git show "HEAD:$notes" | grep -q '^## Rollback' || refuse "$notes has no '## Rollback' section"
# story SQ-CI-005B: only the push run of the trusted workflow on main proves this commit, never a check name alone.
why=$(python3 "$HERE/check_gate_contract.py" --repo "$repo" --sha "$sha" --event push --branch main) || refuse "$why"

if [ "$dry" -eq 1 ]; then
  echo "dry run: would tag $tag at $sha (gate success on main, notes say $tag, tag is new) and push the tag to origin"
  exit 0
fi

git tag -a "$tag" -m "ShipQuick $tag" "$sha"
git push -q origin "refs/tags/$tag"
echo "tagged and pushed $tag at $sha"
