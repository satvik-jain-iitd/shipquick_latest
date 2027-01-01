#!/usr/bin/env python3
"""Story SQ-CI-005A, D: is this commit green, by the trusted workflow run? One answer for review_merge.sh and release.sh.

  check_gate_contract.py --repo o/r --sha <40 hex> --event pull_request --pr N --base-ref dev --base-sha <40 hex>
  check_gate_contract.py --repo o/r --sha <40 hex> --event push --branch main

A check name proves nothing: any workflow can name a job `gate`. Trusted is the run of one workflow file (ci.yml, or a child's
shipquick-call.yml with its pinned checks.yml), of this repo, commit, event and base. Every job that workflow declares must be
there and success. It may skip only when a known condition says so for this event, base, change map and feature file; an
`if:` alone allows nothing, and an unknown condition means the job must run. The rules come from the base revision: a pull
request that changes the workflow cannot prove itself. Anything missing or unreadable refuses.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import change_map   # noqa: E402  (the kit's own reader, beside this file)
import features     # noqa: E402

KIT = "satvik-jain-iitd/shipquick_latest"   # the only repository a child may call for its checks
POLICY = ".shipquick/required-checks.json"   # story #650: the jobs that must be green, per target branch


class Refuse(Exception):
    pass


def caller_pin(caller):
    """(repo, sha) a child's caller uses for checks.yml. The kit's own template (`uses: ./...`) has none."""
    m = re.search(r"^\s*uses:\s*([^.\s#]\S*?)/\.github/workflows/checks\.yml@(\S+)", caller or "", re.M)
    return m.groups() if m else None


def jobs_of_workflow(text):
    """[(job name, its `if:` condition or "")] of a workflow."""
    body = re.split(r"^(?=[^ #\n])", text.split("\njobs:\n", 1)[1], maxsplit=1, flags=re.M)[0]   # up to the next top key
    parts = re.split(r"^  ([A-Za-z_][\w-]*):[ \t]*\n", body, flags=re.M)
    # a job written any other way would drop out without a word, and nobody would ask for it
    lines = re.findall(r"^  [^ #\n].*$", body, re.M)
    if not lines or len(lines) != len(parts) // 2:
        raise Refuse("cannot read the job lines of the workflow: write each job as two spaces, its name and a colon")
    out = []
    for job_id, block in zip(parts[1::2], parts[2::2]):
        name = re.search(r"^    name:\s*(.+?)\s*$", block, re.M)
        cond = re.search(r"^    if:\s*(.+?)\s*$", block, re.M)
        cond = re.sub(r"^\$\{\{\s*(.*?)\s*\}\}$", r"\1", cond.group(1)) if cond else ""
        name = name.group(1).strip("\"'") if name else job_id
        out.append((job_id if "${{" in name else name, cond))
    return out


PR = "github.event_name == 'pull_request'"
MAIN = "github.base_ref == 'main'"
HEAVY = "!(github.event_name == 'pull_request' && startsWith(github.base_ref, 'train/'))"
FLAG = r"needs\.features\.result == 'success' && fromJSON\(needs\.features\.outputs\.flags\)\['([\w-]+)'\]"
AREA = r"needs\.ui-changes\.outputs\.(\w+) != 'false'"


def may_skip(cond, *, event, base_ref, area_on, flag_on):
    """True only when one term of a known `a && b` condition is false here. A term nobody knows never allows a skip."""
    if "||" in cond.removeprefix(HEAVY):   # an `or` can make a false term not matter
        return False
    if cond.startswith(HEAVY):
        if event == "pull_request" and str(base_ref).startswith("train/"):
            return True
        cond = cond[len(HEAVY):].removeprefix(" && ")
    flag = re.search(FLAG, cond)
    if flag:
        cond = (cond[:flag.start()] + cond[flag.end():]).removesuffix(" && ")
        if flag_on(flag.group(1)) is False:
            return True
    for term in filter(None, cond.split(" && ")):
        area = re.fullmatch(AREA, term)
        if term == PR and event != "pull_request":
            return True
        if term == MAIN and base_ref != "main":
            return True
        if area and area_on(area.group(1)) is False:
            return True
    return False


def area_reader(read, repo, ref, changed):
    """area_on(name): False only when the trusted change map names every changed path and none of them turns it on."""
    try:
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "change_map.json"
            f.write_text(read(repo, "scripts/change_map.json", ref), encoding="utf-8")
            areas, free = change_map.load_map(f)
        paths = changed()
    except Exception:   # no map, a broken map or no file list: every area is on
        return lambda name: True

    def hit(p, spec):
        return change_map.matches(p, spec["paths"]) and not change_map.matches(p, spec.get("except", []))

    every = (not paths or any(p in change_map.GUARDED for p in paths)
             or any(not change_map.matches(p, free) and not any(hit(p, s) for s in areas.values()) for p in paths))
    return lambda name: every or name not in areas or any(hit(p, areas[name]) for p in paths)


def flag_reader(read, repo, ref):
    """flag_on(id) from the features file on the trusted ref; no file means the defaults, a broken one refuses."""
    seen = {}

    def flag_on(fid):
        if not seen:
            with tempfile.TemporaryDirectory() as t:
                text = read(repo, ".shipquick/features.json", ref)
                if text is not None:
                    (Path(t) / ".shipquick").mkdir()
                    (Path(t) / ".shipquick" / "features.json").write_text(text, encoding="utf-8")
                try:
                    seen.update(features.read(t)["features"])
                except features.FeaturesError as e:
                    raise Refuse(str(e))
        return seen[fid]["on"] if fid in seen else True

    return flag_on


def one_of_each(pairs):
    if len(dict(pairs)) != len(pairs):
        raise ValueError("a key is written twice")
    return dict(pairs)


def job_list(jobs):
    if not (isinstance(jobs, list) and jobs and all(isinstance(j, str) and j for j in jobs)):
        raise ValueError
    return jobs


def visual_rules(visual, named):
    """Story #657: a replacement for the default screens check. Its jobs must be ones that are judged."""
    if set(visual) != {"jobs", "guard", "covers"}:
        raise ValueError
    for key in visual:
        job_list(visual[key])
    if set(visual["jobs"]) - set(named):
        raise ValueError
    for g in visual["guard"]:   # a plain repo path: anything that could never match a changed file is refused
        parts = (g[:-1] if g.endswith("/") else g).split("/")
        if g != g.strip() or set(g) & set("*?[\\") or {"", ".", ".."} & set(parts):
            raise ValueError
    return visual


