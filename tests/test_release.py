"""Story #324 (A6): scripts/release.sh tags vX.Y.Z only when the notes, the gate and the tag all agree.
Real git in throwaway repos with a bare origin; gh is a fake on PATH that serves check runs for one sha."""
import json
import os
import shlex
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RELEASE = ROOT / "scripts" / "release.sh"
TAG = "v1.2.3"
REPO = "satvik-jain-iitd/shipquick_latest"

FAKE_GH = """#!/usr/bin/env bash
echo "$*" >> "$FAKE_GH_LOG"
case "$*" in
  *"/contents/.github/workflows/shipquick-call.yml?"*) [ -f .github/workflows/shipquick-call.yml ] && { cat .github/workflows/shipquick-call.yml; exit 0; }; echo "HTTP 404" >&2; exit 1 ;;
  *"/contents/.github/workflows/ci.yml?"*) printf 'on: push\\njobs:\\n  gate:\\n    if: always()\\n' ;;
  *"/contents/.shipquick/required-checks.json?"*) echo "HTTP 404" >&2; exit 1 ;;   # story #650: no policy
  *"/contents/.github/workflows/checks.yml?"*) printf 'on: workflow_call\\njobs:\\n  gate:\\n    name: gate\\n' ;;
  *"/check-runs"*) echo '{"check_runs":[{"id":9,"name":"gate","conclusion":"success"}]}' ;;   # any workflow can post one
  *"/jobs"*) jq -c '.jobs[]' "$FAKE_GH_JSON" ;;
  *"actions/runs?head_sha=$FAKE_GH_SHA&"*) jq -c --arg sha "$FAKE_GH_SHA" '.workflow_runs[] | .head_sha = $sha' "$FAKE_GH_JSON" ;;
  *"actions/runs?"*) ;;
  *) echo "fake gh: unexpected $*" >&2; exit 1 ;;
esac
"""


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def check_runs(*runs, **run):
    """One push run of ci.yml on main, with the given jobs."""
    jobs = [{"name": n, "status": s, "conclusion": c} for n, s, c in runs]
    green = all(j["conclusion"] == "success" for j in jobs)
    status = "completed" if all(j["status"] == "completed" for j in jobs) else "in_progress"
    one = {"id": 1, "path": ".github/workflows/ci.yml", "head_repository": {"full_name": REPO}, "event": "push",
           "head_branch": "main", "pull_requests": [], "run_number": 1, "run_attempt": 1, "status": status,
           "conclusion": ("success" if green else "failure") if status == "completed" else None, **run}
    return json.dumps({"workflow_runs": [one] if jobs else [], "jobs": jobs})


@pytest.fixture
def world(tmp_path):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "dev", str(origin)], check=True)
    work = tmp_path / "work"
    subprocess.run(["git", "init", "-q", "-b", "dev", str(work)], check=True)
    git(work, "config", "user.email", "test@example.com")
    git(work, "config", "user.name", "Test")
    git(work, "remote", "add", "origin", str(origin))
    (work / "docs").mkdir()
    (work / "docs" / f"RELEASE_NOTES_{TAG}.md").write_text(f"# ShipQuick {TAG} (10 Nov 2026)\n\nNotes.\n\n## Rollback\n\nPin the last tag.\n", encoding="utf-8")
    (work / "docs" / "demos").mkdir()
    (work / "docs" / "demos" / f"{TAG}.md").write_text("demo\n", encoding="utf-8")
    (work / ".shipquick").mkdir()
    (work / ".shipquick" / "release-repo").write_text(f"{REPO}\n", encoding="utf-8")
    (work / "app.txt").write_text("v1\n", encoding="utf-8")
    git(work, "add", ".")
    git(work, "commit", "-q", "-m", "feat: first")
    old = git(work, "rev-parse", "HEAD")
    (work / "app.txt").write_text("v2\n", encoding="utf-8")
    git(work, "commit", "-qam", "feat: second")
    git(work, "push", "-q", "origin", "dev", "dev:main")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    gh = bin_dir / "gh"
    gh.write_text(FAKE_GH, encoding="utf-8")
    gh.chmod(0o755)
    checks = tmp_path / "checks.json"
    checks.write_text(check_runs(("gate", "completed", "success")), encoding="utf-8")
    log = tmp_path / "gh.log"
    log.write_text("", encoding="utf-8")
    git(work, "remote", "set-url", "origin", f"https://github.com/{REPO}.git")
    w = {"work": work, "origin": origin, "old": old, "bin": bin_dir, "checks": checks, "log": log,
            "head": git(work, "rev-parse", "HEAD")}
    w["ls_log"] = offline_origin(w)
    return w


