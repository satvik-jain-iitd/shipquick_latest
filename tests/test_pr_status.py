"""Story #667: one read-only command that names each blocker of a pull request and who acts."""
import base64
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

    def __call__(self, argv):
        self.calls.append(argv)
        line = " ".join(argv)
        done = lambda out="", rc=0, err="": CompletedProcess(argv, rc, out, err)
        if self.fail and self.fail in line:
            return done(rc=1, err="HTTP 502")
        if argv[0] != "gh":
            name = Path(argv[1]).name
            return done("why", self.rc.get(name, 0))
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
    fake.files, fake.pr["reviews"], fake.rc = [{"filename": path}], [], {"check_gate_contract.py": 1}
    rc, out = status(fake, capsys, monkeypatch)
    [line] = blockers(out)
    assert rc == 1 and line.startswith("- owner boss: ") and "merge by hand" in line and "approv" not in line, out