def required_for(text, branch):
    """(jobs of the judged run, (second workflow, its jobs) or None, visual replacement or None) for this target branch. A branch is never left
    out without a word: name its jobs, or give `not_applicable` a reason."""
    try:
        data = json.loads(text, object_pairs_hook=one_of_each)
        entry = data["branches"][branch]
        if type(data["version"]) is not int or data["version"] != 1 or set(data) != {"version", "branches"}:
            raise ValueError
        if set(entry) == {"not_applicable"}:
            reason = entry["not_applicable"]
            if isinstance(reason, str) and reason.strip():
                return [], None, None
            raise ValueError
        if not entry or set(entry) - {"jobs", "also", "visual"}:
            raise ValueError
        second = None
        if "also" in entry:
            also = entry["also"]
            if set(also) != {"workflow", "jobs"} or not re.fullmatch(r"\.github/workflows/[\w.-]+\.ya?ml", also["workflow"]):
                raise ValueError
            second = also["workflow"], job_list(also["jobs"])
        jobs = job_list(entry["jobs"]) if "jobs" in entry else []
        named = jobs + (second[1] if second else [])
        return jobs, second, visual_rules(entry["visual"], named) if "visual" in entry else None
    except (ValueError, KeyError, TypeError, AttributeError, RecursionError):
        raise Refuse(f"{POLICY} cannot be read, or does not cover the branch {branch}")


