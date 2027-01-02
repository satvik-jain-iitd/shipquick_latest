"""Story #716: the kit's tests run in parallel in CI, and still fail the job when one fails."""
import re
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

CI = Path(__file__).resolve().parent.parent / ".github" / "workflows" / "ci.yml"


def ci_test_job():
    return yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]["test"]


def step(name):
    return next(s for s in ci_test_job()["steps"] if s.get("name") == name)


def pytest_lines():
    return [line.strip() for line in step("Run tests")["run"].splitlines() if line.strip().startswith("pytest")]


def test_the_test_job_runs_the_whole_suite_with_workers():
    base = "pytest -n 4 --dist worksteal --tb=short --durations=10"   # no -k, no -m: nothing is left out
    assert pytest_lines() == [base + ' "${one[@]}"', base + ' "${one[@]/#/--ignore=}"']
    install = step("Install dependencies")["run"]
    assert re.search(r"pytest-xdist==\d+\.\d+\.\d+ execnet==\d+\.\d+\.\d+", install), install


def test_an_unknown_shard_fails_the_step():
    lines = [line.strip() for line in step("Run tests")["run"].splitlines()]
    branches = [line for line in lines if line.startswith(("if ", "elif ", "else", "exit "))]
    assert branches == ['if [ "$SHARD" = 1 ]; then', 'elif [ "$SHARD" = 2 ]; then', "else", "exit 1"]


def test_the_two_shards_cover_every_test_file_once():
    """Shard 1 is the list in ci.yml; shard 2 ignores exactly that list, so the two make the whole suite."""
    root = CI.parents[2]
    listed = step("Run tests")["env"]["SHARD1"].split()
    every = {f"tests/{p.relative_to(root / 'tests').as_posix()}" for p in (root / "tests").rglob("test_*.py")}
    assert listed and len(listed) == len(set(listed)), "shard 1 is empty or names a file twice"
    assert set(listed) <= every, sorted(set(listed) - every)   # test files only, and each one is there
    assert every - set(listed), "shard 2 has nothing to run"
    job = ci_test_job()
    assert job["strategy"]["matrix"]["shard"] == [1, 2] and job["strategy"]["fail-fast"] is False
    assert step("Run tests")["env"]["SHARD"] == "${{ matrix.shard }}" and "if" not in step("Run tests")


def test_a_failing_test_still_fails_the_parallel_run(tmp_path):
    job, run = ci_test_job(), step("Run tests")
    assert not job.get("continue-on-error") and not run.get("continue-on-error") and "||" not in run["run"]
    assert "test" in yaml.safe_load(CI.read_text(encoding="utf-8"))["jobs"]["gate"]["needs"]
    pytest.importorskip("xdist", reason="CI installs pytest-xdist; install it to run this here")
    (tmp_path / "test_x.py").write_text("def test_ok():\n    pass\n\ndef test_bad():\n    assert False\n", encoding="utf-8")
    r = subprocess.run([sys.executable, "-m", "pytest", "-n", "2", "-p", "no:cacheprovider", str(tmp_path)],
                       cwd=tmp_path, capture_output=True, text=True)
    assert r.returncode == 1 and "1 failed, 1 passed" in r.stdout, (r.stdout, r.stderr)


def test_three_run_times_are_recorded():
    """AC-3 is proven on GitHub; this keeps the record from going missing or saying something else."""
    text = (CI.parents[2] / "docs" / "research" / "ci-parallel-times.md").read_text(encoding="utf-8")
    rows = [[int(n) for n in m] for m in re.findall(r"^\| (\d) \| (\d+) \| (\d+) \| (\d+) \|$", text, re.M)]
    assert len(rows) == 3 and all(wait == max(one, two) <= 188 for _, one, two, wait in rows), rows
