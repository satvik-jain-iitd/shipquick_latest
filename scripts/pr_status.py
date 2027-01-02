#!/usr/bin/env python3
"""Story #667: why does a pull request not move, who acts, and what they do. Read only: it posts and merges nothing.

  python3 scripts/pr_status.py <pr> [--repo owner/name]
Exit 0 ready, 1 blocked, 3 unverified. scripts/review_merge.sh still decides every merge.
Rules (roles, protected paths, features) are read from the base branch, never from the pull request. Where the gate has a
reader of its own (roles.py, kit_branch.py, features.py, check_pr_runs.py, check_gate_contract.py, check_roles.py,
check_closes.py) that reader is used here too.
"""
import argparse
import base64
import datetime
import fnmatch
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import check_closes  # noqa: E402
import kit_branch    # noqa: E402
import roles        # noqa: E402

FIELDS = "state,isDraft,mergeable,baseRefName,baseRefOid,headRefOid,title,author,body,labels,reviews,statusCheckRollup"
THREADS = ("query($owner: String!, $name: String!, $n: Int!) { repository(owner: $owner, name: $name) { pullRequest(number: $n) "
           "{ reviewThreads(first: 100) { pageInfo { hasNextPage } nodes { isResolved } } } } }")
GATES = ("gate", "shipquick-checks / gate")
VERDICTS = ("APPROVED", "CHANGES_REQUESTED", "DISMISSED")


class Unknown(Exception):
    pass


def run(argv):
    return subprocess.run(argv, capture_output=True, text=True)


def ask(argv, what):
    p = run(argv)
    if p.returncode != 0:
        raise Unknown(f"cannot read {what}")
    return p.stdout


def file_at(repo, path, ref):
    """The file's text on `ref`, None when it is not there."""
    p = run(["gh", "api", f"repos/{repo}/contents/{path}?ref={ref}", "--jq", ".content"])
    if p.returncode != 0:
        if "404" in p.stderr:
            return None
        raise Unknown(f"cannot read {path} on {ref}")
    return base64.b64decode(p.stdout).decode("utf-8")


def reader(script, *args):
    """(exit code, last line) of one of the gate's own readers."""
    p = run([sys.executable, str(HERE / script), *args])
    lines = (p.stdout or p.stderr).strip().splitlines()
    return p.returncode, lines[-1] if lines else ""


def roles_of(repo, base):
    caller = file_at(repo, ".github/workflows/shipquick-call.yml", base)
    ref = base
    if caller:
        kit, why = kit_branch.parse(caller)
        if why:
            raise Unknown(why)
        ref = kit or base
    text = file_at(repo, ".shipquick/roles.yml", ref)
    if text is None:
        raise Unknown(f"no .shipquick/roles.yml on {ref}")
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "roles.yml"
        f.write_text(text, encoding="utf-8")
        try:
            data = roles.load(f)
        except (OSError, ValueError) as e:
            raise Unknown(str(e))
        rc, approver = reader("roles.py", "get", "owner_approver", "--file", str(f))
    if rc != 0:
        raise Unknown(f"cannot read owner_approver: {approver}")
    return data, data.get("owner_approver", "")


def protected(repo, base, paths):
    """The first changed path on the protected list: the base branch's list, or the kit's own for a child."""
    text = file_at(repo, "scripts/protected_paths.txt", base)
    if text is None:
        text = (HERE / "protected_paths.txt").read_text(encoding="utf-8")
    pats = [p for p in (line.split("#")[0].strip() for line in text.splitlines()) if p]
    return next((f for f in paths if any(fnmatch.fnmatchcase(f, p) for p in pats)), None)


