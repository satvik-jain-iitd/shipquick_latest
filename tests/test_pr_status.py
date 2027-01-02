"""Story #667: one read-only command that names each blocker of a pull request and who acts."""
import base64
import datetime
import json
import sys
from pathlib import Path
from subprocess import CompletedProcess

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import pr_status   # noqa: E402

HEAD = "a" * 40
ROLES = "coder:\n  - dev\nreviewer:\n  - qa\nowner: boss\n"
APPROVE = {"author": {"login": "qa"}, "state": "APPROVED", "commit": {"oid": HEAD},
           "body": "Verdict: ok\nNot checked: none\nSecond review: qa read every changed line"}


def row(name, conclusion="SUCCESS"):
    return {"name": name, "conclusion": conclusion, "startedAt": "2027-01-01T00:00:00Z"}


class Fake:
    """Stands in for every subprocess: gh answers from this object, the gate's readers answer with `rc`."""
    def __init__(self):
        self.calls = []
        self.pr = {"state": "OPEN", "isDraft": False, "mergeable": "MERGEABLE", "baseRefName": "dev", "baseRefOid": "b" * 40,
                   "headRefOid": HEAD, "title": "feat: x", "author": {"login": "dev"}, "body": "Closes #1", "labels": [],
                   "reviews": [APPROVE], "statusCheckRollup": [row("test"), row("gate")]}
        self.files = [{"filename": "app.py"}]
        self.base = {".shipquick/roles.yml": ROLES, "scripts/protected_paths.txt": ".github/workflows/*\nscripts/check_*.py\n.shipquick/*\n"}
        self.behind, self.threads, self.fail, self.rc = 0, [], "", {}
        self.mode, self.why = "auto", "why"

    def __call__(self, argv):
        self.calls.append(argv)
        line = " ".join(argv)
        done = lambda out="", rc=0, err="": CompletedProcess(argv, rc, out, err)
        if self.fail and self.fail in line:
            return done(rc=1, err="HTTP 502")
        if argv[0] != "gh":
            name = Path(argv[1]).name
            if name == "mode.sh":
                return done(self.mode, self.rc.get(name, 0))
            return done(self.why, self.rc.get(name, 0))
        if argv[1:3] == ["pr", "view"]:
            return done(json.dumps(self.pr))
        if "graphql" in argv:
            return done(json.dumps({"data": {"repository": {"pullRequest": {"reviewThreads": {
                "pageInfo": {"hasNextPage": False}, "nodes": self.threads}}}}}))
        path = argv[2]
        if "/contents/" in path:
            name, ref = path.split("/contents/")[1].split("?ref=")
            assert ref != HEAD, "a rule was read from the pull request"
            if name not in self.base:
                return done(rc=1, err="HTTP 404")
            return done(base64.b64encode(self.base[name].encode()).decode())
        if "/compare/" in path:
            return done(str(self.behind))
        if "/files" in path:
            return done(json.dumps(self.files))
        return done("")


def status(fake, capsys, monkeypatch):
    monkeypatch.setattr(pr_status, "run", fake)
    rc = pr_status.main(["7", "--repo", "o/r"])
    return rc, capsys.readouterr().out


def blockers(out):
    return [line for line in out.splitlines() if line.startswith("- ")]


def broken(fake, case):
    if case == "draft":
        fake.pr["isDraft"] = True
    elif case == "conflict":
        fake.pr["mergeable"] = "CONFLICTING"
    elif case == "behind":
        fake.behind = 2
    elif case == "failing":
        fake.pr["statusCheckRollup"][0] = row("test", "FAILURE")
    elif case == "review":
        fake.pr["reviews"] = []
    elif case == "hold":
        fake.pr["labels"] = [{"name": "hold"}]
    elif case == "thread":
        fake.threads = [{"isResolved": False}]


@pytest.mark.parametrize("case,who,words", [("draft", "author dev", "draft"), ("conflict", "author dev", "conflicts"),
    ("behind", "author dev", "2 commit(s) behind"), ("failing", "author dev", "test"), ("review", "reviewer qa", "review"),
    ("hold", "owner boss", "hold"), ("thread", "author dev", "thread")])
def test_s667_each_blocker_has_one_owner_and_one_action(case, who, words, capsys, monkeypatch):
    fake = Fake(); broken(fake, case)
    rc, out = status(fake, capsys, monkeypatch)
    [line] = blockers(out)
    assert rc == 1 and line.startswith(f"- {who}: ") and words in line and " -> " in line, out
    assert out.splitlines()[0].endswith(": blocked")


