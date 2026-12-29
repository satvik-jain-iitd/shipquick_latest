#!/usr/bin/env python3
"""Story SQ-CI-005A: is this commit green, by the trusted workflow run? One answer for review_merge.sh and release.sh.

  check_gate_contract.py --repo o/r --sha <40 hex> --event pull_request --pr N [--caller-file F]
  check_gate_contract.py --repo o/r --sha <40 hex> --event push --branch main [--caller-file F]

A check name proves nothing: any workflow can name a job `gate`. Trusted is the run of one workflow file (ci.yml, or a child's
shipquick-call.yml), of this repo, for this commit and event. Its newest run and attempt must be success, every job done and
not red, and the gate job there once and success. Anything missing or unreadable refuses. A child is known from its caller
file, which the shell script reads from the base branch, never from the PR.
"""
import argparse
import json
import os
import re
import subprocess
import sys

FINE = {"success", "skipped", "neutral"}   # a change-map skip is fine; the gate job itself must be success


class Refuse(Exception):
    pass


def is_child(caller):
    """A child calls the kit's checks.yml from another repository. The kit's own template (`uses: ./...`) does not."""
    return bool(re.search(r"^\s*uses:\s*[^.\s#]\S*/\.github/workflows/checks\.yml@", caller, re.M))


def verify(runs, jobs_of, *, repo, sha, event, pr=None, branch=None, child=False):
    """The id of the run that proves the commit green; jobs_of(run_id, attempt) returns that attempt's jobs."""
    name = "shipquick-call.yml" if child else "ci.yml"
    gate = "shipquick-checks / gate" if child else "gate"

    def trusted(r):
        if (r.get("path") != f".github/workflows/{name}" or r.get("head_sha") != sha or r.get("event") != event
                or (r.get("head_repository") or {}).get("full_name") != repo):
            return False
        if event == "pull_request":
            return [p.get("number") for p in r.get("pull_requests") or []] == [pr]
        return r.get("head_branch") == branch

    found = [r for r in runs if trusted(r)]
    if not found:
        raise Refuse(f"no {name} run for this {event} of {sha[:10]} in {repo}")
    run = max(found, key=lambda r: (r["run_number"], r["run_attempt"]))
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        raise Refuse(f"run {run['id']} is {run.get('conclusion') or run.get('status')}, not success")
    jobs = jobs_of(run["id"], run["run_attempt"])
    if not jobs:
        raise Refuse(f"run {run['id']} has no jobs")
    for j in jobs:
        if j.get("status") != "completed" or j.get("conclusion") not in FINE:
            raise Refuse(f"job {j.get('name')} is {j.get('conclusion') or j.get('status')}")
    gates = [j for j in jobs if j.get("name") == gate]
    if len(gates) != 1 or gates[0]["conclusion"] != "success":
        raise Refuse(f"run {run['id']} needs exactly one job named {gate}, with success")
    return run["id"]


def api_list(path, key):
    """Every item of a paged list, one JSON value after the other. An error refuses."""
    p = subprocess.run(["gh", "api", path, "--paginate", "--jq", f".{key}[]"], capture_output=True, text=True)
    if p.returncode != 0:
        raise Refuse(f"cannot read {path.split('?')[0]}")
    dec, text, i, out = json.JSONDecoder(), p.stdout, 0, []
    while text[i:].strip():
        i += len(text[i:]) - len(text[i:].lstrip())
        item, i = dec.raw_decode(text, i)
        out.append(item)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--repo", required=True)
    ap.add_argument("--sha", required=True)
    ap.add_argument("--event", required=True, choices=["pull_request", "push"])
    ap.add_argument("--pr", type=int)
    ap.add_argument("--branch")
    ap.add_argument("--caller-file", help="shipquick-call.yml of the BASE revision; empty or missing means not a child")
    a = ap.parse_args(argv)
    try:
        if (a.pr if a.event == "pull_request" else a.branch) is None:
            raise Refuse("pull_request needs --pr, push needs --branch")
        caller = ""
        if a.caller_file and os.path.exists(a.caller_file):
            with open(a.caller_file, encoding="utf-8") as f:
                caller = f.read()
        runs = api_list(f"repos/{a.repo}/actions/runs?head_sha={a.sha}&per_page=100", "workflow_runs")
        run_id = verify(runs, lambda i, n: api_list(f"repos/{a.repo}/actions/runs/{i}/attempts/{n}/jobs?per_page=100", "jobs"),
                        repo=a.repo, sha=a.sha, event=a.event, pr=a.pr, branch=a.branch, child=is_child(caller))
    except Refuse as e:
        print(e)
        return 1
    except (OSError, ValueError, KeyError, TypeError) as e:   # unexpected input: a doubt refuses
        print(f"cannot read the workflow runs or jobs ({e.__class__.__name__})")
        return 1
    print(f"trusted gate: run {run_id}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
