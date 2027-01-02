"""The pull request body must link its issue with `Closes #<n>` (story #70, docs/PR_RULES.md section 5). `Fixes #<n>` and `Resolves #<n>` count too: the rule is the LINK regex of close_linked_issues.py.

Usage: python3 scripts/check_closes.py --title "<PR title>" --author "<PR author login>" < body.md
Exit 0 and "Closes link OK", or exit 1 and the reason.
Exempt: titles that start with `release:` or `chore:` (also `release(scope):`, `chore(deps):`), which are release, sync and back-merge pull requests, and Dependabot.
The roadmap counts a story as done only when its issue is closed, so a story PR without a link leaves the page wrong.
"""
import argparse
import re
import sys

from close_linked_issues import LINK, REF
from features import FeaturesError, is_on   # one rule for "this body links an issue", shared with the script that closes the issues

DEPENDABOT = ("dependabot[bot]", "app/dependabot")   # the login in the Actions event, and the one `gh pr view --json author` prints
EXEMPT_TITLE = re.compile(r"^(release|chore)(\([^)]*\))?!?: ")


def check(title: str, author: str, body: str, closing: bool = True) -> str | None:
    if EXEMPT_TITLE.match(title) or author in DEPENDABOT:
        return None
    if not closing:   # story #723: a project that closes by hand still names the story
        if LINK.search(body) or REF.search(body):
            return None
        return "the body has no `Refs #<n>` or `Closes #<n>` line (close-on-merge is off: write `Refs #70`). Release, sync and chore pull requests are exempt by title prefix."
    if not LINK.search(body):
        return "the body has no `Closes #<n>` line (write the issue number, for example `Closes #70`). Release, sync and chore pull requests are exempt by title prefix."
    return None


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--title", required=True)
    parser.add_argument("--author", default="")
    parser.add_argument("--close-on-merge", choices=("on", "off"), help="the `close-on-merge` feature; without it the project's .shipquick/features.json is read (story #424)")
    args = parser.parse_args()
    if args.close_on_merge is None:
        try:
            args.close_on_merge = "on" if is_on("close-on-merge") else "off"
        except FeaturesError as e:
            print(f"the features file is broken ({e}); fix it, the Closes check will not guess")
            return 1
    why = check(args.title, args.author, sys.stdin.read(), closing=args.close_on_merge == "on")
    print(why or "Closes link OK")
    return 1 if why else 0


if __name__ == "__main__":
    sys.exit(main())