@pytest.mark.parametrize("gate", [[row("gate", "FAILURE")], []])
def test_s667_green_project_checks_with_a_bad_gate_are_never_ready(gate, capsys, monkeypatch):
    fake = Fake(); fake.pr["statusCheckRollup"] = [row("test"), *gate]
    rc, out = status(fake, capsys, monkeypatch)
    assert rc != 0 and "project checks: green" in out and "ShipQuick gate: " + ("FAILURE" if gate else "missing") in out, out
    assert ": ready" not in out
    assert gate or any(line.startswith("- maintainer: ") for line in blockers(out)), out


@pytest.mark.parametrize("fail", ["pr view", "roles.yml", "protected_paths", "/compare/", "/files", "graphql", "shipquick-call"])
def test_s667_missing_or_stale_evidence_is_unverified(fail, capsys, monkeypatch):
    fake = Fake(); fake.fail = fail
    rc, out = status(fake, capsys, monkeypatch)
    assert rc == 3 and "unverified" in out and ": ready" not in out, out


@pytest.mark.parametrize("change", ["no_checks", "unknown_merge", "main"])
def test_s667_evidence_github_has_not_made_is_unverified(change, capsys, monkeypatch):
    fake = Fake()
    if change == "no_checks":
        fake.pr["statusCheckRollup"] = []
    elif change == "unknown_merge":
        fake.pr["mergeable"] = "UNKNOWN"
    else:
        fake.pr["baseRefName"] = "main"
    rc, out = status(fake, capsys, monkeypatch)
    assert rc == 3 and ": ready" not in out, out


def test_s667_an_approved_routine_pr_asks_no_owner_approval(capsys, monkeypatch):
    fake = Fake(); fake.base[".shipquick/roles.yml"] = ROLES + "owner_approver: own\n"
    rc, out = status(fake, capsys, monkeypatch)
    assert rc == 0 and out.splitlines()[0].endswith(": ready") and not blockers(out) and "own" not in "".join(blockers(out)), out


def test_s667_a_protected_pr_without_the_owner_approval_names_the_owner(capsys, monkeypatch):
    fake = Fake(); fake.base[".shipquick/roles.yml"] = ROLES + "owner_approver: own\n"
    fake.files = [{"filename": "scripts/check_x.py"}]
    rc, out = status(fake, capsys, monkeypatch)
    [line] = blockers(out)
    assert rc == 1 and line.startswith("- owner own: ") and "approve" in line, out
    fake.pr["reviews"] = [APPROVE, {"author": {"login": "own"}, "state": "APPROVED", "commit": {"oid": HEAD}, "body": ""}]
    assert status(fake, capsys, monkeypatch)[0] == 0


def test_s667_only_read_calls_are_made(capsys, monkeypatch):
    fake = Fake()
    status(fake, capsys, monkeypatch)
    for argv in (a for a in fake.calls if a[0] == "gh"):
        if argv[1:3] == ["pr", "view"]:
            continue
        assert argv[1] == "api", argv
        if argv[2] == "graphql":
            assert "mutation" not in " ".join(argv)
        else:
            assert not {"-X", "--method", "-f", "-F", "--field", "--input"} & set(argv), argv


@pytest.mark.parametrize("path", [".github/workflows/ci.yml", ".github/workflows/shipquick-call.yml", ".shipquick/features.json"])
def test_s667_a_hand_merge_pr_never_asks_for_an_approval(path, capsys, monkeypatch):
    fake = Fake(); fake.base[".shipquick/roles.yml"] = ROLES + "owner_approver: own\n"
    fake.files, fake.rc = [{"filename": path}], {"check_gate_contract.py": 1}
    fake.why = "the pull request changes it: the owner reviews and merges it"
    rc, out = status(fake, capsys, monkeypatch)
    [line] = blockers(out)
    assert rc == 1 and line.startswith("- owner boss: ") and "merge by hand" in line and "approv" not in line, out


def approval(body=None, login="qa", oid=HEAD, state="APPROVED"):
    return {"author": {"login": login}, "state": state, "commit": {"oid": oid}, "body": APPROVE["body"] if body is None else body}


def yes(days):
    return f'Owner yes: {datetime.date.today() - datetime.timedelta(days)} "yes merge it"'


