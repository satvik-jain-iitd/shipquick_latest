"""Story #722: a release into main does not count lines that are already on the integration branch."""
import os
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
CHECKS = ("check_disable_comments.py", "check_design_literals.py")
OLD = {"src/a.ts": "// eslint-disable-next-line\nconst x = 1\n", "src/a.css": "a { color: #ff0000; }\n"}


def git(repo, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=repo, check=True, capture_output=True)


def commit(repo, files, message="x"):
    for name, text in files.items():
        f = repo / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)


@pytest.fixture
def repo(tmp_path):
    """main is empty; dev holds the old lines; `release(name)` cuts a branch from main and takes dev's files."""
    r = tmp_path / "r"
    r.mkdir()
    git(r, "init", "-q", "-b", "main")
    commit(r, {"README.md": "x\n"})
    git(r, "checkout", "-qb", "dev")
    commit(r, OLD)
    for b in ("main", "dev"):
        git(r, "update-ref", f"refs/remotes/origin/{b}", b)
    return r


def cut(repo, name, extra=None):
    git(repo, "checkout", "-qb", name, "main")
    commit(repo, {**OLD, **(extra or {})})


def run(repo, check, base="main", **env):
    clean = {k: v for k, v in os.environ.items() if k not in ("GITHUB_HEAD_REF", "GITHUB_BASE_REF")}   # CI sets both
    return subprocess.run(["python3", str(SCRIPTS / check), "--base", f"origin/{base}", "--repo", str(repo)],
                          env={**clean, **env}, capture_output=True, text=True)


@pytest.mark.parametrize("check", CHECKS)
def test_a_release_into_main_is_skipped(repo, check):
    cut(repo, "release/v1")
    r = run(repo, check)
    assert r.returncode == 0 and "already on origin/dev" in r.stdout, (r.stdout, r.stderr)
    git(repo, "checkout", "-q", "--detach")   # CI: a detached merge commit, the branch names come from Actions
    r = run(repo, check, GITHUB_HEAD_REF="release/v1", GITHUB_BASE_REF="main")
    assert r.returncode == 0, (r.stdout, r.stderr)


@pytest.mark.parametrize("check", CHECKS)
def test_other_branches_are_still_checked(repo, check):
    cut(repo, "feat/x")
    assert run(repo, check).returncode == 1
    assert run(repo, check, GITHUB_HEAD_REF="release/v1", GITHUB_BASE_REF="dev").returncode == 1
    git(repo, "branch", "-m", "release/v1")
    git(repo, "update-ref", "-d", "refs/remotes/origin/dev")   # nothing to compare with: nothing is old
    assert run(repo, check).returncode == 1


@pytest.mark.parametrize("check, name, line", [(CHECKS[0], "src/a.ts", "// eslint-disable-next-line"),
                                               (CHECKS[1], "src/a.css", "a { color: #ff0000; }")])
def test_a_new_line_on_a_release_branch_is_still_checked(repo, check, name, line):
    cut(repo, "release/v1", {name: f"{line}\n{line}\n"})   # the same words a second time are a new line
    r = run(repo, check)
    assert r.returncode == 1 and name in r.stdout, (r.stdout, r.stderr)
    other = name.replace("a.", "b.")
    commit(repo, {name: OLD[name], other: line + "\n"})   # old words in a file dev does not have
    r = run(repo, check)
    assert r.returncode == 1 and other in r.stdout and name + ":" not in r.stdout, (r.stdout, r.stderr)


@pytest.mark.parametrize("head, base", [("release", "main"), ("releasex/y", "main"), ("x/release/y", "main"), ("release/v1", "xmain")])
def test_only_a_release_branch_into_main_is_skipped(repo, head, base):
    cut(repo, "release/v1")
    git(repo, "update-ref", "refs/remotes/origin/xmain", "main")
    for check in CHECKS:
        assert run(repo, check, base=base, GITHUB_HEAD_REF=head, GITHUB_BASE_REF=base).returncode == 1


@pytest.mark.parametrize("name, on_dev, on_release", [
    ("src/a.ts", "// eslint-disable-next-line\nsafe()\nother()\n", "safe()\n// eslint-disable-next-line\neval(x)\n"),
    ("src/a.ts", "// eslint-disable-next-line\na()\nb()\n// eslint-disable-next-line\nc()\n",
     "a()\nb()\n// eslint-disable-next-line\nc()\n// eslint-disable-next-line\neval(x)\n"),
    (".eslintignore", "dist\nsrc\n", "src\ndist\n"),
    ('src/q"uote.ts', "x()\n", "// eslint-disable-next-line\nx()\n"),
    ("src/caf\u00e9.ts", "x()\n", "// eslint-disable-next-line\nx()\n"),
])
def test_a_moved_or_swapped_line_is_new(repo, name, on_dev, on_release):
    commit(repo, {name: on_dev})
    git(repo, "update-ref", "refs/remotes/origin/dev", "dev")
    git(repo, "checkout", "-qb", "release/v1", "main")
    commit(repo, {name: on_release})
    r = run(repo, CHECKS[0])
    assert r.returncode == 1, (r.stdout, r.stderr)


def test_a_tag_named_like_the_integration_branch_is_not_read(repo):
    cut(repo, "release/v1", {"src/new.ts": "// eslint-disable-next-line\n"})
    git(repo, "tag", "origin/dev", "release/v1")
    r = run(repo, CHECKS[0])
    assert r.returncode == 1 and "src/new.ts" in r.stdout, (r.stdout, r.stderr)


@pytest.mark.parametrize("check", CHECKS)
def test_a_plain_rename_on_an_ordinary_branch_still_passes(repo, check):
    git(repo, "checkout", "-qb", "feat/x", "dev")
    git(repo, "mv", "src/a.ts", "src/moved.ts")
    git(repo, "mv", "src/a.css", "src/moved.css")
    git(repo, "commit", "-qm", "mv")
    r = run(repo, check, base="dev")
    assert r.returncode == 0, (r.stdout, r.stderr)


@pytest.mark.parametrize("key, value", [("diff.dstPrefix", "x/"), ("diff.noprefix", "true"), ("color.diff", "always")])
def test_a_local_diff_setting_cannot_hide_a_new_line(repo, key, value):
    cut(repo, "release/v1", {"src/new.css": "a { color: #00ff00; }\n"})
    git(repo, "config", key, value)
    r = run(repo, CHECKS[1])
    assert r.returncode == 1 and "src/new.css:1:" in r.stdout and "x/src" not in r.stdout, (r.stdout, r.stderr)


@pytest.mark.parametrize("check, old, new", [(CHECKS[0], "src/a.ts", "src/b.ts"), (CHECKS[1], "src/a.css", "src/b.css")])
def test_an_old_bad_line_in_a_file_renamed_on_the_release_fails(repo, check, old, new):
    cut(repo, "release/v1")
    git(repo, "mv", old, new)
    git(repo, "commit", "-qm", "mv")
    r = run(repo, check)
    assert r.returncode == 1 and new in r.stdout, (r.stdout, r.stderr)
