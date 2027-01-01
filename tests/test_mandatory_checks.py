"""Story #650: one per-branch list of jobs that must be green, read from a trusted revision. No network."""
import json

import pytest

from test_gate_contract import (BASE, CALL, CHECKS, CHILD_GREEN, CI, FRAMEWORK, GREEN, KIT, PIN, REPO, SHA, child_files,
                                child_run, files, job, refused, run, verify)

P = ".shipquick/required-checks.json"


def policy(branches):
    return json.dumps({"version": 1, "branches": branches})


def with_policy(text, src=None):
    src = files() if src is None else src
    return {**src, (REPO, P, BASE): text, (REPO, P, SHA): text}


NEEDS_BROWSER = policy({"dev": {"jobs": ["gate", "browser"]}})


def test_s650_all_named_jobs_green_passes_and_no_policy_changes_nothing():
    assert verify([run()]) == 1
    assert verify([run()], [*GREEN, job("browser")], with_policy(NEEDS_BROWSER)) == 1
    matrix = [*GREEN, job("browser (webkit)"), job("browser (chromium)")]
    assert verify([run()], matrix, with_policy(policy({"dev": {"jobs": ["browser (webkit)", "browser (chromium)"]}}))) == 1
    assert verify([run()], GREEN, with_policy(policy({"dev": {"not_applicable": "docs only branch"}}))) == 1


@pytest.mark.parametrize("extra", [[], [job("browser", "skipped")], [job("browser", "failure")], [job("browser", "cancelled")]])
def test_s650_a_named_job_that_is_not_green_is_refused(extra):
    refused("browser", [run()], [*GREEN, *extra], with_policy(NEEDS_BROWSER))


def test_s650_a_named_job_green_only_on_an_older_attempt_is_refused():
    refused("not success", [run(), run(run_attempt=2, conclusion="failure")], [*GREEN, job("browser")], with_policy(NEEDS_BROWSER))


@pytest.mark.parametrize("text", ["", policy({"main": {"jobs": ["gate"]}}), "not json", "[]", policy({"dev": {}}),
                                  policy({"dev": {"jobs": []}}), policy({"dev": {"not_applicable": " "}}),
                                  policy({"dev": {"jobs": ["gate"], "skip": True}}),
                                  json.dumps({"version": 2, "branches": {"dev": {"jobs": ["gate"]}}})])
def test_s650_an_unlisted_branch_or_unreadable_policy_is_refused(text):
    refused("required-checks", [run()], GREEN, with_policy(text))


def test_s650_a_pull_request_cannot_change_its_own_requirement():
    refused("required-checks", [run()], [*GREEN, job("browser")], {**with_policy(NEEDS_BROWSER), (REPO, P, SHA): policy({"dev": {"jobs": ["gate"]}})})
    refused("required-checks", [run()], GREEN, {**files(), (REPO, P, SHA): NEEDS_BROWSER})
    rewritten = {**with_policy(NEEDS_BROWSER), (REPO, CI, SHA): FRAMEWORK.replace("if: always()", "if: false")}
    refused("changes ci.yml", [run()], [*GREEN, job("browser")], rewritten)


def test_s650_the_policy_cannot_pick_the_run_that_is_judged():
    """Review of PR #710: a `workflow` key let a run that drops the trusted jobs stand in. It is not supported."""
    own = ".github/workflows/product.yml"
    src = with_policy(policy({"dev": {"workflow": own, "jobs": ["browser"]}}))
    src |= {(REPO, own, BASE): "jobs:\n  browser:\n", (REPO, own, SHA): "jobs:\n  browser:\n"}
    refused("required-checks", [run(path=own)], [job("browser")], src)


@pytest.mark.parametrize("entry", [{"not_applicable": False}, {"not_applicable": 0}, {"not_applicable": []},
                                   {"not_applicable": True}, [], "", ["jobs"]])
def test_s650_an_entry_with_no_real_jobs_or_reason_is_refused(entry):
    refused("required-checks", [run()], GREEN, with_policy(policy({"dev": entry})))


@pytest.mark.parametrize("text", ["[" * 100000, '{"version": true, "branches": {"dev": {"jobs": ["gate"]}}}',
                                  '{"version": 1, "branches": {"dev": {"jobs": ["x"]}, "dev": {"jobs": ["gate"]}}}'], ids=["deep", "bool-version", "key-twice"])
def test_s650_a_strange_policy_file_is_refused(text):
    refused("required-checks", [run()], GREEN, with_policy(text))


def test_s650_a_name_in_brackets_does_not_stand_in_for_the_job():
    refused("browser", [run()], [*GREEN, job("browser (legacy)")], with_policy(NEEDS_BROWSER))


def test_s650_a_split_child_reads_the_policy_of_its_kit_branch():
    caller = (f"jobs:\n  shipquick-checks:\n    uses: {KIT}/.github/workflows/checks.yml@{PIN}\n"
              "    with:\n      kit_branch: documents\n")
    src = {**child_files(), (REPO, CALL, BASE): caller, (REPO, CALL, SHA): caller,
           (REPO, P, "documents"): policy({"dev": {"jobs": ["browser"]}})}
    refused("browser", [child_run()], CHILD_GREEN, src)
    assert verify([child_run()], [*CHILD_GREEN, job("browser")], src) == 1


def test_s650_a_split_child_refuses_a_policy_it_would_not_use():
    caller = (f"jobs:\n  shipquick-checks:\n    uses: {KIT}/.github/workflows/checks.yml@{PIN}\n"
              "    with:\n      kit_branch: documents\n")
    own = policy({"dev": {"jobs": ["browser"]}})
    src = {**child_files(), (REPO, CALL, BASE): caller, (REPO, CALL, SHA): caller, (REPO, P, BASE): own, (REPO, P, SHA): own}
    refused("required-checks", [child_run()], CHILD_GREEN, src)
