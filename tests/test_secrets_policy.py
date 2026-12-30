"""Story SQ-CI-008D: the scan's policy comes from a reviewed revision. A pushed change cannot weaken its own scan."""
import os
import subprocess
import sys

from pathlib import Path

import pytest

from test_secrets_push import fake_secret, leak, pytestmark, repo  # noqa: F401  (fixture and skip mark)

ROOT = Path(__file__).resolve().parents[1]
ALLOW_ALL = "[extend]\nuseDefault = true\n[allowlist]\npaths = ['''.*''']\n"


def blocked(repo, ref="feat/a", **env):
    code, out = repo.push(ref, **env)
    assert code != 0 and not repo.on_remote(ref), out
    return out


def head(repo, ref):
    return repo.git("rev-parse", ref).stdout.strip()


def test_a_config_added_by_the_push_cannot_allow_its_secret(repo):
    repo.branch("feat/a", "dev", (".gitleaks", "x = 1\n"))
    (repo.work / ".gitleaks.toml").write_text(ALLOW_ALL)
    repo.commit(*leak())
    repo.install()
    blocked(repo)


def test_an_ignore_entry_added_by_the_push_cannot_hide_its_secret(repo):
    repo.branch("feat/a", "dev", leak())
    (repo.work / ".gitleaksignore").write_text(f"{head(repo, 'HEAD')}:leak.py:github-pat:1\n")
    repo.commit("ignore")
    repo.install()
    blocked(repo)


def test_an_inline_allow_comment_does_not_hide_a_secret(repo):
    repo.branch("feat/a", "dev", ("leak", f'k = "{fake_secret()}"  # gitleaks:allow\n'))
    repo.install()
    blocked(repo)


def test_an_environment_config_does_not_replace_the_policy(repo):
    repo.branch("feat/a", "dev", leak())
    repo.install()
    blocked(repo, GITLEAKS_CONFIG_TOML=ALLOW_ALL)


def test_a_reviewed_exception_on_the_default_branch_still_works(repo):
    repo.branch("feat/a", "dev", leak())
    sha = head(repo, "HEAD")
    repo.git("checkout", "-q", "dev")
    (repo.work / ".gitleaksignore").write_text(f"# reviewed\n{sha}:leak.py:github-pat:1\n")
    repo.commit("exception")
    repo.git("push", "-q", "origin", "dev")     # before the scan is installed: this stands for the reviewed merge
    repo.git("checkout", "-q", "feat/a")
    repo.install()
    code, out = repo.push("feat/a")
    assert code == 0, out


@pytest.mark.parametrize("how", ["commit", "empty-commit", "tag"])
def test_a_secret_in_a_message_is_blocked(repo, how):
    repo.branch("feat/a", "dev", ("a", None))
    msg = f"chore: token {fake_secret()}"
    ref = "feat/a"
    if how == "tag":
        repo.git("tag", "-a", "v1", "-m", msg)
        ref = "v1"
    else:
        if how == "commit":
            (repo.work / "b.py").write_text("y = 2\n")
            repo.git("add", "-A")
        repo.git("commit", "-q", "--allow-empty", "-m", msg)
    repo.install()
    out = blocked(repo, ref)
    assert msg.split()[-1] not in out, out


def ci(repo, args, lines=""):
    return subprocess.run(["bash", "scripts/check_secrets_push.sh", *args], cwd=repo.work, env=repo.env,
                          capture_output=True, text=True, input=lines)


def test_a_ci_pr_scan_takes_its_policy_from_the_base_sha(repo):
    repo.branch("feat/a", "dev", (".gitleaks", "x = 1\n"))
    (repo.work / ".gitleaks.toml").write_text(ALLOW_ALL)
    repo.commit(*leak())
    base = head(repo, "dev")
    r = ci(repo, ["-", base], f"pr {head(repo, 'HEAD')} refs/pull/1 {base}\n")
    assert r.returncode == 1, r.stdout + r.stderr


@pytest.mark.parametrize("lines", ["", "pr  refs/pull/1 \n"])
def test_a_ci_pr_scan_that_reads_no_ref_fails(repo, lines):
    assert ci(repo, ["-", "HEAD"], lines).returncode == 1


