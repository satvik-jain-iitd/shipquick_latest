"""Story #656: the push scan in a real adopted child. Real pre-commit, real gitleaks, made-up tokens, no network."""
import os
import shutil
import subprocess

from test_adopt import gh  # noqa: F401 (fixture the `adopted` fixture needs)
from test_first_adoption_doc import adopted  # noqa: F401 (the child built by the documented commands)
from test_secrets_push import fake_secret, pytestmark  # noqa: F401 (skip mark)

INSTALL = "bash knowledge/shipquick_latest/scripts/check_secrets_install.sh"


class Child:
    def __init__(self, work, tmp):
        self.work, self.remote = work, tmp / "child-remote.git"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("PRE_COMMIT_", "GIT_", "CI"))}
        self.env.update(GIT_ALLOW_PROTOCOL="file", PRE_COMMIT_HOME=str(tmp / "pc"),
                        GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                        GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
        self.run(f"git init -q --bare -b main '{self.remote}' && git remote set-url origin '{self.remote}'"
                 " && git push -q --no-verify origin main && git checkout -q -b feat/1-x")
        self.run("pre-commit install -f -t pre-push")

    def run(self, script, check=True, **env):
        return subprocess.run(["bash", "-c", script], cwd=self.work, check=check, capture_output=True, text=True,
                              env={**self.env, **env})

    def commit(self, name, text="x = 1\n"):
        (self.work / name).write_text(text)
        self.run(f"git add '{name}' && git commit -q --no-verify -m 'chore: {name}'")

    def push(self, **env):
        r = self.run("git push origin HEAD", check=False, **env)
        return r.returncode, r.stdout + r.stderr

    def on_remote(self, path):
        return subprocess.run(["git", "-C", str(self.remote), "cat-file", "-e", f"feat/1-x:{path}"], env=self.env,
                              capture_output=True).returncode == 0


def make(adopted, tmp_path):  # noqa: F811
    child = Child(adopted[0], tmp_path)
    hooks = child.work / ".git/hooks"
    (hooks / "pre-push.legacy").write_text("#!/usr/bin/env bash\ncat >/dev/null; echo mine-ran\n")
    (hooks / "pre-push.legacy").chmod(0o755)
    child.run(INSTALL)
    return child


def refused(child, path, **env):
    code, out = child.push(**env)
    assert code != 0 and not child.on_remote(path), out
    return out


def test_s656_a_clean_push_passes_and_a_token_is_refused(adopted, tmp_path):  # noqa: F811
    child = make(adopted, tmp_path)
    child.commit("a.py")
    code, out = child.push()
    assert code == 0 and "mine-ran" in out and child.on_remote("a.py"), out
    token = fake_secret()
    child.commit("leak.py", f'k = "{token}"\n')
    out = refused(child, "leak.py")
    assert "leak.py:1" in out and token not in out, out


def test_s656_a_second_install_changes_nothing(adopted, tmp_path):  # noqa: F811
    child = make(adopted, tmp_path)
    child.run(INSTALL)
    child.commit("a.py")
    code, out = child.push()
    assert code == 0 and out.count("mine-ran") == 1, out


def test_s656_a_missing_scanner_stops_the_push(adopted, tmp_path):  # noqa: F811
    child = make(adopted, tmp_path)
    child.commit("a.py")
    bare = tmp_path / "bin"
    bare.mkdir()
    for tool in ("git", "bash", "pre-commit", "python3", "dirname", "cut", "awk", "tr", "env", "cat"):
        (bare / tool).symlink_to(shutil.which(tool))
    assert "gitleaks is not installed" in refused(child, "a.py", PATH=f"{bare}:/bin")


def test_s656_a_scan_that_reads_part_of_the_range_stops_the_push(adopted, tmp_path):  # noqa: F811
    child = make(adopted, tmp_path)
    child.commit("a.py")
    child.commit("b.py")
    shim = tmp_path / "shim"
    shim.mkdir()
    (shim / "gitleaks").write_text('#!/usr/bin/env bash\necho "INF 1 commits scanned." >&2\n')
    (shim / "gitleaks").chmod(0o755)
    assert "1 of 2 commits read" in refused(child, "a.py", PATH=f"{shim}:{os.environ['PATH']}")


def test_s656_hooks_path_makes_the_installer_refuse(adopted, tmp_path):  # noqa: F811
    child = make(adopted, tmp_path)
    child.run(f"mkdir '{tmp_path}/mine' && git config core.hooksPath '{tmp_path}/mine'")
    r = child.run(INSTALL, check=False)
    assert r.returncode == 1 and "core.hooksPath" in r.stdout, r.stdout + r.stderr


def test_s656_a_linked_worktree_is_scanned(adopted, tmp_path):  # noqa: F811
    child = make(adopted, tmp_path)
    wt = tmp_path / "linked"
    child.run(f"git worktree add -q -b feat/2-w '{wt}' && git -C '{wt}' submodule update -q --init")
    child.work = wt
    child.commit("leak.py", f'k = "{fake_secret()}"\n')
    code, out = child.push()
    assert code != 0 and "leak.py:1" in out, out


def test_s656_rolling_the_hooks_back_keeps_the_push_closed_until_reinstall(adopted, tmp_path):  # noqa: F811
    child = make(adopted, tmp_path)
    child.commit("a.py")
    child.run("pre-commit install -f -t pre-push")   # drops the scan's wrapper
    assert "check_secrets_install.sh" in refused(child, "a.py")
    child.run(INSTALL)
    code, out = child.push()
    assert code == 0 and child.on_remote("a.py"), out
