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
    issues = {"1": issue(labels=["epic"]), "2": {**issue(), "title": "Feature: A1"},
              "3": {**issue(), "url": "https://github.com/o/r/pull/3"}, "4": issue(labels=["bug"])}
    proc, calls = run(tmp_path, merged("Closes #1\nCloses #2\nCloses #3\nCloses #4", issues), "--yes")
    assert proc.returncode == 0 and closes(calls) == ["4"], proc.stdout + proc.stderr
    assert "feature" in proc.stdout and "pull request" in proc.stdout, proc.stdout


def test_s676_a_missing_issue_does_not_stop_the_others(tmp_path):
    proc, calls = run(tmp_path, merged("Closes #9\nCloses #4", {"4": issue()}), "--yes")
    assert proc.returncode == 1 and "closure pending: #9" in proc.stderr and closes(calls) == ["4"], proc.stderr
