#!/usr/bin/env bash
# Scan what a push or a pull request adds, with a reviewed policy, and fail closed (stories SQ-CI-008A, D).
# scan-version: 2
# Usage:  check_secrets_push.sh <remote name> [<push url>]   git's pre-push ref list on stdin (local hook)
#         check_secrets_push.sh - <policy commit>             the same ref list on stdin (CI, pull request)
#         check_secrets_push.sh --history <policy commit>     every commit of every ref (CI, push)
# The policy (.gitleaks.toml, .gitleaksignore) is read from a reviewed commit only: the destination's default branch for
# a local push, the base for a pull request. So an exception is merged first, and only then does it count.
set -uo pipefail
export GIT_NO_REPLACE_OBJECTS=1   # git push sends the real objects, so scan the real objects
unset GITLEAKS_CONFIG GITLEAKS_CONFIG_TOML
usage="usage: check_secrets_push.sh <remote> [<url>] | - <policy commit> | --history <policy commit>"
mode=push
[ "${1:-}" = - ] && mode=pr
[ "${1:-}" = --history ] && mode=history
zero=0000000000000000000000000000000000000000
stop() { echo "secrets: $1; the push is stopped"; exit 1; }
command -v gitleaks >/dev/null || stop "gitleaks is not installed (brew install gitleaks)"
gitdir=$(git rev-parse --git-common-dir) && gitdir=$(cd "$gitdir" && pwd) || stop "this is not a git repository"
tmp=$(mktemp -d) || stop "cannot make a temporary folder"
trap 'rm -rf "$tmp"' EXIT

known=""
if [ "$mode" = push ]; then
  dest=${2:-${1:?$usage}}
  # What the destination already holds. git's own error text can carry the URL, so it is not shown.
  # If the list cannot be read, nothing is excluded and no exception applies: more is scanned, never less.
  policy=""
  if git ls-remote "$dest" >"$tmp/heads" 2>/dev/null; then
    policy=$(awk '$2 == "HEAD" {print $1}' "$tmp/heads")
    awk '$2 ~ /^refs\/(heads|tags)\// {print $1}' "$tmp/heads" >"$tmp/oids" || stop "cannot read the server's ref list"
    git cat-file --batch-check='%(objectname) %(objecttype)' <"$tmp/oids" >"$tmp/types" || stop "cannot check the server's refs"
    known=$(awk '$2 == "commit" || $2 == "tag" {printf " %s", $1}' "$tmp/types") || stop "cannot check the server's refs"
  else
    echo "secrets: cannot list the server; every commit of each pushed ref is scanned"
  fi
  [ -z "$policy" ] || git cat-file -e "$policy^{commit}" 2>/dev/null || { echo "secrets: the server's default branch is not fetched, so no exception applies (git fetch, then push again)"; policy=""; }
else
  policy=${2:?$usage}
  git cat-file -e "$policy^{commit}" 2>/dev/null || stop "the policy commit $policy is not here"
fi

: >"$tmp/.gitleaksignore"
printf '[extend]\nuseDefault = true\n' >"$tmp/policy.toml"
if [ -n "$policy" ]; then
  for f in .gitleaks.toml:policy.toml .gitleaksignore:.gitleaksignore; do
    if git cat-file -e "$policy:${f%:*}" 2>/dev/null; then
      git show "$policy:${f%:*}" >"$tmp/${f#*:}" || stop "cannot read ${f%:*} of the reviewed policy"
    fi
  done
fi
# A policy that extends a file or an address would pull in text nobody reviewed, the working tree's too.
if [ -n "$policy" ] && git cat-file -e "$policy:.gitleaks.toml" 2>/dev/null; then
  python3 -c 'import sys, tomllib
def low(d): return {k.lower(): v for k, v in d.items()}
extend = low(low(tomllib.load(open(sys.argv[1], "rb"))).get("extend", {}))
sys.exit(1 if "path" in extend or "url" in extend else 0)' "$tmp/policy.toml" 2>/dev/null \
  || stop "the reviewed scan policy (.gitleaks.toml) is not readable, extends a file or an address, or python3 is older than 3.11"
fi
# --ignore-gitleaks-allow: a comment in the pushed file must not switch the rule off. The source is the git folder, so the
# working tree's own ignore file is not read.
scan=(--no-banner --no-color --redact --config "$tmp/policy.toml" --gitleaks-ignore-path "$tmp" --ignore-gitleaks-allow
      --report-format json --report-path "$tmp/report.json")

