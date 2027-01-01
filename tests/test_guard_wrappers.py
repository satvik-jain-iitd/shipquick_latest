"""Story #680: `env` options must not hide a hook bypass, and a guessed base takes no promotion exemption."""
import time

import pytest

from test_check_local_flags import _g, kit_child, local_env
from test_git_guard import run_guard

HIDDEN = [
    "env git commit --no-verify -m x",
    "env -u X git commit --no-verify -m x",
    "env -i git push --no-verify",
    "env -- git commit -n -m x",
    "/usr/bin/env -C repo git commit --no-verify -m x",
    "env --unset=X GIT_CONFIG_KEY_0=core.hooksPath GIT_CONFIG_VALUE_0=/dev/null git commit -m x",
    "env -u X PRE_COMMIT_ALLOW_NO_CONFIG=1 git commit -m x",
    "env -i -u A -u B PRE_COMMIT_ALLOW_NO_CONFIG=1 git commit -m x",
    "env -S 'git commit --no-verify' ",
    "X=1 env -0 -v git commit --no-verify",
    "cd r && env -u X env -i git push --no-verify origin dev",
]
ORDINARY = [
    "env -u X git commit -m x",
    "env -i PATH=/bin git push origin feat/x",
    "env -u PRE_COMMIT_ALLOW_NO_CONFIG git commit -m x",
    "env | grep git",
    "env -P /bin git status",
    "env " * 19 + "git status",
    "env -u git ls",
    'echo "env -i git commit --no-verify"',
]


@pytest.mark.parametrize("command", HIDDEN)
def test_s680_env_options_do_not_hide_a_hook_bypass(command):
    p = run_guard(command)
    assert p.returncode == 2 and p.stderr.startswith("git_guard: blocked"), (command, p.stderr)


@pytest.mark.parametrize("command", ORDINARY)
def test_s680_ordinary_env_commands_still_run(command):
    p = run_guard(command)
    assert p.returncode == 0, (command, p.stderr)


def code_commit_on_a_bump_branch(tmp_path):
    """A child whose kit branch is `main`: the hook picks main as the base by guessing from history."""
    work = kit_child(tmp_path, kit_line="      kit_branch: main\n")
    origin = tmp_path / "origin.git"
    _g(origin, "branch", "-q", "main", "documents")
    _g(work, "fetch", "-q", "origin")
    _g(work, "checkout", "-q", "-b", "feat/code", "origin/main")
    (work / "app.py").write_text("x = 1\n", encoding="utf-8")
    _g(work, "add", "-A")
    _g(work, "commit", "-q", "-m", "feat: code with no test")
    return work


def test_s680_an_ambiguous_target_takes_no_promotion_exemption(tmp_path):
    r = local_env(code_commit_on_a_bump_branch(tmp_path), "tdd")
    assert "base: origin/main" in r.stdout and "promotion" not in r.stdout and "FAIL tdd" in r.stdout, r.stdout + r.stderr


def test_s680_a_base_of_main_set_by_hand_is_still_a_promotion(tmp_path):
    r = local_env(code_commit_on_a_bump_branch(tmp_path), "tdd", BASE="main")
    assert "tdd exempt: a promotion into main" in r.stdout, r.stdout + r.stderr


# Review of PR #702: short flags written together, attached values, long forms and very long chains.
MORE_HIDDEN = [
    "env -iu X git commit --no-verify -m x",
    "env -vu X git commit --no-verify -m x",
    "env -0u X git commit --no-verify -m x",
    "env -iP /usr/bin git commit --no-verify -m x",
    "env -iC /tmp git commit --no-verify -m x",
    "env -P /bin git commit --no-verify -m x",
    "env --unset X git commit --no-verify -m x",
    "env --chdir /tmp git commit --no-verify -m x",
    "env -- git commit --no-verify -m x",
    "env -S'git commit --no-verify'",
    "env -iS 'git commit --no-verify'",
    "env --split-string='git commit -n'",
    "env " * 1200 + "git commit --no-verify -m x",
]


UNSURE = [
    "env --unset git commit -n -m x",
    "env --uns X git commit -n",
    "env --split='git commit -n'",
    "env --ch /tmp git commit -n",
    "env -a foo git commit -n",
    "env --argv0 foo git commit -n",
    r"env -S 'git\_commit\_-n'",
    "env -S '${NOPE}git commit -n'",
    "env " * 50000 + "git commit --no-verify",
    "env -uX git commit -n",
    "env -u X -- git commit -n",
    "GIT_CONFIG_KEY_0=core.hooksPath env git commit -m x",
    "env -u A git commit -n",
    "env -S '-i git commit -n'",
    "env -S 'A=1;2 git commit -n'",
    "env -S 'git status'",
    "env -- -x=2 git commit -n",
    "env A=1 -x=2 git commit -n",
    "env -- -x=2 PRE_COMMIT_ALLOW_NO_CONFIG=1 git commit -m x",
    "env " * 20 + "git status",
]


@pytest.mark.parametrize("command", UNSURE, ids=lambda c: c[:45])
def test_s680_an_env_form_that_cannot_be_read_for_sure_is_blocked(command):
    assert run_guard(command).returncode == 2, command[:80]


@pytest.mark.parametrize("command", ["env -- -u git", "env -i -- git commit -m x", "env --unset=A git status",
                                     "env --ignore-environment git status", "env --version"])
def test_s680_env_forms_that_can_be_read_run(command):
    assert run_guard(command).returncode == 0, command


def test_s680_a_very_long_env_command_ends_inside_the_hook_timeout():
    started = time.monotonic()
    for command in ("env " * 50000, "env " + "-i " * 50000, "env -S env " * 20000):
        assert run_guard(command + "git commit --no-verify").returncode == 2
    assert time.monotonic() - started < 5


@pytest.mark.parametrize("command", MORE_HIDDEN, ids=lambda c: c[:45])
def test_s680_clustered_and_long_env_forms_are_blocked(command):
    p = run_guard(command)
    assert p.returncode == 2, (command[:80], p.stderr)


@pytest.mark.parametrize("command", ["env -iu git ls", "env -uX git commit -m x", "env -C/tmp git status", "env - git status"])
def test_s680_clustered_env_forms_without_a_bypass_run(command):
    assert run_guard(command).returncode == 0, command


def release_branch_with_many_files(tmp_path):
    work = code_commit_on_a_bump_branch(tmp_path)
    _g(work, "checkout", "-q", "-b", "release/x")
    for i in range(51):
        (work / f"f{i}.txt").write_text("x\n", encoding="utf-8")
    _g(work, "add", "-A")
    _g(work, "commit", "-q", "-m", "chore: many files")
    return work


def test_s680_a_guessed_main_gives_no_size_or_design_exemption(tmp_path):
    r = local_env(release_branch_with_many_files(tmp_path), "pr-size", "frontend-design")
    assert "base: origin/main" in r.stdout and "FAIL pr-size" in r.stdout and "base or head is main" not in r.stdout, r.stdout + r.stderr


def test_s680_a_base_of_main_set_by_hand_keeps_both_exemptions(tmp_path):
    r = local_env(release_branch_with_many_files(tmp_path), "pr-size", "frontend-design", BASE="main")
    assert "skip pr-size" in r.stdout and "base or head is main" in r.stdout, r.stdout + r.stderr


def test_s680_an_attached_path_value_is_read():
    """Story #704: `-P/bin` is one word, so the next word is still the command."""
    assert run_guard("env -P/bin git status").returncode == 0
    assert run_guard("env -P/bin git commit -n -m x").returncode == 2