def latest_rows(repo, pr, view):
    rows = view["statusCheckRollup"] or []
    if any(re.search(r"/actions/runs/\d+", r.get("detailsUrl") or "") for r in rows):
        runs = ask(["gh", "api", f"repos/{repo}/actions/runs?head_sha={view['headRefOid']}&per_page=100", "--paginate",
                    "--jq", ".workflow_runs[]"], "the workflow runs")
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "rows").write_text(json.dumps(rows), encoding="utf-8")
            (Path(t) / "runs").write_text(runs, encoding="utf-8")
            rc, out = reader("check_pr_runs.py", "--pr", str(pr), "--rollup-file", str(Path(t) / "rows"), "--runs-file", str(Path(t) / "runs"))
        if rc != 0:
            raise Unknown(out)
        rows = json.loads(out)
    newest = {}
    for r in sorted(rows, key=lambda r: r.get("startedAt") or r.get("completedAt") or ""):
        newest[r.get("name") or r.get("context")] = (r.get("conclusion") or r.get("state") or "").upper()
    return newest


def examine(repo, pr, blocked, unknown, notes):
    """Fills the two lists. Each part reads on its own, so one failed read does not hide the other blockers."""
    view = json.loads(ask(["gh", "pr", "view", str(pr), "-R", repo, "--json", FIELDS], f"pull request {pr}"))
    base, head, author = view["baseRefName"], view["headRefOid"], view["author"]["login"]
    notes.append(f"PR #{pr} ({base} <- {head[:7]})")
    if view["state"] != "OPEN":
        blocked.append((f"author {author}", f"the pull request is {view['state']}", "nothing to merge"))
        return

    def part(fn):
        try:
            fn()
        except Unknown as e:
            unknown.append(str(e))
        except (OSError, ValueError, KeyError, TypeError) as e:
            unknown.append(f"unexpected answer from GitHub ({e.__class__.__name__})")

    known = {"data": None, "approver": "", "hand": None, "guarded": None}
    me = f"author {author}"

    def who(role):
        data = known["data"]
        if not data:
            return role
        return f"{role} {data['owner'] if role == 'owner' else ', '.join(data[role])}"

    def load_roles():
        known["data"], known["approver"] = roles_of(repo, base)

    def load_files():
        files = json.loads(ask(["gh", "api", f"repos/{repo}/pulls/{pr}/files", "--paginate"], "the changed files"))
        paths = [p for f in files for p in (f.get("filename"), f.get("previous_filename")) if p]
        mine = next((p for p in paths if p.startswith(".shipquick/")), None)
        known["hand"] = mine and f"{mine} is changed, which the gate never merges"
        known["guarded"] = protected(repo, base, paths)

    part(load_roles)
    part(load_files)

    if view["isDraft"]:
        blocked.append((me, "the pull request is a draft", "mark it ready for review"))
    if view["mergeable"] == "CONFLICTING":
        blocked.append((me, "conflicts with the base branch", f"merge {base} in and solve them"))
    elif view["mergeable"] != "MERGEABLE":
        unknown.append("GitHub has not worked out yet whether it can merge")
    for label in view.get("labels") or []:
        if label["name"].lower() in ("hold", "do-not-merge"):
            blocked.append((who("owner"), f"held by the label {label['name']}", "remove it when the hold is over"))

    def check_behind():
        n = int(ask(["gh", "api", f"repos/{repo}/compare/{base}...{head}", "--jq", ".behind_by"], "how far behind the head is"))
        if n:
            blocked.append((me, f"{n} commit(s) behind {base}", f"merge {base} in"))

    def check_checks():
        rows = latest_rows(repo, pr, view)
        project = {n: c for n, c in rows.items() if n not in GATES}
        bad = [n for n, c in project.items() if c not in ("SUCCESS", "SKIPPED", "NEUTRAL", "", "PENDING")]
        waiting = [n for n, c in project.items() if c in ("", "PENDING")]
        gate = next((rows[n] or "PENDING" for n in GATES if n in rows), "missing")
        notes.append(f"project checks: {'failing' if bad else 'pending' if waiting else 'green' if project else 'none'}")
        notes.append(f"ShipQuick gate: {gate}")
        if not rows:
            unknown.append("no check has run on this head")
            return
        if bad:
            blocked.append((me, f"failing checks: {', '.join(sorted(bad))}", "fix them and push"))
        if waiting or gate == "PENDING":
            blocked.append((me, "checks are still running", "wait for them"))
        elif gate == "missing":
            blocked.append(("maintainer", "the ShipQuick gate check did not run", "restore the gate job or its caller"))
        elif gate != "SUCCESS" and not bad:
            blocked.append((me, f"the ShipQuick gate is {gate}", "open its log and fix what it names"))
        # the gate's own reader also says when only the owner can merge (a child's judged workflow differs from the kit's)
        rc, why = reader("check_gate_contract.py", "--repo", repo, "--sha", head, "--event", "pull_request", "--pr", str(pr),
                         "--base-ref", base, "--base-sha", view["baseRefOid"])
        if rc != 0 and "owner reviews and merges it" in why:
            known["hand"] = known["hand"] or why
        elif rc != 0 and gate == "SUCCESS" and not bad and not known["hand"]:
            blocked.append(("maintainer", f"the gate run is not trusted: {why}", "fix what it names and run the checks again"))

    def check_threads():
        owner, name = repo.split("/")
        data = json.loads(ask(["gh", "api", "graphql", "-f", f"query={THREADS}", "-f", f"owner={owner}", "-f", f"name={name}",
                               "-F", f"n={pr}"], "the review threads"))["data"]["repository"]["pullRequest"]["reviewThreads"]
        if data["pageInfo"]["hasNextPage"]:
            raise Unknown("more than 100 review threads")
        n = sum(not t["isResolved"] for t in data["nodes"])
        if n:
            blocked.append((me, f"{n} unresolved review thread(s)", "answer each one; the reviewer resolves it"))

    def check_feature():
        rc, why = reader("features.py", "remote", "merge-gate", "--repo", repo, "--ref", base)
        if rc == 1:
            blocked.append((who("owner"), "the merge gate is off", "merge by hand"))
        elif rc != 0:
            raise Unknown(f"cannot read the merge-gate feature: {why}")
        rc, _ = reader("features.py", "remote", "close-on-merge", "--repo", repo, "--ref", base)
        if rc not in (0, 1):
            raise Unknown("cannot read the close-on-merge feature")
        p = check_closes.check(view["title"], author, view["body"] or "", closing=rc == 0)
        if p:
            blocked.append((me, f"the body does not link its story ({p})", "add the Closes line"))

    def check_review():
        data, hand = known["data"], known["hand"]
        if not data:
            return
        if not author.startswith(("dependabot", "app/dependabot")) and author not in data["coder"]:
            blocked.append((who("owner"), f"the author {author} is not a coder account", "merge by hand or have a coder open it"))
        last = {}
        for r in view["reviews"]:
            if r["state"] in VERDICTS:
                last[(r.get("author") or {}).get("login")] = r
        for login, r in last.items():
            if r["state"] == "CHANGES_REQUESTED":
                blocked.append((me, f"{login} asks for changes", f"make them, then {login} reviews again"))
        good = [r for login, r in last.items() if login in data["reviewer"] and login != author
                and r["state"] == "APPROVED" and r["commit"]["oid"] == head]
        if not good:
            if not any(r["state"] == "CHANGES_REQUESTED" for r in last.values()):
                blocked.append((who("reviewer"), "no review approval on the latest commit", "review it"))
            return
        body = (good[0].get("body") or "").replace("\r", "")
        if not (re.search(r"^Verdict:", body, re.M) and re.search(r"^Not checked:", body, re.M)):
            blocked.append((who("reviewer"), "the approval lacks a `Verdict:` or `Not checked:` line", "approve again with both"))
        if data.get("reviewer_sessions"):
            check_session(repo, pr, body, data["reviewer_sessions"], blocked, who("reviewer"))
        if hand:   # only after a reviewer approved this head; no other approval is asked for
            blocked.append((who("owner"), hand, "check it, then merge by hand"))
        elif known["guarded"]:
            check_protected(view, body, known, blocked, who)

    def check_mode():
        p = run(["bash", str(HERE / "mode.sh"), "get"])
        mode = p.stdout.strip()
        if p.returncode != 0 or mode not in ("auto", "semi", "manual"):
            raise Unknown("the mode is not set or cannot be read")
        if mode != "auto":
            blocked.append((who("owner"), f"the mode is {mode}, so no agent merges", "merge by hand"))

    for fn in (check_mode, check_behind, check_checks, check_threads, check_feature, check_review):
        part(fn)

    def check_extra():
        if base == "main":
            raise Unknown("the UAT list and the freeze for main are checked only by review_merge.sh")
        if re.search(r"^Design board:", view["body"] or "", re.M) and (file_at(repo, "docs/screens.txt", base) or "").strip():
            raise Unknown("the design review line is checked only by review_merge.sh")

    part(check_extra)