def run(w, *args, sha=None, checks=None, repo=REPO):
    env = dict(os.environ)
    env.update({"PATH": f"{w['bin']}{os.pathsep}{env['PATH']}", "FAKE_GH_LOG": str(w["log"]),
                "FAKE_GH_JSON": str(checks or w["checks"]), "FAKE_GH_SHA": sha or w["head"]})
    if repo:
        env["RELEASE_REPO"] = repo
    else:
        env.pop("RELEASE_REPO", None)
    return subprocess.run(["bash", str(RELEASE), *args], cwd=w["work"], capture_output=True, text=True, env=env)


def commit_and_push(w):
    git(w["work"], "add", "-A")
    git(w["work"], "commit", "-qm", "chore: more")
    git(w["work"], "push", "-q", str(w["origin"]), "dev", "dev:main")
    w["head"] = git(w["work"], "rev-parse", "HEAD")


def no_tag_anywhere(w):
    assert git(w["work"], "tag", "-l", TAG) == ""
    assert git(w["origin"], "tag", "-l", TAG) == ""


def test_s324_a_green_gate_on_head_dry_run_prints_the_plan_and_tags_nothing(world):
    r = run(world, TAG, "--dry-run")
    assert r.returncode == 0, r.stderr
    assert f"would tag {TAG} at {world['head']}" in r.stdout
    no_tag_anywhere(world)


def test_s324_a_green_gate_on_head_tags_annotated_at_head_and_pushes_the_tag(world):
    r = run(world, TAG)
    assert r.returncode == 0, r.stderr
    assert git(world["work"], "cat-file", "-t", f"refs/tags/{TAG}") == "tag"
    assert git(world["work"], "rev-parse", f"{TAG}^{{commit}}") == world["head"]
    assert f"refs/tags/{TAG}" in git(world["origin"], "show-ref")


def offline_origin(w):
    """A `git` on PATH that answers `ls-remote origin` from the local bare repo, so a github.com origin needs no network
    and no login. Every other git call is the real git, so `remote get-url origin` still says the github.com URL."""
    log = w["bin"].parent / "ls-remote.log"
    shim = w["bin"] / "git"
    shim.write_text(f'''#!/usr/bin/env bash
if [ "$1" = ls-remote ] || [ "$1" = push ]; then
  echo "$*" >> {shlex.quote(str(log))}
  args=()
  for a in "$@"; do [ "$a" = origin ] && a={shlex.quote(str(w["origin"]))}; args+=("$a"); done
  set -- "${{args[@]}}"
fi
exec {shlex.quote(shutil.which("git"))} "$@"
''', encoding="utf-8")
    shim.chmod(0o755)
    return log


def test_s324_the_check_is_read_for_the_exact_head_sha_and_the_repo_comes_from_origin(world):
    log = world["ls_log"]
    git(world["work"], "remote", "set-url", "origin", "https://klickbae8yt-star@github.com/satvik-jain-iitd/shipquick_latest.git")
    r = run(world, TAG, "--dry-run", repo=None)
    assert r.returncode == 0, r.stderr
    assert f"repos/{REPO}/actions/runs?head_sha={world['head']}" in world["log"].read_text(encoding="utf-8")
    assert f"ls-remote --tags origin refs/tags/{TAG}" in log.read_text(encoding="utf-8").splitlines()


