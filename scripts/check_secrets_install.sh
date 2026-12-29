#!/usr/bin/env bash
# Install the pre-push secret scan next to pre-commit's hook (story SQ-CI-008B). Safe to run again.
# pre-commit runs hooks/pre-push.legacy with git's own arguments and ref list; its own hook env has the first ref only.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
hooks=$(git rev-parse --git-path hooks)
grep -qs pre-commit "$hooks/pre-push" || { echo "secrets: run 'pre-commit install' first, then this again"; exit 1; }
mark='# shipquick-push-scan'
legacy="$hooks/pre-push.legacy"
if [ -e "$legacy" ] && ! grep -qF "$mark" "$legacy"; then
  [ ! -e "$hooks/pre-push.own" ] || { echo "secrets: $legacy and $hooks/pre-push.own are both yours; merge them into one, then run this again"; exit 1; }
  mv "$legacy" "$hooks/pre-push.own"
  echo "secrets: your pre-push hook is kept as $hooks/pre-push.own and still runs"
fi
# A copy in the hooks folder: every worktree has it, and the branch being pushed cannot change it.
cp "$here/check_secrets_push.sh" "$hooks/shipquick-push-scan.sh"
cat >"$legacy" <<HOOK
#!/usr/bin/env bash
$mark
dir="\$(cd "\$(dirname "\$0")" && pwd)"
refs=\$(cat)
printf '%s\n' "\$refs" | bash "\$dir/shipquick-push-scan.sh" "\$@" || exit 1
[ ! -x "\$dir/pre-push.own" ] || printf '%s\n' "\$refs" | "\$dir/pre-push.own" "\$@"
HOOK
chmod +x "$legacy"
echo "secrets: the push scan is installed in $hooks"
