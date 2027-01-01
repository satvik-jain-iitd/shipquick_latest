"""Story #716: the kit's tests run in parallel in CI, and still fail the job when one fails."""
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

CI = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml"


def test_job():
    return yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]["test"]


def step(name):
    return next(s for s in test_job()["steps"] if s.get("name") == name)


def run_line():
    lines = [line.strip() for line in step("Run tests")["run"].splitlines() if line.strip().startswith("pytest")]
    assert len(lines) == 1, lines
    return lines[0]


def test_the_test_job_runs_the_whole_suite_with_workers():
    assert run_line() == "pytest -n 4 --dist worksteal --tb=short --durations=10"   # no path, no -k, no -m: nothing is left out
    install = step("Install dependencies")["run"]
    assert re.search(r"pytest-xdist==\d+\.\d+\.\d+ execnet==\d+\.\d+\.\d+", install), install


def test_a_failing_test_still_fails_the_parallel_run(tmp_path):
    job, run = test_job(), step("Run tests")
    assert not job.get("continue-on-error") and not run.get("continue-on-error") and "||" not in run["run"]
    pytest.importorskip("xdist", reason="CI installs pytest-xdist; install it to run this here")
    (tmp_path / "test_x.py").write_text("def test_ok():\n    pass\n\ndef test_bad():\n    assert False\n", encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "pytest", "-n", "2", "-p", "no:cacheprovider", str(tmp_path)],
                       cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 1 and "1 failed, 1 passed" in r.stdout, (r.stdout, r.stderr)