def test_s324_the_shipquick_checks_gate_name_also_counts(world):
    (world["work"] / ".github" / "workflows").mkdir(parents=True)
    (world["work"] / ".github" / "workflows" / "shipquick-call.yml").write_text(f"    uses: {REPO}/.github/workflows/checks.yml@{'c' * 40}\n", encoding="utf-8")   # a child
    commit_and_push(world)
    used = [{"path": f"{REPO}/.github/workflows/checks.yml@{'c' * 40}", "sha": "c" * 40}]
    world["checks"].write_text(check_runs(("shipquick-checks / gate", "completed", "success"), path=".github/workflows/shipquick-call.yml", referenced_workflows=used), encoding="utf-8")
    r = run(world, TAG, "--dry-run")
    assert r.returncode == 0, r.stderr


def test_s324_a_missing_notes_file_refuses_and_tags_nothing(world):
    (world["work"] / "docs" / f"RELEASE_NOTES_{TAG}.md").unlink()
    r = run(world, TAG)
    assert r.returncode == 1 and "does not exist" in r.stderr
    no_tag_anywhere(world)


def test_s324_a_notes_version_line_that_is_not_the_tag_refuses(world):
    (world["work"] / "docs" / f"RELEASE_NOTES_{TAG}.md").write_text("# ShipQuick v1.2.2 (9 Nov 2026)\n", encoding="utf-8")
    r = run(world, TAG)
    assert r.returncode == 1 and "version" in r.stderr and TAG in r.stderr
    no_tag_anywhere(world)


def test_s324_a_tag_that_exists_locally_refuses(world):
    git(world["work"], "tag", "-a", TAG, "-m", "old", world["old"])
    r = run(world, TAG)
    assert r.returncode == 1 and "already exists locally" in r.stderr
    assert git(world["origin"], "tag", "-l", TAG) == ""


def test_s324_a_tag_that_exists_only_on_origin_refuses(world):
    git(world["work"], "tag", "-a", TAG, "-m", "old", world["old"])
    git(world["work"], "push", "-q", str(world["origin"]), TAG)
    git(world["work"], "tag", "-d", TAG)
    r = run(world, TAG)
    assert r.returncode == 1 and "already exists on origin" in r.stderr


def test_s324_no_gate_check_on_head_refuses(world):
    world["checks"].write_text(check_runs(("ci", "completed", "success")), encoding="utf-8")
    r = run(world, TAG)
    assert r.returncode == 1 and "job gate is missing" in r.stderr
    no_tag_anywhere(world)


def test_s324_a_failed_gate_refuses_and_says_its_result(world):
    world["checks"].write_text(check_runs(("gate", "completed", "failure")), encoding="utf-8")
    r = run(world, TAG)
    assert r.returncode == 1 and "is failure, not success" in r.stderr
    no_tag_anywhere(world)


def test_s324_a_gate_still_running_refuses(world):
    world["checks"].write_text(check_runs(("gate", "in_progress", None)), encoding="utf-8")
    r = run(world, TAG)
    assert r.returncode == 1 and "is in_progress, not success" in r.stderr
    no_tag_anywhere(world)


def test_s324_a_green_gate_on_an_older_commit_does_not_count_for_head(world):
    r = run(world, TAG, sha=world["old"])
    assert r.returncode == 1 and "no ci.yml run" in r.stderr
    no_tag_anywhere(world)


def test_s324_a_version_that_is_not_vX_Y_Z_refuses_before_any_gh_call(world):
    r = run(world, "v1.2")
    assert r.returncode == 1 and "vX.Y.Z" in r.stderr
    assert world["log"].read_text(encoding="utf-8") == ""


