"""Story #661: a sync plan for the gate files that writes nothing, and an apply of exactly that plan."""
import re
import subprocess

import pytest

from test_adopt import ROOT, adopt, child, gh, rule24_child   # noqa: F401 (child and gh are fixtures)
from test_adopt_override import FEATURES, HOOKS, LIST, commit, git, listing, split

SUB = "knowledge/shipquick_latest"


def behind(child, **kw):
    """A code branch with one gate file changed (replace) and one removed (add), all committed."""
    split(child, **kw)
    (child / SUB).mkdir(parents=True, exist_ok=True)   # a real clone has the folder of the pin
    git(child, "rm", "-q", HOOKS)
    git(child, "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "x")
    return child


def state(child):
    return (git(child, "rev-parse", "HEAD"), git(child, "ls-files", "-s"), git(child, "status", "--porcelain", "--ignored"),
            {p.relative_to(child).as_posix(): p.read_bytes() for p in child.rglob("*") if p.is_file() and ".git" not in p.parts})


def plan(child):
    r = adopt(child, "--gate-files", "--plan")
    assert r.returncode == 0, (r.stdout, r.stderr)
    return r.stdout, re.search(r"^plan id: (\w+)$", r.stdout, re.M)[1]


def apply(child, pid):
    return adopt(child, "--gate-files", "--apply", pid)


def refused(child, pid, words):
    before = state(child)
    r = apply(child, pid)
    assert r.returncode == 2 and words in r.stderr, (r.returncode, r.stdout, r.stderr)
    assert state(child) == before


def test_s661_the_plan_names_every_gate_file_and_writes_nothing(child):
    behind(child)
    before = state(child)
    out, _ = plan(child)
    assert state(child) == before
    names = [n for n in (ROOT / "scripts" / "gate_files.txt").read_text().splitlines() if n and not n.startswith("#")]
    for n in names:
        assert len(re.findall(rf"^(add|replace|keep|skip) +{re.escape(n)}: ", out, re.M)) == 1, (n, out)
    assert re.search(rf"^add +{re.escape(HOOKS)}: ", out, re.M) and re.search(rf"^replace +{re.escape(FEATURES)}: ", out, re.M)


def test_s661_a_listed_override_is_kept_and_the_plan_says_why(child):
    behind(child, text=listing(FEATURES))
    mine = (child / FEATURES).read_bytes()
    out, pid = plan(child)
    assert re.search(rf"^keep +{re.escape(FEATURES)}: differs on purpose", out, re.M), out
    assert apply(child, pid).returncode == 0
    assert (child / FEATURES).read_bytes() == mine


@pytest.mark.parametrize("move", ["kit", "head", "branch", "content"])
def test_s661_a_stale_plan_id_is_refused_and_writes_nothing(child, move):
    behind(child)
    _, pid = plan(child)
    if move == "content":   # the same action, other bytes on disk
        (child / FEATURES).write_text("{}\n", encoding="utf-8")
    elif move == "branch":
        git(child, "switch", "-q", "-c", "other")
    else:
        code = git(child, "symbolic-ref", "--short", "HEAD").strip()
        if move == "kit":
            git(child, "switch", "-q", "dev")
        (child / "note.txt").write_text("x\n", encoding="utf-8")
        commit(child, "note.txt")
        git(child, "switch", "-q", code)
        (child / SUB).mkdir(parents=True, exist_ok=True)
    refused(child, pid, "the plan changed")


@pytest.mark.parametrize("dirt", ["edit", "staged", "untracked", "ignored_at_gate_path", "ignored_same_as_kit"])
def test_s661_a_dirty_child_is_refused_and_writes_nothing(child, dirt):
    behind(child)
    if dirt.startswith("ignored"):
        (child / ".git" / "info").mkdir(exist_ok=True)
        (child / ".git" / "info" / "exclude").write_text(HOOKS + "\n", encoding="utf-8")
        (child / HOOKS).write_text(git(child, "show", f"dev:{HOOKS}") if dirt == "ignored_same_as_kit" else "mine\n", encoding="utf-8")
    elif dirt == "untracked":
        (child / "new.txt").write_text("x\n", encoding="utf-8")
    else:
        (child / FEATURES).write_text("{}\n", encoding="utf-8")
        if dirt == "staged":
            git(child, "add", FEATURES)
    _, pid = plan(child)   # planned on the dirty child, so the plan id matches and only the clean check can refuse
    refused(child, pid, "not clean" if not dirt.startswith("ignored") else HOOKS)


def test_s661_the_rollback_commands_restore_the_child(child):
    split(child, body='{"mine": 1}\n')
    (child / SUB).mkdir(parents=True, exist_ok=True)
    git(child, "rm", "-q", HOOKS)
    (child / ".gitmodules").write_text('[submodule "vendor/other"]\n\tpath = vendor/other\n\turl = https://github.com/owner/other.git\n', encoding="utf-8")
    git(child, "add", ".gitmodules")
    git(child, "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "x")
    git(child, "update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},{SUB}")   # an old pin, so the pin is replaced
    git(child, "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "x")
    (child / "app.txt").write_text("mine\n", encoding="utf-8")
    commit(child, "app.txt")
    before = state(child)
    out, pid = plan(child)
    r = apply(child, pid)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert state(child) != before and (child / "app.txt").read_text() == "mine\n"
    undo = re.findall(r"; undo: (.+)$", out, re.M)
    assert len(undo) == 3 and any("--cacheinfo" in u for u in undo), out
    for line in undo:
        subprocess.run(["bash", "-c", line], check=True, capture_output=True)
    assert state(child) == before


def test_s661_the_rollback_removes_a_pin_that_was_added(child):
    behind(child)
    git(child, "update-index", "--force-remove", SUB)
    git(child, "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "x")
    before = git(child, "ls-files", "-s")
    out, pid = plan(child)
    assert apply(child, pid).returncode == 0
    for line in re.findall(r"; undo: (.+)$", out, re.M):
        subprocess.run(["bash", "-c", line], check=True, capture_output=True)
    assert git(child, "ls-files", "-s") == before and git(child, "diff", "--cached", "--name-only") == ""


def test_s661_check_still_fails_for_a_missing_or_changed_gate_file(child, gh):
    behind(child)
    _, pid = plan(child)
    assert apply(child, pid).returncode == 0
    (child / HOOKS).unlink()
    (child / FEATURES).write_text("{}\n", encoding="utf-8")
    r = adopt(child, "--check", env=gh)
    assert r.returncode == 1
    assert f"gate file {HOOKS} is not on" in r.stdout and f"gate file {FEATURES} on " in r.stdout, r.stdout


def test_s661_the_kit_branch_has_no_plan(child):
    behind(child)
    git(child, "switch", "-q", "dev")
    before = state(child)
    r = adopt(child, "--gate-files", "--plan")
    assert r.returncode == 2 and "code branch" in r.stderr, (r.stdout, r.stderr)
    assert state(child) == before


@pytest.mark.parametrize("args", [("--plan",), ("--apply", "x"), ("--gate-files", "--plan", "--apply", "x"), ("--gate-files", "--apply")])
def test_s661_wrong_flag_mixes_are_a_usage_error(child, args):
    r = adopt(child, *args)
    assert r.returncode == 2 and "usage:" in r.stderr, r.stderr
