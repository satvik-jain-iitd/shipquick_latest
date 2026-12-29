#!/usr/bin/env python3
"""Story SQ-CI-005A, D: is this commit green, by the trusted workflow run? One answer for review_merge.sh and release.sh.

  check_gate_contract.py --repo o/r --sha <40 hex> --event pull_request --pr N --base-ref dev --base-sha <40 hex>
  check_gate_contract.py --repo o/r --sha <40 hex> --event push --branch main

A check name proves nothing: any workflow can name a job `gate`. Trusted is the run of one workflow file (ci.yml, or a child's
shipquick-call.yml with its pinned checks.yml), of this repo, commit, event and base. Every job that workflow declares must be
there; a job without a condition, and the tests and the secret scan, must be success; only a conditional job may skip. The
rules come from the base revision: a pull request that changes the workflow cannot prove itself. Anything missing or
unreadable refuses.
"""
import argparse
import json
import re
import subprocess
import sys

KIT = "satvik-jain-iitd/shipquick_latest"   # the only repository a child may call for its checks
EXTRA_REQUIRED = {"test", "features", "secret-scan"}   # carry an `if:`, and still may never be skipped


class Refuse(Exception):
    pass


def caller_pin(caller):
    """(repo, sha) a child's caller uses for checks.yml. The kit's own template (`uses: ./...`) has none."""
    m = re.search(r"^\s*uses:\s*([^.\s#]\S*?)/\.github/workflows/checks\.yml@(\S+)", caller or "", re.M)
    return m.groups() if m else None


def jobs_of_workflow(text):
    """[(job name, may_skip)] of a workflow. A job may skip only when it has an `if:` other than always()."""
    parts = re.split(r"^  ([A-Za-z_][\w-]*):[ \t]*\n", text.split("\njobs:\n", 1)[1], flags=re.M)
    out = []
    for job_id, block in zip(parts[1::2], parts[2::2]):
        name = re.search(r"^    name:\s*(.+?)\s*$", block, re.M)
        cond = re.search(r"^    if:\s*(.+?)\s*$", block, re.M)
        name = name.group(1).strip("\"'") if name else job_id
        out.append((job_id if "${{" in name else name, bool(cond) and cond.group(1) != "always()"))
    return out


def verify(runs, jobs_of, read, *, repo, sha, event, pr=None, branch=None, base_ref=None, base_sha=None):
    """The id of the run that proves the commit green. jobs_of(run_id, attempt) lists that attempt's jobs;
    read(repo, path, ref) gives a file's text, or None when it is not there."""
    trusted_ref = base_sha if event == "pull_request" else sha   # a PR is judged by its base, never by itself
    call = ".github/workflows/shipquick-call.yml"
    pin = caller_pin(read(repo, call, trusted_ref))
    path = call if pin else ".github/workflows/ci.yml"
    name = path.rsplit("/", 1)[1]
    text = read(repo, path, trusted_ref)
    if text is None:
        raise Refuse(f"cannot read {name} at the trusted revision {str(trusted_ref)[:10]}")
    if event == "pull_request" and read(repo, path, sha) != text:
        raise Refuse(f"the pull request changes {name}, so its run cannot prove itself: the owner reviews and merges it")

    def trusted(r):
        if (r.get("path") != path or r.get("head_sha") != sha or r.get("event") != event
                or (r.get("head_repository") or {}).get("full_name") != repo):
            return False
        if event == "pull_request":
            prs = r.get("pull_requests") or []
            base = (prs[0].get("base") or {}) if len(prs) == 1 else {}
            return (len(prs) == 1 and prs[0].get("number") == pr
                    and base.get("ref") == base_ref and base.get("sha") == base_sha)
        return r.get("head_branch") == branch

    found = [r for r in runs if trusted(r)]
    if not found:
        raise Refuse(f"no {name} run for this {event} of {sha[:10]} against this base in {repo}")
    run = max(found, key=lambda r: (r["run_number"], r["run_attempt"]))
    if run.get("status") != "completed" or run.get("conclusion") != "success":
        raise Refuse(f"run {run['id']} is {run.get('conclusion') or run.get('status')}, not success")

    prefix = ""
    if pin:
        kit, kit_sha = pin
        if kit != KIT or not re.fullmatch(r"[0-9a-f]{40}", kit_sha):
            raise Refuse(f"the caller uses {kit}@{kit_sha[:10]}; expected {KIT} at a full commit")
        used = f"{KIT}/.github/workflows/checks.yml@{kit_sha}"
        if not any(w.get("path") == used and w.get("sha") == kit_sha for w in run.get("referenced_workflows") or []):
            raise Refuse(f"run {run['id']} did not use the pinned checks.yml@{kit_sha[:10]}")
        text = read(KIT, ".github/workflows/checks.yml", kit_sha)
        if text is None:
            raise Refuse(f"cannot read the pinned checks.yml@{kit_sha[:10]}")
        prefix = "shipquick-checks / "

    jobs = jobs_of(run["id"], run["run_attempt"])
    for j in jobs:   # neutral is never a pass; anything unfinished or red refuses
        if j.get("status") != "completed" or j.get("conclusion") not in ("success", "skipped"):
            raise Refuse(f"job {j.get('name')} is {j.get('conclusion') or j.get('status')}")
    for job, may_skip in jobs_of_workflow(text):
        full = prefix + job
        mine = [j for j in jobs if j.get("name") == full or str(j.get("name")).startswith(full + " (")]
        if not mine:
            raise Refuse(f"job {full} is missing from run {run['id']}")
        required = not may_skip or (job in EXTRA_REQUIRED and event == "pull_request") or job == "test"
        if required and any(j["conclusion"] != "success" for j in mine):
            raise Refuse(f"job {full} is skipped, and it must run")
    return run["id"]


def read_file(repo, path, ref):
    p = subprocess.run(["gh", "api", f"repos/{repo}/contents/{path}?ref={ref}", "-H", "Accept: application/vnd.github.raw"],
                       capture_output=True, text=True)
    if p.returncode == 0:
        return p.stdout
    if "HTTP 404" in p.stderr:
        return None
    raise Refuse(f"cannot read {path} of {repo}")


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
    ap.add_argument("--base-ref")
    ap.add_argument("--base-sha")
    a = ap.parse_args(argv)
    try:
        if a.event == "pull_request" and not (a.pr and a.base_ref and a.base_sha):
            raise Refuse("pull_request needs --pr, --base-ref and --base-sha")
        if a.event == "push" and not a.branch:
            raise Refuse("push needs --branch")
        runs = api_list(f"repos/{a.repo}/actions/runs?head_sha={a.sha}&per_page=100", "workflow_runs")
        run_id = verify(runs, lambda i, n: api_list(f"repos/{a.repo}/actions/runs/{i}/attempts/{n}/jobs?per_page=100", "jobs"),
                        read_file, repo=a.repo, sha=a.sha, event=a.event, pr=a.pr, branch=a.branch,
                        base_ref=a.base_ref, base_sha=a.base_sha)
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