def check_session(repo, pr, body, sessions, blocked, reviewer):
    commits = json.loads(ask(["gh", "api", f"repos/{repo}/pulls/{pr}/commits", "--paginate"], "the commits") or "[]")
    built = sorted({m for c in commits if len(c["parents"]) < 2
                    for m in re.findall(r"^Built-by:\s*(\S+)", c["commit"]["message"], re.M)})
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "review"
        f.write_text(body, encoding="utf-8")
        rc, why = reader("check_roles.py", "--review-body-file", str(f), "--built-by", ",".join(built),
                         "--reviewer-sessions", ",".join(sessions))
    if rc != 0:
        blocked.append((reviewer, why, "approve again from a reviewer session"))


def check_protected(view, approval, known, blocked, who):
    """The gate's protected-path rule (inline bash in review_merge.sh, so written again here)."""
    head, path, approver = view["headRefOid"], known["guarded"], known["approver"]
    lines = [line for line in approval.splitlines() if line.startswith("Second review: ")]
    word = r"[^\W_]{2,}"
    if not (any("<" not in line and len(line) >= 25 for line in lines)
            and any(re.search(rf"{word}(?:(?:[^\w]|_)+{word}){{2,}}", line[15:]) for line in lines)):
        blocked.append((who("reviewer"), f"{path} is protected and the approval has no full `Second review:` line",
                        "approve again with who reviewed and what they found"))
    if approver:
        mine = [r for r in view["reviews"] if r["state"] != "PENDING" and (r.get("author") or {}).get("login", "").lower() == approver.lower()]
        if not (mine and mine[-1]["state"] == "APPROVED" and mine[-1]["commit"]["oid"] == head):
            blocked.append((f"owner {approver}", f"{path} is protected", "approve the latest commit on GitHub; do not press Merge"))
    elif not owner_yes(approval):
        blocked.append((who("owner"), f"{path} is protected", "say yes to the reviewer, who records it in the approval"))


