"""Story #649: the first-adoption commands in docs/ADOPTION.md work as written on an empty child. Real git, no network."""
import os
import re
import subprocess
from pathlib import Path

import pytest

from test_adopt import FAKE_PRECOMMIT, PONYTAIL_ON, ROOT, gh, with_origin  # noqa: F401 (gh is a fixture)

TAG = "v9.9.9"


def commands(block=0):
    text = (ROOT / "docs" / "ADOPTION.md").read_text(encoding="utf-8")
    m = re.search(r"^## First adoption\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    assert m, "docs/ADOPTION.md has no section `First adoption`"
    return re.findall(r"```bash\n(.*?)```", m.group(1), re.S)[block]


def sh(cwd, script, env=None):
    e = {**(env or os.environ), "GIT_ALLOW_PROTOCOL": "file", "PATH": f"{FAKE_PRECOMMIT}:{(env or os.environ)['PATH']}",
         "SHIPQUICK_CLAUDE_SETTINGS": str(PONYTAIL_ON)}
    e.pop("CI", None)
    return subprocess.run(["bash", "-c", "set -e\n" + script], cwd=cwd, capture_output=True, text=True, env=e)


@pytest.fixture
def adopted(tmp_path, gh):  # noqa: F811
    kit, child = tmp_path / "kit.git", tmp_path / "child"
    assert sh(tmp_path, f"git clone -q --bare '{ROOT}' kit.git && git -C kit.git tag {TAG} HEAD").returncode == 0
    assert sh(tmp_path, "git init -q -b main child && git -C child config user.email t@example.com && git -C child config user.name T").returncode == 0
    with_origin(child)   # a clone of a new GitHub repo has one; the gh stub answers for it
    script = commands()
    for key, value in {"<kit url>": str(kit), "<release tag>": TAG, "<coder>": "c", "<reviewer>": "r", "<owner>": "o"}.items():
        script = script.replace(key, value)
    r = sh(child, script)
    assert r.returncode == 0, r.stdout + r.stderr
    return child, gh


def check(adopted_child):
    child, stub = adopted_child
    return sh(child, commands(1), env=stub)


def test_s649_the_documented_first_adoption_ends_adopted_on_an_empty_child(adopted):
    r = check(adopted)
    assert r.returncode == 0 and "adopted" in r.stdout and "not adopted" not in r.stdout, r.stdout + r.stderr


def test_s649_a_wrong_pin_fails_the_check(adopted):
    assert sh(adopted[0], "git -C knowledge/shipquick_latest -c user.email=t@example.com -c user.name=T commit -q --allow-empty -m other && git add knowledge/shipquick_latest && git commit -qm pin").returncode == 0
    r = check(adopted)
    assert r.returncode == 1 and "is pinned to" in r.stdout


def test_s649_a_missing_pin_fails_the_check(adopted):
    assert sh(adopted[0], "git rm -q --cached knowledge/shipquick_latest && git commit -qm drop").returncode == 0
    r = check(adopted)
    assert r.returncode == 1 and "no knowledge/shipquick_latest submodule" in r.stdout


def test_s649_the_documented_commands_do_not_clone_shallow():
    assert "--depth" not in commands()