def is_there(read, repo, path, ref):
    try:
        return read(repo, path, ref) is not None
    except ValueError:   # a picture is not text, but it is there
        return True


def check_visual(visual, read, repo, sha, trusted_ref, changed):
    """Coverage drift and guarded files. It does not prove a test looked at a screen: the named jobs only ran and passed."""
    try:
        paths = changed()
    except Exception:
        raise Refuse("cannot read the changed files, so the visual guard cannot be checked")
    for guard in visual["guard"]:
        name = guard.rstrip("/")
        if not is_there(read, repo, name, trusted_ref):
            raise Refuse(f"the guard entry {guard} of {POLICY} is not there at the base, so it guards nothing")
        low = name.casefold()
        hit = next((p for p in paths if p.casefold() == low or p.casefold().startswith(low + "/")), None)
        if hit:
            raise Refuse(f"{hit} is a guarded visual file: the owner reviews and merges it")
    lists = [t for t in (read(repo, "docs/screens.txt", ref) for ref in (trusted_ref, sha)) if t is not None]
    # a line is `name | path | viewport | setup step` (docs/SCREENS.md); the first column is the screen
    screens = {l.split("|")[0].strip() for t in lists for l in t.split("\n") if l.strip() and not l.strip().startswith("#")}
    if not screens:
        raise Refuse("docs/screens.txt lists no screen, so the replacement has no inventory to cover")
    missing = sorted(screens - set(visual["covers"]))
    if missing:
        raise Refuse(f"{POLICY} does not cover these screens of docs/screens.txt: {', '.join(missing)}")


def green_jobs(jobs, required, run_id):
    """Nothing in the run is red or unfinished (neutral is never a pass), and every named job is there and success."""
    for j in jobs:
        if j.get("status") != "completed" or j.get("conclusion") not in ("success", "skipped"):
            raise Refuse(f"job {j.get('name')} is {j.get('conclusion') or j.get('status')}")
    for want in required:
        mine = [j for j in jobs if j.get("name") == want]   # exact name: each matrix leg is listed on its own
        if not mine or any(j.get("conclusion") != "success" for j in mine):
            raise Refuse(f"job {want} is named in {POLICY} and is not success in run {run_id}")


