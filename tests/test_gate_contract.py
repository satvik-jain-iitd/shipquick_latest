"""Story SQ-CI-005A, D: one contract for "this commit is green", from synthetic GitHub API answers. No network."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("gc", ROOT / "scripts/check_gate_contract.py")
gc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gc)

REPO, SHA, BASE, PIN = "o/r", "a" * 40, "b" * 40, "c" * 40
KIT = gc.KIT
CI, CALL = ".github/workflows/ci.yml", ".github/workflows/shipquick-call.yml"
FRAMEWORK = """on: push
jobs:
  secret-scan:
    runs-on: x
  test:
    if: ${{ !(github.event_name == 'pull_request' && startsWith(github.base_ref, 'train/')) }}
    strategy:
      matrix:
        python-version: ["3.12"]
  ui:
    if: ${{ !(github.event_name == 'pull_request' && startsWith(github.base_ref, 'train/')) && needs.ui-changes.outputs.ios != 'false' }}
  roles:
    if: github.event_name == 'pull_request'
  uat:
    if: github.event_name == 'pull_request' && github.base_ref == 'main'
  odd:
    if: env.SKIP_ME != '1'
  gate:
    name: ${{ 'gate' }}
    if: always()
"""
CHECKS = """on: workflow_call
jobs:
  adoption:
    runs-on: x
  features:
    if: github.event_name == 'pull_request'
  story:
    if: github.event_name == 'pull_request' && needs.features.result == 'success' && fromJSON(needs.features.outputs.flags)['story']
  secret-scan:
    if: github.event_name == 'pull_request'
  gate:
    name: gate
    if: always()
