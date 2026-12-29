#!/usr/bin/env bash
# Scan exactly the commits a push adds, and fail closed (story SQ-CI-008A).
# Usage: check_secrets_push.sh <remote name> [<push url>] (or "-" in CI), with git's pre-push ref list on stdin.
set -uo pipefail
export GIT_NO_REPLACE_OBJECTS=1   # git push sends the real objects, so scan the real objects
dest=${2:-${1:?usage: check_secrets_push.sh <remote> [<url>]}}
zero=0000000000000000000000000000000000000000
stop() { echo "secrets: $1; the push is stopped"; exit 1; }
command -v gitleaks >/dev/null || stop "gitleaks is not installed (brew install gitleaks)"
tmp=$(mktemp -d) || stop "cannot make a temporary folder"
trap 'rm -rf "$tmp"' EXIT

# What the destination already holds. git's own error text can carry the URL, so it is not shown.
# If the list cannot be read, nothing is excluded: more is scanned, never less.
if [ "$dest" = - ]; then
  known=""   # CI: the server already holds the PR's commits, so only the base sha in the ref line is excluded
elif git ls-remote --heads --tags "$dest" >"$tmp/heads" 2>/dev/null; then
  cut -f1 "$tmp/heads" >"$tmp/oids" || stop "cannot read the server's ref list"
  git cat-file --batch-check='%(objectname) %(objecttype)' <"$tmp/oids" >"$tmp/types" || stop "cannot check the server's refs"
  known=$(awk '$2 == "commit" || $2 == "tag" {printf " %s", $1}' "$tmp/types") || stop "cannot check the server's refs"
else
  echo "secrets: cannot list the server; every commit of each pushed ref is scanned"
  known=""
fi

fail=0
while read -r _ lsha rref rsha || [ -n "${lsha:-}" ]; do
  [ "$lsha" = "$zero" ] && continue   # a deletion adds no commits
  [ "$(git cat-file -t "$lsha^{}" 2>/dev/null)" = commit ] || stop "$rref does not point at a commit that can be scanned"
  not=$known
  [ "$rsha" != "$zero" ] && git cat-file -e "$rsha^{commit}" 2>/dev/null && not="$not $rsha"
  range="$lsha${not:+ --not$not}"

  git rev-list --min-parents=3 $range >"$tmp/octopus" || stop "cannot list the new commits of $rref"
  merges=--diff-merges=remerge
  [ -s "$tmp/octopus" ] && merges=--diff-merges=separate   # remerge shows nothing for a merge of 3 or more
  # --text and the two --no flags: a .gitattributes or diff setting must not hide a file from the scan.
  opts="--text --no-textconv --no-ext-diff $merges $range"

  # The commits that carry file content. The scanner must report the same number, or it did not read them all.
  git log --format='commit %H' --numstat --diff-filter=d $opts >"$tmp/numstat" || stop "git cannot read the new commits of $rref"
  want=$(awk '$1 == "commit" && NF == 2 {c = $2; next} $1 + $2 > 0 {seen[c] = 1} END {n = 0; for (k in seen) n++; print n}' "$tmp/numstat") || stop "cannot count the new commits of $rref"
  echo "secrets: $rref: $want commit(s) with new content"
  [ "$want" = 0 ] && continue

  rc=0
  gitleaks git --no-banner --no-color --redact --report-format json --report-path "$tmp/report.json" --log-opts="$opts" . >"$tmp/log" 2>&1 || rc=$?
  got=$(sed -n 's/.* \([0-9][0-9]*\) commits scanned.*/\1/p' "$tmp/log")
  # Only the place and the rule are printed, never the line: it may hold another secret.
  python3 -c 'import json,sys
for f in json.load(open(sys.argv[1])): print("secrets: found %s in %s:%s (commit %s)" % (f["RuleID"], f["File"], f["StartLine"], f["Commit"][:10]))' "$tmp/report.json" 2>/dev/null
  if [ "$rc" != 0 ] || [ "$got" != "$want" ] || grep -q ' ERR ' "$tmp/log"; then
    echo "secrets: $rref: the scan found a secret or did not finish (exit $rc, ${got:-no} of $want commits read)"
    fail=1
  fi
  rm -f "$tmp/report.json"
done
exit $fail
