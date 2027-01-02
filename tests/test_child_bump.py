"""Story #580: a dry-run planner that says which child needs a new kit pin. The fetch is a small fake; no network."""
import base64
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import adoption_scan as scan  # noqa: E402
import child_bump as cb  # noqa: E402

OLD = "a" * 40
NEW = "b" * 40
CALL = "repos/example-org/{}/contents/.github/workflows/shipquick-call.yml?ref=main"


def call_file(sha):
    return {"content": base64.b64encode(f"with:\n  shipquick_ref: {sha}\n".encode()).decode()}


def fake_fetch(pins):
    def fetch(path):
        for name, sha in pins.items():
            if path == f"repos/example-org/{name}":
                return {"default_branch": "main"}
            if path == CALL.format(name):
                return call_file(sha) if sha else None
        return None
    return fetch


def test_a_pin_that_differs_from_the_release_is_a_bump():
    rows = cb.plan([("example-org/child-a", OLD, "")], NEW)
    assert rows == [("example-org/child-a", "bump", f"{OLD} -> {NEW}")]


def test_a_pin_equal_to_the_release_is_current():
    assert cb.plan([("example-org/child-a", NEW, "")], NEW)[0][1] == "current"


def test_a_missing_or_empty_registry_exits_1(tmp_path, capsys):
    assert cb.run(str(tmp_path / "nope.md"), NEW, fake_fetch({})) == 1
    assert "nope.md" in capsys.readouterr().err
    empty = tmp_path / "children.md"
    empty.write_text("just prose\n")
    assert cb.run(str(empty), NEW, fake_fetch({})) == 1
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "child_bump.py"), "--release-sha", "xyz"], capture_output=True)
    assert r.returncode == 2


def test_the_planner_reuses_the_scan_reader_and_pin():
    src = (ROOT / "scripts" / "child_bump.py").read_text()
    assert "adoption_scan" in src and "read_children" in src and "read_pin" in src
    assert "re.compile" not in src and "CHILD_LINE" not in src
    assert scan.read_pin("example-org/child-a", fake_fetch({"child-a": OLD})) == (OLD, "")
    sha, why = scan.read_pin("example-org/child-b", fake_fetch({"child-b": None}))
    assert sha is None and "shipquick-call.yml" in why


def test_the_script_has_no_apply():
    src = (ROOT / "scripts" / "child_bump.py").read_text()
    assert "--apply" not in src and "write_text" not in src


def test_the_fixtures_use_made_up_names_only():
    import re
    text = Path(__file__).read_text()
    owners = re.findall(r"([\w.-]+)/child-[a-z]\b", text)
    assert owners and all(o.endswith("example-org") for o in owners)


def test_each_child_costs_two_reads_in_read_pin_and_in_check_child():
    import datetime
    calls = []
    inner = fake_fetch({"child-a": OLD})

    def counting(path):
        calls.append(path)
        return inner(path)

    scan.read_pin("example-org/child-a", counting)
    assert len(calls) == 2
    calls.clear()
    scan.check_child("example-org/child-a", counting, 14, datetime.datetime.now(datetime.timezone.utc))
    assert [c for c in calls if "contents" in c or c == "repos/example-org/child-a"] == calls[:2]
    assert calls[:2].count("repos/example-org/child-a") == 1 and len([c for c in calls if "shipquick-call.yml" in c]) == 1


WF = ROOT / ".github" / "workflows" / "child-bump-plan.yml"


def test_a_private_child_is_read_with_the_child_token(tmp_path):
    reg = tmp_path / "children.md"
    reg.write_text("example-org/child-a private\nexample-org/child-b\n")
    seen = []
    inner = fake_fetch({"child-a": OLD, "child-b": OLD})

    def fetch(path, token=None):
        seen.append((path, token))
        return inner(path)

    assert cb.run(str(reg), NEW, fetch, token="T0KEN") == 0
    assert seen and all(t == "T0KEN" for p, t in seen if "child-a" in p)
    assert all(t is None for p, t in seen if "child-b" in p)


def test_the_workflow_runs_the_planner_on_a_release_tag():
    text = WF.read_text()
    assert 'tags: ["v*"]' in text and "workflow_dispatch:" in text and "tag:" in text
    assert "timeout-minutes:" in text and "uses: actions/checkout@" in text
    assert "python3 scripts/child_bump.py --release-sha" in text
    assert "${{ inputs.tag" not in text.split("run:", 1)[1]  # the tag goes through env, never into script text
    assert "SHIPQUICK_CHILD_TOKEN: ${{ secrets.SHIPQUICK_CHILD_TOKEN }}" in text


def test_the_workflow_is_read_only_and_writes_nothing():
    text = WF.read_text()
    assert "permissions:\n  contents: read\n" in text and "write" not in text.replace("writes", "")
    for word in ("gh issue", "gh pr", "git push", "upload-artifact", "git branch"):
        assert word not in text


