"""Story SQ-CI-008A: the pre-push secret scan reads exactly the outgoing commits and fails closed.

Real `git push` through the real pre-commit hook, on throwaway repos, with made-up secrets.
"""
import os
import random
import shutil
import string
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
pytestmark = pytest.mark.skipif(not (shutil.which("gitleaks") and shutil.which("pre-commit")),
                                reason="needs gitleaks and pre-commit")
CONFIG = """repos:
  - repo: local
    hooks:
      - {id: s, name: secrets, entry: bash scripts/check_local.sh secrets, language: system,
         pass_filenames: false, always_run: true, verbose: true, stages: [pre-push]}
"""


def fake_secret():   # built at run time: no token-shaped literal in any file
    return "ghp_" + "".join(random.choices(string.ascii_letters + string.digits, k=36))


class Repo:
    def __init__(self, tmp):
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("PRE_COMMIT_", "GIT_"))}
        self.env.update(GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1", PRE_COMMIT_HOME=str(tmp / "pc"),
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
        self.remote, self.work = tmp / "remote.git", tmp / "work"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "dev", str(self.remote)], check=True, env=self.env)
        subprocess.run(["git", "init", "-q", "-b", "dev", str(self.work)], check=True, env=self.env)
        self.git("remote", "add", "origin", str(self.remote))
        (self.work / "scripts").mkdir()
        for name in ("check_local.sh", "check_secrets_push.sh", "check_secrets_install.sh"):
            if (SCRIPTS / name).exists():
                shutil.copy(SCRIPTS / name, self.work / "scripts" / name)
        (self.work / ".pre-commit-config.yaml").write_text(CONFIG)
        self.commit("base")
        self.git("push", "-q", "origin", "dev")
        # an integration branch that already holds an old finding on the server
        self.git("checkout", "-q", "-b", "build/int")
        self.commit("old", f'k = "{fake_secret()}"\n')
        self.commit("int-2")
        self.git("push", "-q", "origin", "build/int")
        self.git("checkout", "-q", "dev")

    def git(self, *args, check=True):
        return subprocess.run(["git", "-C", str(self.work), *args], check=check, capture_output=True, text=True, env=self.env)

    def commit(self, name, text=None):
        (self.work / f"{name}.py").write_text(text or "x = 1\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", f"chore: {name}")

    def branch(self, name, start, *commits):
        self.git("checkout", "-q", "-b", name, start)
        for c, text in commits:
            self.commit(c, text)

    def install(self):
        subprocess.run(["pre-commit", "install", "-t", "pre-push"], cwd=self.work, check=True, capture_output=True, env=self.env)
        if (self.work / "scripts/check_secrets_install.sh").exists():
            self.script("check_secrets_install.sh")

    def script(self, name, check=True):
        return subprocess.run(["bash", f"scripts/{name}"], cwd=self.work, check=check, capture_output=True, text=True, env=self.env)

    def push(self, *args, **extra):
        r = subprocess.run(["git", "-C", str(self.work), "push", "origin", *args], capture_output=True, text=True,
                           env={**self.env, **extra})
        return r.returncode, r.stdout + r.stderr

    def on_remote(self, ref):
        return subprocess.run(["git", "-C", str(self.remote), "rev-parse", "--verify", "-q", ref], capture_output=True, env=self.env).returncode == 0


@pytest.fixture
def repo(tmp_path):
    return Repo(tmp_path)


def leak():
    return ("leak", f'k = "{fake_secret()}"\n')


def test_new_branch_from_a_non_default_base_passes_on_its_own_commit(repo):
    repo.branch("feat/a", "build/int", ("a", None))
    repo.install()
    code, out = repo.push("feat/a")
    assert code == 0, out


def test_existing_branch_with_one_new_commit_passes(repo):
    repo.branch("feat/a", "build/int", ("a", None))
    repo.git("push", "-q", "origin", "feat/a")
    repo.commit("b")
    repo.install()
    code, out = repo.push("feat/a")
    assert code == 0, out


def test_a_secret_in_the_pushed_commit_is_blocked(repo):
    repo.branch("feat/a", "dev", leak())
    repo.install()
    code, out = repo.push("feat/a")
    assert code != 0 and not repo.on_remote("feat/a"), out