def test_sq005_a_green_gate_from_another_workflow_does_not_release(world):
    checks = world["checks"].parent / "other.json"
    checks.write_text(check_runs(("gate", "completed", "success"), path=".github/workflows/other.yml"), encoding="utf-8")
    r = run(world, TAG, checks=checks)
    assert r.returncode == 1 and "no ci.yml run" in r.stderr, r.stderr
    no_tag_anywhere(world)


def test_sq005_a_pull_request_run_does_not_release(world):
    checks = world["checks"].parent / "pr.json"
    checks.write_text(check_runs(("gate", "completed", "success"), event="pull_request"), encoding="utf-8")
    assert run(world, TAG, checks=checks).returncode == 1
    no_tag_anywhere(world)


def test_sq005_the_kits_own_caller_template_does_not_block_its_release(world):
    (world["work"] / ".github" / "workflows").mkdir(parents=True)
    (world["work"] / ".github" / "workflows" / "shipquick-call.yml").write_text((ROOT / ".github/workflows/shipquick-call.yml").read_text(encoding="utf-8"), encoding="utf-8")
    commit_and_push(world)
    r = run(world, TAG, "--dry-run")
    assert r.returncode == 0, r.stderr


def refused_release(w, text, **kw):
    r = run(w, TAG, **kw)
    assert r.returncode == 1 and text in r.stderr, r.stderr
    no_tag_anywhere(w)


def test_sq005_a_dirty_checkout_does_not_release(world):
    (world["work"] / "app.txt").write_text("changed\n", encoding="utf-8")
    refused_release(world, "not clean")


def test_sq005_a_commit_that_is_not_main_on_origin_does_not_release(world):
    git(world["work"], "commit", "-q", "--allow-empty", "-m", "feat: not on main")
    world["head"] = git(world["work"], "rev-parse", "HEAD")
    refused_release(world, "main on origin")


@pytest.mark.parametrize("path", [".shipquick/release-repo", f"docs/demos/{TAG}.md"])
def test_sq005_a_missing_release_file_does_not_release(world, path):
    git(world["work"], "rm", "-q", path)
    commit_and_push(world)
    refused_release(world, path)


def test_sq005_notes_without_a_rollback_section_do_not_release(world):
    notes = world["work"] / "docs" / f"RELEASE_NOTES_{TAG}.md"
    notes.write_text(f"# ShipQuick {TAG}\n", encoding="utf-8")
    commit_and_push(world)
    refused_release(world, "Rollback")


@pytest.mark.parametrize("url", ["https://github.com/someone/else.git", "/tmp/elsewhere.git", "https://github.com.evil.test/{REPO}.git",
                                 "https://evil.test/github.com/{REPO}.git",
                                 "https://127.0.0.1:7#@github.com/{REPO}.git", "https://127.0.0.1:7?@github.com/{REPO}.git"])
def test_sq005_a_fetch_url_that_is_not_the_approved_repository_does_not_release(world, url):
    git(world["work"], "remote", "set-url", "origin", url.format(REPO=REPO))
    refused_release(world, "approved", repo=None)


@pytest.mark.parametrize("config", [["remote.origin.pushurl", "https://github.com/someone/else.git"],
                                    ["url.https://github.com/someone/else.pushInsteadOf", f"https://github.com/{REPO}"],
                                    ["url.https://github.com/someone/else.insteadOf", f"https://github.com/{REPO}"]])
def test_sq005_a_push_or_rewrite_elsewhere_does_not_release(world, config):
    git(world["work"], "config", *config)
    refused_release(world, "approved", repo=None)


def test_sq005_a_second_push_url_does_not_release(world):
    for url in (f"https://github.com/{REPO}.git", "https://github.com/someone/else.git"):
        git(world["work"], "config", "--add", "remote.origin.pushurl", url)
    refused_release(world, "approved", repo=None)


def test_sq005_the_environment_cannot_name_the_repository(world):
    git(world["work"], "remote", "set-url", "origin", "https://github.com/someone/else.git")
    refused_release(world, "approved", repo=REPO)
