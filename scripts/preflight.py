#!/usr/bin/env python3
"""Story #659: what is required on a branch now, what could be required next, and in what order. It only reads.

  preflight.py --repo o/r --branch dev [--check NAME ...]

The proposed checks are the jobs `.shipquick/required-checks.json` names for the branch, or the `--check` names.
A check is proposed only when GitHub Actions has run it under that exact name on a pull request into the branch.
Anything that cannot be read is "not verified", and then nothing is proposed. Exit 0 verified, 1 not verified.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_gate_contract as gate   # noqa: E402  (the one reader of the policy and of paged lists)

RECENT = 10   # pull requests looked at for the names that ran


def required_now(repo, branch):
    """The check names required today, by branch protection and by rulesets."""
    # the branch itself, not /protection: read access is enough, and a 404 there cannot be told from "no right to look"
    p = subprocess.run(["gh", "api", f"repos/{repo}/branches/{quote(branch, safe='')}"], capture_output=True, text=True)
    if p.returncode != 0:
        raise gate.Refuse(f"the protection of {branch} cannot be read")
    status = json.loads(p.stdout)["protection"]["required_status_checks"]
    names = set(status["contexts"]) | {c["context"] for c in status.get("checks") or []}
    for rule in gate.api_list(f"repos/{repo}/rules/branches/{quote(branch, safe='')}?per_page=100", None):
        if rule.get("type") == "required_status_checks":
            names |= {c["context"] for c in rule["parameters"]["required_status_checks"]}
    return names


def seen_checks(repo, branch):
    """Names GitHub Actions has run on recent pull requests into the branch."""
    p = subprocess.run(["gh", "api", f"repos/{repo}/pulls?base={quote(branch, safe='')}&state=all&sort=updated&direction=desc&per_page={RECENT}",
                        "--jq", ".[]"], capture_output=True, text=True)
    if p.returncode != 0:
        raise gate.Refuse(f"the pull requests into {branch} cannot be read")
    seen = set()
    for line in p.stdout.splitlines():
        sha = json.loads(line)["head"]["sha"]
        runs = gate.api_list(f"repos/{repo}/commits/{sha}/check-runs?per_page=100", "check_runs")
        seen |= {r["name"] for r in runs if (r.get("app") or {}).get("slug") == "github-actions"}
    return seen


def proposed(repo, branch, names):
    """(names to require, reason when the branch needs none)."""
    if names:
        return set(names), None
    text = gate.read_file(repo, gate.POLICY, branch)
    if text is None:
        raise gate.Refuse(f"{branch} has no {gate.POLICY}: name the checks with --check")
    jobs, second, _ = gate.required_for(text, branch)
    entry = json.loads(text)["branches"][branch]
    return set(jobs) | set(second[1] if second else []), entry.get("not_applicable")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--branch", required=True)
    ap.add_argument("--check", action="append", default=[])
    a = ap.parse_args(argv)
    try:
        now = required_now(a.repo, a.branch)   # first: a missing branch must not read as a missing policy file
        want, reason = proposed(a.repo, a.branch, a.check)
        seen = seen_checks(a.repo, a.branch) if want else set()
    except (gate.Refuse, OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        print(f"{a.branch}: not verified. {e}")
        return 1

    def listed(names):
        return ", ".join(sorted(names)) or "none"

    ready = want & seen - now
    print(f"{a.repo} {a.branch}")
    print(f"required now: {listed(now)}")
    if reason:
        print(f"nothing to add: {reason}")
        return 0
    print(f"required after: {listed(now | ready)}")
    for n, name in enumerate(sorted(ready), 1):
        print(f"{n}. require `{name}` (it has run on a pull request into {a.branch})")
    for name in sorted(want - seen - now):
        print(f"do not require `{name}` yet: no pull request into {a.branch} shows it. Open one where it runs first.")
    for name in sorted(now - seen) if want else []:
        print(f"warning: `{name}` is required now but no recent pull request into {a.branch} shows it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