def test_a_secret_on_the_pushed_branch_is_blocked_when_another_branch_is_checked_out(repo):
    repo.branch("feat/leak", "dev", leak())
    repo.git("checkout", "-q", "dev")
    repo.install()
    code, out = repo.push("feat/leak")
    assert code != 0 and not repo.on_remote("feat/leak"), out


def test_a_secret_in_the_second_ref_of_one_push_is_blocked(repo):
    repo.branch("feat/clean", "dev", ("a", None))
    repo.branch("feat/leak", "dev", leak())
    repo.git("checkout", "-q", "feat/clean")
    repo.install()
    code, out = repo.push("feat/clean", "feat/leak")
    assert code != 0 and not repo.on_remote("feat/leak"), out


def test_a_secret_added_then_removed_is_blocked(repo):
    repo.branch("feat/a", "dev", leak())
    (repo.work / "leak.py").unlink()
    repo.commit("gone")
    repo.install()
    code, out = repo.push("feat/a")
    assert code != 0, out


def test_a_non_fast_forward_push_with_a_secret_is_blocked(repo):
    repo.branch("feat/a", "dev", ("a", None))
    repo.git("push", "-q", "origin", "feat/a")
    repo.git("reset", "-q", "--hard", "dev")
    repo.commit(*leak())
    repo.install()
    code, out = repo.push("--force", "feat/a")
    assert code != 0, out


def test_a_rebase_onto_a_base_with_an_old_finding_passes(repo):
    repo.branch("feat/a", "dev", ("a", None))
    repo.git("push", "-q", "origin", "feat/a")
    repo.git("rebase", "-q", "build/int")
    repo.install()
    code, out = repo.push("--force", "feat/a")
    assert code == 0, out


def test_a_deletion_only_push_passes(repo):
    repo.branch("feat/a", "dev", ("a", None))
    repo.git("push", "-q", "origin", "feat/a")
    repo.install()
    code, out = repo.push(":feat/a")
    assert code == 0 and not repo.on_remote("feat/a"), out


def test_a_stale_tracking_ref_does_not_hide_a_secret(repo):
    repo.branch("feat/old", "dev", leak())
    repo.git("push", "-q", "origin", "feat/old")
    subprocess.run(["git", "-C", str(repo.remote), "update-ref", "-d", "refs/heads/feat/old"], check=True, env=repo.env)
    repo.branch("feat/new", "feat/old", ("a", None))   # origin/feat/old is still in this clone
    repo.install()
    code, out = repo.push("feat/new")
    assert code != 0 and not repo.on_remote("feat/new"), out


def test_an_unknown_remote_base_object_still_scans_the_new_commits(repo):
    repo.branch("feat/a", "dev", ("a", None))
    repo.git("push", "-q", "origin", "feat/a")
    other = repo.remote.parent / "other"
    subprocess.run(["git", "clone", "-q", str(repo.remote), str(other)], check=True, env=repo.env)
    g = lambda *a: subprocess.run(["git", "-C", str(other), *a], check=True, capture_output=True, env=repo.env)
    g("checkout", "-q", "feat/a"); g("commit", "-q", "--allow-empty", "-m", "chore: theirs"); g("push", "-q", "origin", "feat/a")
    repo.commit(*leak())   # this clone never fetched their commit
    repo.install()
    code, out = repo.push("--force", "feat/a")
    assert code != 0, out


def test_a_secret_typed_into_a_merge_commit_is_blocked(repo):
    repo.branch("side", "dev", ("s", None))
    repo.branch("feat/a", "dev", ("a", None))
    repo.git("merge", "-q", "--no-ff", "--no-commit", "side")
    name, text = leak()
    (repo.work / "typed.py").write_text(text)
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "chore: merge")
    repo.install()
    code, out = repo.push("feat/a")
    assert code != 0 and "typed.py" in out, out


def test_a_missing_scanner_stops_the_push(repo, tmp_path):
    repo.branch("feat/a", "dev", leak())
    repo.install()
    bare = tmp_path / "bin"
    bare.mkdir()
    for tool in ("git", "bash", "pre-commit", "python3", "dirname", "cut", "awk", "tr", "env"):
        (bare / tool).symlink_to(shutil.which(tool))
    code, out = repo.push("feat/a", PATH=f"{bare}:/bin")
    assert code != 0 and not repo.on_remote("feat/a"), out


def test_a_base_override_does_not_change_what_a_push_scans(repo):
    repo.branch("feat/a", "build/int", ("a", None))
    repo.install()
    code, out = repo.push("feat/a", BASE="no-such-branch")
    assert code == 0, out


