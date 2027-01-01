"""Story #676: close only the linked work items, and say what is still pending."""
from test_close_linked_issues import issue, run


def merged(body, issues, **extra):
    return {"default": "main", "pr": {"number": 7, "state": "MERGED", "baseRefName": "dev", "body": body},
            "issues": issues, **extra}


def closes(calls):
    return [c.split()[2] for c in calls.splitlines() if c.startswith("issue close")]


def test_s676_a_failed_close_is_reported_pending_and_the_retry_closes_once(tmp_path):
    fx = merged("Closes #39\nCloses #50", {"39": issue(), "50": issue()}, fail_once="39")
    proc, calls = run(tmp_path, fx, "--yes")
    assert proc.returncode == 1 and "closure pending: #39" in proc.stderr, proc.stdout + proc.stderr
    assert closes(calls) == ["39", "50"]
    fx["issues"]["50"] = issue("CLOSED")
    proc, calls = run(tmp_path, fx, "--yes")
    assert proc.returncode == 0 and closes(calls) == ["39"], proc.stderr


def test_s676_epics_features_and_pull_requests_are_never_closed(tmp_path):
    issues = {"1": issue(labels=["Epic"]), "2": {**issue(), "title": "feature: A1"}, "3": {**issue(), "title": "[Feature] A2"},
              "4": issue(labels=["Feature"]), "5": {**issue(), "url": "https://github.com/o/r/pull/5"},
              "6": {**issue(labels=["bug"]), "url": "https://github.com/o/pull/issues/6"}}   # a repo named `pull`
    proc, calls = run(tmp_path, merged("\n".join(f"Closes #{n}" for n in issues), issues), "--yes")
    assert proc.returncode == 0 and closes(calls) == ["6"], proc.stdout + proc.stderr
    assert "feature" in proc.stdout and "pull request" in proc.stdout, proc.stdout


def test_s676_a_dry_run_with_an_unreadable_link_closes_nothing(tmp_path):
    proc, calls = run(tmp_path, merged("Closes #9\nCloses #4", {"4": issue()}))
    assert proc.returncode == 1 and closes(calls) == [] and "closure pending: #9" in proc.stderr, proc.stderr


def test_s676_a_missing_issue_does_not_stop_the_others(tmp_path):
    proc, calls = run(tmp_path, merged("Closes #9\nCloses #4", {"4": issue()}), "--yes")
    assert proc.returncode == 1 and "closure pending: #9" in proc.stderr and closes(calls) == ["4"], proc.stderr