def test_a_ci_pr_scan_with_an_unknown_base_sha_fails(repo):
    repo.branch("feat/a", "dev", ("a", None))
    r = ci(repo, ["-", "f" * 40], f"pr {head(repo, 'HEAD')} refs/pull/1 {'f' * 40}\n")
    assert r.returncode == 1, r.stdout + r.stderr


def test_the_history_scan_reads_every_ref_and_fails_closed(repo):
    r = ci(repo, ["--history", "dev"])     # build/int holds an old finding on another ref
    assert r.returncode == 1 and "old.py" in r.stdout, r.stdout + r.stderr
    repo.git("branch", "-q", "-D", "build/int")
    repo.git("update-ref", "-d", "refs/remotes/origin/build/int")
    r = ci(repo, ["--history", "dev"])
    assert r.returncode == 0, r.stdout + r.stderr


def test_the_push_scan_works_from_a_linked_worktree(repo):
    repo.install()
    wt = repo.work.parent / "linked"
    repo.git("worktree", "add", "-q", "-b", "feat/w", str(wt), "dev")
    (wt / "leak.py").write_text(leak()[1])
    for args in (["add", "-A"], ["commit", "-q", "-m", "chore: leak"]):
        subprocess.run(["git", "-C", str(wt), *args], check=True, env=repo.env, capture_output=True)
    r = subprocess.run(["git", "-C", str(wt), "push", "origin", "feat/w"], env=repo.env, capture_output=True, text=True)
    assert r.returncode != 0 and not repo.on_remote("feat/w"), r.stdout + r.stderr


@pytest.mark.parametrize("break_it", ["older", "not-executable", "gone"])
def test_a_stale_or_broken_install_stops_the_push(repo, break_it):
    repo.branch("feat/a", "dev", ("a", None))
    repo.install()
    hooks = repo.work / ".git/hooks"
    scan = hooks / "shipquick-push-scan.sh"
    if break_it == "older":
        scan.write_text(scan.read_text().replace("# scan-version: 2", "# scan-version: 1"))
    elif break_it == "not-executable":
        os.chmod(hooks / "pre-push.legacy", 0o644)
    else:
        scan.unlink()
    out = blocked(repo)
    assert "check_secrets_install.sh" in out or break_it == "gone", out


def test_a_hand_written_hook_under_core_hookspath_is_not_taken_for_pre_commits(repo):
    hooks = repo.work.parent / "myhooks"
    hooks.mkdir()
    (hooks / "pre-push").write_text("#!/bin/sh\n# runs pre-commit sometimes\nexit 0\n")
    repo.git("config", "core.hooksPath", str(hooks))
    r = repo.script("check_secrets_install.sh", check=False)
    assert r.returncode == 1 and not (hooks / "pre-push.legacy").exists(), r.stdout


@pytest.mark.parametrize("config", ['[extend]\npath = "extra.toml"\n', '[Extend]\nPath = "extra.toml"\n',
                                    'extend = { url = "https://example.test/x.toml" }\n', 'not toml ['])
def test_a_reviewed_policy_cannot_pull_in_an_unreviewed_file(repo, config):
    repo.git("checkout", "-q", "dev")
    (repo.work / ".gitleaks.toml").write_text(config)
    repo.commit("policy")
    repo.git("push", "-q", "origin", "dev")
    repo.branch("feat/a", "dev", leak())
    (repo.work / "extra.toml").write_text("[allowlist]\npaths = ['''.*''']\n")   # never committed
    repo.install()
    assert "policy" in blocked(repo)


@pytest.mark.parametrize("path", [".gitleaks.toml", ".gitleaksignore"])
def test_the_scan_policy_files_are_protected_paths(path):
    assert path in (ROOT / "scripts/protected_paths.txt").read_text(encoding="utf-8").split("\n")


def test_an_older_python_still_pushes_when_there_is_no_custom_policy(repo):
    shim = repo.work.parent / "oldpy"
    shim.mkdir()
    (shim / "python3").write_text(f'#!/bin/sh\ncase "$*" in *tomllib*) exit 1 ;; esac\nexec {sys.executable} "$@"\n')
    (shim / "python3").chmod(0o755)
    repo.branch("feat/a", "dev", ("ok.txt", "fine\n"))
    repo.install()
    code, out = repo.push("feat/a", PATH=f"{shim}{os.pathsep}{os.environ['PATH']}")
    assert code == 0, out