def test_the_workflow_fails_on_a_tag_with_no_commit():
    text = WF.read_text()
    assert 'git rev-parse --verify "refs/tags/$TAG^{commit}"' in text
    assert '-z "$TAG"' in text and "exit 1" in text
    assert "|| true" not in text and "continue-on-error" not in text


def test_the_workflow_step_keeps_the_planner_exit_code():
    text = WF.read_text()
    assert "set -o pipefail" in text and "GITHUB_STEP_SUMMARY" in text
    assert "|| true" not in text and "continue-on-error" not in text


def test_the_workflow_step_has_the_workflow_token_for_public_children():
    # without GH_TOKEN, gh cannot read any public child on a runner and every child is `unread`
    text = WF.read_text()
    assert "GH_TOKEN: ${{ github.token }}" in text.split("env:", 1)[1].split("run:", 1)[0]


KIT = "c" * 40


def repo(name, caller_pin=OLD, kit="", kit_pin=None, rules=None, protection=None):
    """API answers for one child. A value that is an Exception is raised; a path not listed is a 404 (None)."""
    base = f"repos/example-org/{name}"
    call = f"with:\n  shipquick_ref: {caller_pin}\n" + (f"  kit_branch: {kit}\n" if kit else "")
    out = {base: {"default_branch": "main"}, f"{base}/rules/branches/main": [] if rules is None else rules,
           f"{base}/branches/main/protection": {} if protection is None else protection}
    if caller_pin is not None:
        out[f"{base}/contents/.github/workflows/shipquick-call.yml?ref=main"] = {"content": base64.b64encode(call.encode()).decode()}
    if kit:
        out[f"{base}/branches/{kit}"] = {"name": kit}
        if kit_pin:
            out[f"{base}/contents/knowledge/shipquick_latest?ref={kit}"] = {"type": "submodule", "sha": kit_pin}
    return out


def plan_run(tmp_path, capsys, api, names=("child-a",)):
    reg = tmp_path / "children.md"
    reg.write_text("".join(f"example-org/{n}\n" for n in names))

    def fetch(path):
        got = api.get(path)
        if isinstance(got, Exception):
            raise got
        return got

    rc = cb.run(str(reg), NEW, fetch)
    return rc, capsys.readouterr()


def test_s672_each_active_target_has_its_own_line(tmp_path, capsys):
    rc, out = plan_run(tmp_path, capsys, repo("child-a", caller_pin=NEW, kit="documents", kit_pin=KIT))
    assert f"current: example-org/child-a@main: {NEW}" in out.out
    assert f"bump: example-org/child-a@documents: {KIT} -> {NEW}" in out.out
    assert out.out.splitlines()[0] == "summary: 1 bump, 1 current, 0 missing, 0 unread"


@pytest.mark.parametrize("api,line", [
    (repo("child-a", caller_pin=None), "missing: example-org/child-a@main: "),
    (repo("child-a", caller_pin="main"), "missing: example-org/child-a@main: "),
    (repo("child-a", caller_pin=NEW, kit="documents"), "missing: example-org/child-a@documents: "),
])
def test_s672_a_missing_caller_or_pin_is_never_current(api, line, tmp_path, capsys):
    out = plan_run(tmp_path, capsys, api)[1].out
    assert line in out and line.replace("missing", "current") not in out, out


@pytest.mark.parametrize("path,target", [
    ("", "default"), ("/contents/.github/workflows/shipquick-call.yml?ref=main", "main"),
    ("/branches/documents", "documents"), ("/contents/knowledge/shipquick_latest?ref=documents", "documents"),
])
def test_s672_an_unread_target_is_never_current_or_missing(path, target, tmp_path, capsys):
    api = repo("child-a", caller_pin=NEW, kit="documents", kit_pin=NEW)
    api["repos/example-org/child-a" + path] = cb.Unread("HTTP 502")
    out = plan_run(tmp_path, capsys, api)[1].out
    assert f"unread: example-org/child-a@{target}" in out, out
    assert f"current: example-org/child-a@{target}" not in out and "missing:" not in out
    assert "0 missing, 1 unread" in out.splitlines()[0]


def test_s672_a_kit_branch_that_is_not_there_is_unread(tmp_path, capsys):
    api = repo("child-a", caller_pin=NEW, kit="documents", kit_pin=NEW)
    del api["repos/example-org/child-a/branches/documents"]
    assert "unread: example-org/child-a@documents" in plan_run(tmp_path, capsys, api)[1].out


GATE_RULE = [{"type": "required_status_checks", "parameters": {"required_status_checks": [
    {"context": "shipquick-checks / gate", "integration_id": 15368}]}}]