def owner_yes(approval):
    """`Owner yes: <date> "<words>"`, the date today or up to 14 days back (the gate's rule)."""
    yes = re.compile(r'Owner yes: (\d{4}-\d{2}-\d{2}) "(?=[^"]*[^\W\d_])([^"<>]{2,})"\s*')
    m = next((m for m in map(yes.fullmatch, approval.splitlines()) if m), None)
    try:
        return bool(m) and 0 <= (datetime.date.today() - datetime.date.fromisoformat(m[1])).days <= 14
    except ValueError:
        return False


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("pr", type=int)
    ap.add_argument("--repo")
    a = ap.parse_args(argv)
    blocked, unknown, notes = [], [], []
    try:
        repo = a.repo or ask(["gh", "repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"], "the repository").strip()
        examine(repo, a.pr, blocked, unknown, notes)
    except (Unknown, OSError, ValueError, KeyError, TypeError) as e:
        unknown.append(str(e) or e.__class__.__name__)
    word, code = ("unverified", 3) if unknown else ("blocked", 1) if blocked else ("ready", 0)
    print(f"{notes[0] if notes else f'PR #{a.pr}'}: {word}")
    print("\n".join(notes[1:]), end="\n" if notes[1:] else "")
    for actor, what, action in blocked:
        print(f"- {actor}: {what} -> {action}")
    for what in unknown:
        print(f"? unverified: {what}")
    print("review_merge.sh still decides the merge.")
    return code


if __name__ == "__main__":
    sys.exit(main())
