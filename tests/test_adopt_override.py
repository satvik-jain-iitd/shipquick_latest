"""Story #658: an owner-approved list on the kit branch names gate files that may differ on a code branch."""
import json
import subprocess

import pytest

from test_adopt import HEAD, adopt, child, gh, rule24_child   # noqa: F401 (child and gh are fixtures)

LIST = ".shipquick/branch-overrides.json"
HOOKS = ".pre-commit-config.yaml"
FEATURES = ".shipquick/features.json"


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def commit(repo, *paths):
    git(repo, "add", "--", *paths)   # never -A: with no checkout on disk it would drop the kit pin
    git(repo, "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "x")


def listing(*files):
    return json.dumps({"version": 1, "may_differ": list(files)})


def split(child, text=None, on_main=None, kit="dev", differ=FEATURES, body=None):
    """A code branch `main` (or `code`) that carries the gate files, with `differ` changed on it; `text` is the list on the kit branch."""
    rule24_child(child, kit_line=kit) if kit == "dev" else rule24_child(child)
    code = git(child, "symbolic-ref", "--short", "HEAD").strip()
    if text is not None:
        git(child, "checkout", "-q", "dev")
        (child / LIST).parent.mkdir(exist_ok=True)
        (child / LIST).write_text(text, encoding="utf-8")
        commit(child, LIST)
        git(child, "checkout", "-q", code)
    if on_main is not None:
        (child / LIST).write_text(on_main, encoding="utf-8")
    old = (child / differ).read_text(encoding="utf-8") if (child / differ).exists() else ""
    (child / differ).write_text(body if body is not None else old + "\n\n", encoding="utf-8")
    commit(child, differ, *([LIST] if on_main is not None else []))
    return child


def test_s658_a_listed_difference_passes_and_an_unlisted_one_fails(child, gh):
    r = adopt(split(child, listing(FEATURES)), "--check", env=gh)
    assert r.returncode == 0, (r.stdout, r.stderr)
    assert f"{FEATURES} differs from dev on purpose" in r.stdout
    again = adopt(child, "--gate-files")
    assert again.returncode == 0 and f"kept      {FEATURES} (differs on purpose" in again.stdout, again.stdout
    assert git(child, "diff", "--cached", "--name-only").strip() == ""   # --gate-files staged nothing


def test_s658_with_no_list_a_difference_still_fails(child, gh):
    r = adopt(split(child), "--check", env=gh)
    assert r.returncode == 1 and f"gate file {FEATURES} on main differs" in r.stdout, r.stdout


@pytest.mark.parametrize("never", [".github/workflows/shipquick-call.yml", "knowledge/shipquick_latest", ".gitmodules",
                                   ".shipquick/roles.yml", LIST])
def test_s658_a_name_that_can_never_be_listed_fails(child, gh, never):
    r = adopt(split(child, listing(FEATURES, never)), "--check", env=gh)
    assert r.returncode == 1 and "can never be listed" in r.stdout, r.stdout


@pytest.mark.parametrize("text", ["", "not json", "[]", listing(".shipquick/*"), listing(FEATURES, FEATURES), listing("app.py"),
                                  '{"version": 1, "may_differ": [], "may_differ": []}', '{"version": 2, "may_differ": []}',
                                  '{"version": 1, "may_differ": [], "all": true}', '{"version": 1.0, "may_differ": []}',
                                  '{"version": true, "may_differ": []}', '{"version": 1, "may_differ": []}\x00'])
def test_s658_a_weak_list_fails(child, gh, text):
    r = adopt(split(child, text), "--check", env=gh)
    assert r.returncode == 1 and "branch-overrides.json" in r.stdout, r.stdout


def test_s658_a_list_on_the_code_branch_only_does_not_count(child, gh):
    r = adopt(split(child, on_main=listing(FEATURES)), "--check", env=gh)
    assert r.returncode == 1 and f"gate file {FEATURES} on main differs" in r.stdout, r.stdout


WORDS = "check_local.sh id: shipquick-kit"
HOLLOW = [
    f'repos: []\nx-note: "{WORDS}"\n',
    f"repos:\n  - repo: local\n    hooks:\n      - id: other\n        name: \"{WORDS}\"\n        entry: \"true\"\n        language: system\n",
    ("        stages: [pre-commit, pre-push, prepare-commit-msg]", "        stages: [manual]"),
    f"repos: []\nnote: |\n  {WORDS}\n",
    'exclude: "check_local.sh|id: shipquick-kit"\nrepos: []\n',
    ('entry: bash -c \'test', 'entry: bash -c \'true || test'),
    f"repos: []#{WORDS}\n",
    ("repos:\n", "default_stages: [manual]\nrepos:\n"),
]


@pytest.mark.parametrize("hollow", HOLLOW)
def test_s658_a_listed_hook_file_must_keep_the_shipquick_hooks(child, gh, hollow):
    split(child, listing(HOOKS), differ=HOOKS)
    if isinstance(hollow, tuple):
        text = (child / HOOKS).read_text(encoding="utf-8")
        assert hollow[0] in text
        hollow = text.replace(hollow[0], hollow[1], 1)
    (child / HOOKS).write_text(hollow, encoding="utf-8")
    commit(child, HOOKS)
    r = adopt(child, "--check", env=gh)
    assert r.returncode == 1 and "ShipQuick hooks" in r.stdout and "on purpose" not in r.stdout, r.stdout


def test_s658_a_listed_hook_file_may_add_its_own_hooks(child, gh):
    split(child, listing(HOOKS), differ=HOOKS)
    extra = "  - repo: local\n    hooks:\n      - id: mine\n        name: mine\n        entry: \"true\"\n        language: system\n"
    (child / HOOKS).write_text((child / HOOKS).read_text(encoding="utf-8").rstrip() + "\n" + extra, encoding="utf-8")
    commit(child, HOOKS)
    r = adopt(child, "--check", env=gh)
    assert r.returncode == 0 and f"{HOOKS} differs from dev on purpose" in r.stdout, r.stdout


def test_s658_a_bad_list_is_refused_on_the_kit_branch_too(child, gh):
    rule24_child(child)
    git(child, "checkout", "-q", "dev")
    (child / LIST).parent.mkdir(exist_ok=True)
    (child / LIST).write_text("not json", encoding="utf-8")
    commit(child, LIST)
    r = adopt(child, "--check", env=gh)
    assert r.returncode == 1 and "branch-overrides.json" in r.stdout, r.stdout


def test_s658_missing_evidence_or_a_wrong_checkout_does_not_pass(child, gh):
    split(child, listing(FEATURES))
    sub = child / "knowledge" / "shipquick_latest"
    sub.mkdir(parents=True, exist_ok=True)
    git(sub, "init", "-q")
    git(sub, "-c", "user.email=t@e.com", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "other")
    r = adopt(child, "--check", env=gh)
    assert r.returncode == 1 and "submodule checkout" in r.stdout, r.stdout
    git(child, "branch", "-q", "-D", "dev")
    git(child, "update-ref", "-d", "refs/remotes/origin/dev")
    r = adopt(child, "--check", env=gh)
    assert r.returncode == 1 and "kit branch dev not found" in r.stdout, r.stdout


def test_s658_a_kit_branch_named_main_works(child, gh):
    rule24_child(child)
    git(child, "branch", "-q", "-M", "main", "code")
    git(child, "branch", "-q", "-M", "dev", "main")
    git(child, "checkout", "-q", "code")
    call = child / ".github" / "workflows" / "shipquick-call.yml"
    for branch in ("main", "code"):
        git(child, "checkout", "-q", branch)
        call.write_text(call.read_text(encoding="utf-8").replace("kit_branch: dev", "kit_branch: main"), encoding="utf-8")
        if branch == "main":
            (child / LIST).parent.mkdir(exist_ok=True)
            (child / LIST).write_text(listing(FEATURES), encoding="utf-8")
        else:
            (child / FEATURES).write_text((child / FEATURES).read_text(encoding="utf-8") + "\n", encoding="utf-8")
        commit(child, str(call.relative_to(child)), LIST if branch == "main" else FEATURES)
    r = adopt(child, "--check", env=gh)
    assert r.returncode == 0 and f"{FEATURES} differs from main on purpose" in r.stdout, (r.stdout, r.stderr)


def test_s658_a_listed_file_that_is_missing_fails(child, gh):
    split(child, listing(FEATURES))
    git(child, "rm", "-q", FEATURES)
    git(child, "-c", "core.hooksPath=/dev/null", "commit", "-q", "-m", "x")
    r = adopt(child, "--check", env=gh)
    assert r.returncode == 1 and f"gate file {FEATURES} is not on main" in r.stdout, r.stdout


def bad_list_on_dev(child):
    rule24_child(child)
    git(child, "checkout", "-q", "dev")
    (child / LIST).parent.mkdir(exist_ok=True)
    (child / LIST).write_text("not json", encoding="utf-8")
    commit(child, LIST)
    git(child, "checkout", "-q", "main")


def test_s658_a_bad_list_alone_fails_a_code_branch(child, gh):
    bad_list_on_dev(child)
    r = adopt(child, "--check", env=gh)
    assert r.returncode == 1 and "branch-overrides.json" in r.stdout and "differs" not in r.stdout, r.stdout


def test_s658_gate_files_with_a_bad_list_writes_nothing(child, gh):
    split(child, "not json")
    before = (child / FEATURES).read_text(encoding="utf-8")
    r = adopt(child, "--gate-files")
    assert r.returncode == 2 and "Nothing was written" in r.stderr, (r.stdout, r.stderr)
    assert (child / FEATURES).read_text(encoding="utf-8") == before
    assert git(child, "diff", "--cached", "--name-only").strip() == ""


def test_s658_a_listed_hook_file_that_is_not_yaml_fails(child, gh):
    r = adopt(split(child, listing(HOOKS), differ=HOOKS, body="repos: [\n# check_local.sh id: shipquick-kit\n"), "--check", env=gh)
    assert r.returncode == 1 and "cannot be read as a hook config" in r.stdout, r.stdout


def test_s658_a_kit_copy_with_no_shipquick_hooks_fails(child, gh):
    split(child, listing(HOOKS), differ=HOOKS)
    git(child, "checkout", "-q", "dev")
    (child / HOOKS).write_text("repos: []\n", encoding="utf-8")
    commit(child, HOOKS)
    git(child, "checkout", "-q", "main")
    r = adopt(child, "--check", env=gh)
    assert r.returncode == 1 and "no ShipQuick hooks to compare with" in r.stdout, r.stdout