@pytest.mark.parametrize("key,value,word", [
    (None, None, "not required"), ("rules/branches/main", cb.Unread("403"), "unknown"), ("rules/branches/main", None, "unknown"),
    ("branches/main/protection", cb.Unread("403"), "unknown"), ("branches/main/protection", None, "unknown"),
    ("rules/branches/main", GATE_RULE, "required"),
])
def test_s672_unreadable_gate_rules_are_unknown(key, value, word, tmp_path, capsys):
    api = repo("child-a")
    if key:
        api[f"repos/example-org/child-a/{key}"] = value
    assert f"[gate: {word}]" in plan_run(tmp_path, capsys, api)[1].out


def test_s672_unread_is_a_visible_warning_and_not_a_failure(tmp_path, capsys):
    rc, got = plan_run(tmp_path, capsys, {}, names=("child-a", "child-b"))
    assert rc == 0
    assert got.out.splitlines()[0] == "NOTHING READ. summary: 0 bump, 0 current, 0 missing, 2 unread"
    assert "::warning " in got.err and "2 unread" in got.err
    rc, got = plan_run(tmp_path, capsys, repo("child-a", caller_pin=NEW))
    assert rc == 0 and "::warning" not in got.err and "NOTHING" not in got.out


@pytest.mark.parametrize("stderr,expect", [("gh: Not Found (HTTP 404)", None), ("gh: Branch not protected (HTTP 404)", {}),
                                           ("gh: Forbidden (HTTP 403)", "raise")])
def test_s672_only_read_calls_with_the_right_token(stderr, expect, monkeypatch):
    seen = []

    def fake(argv, **kw):
        seen.append((argv, kw["env"].get("GH_TOKEN")))
        return subprocess.CompletedProcess(argv, 1, "", stderr)

    monkeypatch.setenv("GH_TOKEN", "OWN")
    monkeypatch.setattr(cb.subprocess, "run", fake)
    if expect == "raise":
        with pytest.raises(cb.Unread):
            cb.gh_read("repos/o/r", token="CHILD")
    else:
        assert cb.gh_read("repos/o/r", token="CHILD") == expect
    assert seen == [(["gh", "api", "repos/o/r"], "CHILD")]


def test_s672_a_private_child_without_a_token_is_unread_and_never_read(tmp_path, capsys):
    reg = tmp_path / "children.md"
    reg.write_text("example-org/child-a private\n")
    calls = []
    assert cb.run(str(reg), NEW, lambda path, token=None: calls.append(path)) == 0
    assert calls == []
    assert "unread: example-org/child-a@default: private, no token" in capsys.readouterr().out


def test_s672_a_broken_kit_branch_line_is_unread(tmp_path, capsys):
    out = plan_run(tmp_path, capsys, repo("child-a", caller_pin=NEW, kit="${{ vars.x }}"))[1].out
    assert "unread: example-org/child-a@kit: " in out


def test_s672_a_kit_branch_that_is_the_default_branch_gives_one_line(tmp_path, capsys):
    out = plan_run(tmp_path, capsys, repo("child-a", caller_pin=NEW, kit="main", kit_pin=NEW))[1].out
    assert out.count("example-org/child-a@main") == 1
    assert out.splitlines()[0] == "summary: 0 bump, 1 current, 0 missing, 0 unread"


def test_s672_a_folder_in_place_of_the_submodule_is_missing(tmp_path, capsys):
    api = repo("child-a", caller_pin=NEW, kit="documents")
    api["repos/example-org/child-a/contents/knowledge/shipquick_latest?ref=documents"] = {"type": "dir", "sha": NEW}
    assert "missing: example-org/child-a@documents: " in plan_run(tmp_path, capsys, api)[1].out


def test_s672_an_answer_that_is_not_json_is_unread(monkeypatch):
    monkeypatch.setattr(cb.subprocess, "run", lambda argv, **kw: subprocess.CompletedProcess(argv, 0, "<html>", ""))
    with pytest.raises(cb.Unread):
        cb.gh_read("repos/o/r")


def test_s672_classic_branch_protection_alone_makes_the_gate_required(tmp_path, capsys):
    classic = {"required_status_checks": {"checks": [{"context": "shipquick-checks / gate", "app_id": 15368}]}}
    assert "[gate: required]" in plan_run(tmp_path, capsys, repo("child-a", protection=classic))[1].out


def test_s672_missing_alone_warns_and_part_unread_is_not_nothing_read(tmp_path, capsys):
    got = plan_run(tmp_path, capsys, repo("child-a", caller_pin=None))[1]
    assert "::warning " in got.err and "1 missing" in got.err
    got = plan_run(tmp_path, capsys, repo("child-a", caller_pin=NEW), names=("child-a", "child-b"))[1]
    assert got.out.splitlines()[0] == "summary: 0 bump, 1 current, 0 missing, 1 unread"