"""
CALLER = f"jobs:\n  shipquick-checks:\n    uses: {KIT}/.github/workflows/checks.yml@{PIN}\n"


def run(**kw):
    return {"id": 1, "path": CI, "head_sha": SHA, "head_repository": {"full_name": REPO}, "event": "pull_request",
            "head_branch": "feat/x", "pull_requests": [{"number": 7, "base": {"ref": "dev", "sha": BASE}}],
            "run_number": 5, "run_attempt": 1, "status": "completed", "conclusion": "success", **kw}


def job(name, conclusion="success", status="completed"):
    return {"name": name, "status": status, "conclusion": conclusion}


GREEN = [job("secret-scan"), job("test (3.12)"), job("ui", "skipped"), job("roles"), job("uat", "skipped"), job("odd"), job("gate")]
CHILD_GREEN = [job("shipquick-checks / " + n)
               for n in ("adoption", "features", "story", "secret-scan", "gate")]


MAP = (ROOT / "scripts/change_map.json").read_text(encoding="utf-8")
FLAGS = ".shipquick/features.json"
STORY_OFF = '{"features": {"story": {"on": false}}}'


def files(extra=()):
    return {(REPO, "scripts/change_map.json", BASE): MAP, (REPO, "scripts/change_map.json", SHA): MAP, (REPO, CI, BASE): FRAMEWORK, (REPO, CI, SHA): FRAMEWORK, **dict(extra)}


def child_files(**kw):
    return {(REPO, CALL, BASE): CALLER, (REPO, CALL, SHA): CALLER,
            (KIT, ".github/workflows/checks.yml", PIN): CHECKS, **kw}


def child_run(**kw):
    ref = [{"path": f"{KIT}/.github/workflows/checks.yml@{PIN}", "sha": PIN}]
    return run(**{"path": CALL, "referenced_workflows": ref, **kw})


def verify(runs, jobs=GREEN, src=None, changed=("docs/x.md",), **kw):
    src = files() if src is None else src
    want = {"repo": REPO, "sha": SHA, "event": "pull_request", "pr": 7, "base_ref": "dev", "base_sha": BASE, **kw}
    return gc.verify(runs, lambda i, n: list(jobs), lambda repo, path, ref: src.get((repo, path, ref)),
                     changed=lambda: list(changed), **want)


def refused(match, *args, **kw):
    with pytest.raises(gc.Refuse, match=match):
        verify(*args, **kw)


def swap(jobs, name, new):
    return [new if j["name"] == name else j for j in jobs if new or j["name"] != name]


def test_the_trusted_green_run_passes_with_change_map_skips():
    assert verify([run()]) == 1


@pytest.mark.parametrize("bad", [{"path": ".github/workflows/other.yml"}, {"head_sha": "d" * 40},
                                 {"head_repository": {"full_name": "fork/r"}}, {"head_repository": None},
                                 {"event": "workflow_dispatch"}, {"pull_requests": []},
                                 {"pull_requests": [{"number": 8, "base": {"ref": "dev", "sha": BASE}}]}])
def test_a_green_run_that_is_not_the_trusted_one_does_not_count(bad):
    refused("no ci.yml run", [run(**bad)])


@pytest.mark.parametrize("base", [{"ref": "main", "sha": BASE}, {"ref": "dev", "sha": "d" * 40}])
def test_a_run_for_another_baseline_does_not_count(base):
    refused("no ci.yml run", [run(pull_requests=[{"number": 7, "base": base}])])


def test_the_newest_run_and_attempt_decide():
    refused("failure", [run(), run(id=2, run_number=6, conclusion="failure")])
    refused("in_progress", [run(), run(run_attempt=2, status="in_progress", conclusion=None)])


@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "skipped", "neutral", None])
def test_a_run_that_is_not_success_refuses(conclusion):
    refused("not success", [run(conclusion=conclusion)])


@pytest.mark.parametrize("name", ["secret-scan", "test (3.12)", "ui", "gate"])
def test_every_job_of_the_trusted_workflow_must_be_there(name):
    refused("missing", [run()], swap(GREEN, name, None))


@pytest.mark.parametrize("name,conclusion", [("secret-scan", "skipped"), ("test (3.12)", "skipped"), ("gate", "skipped"),
                                             ("ui", "neutral"), ("ui", "failure"), ("ui", "cancelled")])
def test_only_a_conditional_job_may_skip_and_nothing_is_neutral(name, conclusion):
    refused(name.split()[0], [run()], swap(GREEN, name, job(name, conclusion)))


def test_a_skipped_required_pr_check_refuses():
    refused("roles is skipped", [run()], swap(GREEN, "roles", job("roles", "skipped")))


def test_a_condition_the_contract_does_not_know_must_run():
    refused("odd is skipped", [run()], swap(GREEN, "odd", job("odd", "skipped")))


def test_a_main_only_job_must_run_on_a_pr_into_main():
    refused("uat is skipped", [run(pull_requests=[{"number": 7, "base": {"ref": "main", "sha": BASE}}])], base_ref="main")


@pytest.mark.parametrize("path", ["ui/ios/A.swift", "design/tokens.json", "nobody/names.this", "scripts/change_map.json"])
def test_a_phone_job_must_run_when_the_change_map_turns_its_area_on(path):
    refused("ui is skipped", [run()], changed=[path])


def test_an_unreadable_change_map_means_every_area_runs():
    src = files()
    del src[(REPO, "scripts/change_map.json", BASE)]
    refused("ui is skipped", [run()], src=src)


def test_a_child_job_whose_feature_is_on_cannot_skip():
    n = "shipquick-checks / story"
    refused("story is skipped", [child_run()], swap(CHILD_GREEN, n, job(n, "skipped")), child_files())


def test_a_child_job_whose_feature_is_off_on_the_base_may_skip():
    n = "shipquick-checks / story"
    assert verify([child_run()], swap(CHILD_GREEN, n, job(n, "skipped")), child_files() | {(REPO, FLAGS, BASE): STORY_OFF}) == 1


def test_a_pr_that_turns_a_feature_off_in_its_own_head_gains_nothing():
    n = "shipquick-checks / story"
    refused("story is skipped", [child_run()], swap(CHILD_GREEN, n, job(n, "skipped")), child_files() | {(REPO, FLAGS, SHA): STORY_OFF})


def test_a_pr_that_changes_the_workflow_cannot_set_its_own_rules():
    refused("changes", [run()], src=files([((REPO, CI, SHA), FRAMEWORK.replace("  secret-scan:\n", "  nothing:\n"))]))


def test_an_unreadable_trusted_workflow_refuses():
    refused("cannot read", [run()], src={})


def test_a_child_passes_with_its_pinned_kit():
    assert verify([child_run()], CHILD_GREEN, child_files()) == 1


@pytest.mark.parametrize("referenced", [None, [], [{"path": f"{KIT}/.github/workflows/checks.yml@{'d' * 40}", "sha": "d" * 40}]])
def test_a_child_run_that_did_not_use_the_pinned_kit_refuses(referenced):
    refused("pinned", [child_run(referenced_workflows=referenced)], CHILD_GREEN, child_files())


def test_a_child_that_calls_another_repo_refuses():
    other = CALLER.replace(KIT, "evil/kit")
    refused("expected", [child_run()], CHILD_GREEN, child_files(**{}) | {(REPO, CALL, BASE): other, (REPO, CALL, SHA): other})


@pytest.mark.parametrize("name", ["secret-scan", "features", "adoption"])
def test_a_child_mandatory_job_cannot_skip(name):
    n = "shipquick-checks / " + name
    refused(name, [child_run()], swap(CHILD_GREEN, n, job(n, "skipped")), child_files())


def test_a_child_missing_its_scan_refuses():
    refused("missing", [child_run()], swap(CHILD_GREEN, "shipquick-checks / secret-scan", None), child_files())


def test_a_release_takes_only_the_push_run_on_main():
    push = run(event="push", head_branch="main", pull_requests=[])
    kw = {"event": "push", "branch": "main", "pr": None, "base_ref": None, "base_sha": None}
    assert verify([push], **kw) == 1
    refused("no ci.yml run", [run()], **kw)
    refused("no ci.yml run", [run(event="push", head_branch="dev")], **kw)


def test_the_kits_own_caller_template_does_not_make_it_a_child():
    assert not gc.caller_pin((ROOT / CALL).read_text(encoding="utf-8"))


@pytest.mark.parametrize("wf", ["ci.yml", "checks.yml"])
def test_the_real_workflows_parse_with_their_mandatory_jobs(wf):
    jobs = dict(gc.jobs_of_workflow((ROOT / ".github/workflows" / wf).read_text(encoding="utf-8")))
    assert jobs["secret-scan"] == (gc.PR if wf == "checks.yml" else "") and "gate" in jobs


def test_an_unreadable_api_refuses(monkeypatch):
    class R:
        returncode, stdout, stderr = 1, "", "rate limited"
    monkeypatch.setattr(gc.subprocess, "run", lambda *a, **k: R())
    assert gc.main(["--repo", REPO, "--sha", SHA, "--event", "pull_request", "--pr", "7", "--base-ref", "dev", "--base-sha", BASE]) == 1


@pytest.mark.parametrize("wf", ["ci.yml", "checks.yml"])
def test_every_condition_of_the_real_workflows_is_known(wf):
    """With everything off (a push, no area, no feature) each conditional job may skip, so no real condition is unknown."""
    for job, cond in gc.jobs_of_workflow((ROOT / ".github/workflows" / wf).read_text(encoding="utf-8")):
        if cond not in ("", "always()"):
            assert gc.may_skip(cond, event="pull_request" if "train/" in cond else "push", base_ref="train/x",
                               area_on=lambda a: False, flag_on=lambda f: False), (job, cond)


@pytest.mark.parametrize("line", ["  scan:   # note", '  "scan":', "  scan: {runs-on: x}"])
def test_a_job_line_the_reader_cannot_take_refuses(line):
    with pytest.raises(gc.Refuse, match="cannot read the job"):
        gc.jobs_of_workflow(f"on: push\njobs:\n  build:\n    runs-on: x\n{line}\n    runs-on: x\n")


@pytest.mark.parametrize("cond", [f"{gc.PR} || always() && {gc.MAIN}", f"{gc.HEAVY} || always()"])
def test_a_condition_with_or_never_allows_a_skip(cond):
    base = "train/x" if cond.startswith(gc.HEAVY) else "dev"
    assert not gc.may_skip(cond, event="pull_request", base_ref=base, area_on=lambda a: True, flag_on=lambda f: True)
