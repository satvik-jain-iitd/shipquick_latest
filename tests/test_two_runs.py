"""Story #654: the ShipQuick run and the project's own run must both be authentic and green. No network."""
import json

import pytest

from test_gate_contract import (BASE, CALL, CHILD_GREEN, CI, KIT, REPO, SHA, child_files, child_run, job, refused, run,
                                verify)
from test_mandatory_checks import P, policy, with_policy

OWN = "on: pull_request\njobs:\n  browser:\n"


def two(entry=None):
    entry = entry or {"also": {"workflow": CI, "jobs": ["browser"]}}
    return with_policy(policy({"dev": entry}), child_files() | {(REPO, CI, BASE): OWN, (REPO, CI, SHA): OWN})


def product(**kw):
    return run(**{"id": 2, **kw})


def judge(runs, own=(job("browser"),), kit=CHILD_GREEN, src=None, **kw):
    jobs = {1: list(kit), 2: list(own)}
    from test_gate_contract import gc
    src = two() if src is None else src
    want = {"repo": REPO, "sha": SHA, "event": "pull_request", "pr": 7, "base_ref": "dev", "base_sha": BASE, **kw}
    return gc.verify(runs, lambda i, n: jobs.get(i, [job("browser")]), lambda r, p, ref: src.get((r, p, ref)),
                     changed=lambda: ["docs/x.md"], **want)


def no(match, *a, **kw):
    from test_gate_contract import gc
    with pytest.raises(gc.Refuse, match=match):
        judge(*a, **kw)


def test_s654_both_authentic_runs_pass():
    assert judge([child_run(), product()]) == 1
    assert judge([child_run()], kit=[*CHILD_GREEN, job("browser")], src=two({"jobs": ["browser"]})) == 1
    both = two({"jobs": ["shipquick-checks / gate"], "also": {"workflow": CI, "jobs": ["browser"]}})
    assert judge([child_run(), product()], src=both) == 1


@pytest.mark.parametrize("bad", [None, {"conclusion": "failure"}, {"conclusion": "cancelled"},
                                 {"status": "in_progress", "conclusion": None}, {"head_sha": "d" * 40},
                                 {"head_repository": {"full_name": "x/y"}}, {"event": "push"}, {"path": CI + "x"},
                                 {"pull_requests": []},
                                 {"pull_requests": [{"number": 8, "base": {"ref": "dev", "sha": BASE}}]},
                                 {"pull_requests": [{"number": 7, "base": {"ref": "main", "sha": BASE}}]},
                                 {"pull_requests": [{"number": 7, "base": {"ref": "dev", "sha": "e" * 40}}]}])
def test_s654_a_second_run_that_is_not_authentic_and_green_is_refused(bad):
    no("ci.yml|run 2", [child_run()] + ([] if bad is None else [product(**bad)]))


def test_s654_a_newer_failed_attempt_of_the_second_run_wins():
    no("not success", [child_run(), product(), product(run_attempt=2, conclusion="failure")])


@pytest.mark.parametrize("own", [[], [job("browser", "skipped")], [job("browser", "failure")],
                                 [job("browser"), job("lint", "failure")]])
def test_s654_a_job_that_is_not_green_in_the_second_run_is_refused(own):
    no("job ", [child_run(), product()], own=own)


def test_s654_a_job_of_the_same_name_in_another_run_cannot_stand_in():
    other = run(id=3, path=".github/workflows/other.yml", run_number=99)
    no("browser", [child_run(), product(), other], own=[job("build")], kit=[*CHILD_GREEN, job("browser")])


@pytest.mark.parametrize("path", [CI, CALL])
def test_s654_a_pull_request_cannot_change_either_workflow(path):
    src = two()
    src[(REPO, path, SHA)] = src[(REPO, path, BASE)] + "# changed\n"
    no("changes", [child_run(), product()], src=src)


@pytest.mark.parametrize("also", [{"workflow": CALL, "jobs": ["browser"]}, {"workflow": "../ci.yml", "jobs": ["browser"]},
                                  {"workflow": ".github/workflows/none.yml", "jobs": ["browser"]},
                                  {"workflow": CI, "jobs": []}, {"workflow": CI}, {"jobs": ["browser"]},
                                  {"workflow": CI, "jobs": ["browser"], "skip": True}, [], None])
def test_s654_a_weak_second_entry_is_refused(also):
    no("required-checks|none.yml", [child_run(), product()], src=two({"also": also}))


def test_s654_a_failed_or_missing_shipquick_run_is_refused_with_a_green_second_run():
    no("not success", [child_run(conclusion="failure"), product()])
    no("no shipquick-call.yml run", [product()])


def test_s654_a_second_workflow_outside_the_workflows_folder_is_refused():
    no("required-checks", [child_run(), product()], src=two({"also": {"workflow": "docs/x.yml", "jobs": ["browser"]}}))


def test_s654_an_uncalled_repo_cannot_name_its_own_run_twice():
    from test_gate_contract import files
    refused("second run", [run()], [job("gate")], with_policy(policy({"dev": {"also": {"workflow": CI, "jobs": ["gate"]}}}), files()))