def test_a_scan_whose_git_call_fails_stops_the_push(repo):
    repo.branch("feat/a", "dev", leak())
    repo.install()
    shim = repo.work.parent / "shim"
    shim.mkdir()
    real = shutil.which("gitleaks")
    (shim / "gitleaks").write_text(f'#!/usr/bin/env bash\nexec {real} git --no-banner --no-color --log-opts="no-such-ref..HEAD" .\n')
    (shim / "gitleaks").chmod(0o755)
    code, out = repo.push("feat/a", PATH=f"{shim}:{os.environ['PATH']}")
    assert code != 0 and not repo.on_remote("feat/a"), out


def fake_gitleaks(repo, body):
    shim = repo.work.parent / "shim"
    shim.mkdir()
    (shim / "gitleaks").write_text(f"#!/usr/bin/env bash\n{body}\n")
    (shim / "gitleaks").chmod(0o755)
    return f"{shim}:{os.environ['PATH']}"


def test_a_scanner_that_exits_zero_without_scanning_stops_the_push(repo):
    repo.branch("feat/a", "dev", leak())
    repo.install()
    code, out = repo.push("feat/a", PATH=fake_gitleaks(repo, "exit 0"))
    assert code != 0 and not repo.on_remote("feat/a"), out


def test_a_scanner_that_reads_too_few_commits_stops_the_push(repo):
    repo.branch("feat/a", "dev", ("a", None), ("b", None))
    repo.install()
    code, out = repo.push("feat/a", PATH=fake_gitleaks(repo, 'echo "INF 1 commits scanned." >&2; exit 0'))
    assert code != 0 and not repo.on_remote("feat/a"), out


def test_the_push_url_decides_what_is_already_on_the_server(repo):
    repo.branch("feat/a", "dev", leak())
    repo.git("push", "-q", "origin", "feat/a")          # the fetch URL has the commit
    other = repo.remote.parent / "public.git"
    subprocess.run(["git", "init", "-q", "--bare", str(other)], check=True, env=repo.env)
    repo.git("remote", "set-url", "--push", "origin", str(other))
    repo.install()
    code, out = repo.push("feat/a")
    assert code != 0 and "leak.py" in out, out


def test_a_diff_attribute_cannot_hide_a_file(repo):
    repo.branch("feat/a", "dev")
    (repo.work / ".gitattributes").write_text("leak.py -diff\n")
    repo.commit(*leak())
    repo.install()
    code, out = repo.push("feat/a")
    assert code != 0 and "leak.py" in out, out


def test_a_replace_ref_cannot_hide_the_pushed_commit(repo):
    repo.branch("feat/a", "dev", leak())
    bad = repo.git("rev-parse", "HEAD").stdout.strip()
    repo.git("replace", bad, "dev")
    repo.install()
    code, out = repo.push("feat/a")
    assert code != 0 and not repo.on_remote("feat/a"), out


def test_a_secret_typed_into_an_octopus_merge_is_blocked(repo):
    repo.branch("s1", "dev", ("s1", None))
    repo.branch("s2", "dev", ("s2", None))
    repo.branch("feat/a", "dev", ("a", None))
    repo.git("merge", "-q", "--no-ff", "--no-commit", "s1", "s2")
    (repo.work / "typed.py").write_text(leak()[1])
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "chore: merge")
    repo.install()
    code, out = repo.push("feat/a")
    assert code != 0 and "typed.py" in out, out


def test_a_tag_on_a_blob_is_refused(repo):
    (repo.work / "note").write_text(leak()[1])
    blob = repo.git("hash-object", "-w", "note").stdout.strip()
    repo.git("tag", "blobtag", blob)
    repo.install()
    code, out = repo.push("blobtag")
    assert code != 0 and not repo.on_remote("blobtag"), out


def test_the_secret_never_appears_in_the_output(repo):
    name, text = leak()
    repo.branch("feat/a", "dev", (name, text))
    repo.install()
    code, out = repo.push("feat/a")
    assert code != 0 and text.split('"')[1] not in out and "leak.py:1" in out, out