def protect(fake, extra="", approver=False):
    fake.files = [{"filename": "scripts/check_x.py"}]
    if approver:
        fake.base[".shipquick/roles.yml"] = ROLES + "owner_approver: own\n"
    fake.pr["reviews"] = [approval(APPROVE["body"] + "\n" + extra)]


SECOND = "Verdict: ok\nNot checked: none\n"
ONE_RULE = {   # break one rule: (how, the actor of the one line, words in it)
    "old_head": (lambda f: f.pr.update(reviews=[approval(oid="c" * 40)]), "reviewer qa", "review"),
    "self_approval": (lambda f: (f.base.update({".shipquick/roles.yml": ROLES.replace("  - qa", "  - qa\n  - dev")}),
                                 f.pr.update(reviews=[approval(login="dev")])), "reviewer qa, dev", "review"),
    "no_verdict": (lambda f: f.pr.update(reviews=[approval("Not checked: none")]), "reviewer qa", "Verdict"),
    "changes": (lambda f: f.pr.update(reviews=[approval(), approval(login="boss", state="CHANGES_REQUESTED")]), "author dev", "boss asks"),
    "shipquick_file": (lambda f: setattr(f, "files", [{"filename": ".shipquick/mode"}]), "owner boss", "merge by hand"),
    "no_not_checked": (lambda f: f.pr.update(reviews=[approval("Verdict: ok")]), "reviewer qa", "Not checked"),
    "contract": (lambda f: f.rc.update({"check_gate_contract.py": 1}), "maintainer", "not trusted"),
    "merge_gate_off": (lambda f: f.rc.update({"features.py": 1}), "owner boss", "merge gate is off"),
    "no_closes": (lambda f: f.pr.update(body="no link"), "author dev", "link"),
    "not_a_coder": (lambda f: f.pr.update(author={"login": "stranger"}), "owner boss", "not a coder"),
    "waiting": (lambda f: f.pr["statusCheckRollup"].__setitem__(0, row("test", "")), "author dev", "still running"),
    "manual": (lambda f: setattr(f, "mode", "manual"), "owner boss", "mode is manual"),
    "semi": (lambda f: setattr(f, "mode", "semi"), "owner boss", "mode is semi"),
    "short_second": (lambda f: (protect(f, yes(0)), f.pr.update(reviews=[approval(SECOND + "Second review: xxxxxxxxxxxx\n" + yes(0))])),
                     "reviewer qa", "Second review"),
    "no_second": (lambda f: (protect(f), f.pr.update(reviews=[approval(SECOND + yes(0))])), "reviewer qa", "Second review"),
    "old_yes": (lambda f: protect(f, yes(15)), "owner boss", "protected"),
    "future_yes": (lambda f: protect(f, yes(-1)), "owner boss", "protected"),
    "owner_old_head": (lambda f: (protect(f, approver=True), f.pr["reviews"].append(approval("", "own", "c" * 40))), "owner own", "approve"),
    "renamed_away": (lambda f: (protect(f), f.pr.update(reviews=[approval()]),
                                setattr(f, "files", [{"filename": "a.py", "previous_filename": "scripts/check_x.py"}])),
                     "owner boss", "protected"),
}


@pytest.mark.parametrize("rule", ONE_RULE)
def test_s667_one_broken_rule_gives_one_line(rule, capsys, monkeypatch):
    how, who, words = ONE_RULE[rule]
    fake = Fake(); how(fake)
    rc, out = status(fake, capsys, monkeypatch)
    [line] = blockers(out)
    assert rc == 1 and line.startswith(f"- {who}: ") and words in line, out


def test_s667_a_protected_pr_with_both_lines_is_ready(capsys, monkeypatch):
    fake = Fake(); protect(fake, yes(14))
    assert status(fake, capsys, monkeypatch)[0] == 0


def test_s667_an_unset_mode_is_unverified(capsys, monkeypatch):
    fake = Fake(); fake.mode, fake.rc = "", {"mode.sh": 3}
    assert status(fake, capsys, monkeypatch)[0] == 3


@pytest.mark.parametrize("reviews,who", [([], "reviewer qa"), ([APPROVE, approval(login="qa", state="CHANGES_REQUESTED")], "author dev")])
def test_s667_a_hand_merge_pr_still_needs_its_review_first(reviews, who, capsys, monkeypatch):
    fake = Fake(); fake.files, fake.pr["reviews"] = [{"filename": ".shipquick/mode"}], reviews
    [line] = blockers(status(fake, capsys, monkeypatch)[1])
    assert line.startswith(f"- {who}: "), line
