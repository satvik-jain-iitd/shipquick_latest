"""Story SQ-CI-005A: one contract for "this commit is green", from synthetic GitHub API answers. No network."""
import importlib.util
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("gc", Path(__file__).resolve().parents[1] / "scripts/check_gate_contract.py")
gc = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(gc)

REPO, SHA, CI = "o/r", "a" * 40, ".github/workflows/ci.yml"


def run(**kw):
    return {"id": 1, "path": CI, "head_sha": SHA, "head_repository": {"full_name": REPO}, "event": "pull_request",
            "head_branch": "feat/x", "pull_requests": [{"number": 7}], "run_number": 5, "run_attempt": 1,
            "status": "completed", "conclusion": "success", **kw}


def job(name="gate", conclusion="success", status="completed"):
    return {"name": name, "status": status, "conclusion": conclusion}


def verify(runs, jobs=(job(), job("test"), job("ui", "skipped")), **kw):
    want = {"repo": REPO, "sha": SHA, "event": "pull_request", "pr": 7, **kw}
    return gc.verify(runs, lambda run_id, attempt: list(jobs), **want)


def refused(match, *args, **kw):
    with pytest.raises(gc.Refuse, match=match):
        verify(*args, **kw)


def test_the_trusted_green_run_passes_with_change_map_skips():
    assert verify([run()]) == 1


def test_no_run_refuses():
    refused("no ci.yml run", [])


@pytest.mark.parametrize("bad", [{"path": ".github/workflows/other.yml"}, {"head_sha": "b" * 40},
                                 {"head_repository": {"full_name": "fork/r"}}, {"head_repository": None},
                                 {"event": "workflow_dispatch"}, {"pull_requests": []}, {"pull_requests": [{"number": 8}]}])
def test_a_green_run_that_is_not_the_trusted_one_does_not_count(bad):
    refused("no ci.yml run", [run(**bad)])


def test_the_newest_run_decides():
    refused("failure", [run(), run(id=2, run_number=6, conclusion="failure")])


def test_the_newest_attempt_decides():
    refused("in_progress", [run(), run(run_attempt=2, status="in_progress", conclusion=None)])


@pytest.mark.parametrize("conclusion", ["failure", "cancelled", "skipped", "neutral", None])
def test_a_run_that_is_not_success_refuses(conclusion):
    refused("not success", [run(conclusion=conclusion)])


def test_no_jobs_refuses():
    refused("no jobs", [run()], jobs=())


@pytest.mark.parametrize("jobs", [(job("test"),), (job("test"), job("gate", "skipped")), (job(), job()),
                                  (job("shipquick-checks / gate"),)])
def test_the_gate_job_must_be_there_once_and_green(jobs):
    refused("gate", [run()], jobs=jobs)


@pytest.mark.parametrize("bad", [job("test", "failure"), job("test", "cancelled"), job("test", None, "queued")])
def test_every_job_must_be_done_and_not_red(bad):
    refused("test", [run()], jobs=(job(), bad))


def test_a_child_is_judged_by_its_caller_workflow_and_gate_name():
    caller = ".github/workflows/shipquick-call.yml"
    assert verify([run(path=caller)], jobs=(job("shipquick-checks / gate"),), child=True) == 1
    refused("no shipquick-call.yml run", [run()], child=True)


def test_a_release_takes_only_the_push_run_on_main():
    push = run(event="push", head_branch="main", pull_requests=[])
    assert verify([push], event="push", branch="main", pr=None) == 1
    refused("no ci.yml run", [run()], event="push", branch="main", pr=None)
    refused("no ci.yml run", [run(event="push", head_branch="dev")], event="push", branch="main", pr=None)


def test_an_unreadable_api_refuses(monkeypatch):
    class R:
        returncode, stdout = 1, ""
    monkeypatch.setattr(gc.subprocess, "run", lambda *a, **k: R())
    assert gc.main(["--repo", REPO, "--sha", SHA, "--event", "pull_request", "--pr", "7"]) == 1


ROOT = Path(__file__).resolve().parents[1]
CHILD_CALLER = "jobs:\n  shipquick-checks:\n    uses: satvik-jain-iitd/shipquick_latest/.github/workflows/checks.yml@" + "c" * 40 + " # v0.16.0\n"


def test_the_kits_own_caller_template_does_not_make_it_a_child():
    assert not gc.is_child((ROOT / ".github/workflows/shipquick-call.yml").read_text(encoding="utf-8"))


def test_a_caller_that_uses_the_kit_from_another_repo_is_a_child():
    assert gc.is_child(CHILD_CALLER) and not gc.is_child("") and not gc.is_child("# uses: o/r/.github/workflows/checks.yml@x\n")