def verify(runs, jobs_of, read, *, changed, repo, sha, event, pr=None, branch=None, base_ref=None, base_sha=None):
    """The id of the run that proves the commit green. jobs_of(run_id, attempt) lists that attempt's jobs;
    read(repo, path, ref) gives a file's text, or None when it is not there."""
    trusted_ref = base_sha if event == "pull_request" else sha   # a PR is judged by its base, never by itself
    call = ".github/workflows/shipquick-call.yml"
    caller = read(repo, call, trusted_ref)
    pin = caller_pin(caller)
    path = call if pin else ".github/workflows/ci.yml"
    kit_branch = re.search(r"^\s*kit_branch:\s*[\"']?([\w./-]+)", caller or "", re.M) if pin else None
    rules_ref = kit_branch.group(1) if kit_branch else trusted_ref   # a split child keeps its rules on the kit branch
    on_base = read(repo, POLICY, trusted_ref)
    if event == "pull_request" and read(repo, POLICY, sha) != on_base:
        raise Refuse(f"the pull request changes {POLICY}: the owner reviews and merges it")
    rules = on_base if rules_ref == trusted_ref else read(repo, POLICY, rules_ref)
    if on_base is not None and on_base != rules:
        raise Refuse(f"{POLICY} on this branch is not the one on {rules_ref}, so it would not be used")
    required, second, visual = (required_for(rules, base_ref if event == "pull_request" else branch)
                                if rules is not None else ([], None, None))
    if second and second[0] == path:
        raise Refuse(f"{POLICY} cannot name {path} as a second run: it is the run that is judged")

    def unchanged(wf):
        """The workflow text at the trusted revision; a pull request that changes it cannot prove itself."""
        name = wf.rsplit("/", 1)[1]
        text = read(repo, wf, trusted_ref)
        if text is None:
            raise Refuse(f"cannot read {name} at the trusted revision {str(trusted_ref)[:10]}")
        if event == "pull_request" and read(repo, wf, sha) != text:
            raise Refuse(f"the pull request changes {name}, so its run cannot prove itself: the owner reviews and merges it")
        return text

    def trusted(r, wf):
        if (r.get("path") != wf or r.get("head_sha") != sha or r.get("event") != event
                or (r.get("head_repository") or {}).get("full_name") != repo):
            return False
        if event == "pull_request":
            prs = r.get("pull_requests") or []
            base = (prs[0].get("base") or {}) if len(prs) == 1 else {}
            return (len(prs) == 1 and prs[0].get("number") == pr
                    and base.get("ref") == base_ref and base.get("sha") == base_sha)
        return r.get("head_branch") == branch

    def newest(wf):
        found = [r for r in runs if trusted(r, wf)]
        if not found:
            raise Refuse(f"no {wf.rsplit('/', 1)[1]} run for this {event} of {sha[:10]} against this base in {repo}")
        run = max(found, key=lambda r: (r["run_number"], r["run_attempt"]))
        if run.get("status") != "completed" or run.get("conclusion") != "success":
            raise Refuse(f"run {run['id']} is {run.get('conclusion') or run.get('status')}, not success")
        return run

    text = unchanged(path)
    run = newest(path)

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
    green_jobs(jobs, required, run["id"])
    if second:   # story #654: the project's own run, proven the same way; jobs are looked up in this run only
        unchanged(second[0])
        other = newest(second[0])
        green_jobs(jobs_of(other["id"], other["run_attempt"]), second[1], other["id"])
    if visual and event == "pull_request":   # a push was judged when its pull request merged
        check_visual(visual, read, repo, sha, trusted_ref, changed)
    area_on = area_reader(read, repo, trusted_ref, changed)
    flag_on = flag_reader(read, repo, rules_ref)
    for job, cond in jobs_of_workflow(text):
        full = prefix + job
        mine = [j for j in jobs if j.get("name") == full or str(j.get("name")).startswith(full + " (")]
        if not mine:
            raise Refuse(f"job {full} is missing from run {run['id']}")
        if (any(j["conclusion"] != "success" for j in mine)
                and not may_skip(cond, event=event, base_ref=base_ref if event == "pull_request" else None,
                                 area_on=area_on, flag_on=flag_on)):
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
    p = subprocess.run(["gh", "api", path, "--paginate", "--jq", f".{key}[]" if key else ".[]"], capture_output=True, text=True)
    if p.returncode != 0:
        raise Refuse(f"cannot read {path.split('?')[0]}")
    dec, text, i, out = json.JSONDecoder(), p.stdout, 0, []
    while text[i:].strip():
        i += len(text[i:]) - len(text[i:].lstrip())
        item, i = dec.raw_decode(text, i)
        out.append(item)
    return out


def changed_files(repo, sha, event, pr=None):
    """Every path the change touches, old names too. A push is read against its first parent. A full page limit refuses
    the list, so every area is on."""
    if event == "pull_request":
        files, limit = api_list(f"repos/{repo}/pulls/{pr}/files?per_page=100", None), 3000
    else:
        files, limit = api_list(f"repos/{repo}/commits/{sha}?per_page=100", "files"), 300
    if len(files) >= limit:
        raise Refuse("too many changed files to list")
    return [p for f in files for p in (f.get("filename"), f.get("previous_filename")) if p]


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
                        read_file, changed=lambda: changed_files(a.repo, a.sha, a.event, a.pr), repo=a.repo, sha=a.sha, event=a.event, pr=a.pr, branch=a.branch,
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
