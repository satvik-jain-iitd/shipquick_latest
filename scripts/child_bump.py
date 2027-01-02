"""Story #580, #672: a dry-run planner. Which active target pins a kit commit other than a release commit?

Usage: python3 scripts/child_bump.py --release-sha <40 hex> [--children docs/children.md]
A target is a child's default branch, plus its kit branch when the caller names one. First line: the counts. Then one line
per target (`bump`, `current`, `missing` or `unread`). The default-branch line ends with the gate: `required`,
`not required` or `unknown`. The run is advisory: unread or missing targets warn and exit 0.
Exit 1: the registry is missing or empty. Exit 2: the release sha is not 40 hex letters.

Known limit: `bump` means "the pin is not the release commit". It does not check whether the pin is older or newer.
Dry run only: it writes nothing and reads GitHub with the login the scan already uses. A child marked `private` is
read only with the token in SHIPQUICK_CHILD_TOKEN; without it the child is `unread` and no call is made. The registry and the caller are read
with `read_children`, `read_caller` and `read_pin` of scripts/adoption_scan.py.
"""
import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import adoption_scan  # noqa: E402
import kit_branch  # noqa: E402

WORDS = ("bump", "current", "missing", "unread")


class Unread(Exception):
    """GitHub did not answer. Never the same thing as "the file is not there"."""


def gh_read(path, token=None):
    """GET one API path. None = 404, {} = the branch has no protection, Unread = anything else."""
    env = dict(os.environ)
    if token:
        env["GH_TOKEN"] = token
    p = subprocess.run(["gh", "api", path], capture_output=True, text=True, env=env)
    if p.returncode == 0:
        try:
            return json.loads(p.stdout)
        except json.JSONDecodeError:
            raise Unread(f"{path}: the answer is not JSON")
    if "Branch not protected" in p.stderr:
        return {}
    if "HTTP 404" in p.stderr:
        return None
    raise Unread(f"{path}: {(p.stderr.strip().splitlines() or ['gh failed'])[-1]}")


def plan(rows, release_sha):
    """rows: (target, pin, why). Returns (target, "bump" | "current" | "unread", detail) per target. No network."""
    out = []
    for target, pin, why in rows:
        if not pin:
            out.append((target, "unread", why))
        elif pin == release_sha:
            out.append((target, "current", pin))
        else:
            out.append((target, "bump", f"{pin} -> {release_sha}"))
    return out


def gate_word(child, branch, fetch):
    try:
        rules = fetch(f"repos/{child}/rules/branches/{branch}")
        if rules is None:
            return "unknown"
        if kit_branch.gate_gap(child, branch, None, rules) is None:
            return "required"
        protection = fetch(f"repos/{child}/branches/{branch}/protection")
    except Unread:
        return "unknown"
    if protection is None:   # a 404 without admin rights: the classic rules are not visible
        return "unknown"
    return "required" if kit_branch.gate_gap(child, branch, protection, rules) is None else "not required"


def targets(child, release_sha, fetch):
    """[(target, word, detail)] for one child."""
    seen = {}

    def once(path):
        if path not in seen:
            seen[path] = fetch(path)
        return seen[path]

    try:
        info = once(f"repos/{child}")
        if not info:
            return [(f"{child}@default", "unread", f"cannot read {child}")]
        branch = info["default_branch"]
        pin, why = adoption_scan.read_pin(child, once)
        body = adoption_scan.read_caller(child, once)[1]
    except Unread as e:
        return [(f"{child}@{(seen.get(f'repos/{child}') or {}).get('default_branch', 'default')}", "unread", str(e))]
    main_target = f"{child}@{branch}"
    word, detail = plan([(main_target, pin, why)], release_sha)[0][1:] if pin else ("missing", why)
    out = [(main_target, word, f"{detail} [gate: {gate_word(child, branch, fetch)}]")]
    kit, bad = kit_branch.parse(body or "")
    if bad:
        out.append((f"{child}@kit", "unread", bad))
    elif kit and kit != branch:
        target = f"{child}@{kit}"
        try:
            if not once(f"repos/{child}/branches/{kit}"):
                return out + [(target, "unread", f"cannot read branch {kit}")]
            sub = once(f"repos/{child}/contents/knowledge/shipquick_latest?ref={kit}")
        except Unread as e:
            return out + [(target, "unread", str(e))]
        if sub and sub.get("type") == "submodule":
            out += plan([(target, sub.get("sha"), "the submodule has no commit")], release_sha)
        else:
            out.append((target, "missing", "no knowledge/shipquick_latest submodule"))
    return out


def run(children_path, release_sha, fetch, token=None) -> int:
    try:
        children = adoption_scan.read_children(children_path)
    except OSError as e:
        print(f"cannot read the registry {children_path}: {e}", file=sys.stderr)
        return 1
    if not children:
        print(f"no child in {children_path}: nothing to plan", file=sys.stderr)
        return 1
    result = []
    for child, private in children:
        if private and not token:   # never fall back to the login of whoever runs this
            result.append((f"{child}@default", "unread", f"private, no token ({adoption_scan.CHILD_TOKEN_ENV} not set)"))
            continue
        result += targets(child, release_sha, (lambda p: fetch(p, token=token)) if private else fetch)
    n = {w: sum(1 for r in result if r[1] == w) for w in WORDS}
    counts = ", ".join(f"{n[w]} {w}" for w in WORDS)
    print(f"{'NOTHING READ. ' if n['unread'] == len(result) else ''}summary: {counts}")
    for target, word, detail in result:
        print(f"{word}: {target}: {detail}")
    if n["unread"] or n["missing"]:
        print(f"::warning title=Child bump plan::{n['unread']} unread, {n['missing']} missing: this plan is not complete", file=sys.stderr)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(prog="child_bump")
    ap.add_argument("--release-sha", required=True)
    ap.add_argument("--children", default=str(adoption_scan.ROOT / "docs" / "children.md"))
    args = ap.parse_args()
    if not re.fullmatch(r"[0-9a-f]{40}", args.release_sha):
        print("--release-sha must be 40 hex letters", file=sys.stderr)
        return 2
    return run(args.children, args.release_sha, gh_read, os.environ.get(adoption_scan.CHILD_TOKEN_ENV))


if __name__ == "__main__":
    sys.exit(main())