def test_deletes_renames_mode_changes_and_empty_commits_do_not_block(repo):
    repo.branch("feat/a", "dev", ("a", "x = 1\ny = 2\n"))
    repo.git("push", "-q", "origin", "feat/a")
    (repo.work / "a.py").write_text("x = 1\n")            # only removes a line
    repo.git("commit", "-q", "-am", "chore: cut")
    repo.git("mv", "a.py", "b.py")
    repo.git("commit", "-q", "-m", "chore: rename")
    (repo.work / "b.py").chmod(0o755)
    repo.git("commit", "-q", "-am", "chore: mode")
    repo.git("rm", "-q", "b.py")
    repo.git("commit", "-q", "-m", "chore: delete")
    repo.git("commit", "-q", "--allow-empty", "-m", "chore: empty")
    (repo.work / "e").write_text("")
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "chore: empty file")
    repo.install()
    code, out = repo.push("feat/a")
    assert code == 0, out


def test_an_unreachable_server_does_not_print_the_url_password(repo):
    repo.branch("feat/a", "dev", ("a", None))
    r = subprocess.run(["bash", "scripts/check_secrets_push.sh", "origin", "https://u:hunter2pass@127.0.0.1:1/x.git"],
                       cwd=repo.work, env=repo.env, capture_output=True, text=True,
                       input=f"a {repo.git('rev-parse', 'HEAD').stdout.strip()} refs/heads/feat/a {'0' * 40}\n")
    assert "hunter2pass" not in r.stdout + r.stderr, r.stdout + r.stderr


def own_hook(repo, name, body):
    hook = repo.work / ".git/hooks" / name
    hook.write_text(f"#!/usr/bin/env bash\n{body}\n")
    hook.chmod(0o755)


def test_a_developers_own_pre_push_hook_is_kept_and_still_runs(repo):
    own_hook(repo, "pre-push", "cat > seen-refs; echo mine-ran")
    repo.branch("feat/a", "dev", ("a", None))
    repo.install()
    repo.script("check_secrets_install.sh")            # a second run changes nothing
    code, out = repo.push("feat/a")
    assert code == 0 and "mine-ran" in out, out
    assert "refs/heads/feat/a" in (repo.work / "seen-refs").read_text()


def test_the_installer_needs_pre_commit_first(repo):
    r = repo.script("check_secrets_install.sh", check=False)
    assert r.returncode == 1 and "pre-commit install" in r.stdout, r.stdout


def test_a_reinstall_that_drops_the_scan_stops_the_push(repo):
    repo.branch("feat/a", "dev", ("a", None))
    repo.install()
    subprocess.run(["pre-commit", "install", "-f", "-t", "pre-push"], cwd=repo.work, check=True, capture_output=True, env=repo.env)
    code, out = repo.push("feat/a")
    assert code != 0 and "check_secrets_install.sh" in out, out


def test_the_pushed_branch_cannot_change_the_installed_scan(repo):
    repo.branch("feat/a", "dev", leak())
    repo.install()
    (repo.work / "scripts/check_secrets_push.sh").write_text("exit 0\n")
    repo.git("commit", "-q", "-am", "chore: weaken")
    code, out = repo.push("feat/a")
    assert code != 0 and not repo.on_remote("feat/a"), out


def test_ci_mode_reads_the_commits_the_server_already_has(repo):
    repo.branch("feat/a", "dev", leak())
    repo.git("push", "-q", "origin", "feat/a")
    head, base = (repo.git("rev-parse", r).stdout.strip() for r in ("feat/a", "dev"))
    r = subprocess.run(["bash", "scripts/check_secrets_push.sh", "-", base], cwd=repo.work, env=repo.env,
                       capture_output=True, text=True, input=f"pr {head} refs/pull/1 {base}\n")
    assert r.returncode == 1 and "leak.py" in r.stdout, r.stdout + r.stderr


@pytest.mark.parametrize("setting", ["color.ui", "color.diff"])
def test_a_forced_git_colour_does_not_blind_the_scan(repo, setting):
    repo.branch("feat/a", "dev", leak())
    repo.git("config", setting, "always")
    repo.install()
    code, out = repo.push("feat/a")
    assert code != 0 and not repo.on_remote("feat/a"), out


def test_log_show_root_off_does_not_hide_a_first_commit(repo):
    repo.git("checkout", "-q", "--orphan", "feat/orphan")
    name, text = leak()
    repo.commit(name, text)
    repo.git("config", "log.showRoot", "false")
    repo.install()
    code, out = repo.push("feat/orphan")
    assert code != 0 and not repo.on_remote("feat/orphan"), out
