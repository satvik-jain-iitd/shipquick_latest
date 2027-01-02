"""Close the story issues a merged PR links with "Closes #N".

GitHub only auto-closes when a PR merges into the default branch.
Feature PRs here merge into dev, so their issues stay open. This script
closes them by hand, after one yes from the owner.

Usage:
    python3 scripts/close_linked_issues.py <pr-number>         # dry run: list only
    python3 scripts/close_linked_issues.py <pr-number> --yes   # close them

Rules:
- Only a PR whose state is MERGED counts. Open or closed-unmerged: exit 1.
- Merged into the default branch: nothing to do, GitHub did it.
- Only issues linked by Closes/Fixes/Resolves #N. Never epics (label `epic`), features (label `feature`, title `Feature:` or `[Feature]`) or pull requests.
- Already closed issues are skipped, so the same command is safe to run again.
- A link that cannot be read or closed is named as `closure pending`, the others still close, and the exit code is 1.
"""
import json
import os
import re
import subprocess
import sys

from features import FeaturesError, is_on, remote_flag
from kit_branch import parse as kit_branch

LINK = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s+#(\d+)", re.I)


REF = re.compile(r"\b(?:refs?|references?)\s+#(\d+)", re.I)   # story #723: names the story, never closes it


def closing_on() -> bool:
    """`close-on-merge` for the pull request being judged. In Actions: read from GitHub on the base branch, or the
    kit branch the base's caller names, as the features job does. On a Mac: the local file."""
    repo, base = os.environ.get("GH_REPO"), os.environ.get("GITHUB_BASE_REF")
    if not (repo and base):
        return is_on("close-on-merge")
    out = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw",
                          f"repos/{repo}/contents/.github/workflows/shipquick-call.yml?ref={base}"], capture_output=True, text=True)
    if out.returncode != 0 and "HTTP 404" not in out.stderr:
        raise FeaturesError(f"cannot read shipquick-call.yml on {base}: {out.stderr.strip()}")
    kit, why = kit_branch(out.stdout if out.returncode == 0 else "")
    if why:
        raise FeaturesError(why)
    if kit:   # a missing branch answers 404 for the flag file too, which would read as "on"
        found = subprocess.run(["gh", "api", f"repos/{repo}/branches/{kit}"], capture_output=True, text=True)
        if found.returncode != 0:
            raise FeaturesError(f"cannot read the kit branch {kit}: {found.stderr.strip()}")
    return remote_flag(repo, kit or base, "close-on-merge")


def story_numbers(body: str) -> list[str]:
    """The issues a pull request body names for the story checks: Closes, and Refs when close-on-merge is off."""
    found = LINK.findall(body)
    if REF.search(body) and not closing_on():   # no Refs in the body: no flag is read
        found += REF.findall(body)
    return list(dict.fromkeys(found))


def say_if_nothing_checked(checked: bool) -> None:
    """Story #723: with close-on-merge off, a check that read no story says so. A message only: it never fails."""
    if checked:
        return
    try:
        off = not closing_on()
    except FeaturesError:
        return
    if off:
        print("no named issue is a user story: nothing was checked")


def gh(*args):
    out = subprocess.run(["gh", *args], check=True, capture_output=True, text=True).stdout
    return json.loads(out) if "--json" in args else out


def main() -> int:
    if len(sys.argv) < 2 or not sys.argv[1].isdigit():
        print(__doc__)
        return 2
    pr_number, do_close = int(sys.argv[1]), "--yes" in sys.argv
    # `gh repo view` ignores GH_REPO and reads the folder's git remotes (issue #88); `gh api` honours it.
    default = json.loads(gh("api", "repos/{owner}/{repo}"))["default_branch"]
    pr = gh("pr", "view", str(pr_number), "--json", "state,baseRefName,body")
    base = pr["baseRefName"]
    try:   # story #424: the `close-on-merge` feature, read as committed on the PR's base branch (the same file CI reads), never the local tree
        if not remote_flag("{owner}/{repo}", base, "close-on-merge"):
            print("close-on-merge is off: closing nothing.")
            return 0
    except FeaturesError as e:
        print(f"close_linked_issues.py: the features file cannot be read ({e}); closing nothing.", file=sys.stderr)
        return 2

    if pr["state"] != "MERGED":
        print(f"PR #{pr_number} is {pr['state']}, not MERGED. Closing nothing.")
        return 1
    if base == default:
        print(f"PR #{pr_number} merged into default branch {default}. GitHub closes the issues itself.")
        return 0

    to_close, skipped, pending = [], [], []
    for n in dict.fromkeys(LINK.findall(pr["body"] or "")):
        try:
            info = gh("issue", "view", n, "--json", "state,labels,title,url")
        except subprocess.CalledProcessError:
            pending.append(n)
            continue
        labels = {l["name"].lower() for l in info["labels"]}
        title = info.get("title", "").lower()
        if "epic" in labels:
            skipped.append((n, "epic, never closed by a PR"))
        elif "feature" in labels or title.startswith(("feature:", "[feature]")):
            skipped.append((n, "feature, never closed by a PR"))
        elif re.search(r"/pull/\d+$", info.get("url", "")):
            skipped.append((n, "a pull request, not an issue"))
        elif info["state"] != "OPEN":
            skipped.append((n, f"already {info['state'].lower()}"))
        else:
            to_close.append(n)

    print(f"PR #{pr_number} merged into {base} (default is {default}).")
    for n, why in skipped:
        print(f"  skip  #{n}: {why}")
    for n in to_close:
        print(f"  close #{n}")
    if to_close and not do_close:
        print(f"Dry run. Re-run with --yes to close {len(to_close)} issue(s).")
    elif to_close:
        comment = f"Done in PR #{pr_number} (merged to {base})."
        for n in to_close:
            try:
                gh("issue", "close", n, "--comment", comment)
                print(f"  closed #{n}")
            except subprocess.CalledProcessError:
                pending.append(n)
    else:
        print("Nothing to close.")
    if pending:
        print(f"closure pending: {', '.join('#' + n for n in pending)}. The PR stays merged. "
              f"Fix the cause and run this command again.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