show_findings() {   # only the place and the rule, never the line: it may hold another secret
  python3 -c 'import json,sys
for f in json.load(open(sys.argv[1])): print("secrets: found %s in %s:%s (commit %s)" % (f["RuleID"], f["File"] or "a commit or tag message", f["StartLine"], f["Commit"][:10] or "-"))' "$tmp/report.json" 2>/dev/null
  rm -f "$tmp/report.json"
}

scan_range() {   # scan_range <label> <revision arguments for git log>
  local label=$1 range=$2 merges opts want got rc
  git rev-list --min-parents=3 $range >"$tmp/octopus" || stop "cannot list the new commits of $label"
  merges=--diff-merges=remerge
  [ -s "$tmp/octopus" ] && merges=--diff-merges=separate   # remerge shows nothing for a merge of 3 or more
  # --text and the two --no flags: a .gitattributes or diff setting must not hide a file from the scan.
  # --no-color and --root: a developer's colour or log.showRoot setting must not empty the patch.
  opts="--no-color --root --text --no-textconv --no-ext-diff $merges $range"
  # The commits that carry file content, read from the same patch, in the same folder, as the scanner reads. It must report
  # the same number, or it did not read them all.
  git -C "$gitdir" log -p -U0 $opts >"$tmp/patch" || stop "git cannot read the new commits of $label"
  want=$(LC_ALL=C awk '/^commit [0-9a-f]+/ {c = $2; del = 0} /^diff --/ {del = 0} /^deleted file mode/ {del = 1} /^@@/ && !del {seen[c] = 1} END {n = 0; for (k in seen) n++; print n}' "$tmp/patch") || stop "cannot count the new commits of $label"
  rm -f "$tmp/patch"
  echo "secrets: $label: $want commit(s) with new content"
  if [ "$want" != 0 ]; then
    rc=0
    gitleaks git "${scan[@]}" --log-opts="$opts" "$gitdir" >"$tmp/log" 2>&1 || rc=$?
    got=$(sed -n 's/.* \([0-9][0-9]*\) commits scanned.*/\1/p' "$tmp/log")
    show_findings
    if [ "$rc" != 0 ] || [ "$got" != "$want" ] || grep -q ' ERR ' "$tmp/log"; then
      echo "secrets: $label: the scan found a secret or did not finish (exit $rc, ${got:-no} of $want commits read)"
      fail=1
    fi
  fi
  git log --format=%B $range >>"$tmp/messages" || stop "cannot read the commit messages of $label"
}

scan_messages() {
  local size got rc=0
  size=$(($(wc -c <"$tmp/messages")))
  [ "$size" != 0 ] || return 0
  gitleaks stdin "${scan[@]}" <"$tmp/messages" >"$tmp/log" 2>&1 || rc=$?
  got=$(sed -n 's/.* scanned ~\([0-9][0-9]*\) bytes.*/\1/p' "$tmp/log")
  show_findings
  if [ "$rc" != 0 ] || [ "$got" != "$size" ] || grep -q ' ERR ' "$tmp/log"; then
    echo "secrets: a commit or tag message holds a secret, or the scan did not finish (exit $rc, ${got:-no} of $size bytes read); reword it"
    fail=1
  fi
}

fail=0
: >"$tmp/messages"
if [ "$mode" = history ]; then
  scan_range "all refs" --all
  git for-each-ref --format='%(contents)' refs/tags >>"$tmp/messages" || stop "cannot read the tag messages"
else
  refs=0
  while read -r _ lsha rref rsha || [ -n "${lsha:-}" ]; do
    [ "$lsha" = "$zero" ] && continue   # a deletion adds no commits
    [ "$(git cat-file -t "$lsha^{}" 2>/dev/null)" = commit ] || stop "$rref does not point at a commit that can be scanned"
    refs=$((refs + 1))
    obj=$lsha
    while [ "$(git cat-file -t "$obj")" = tag ]; do   # annotated tags, also a tag of a tag
      git cat-file tag "$obj" >"$tmp/tag" || stop "cannot read the tag $rref"
      sed '1,/^$/d' "$tmp/tag" >>"$tmp/messages" || stop "cannot read the tag $rref"
      obj=$(awk '$1 == "object" {print $2; exit}' "$tmp/tag")
    done
    not=$known
    if [ "$mode" = pr ]; then
      not=" $policy"
    elif [ "$rsha" != "$zero" ] && git cat-file -e "$rsha^{commit}" 2>/dev/null; then
      not="$not $rsha"
    fi
    scan_range "$rref" "$lsha${not:+ --not$not}"
  done
  # a pull request job that was handed no commit proved nothing
  [ "$mode" != pr ] || [ "$refs" -gt 0 ] || stop "no commit was given to scan"
fi
scan_messages
exit $fail
