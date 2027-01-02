"""Story #723: with `close-on-merge` off, the story checks read `Refs #n`, and a pull request still names its story."""
import base64
import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
OFF = json.dumps({"version": 1, "features": {"close-on-merge": {"on": False}}})
ON = json.dumps({"version": 1, "features": {"close-on-merge": {"on": True}}})
STORY_CHECKS = ("check_story.py", "check_story_size.py", "check_intent_verify.py", "check_ac_trace.py")
# a labelled story that breaks every rule: no Who does it, no Size, no intent comment, no AC test
BAD = json.dumps({"labels": [{"name": "user-story"}], "body": "AC-1: x\n", "createdAt": "2030-01-01T00:00:00Z", "comments": []})
GH = """#!/usr/bin/env bash
echo "$*" >> "$STUB/calls"
case "$*" in
  issue\\ view*) cat "$STUB/issue" ;;
  pr\\ view*) echo '{"state":"MERGED","baseRefName":"dev","body":"Closes #9\\nRefs #9\\n"}' ;;
  "api repos/{owner}/{repo}") echo '{"default_branch":"main"}' ;;
  *repos/o/r/branches/documents*) echo '{}' ;;
  *shipquick-call.yml*) [ -f "$STUB/caller_500" ] && { echo "gh: HTTP 500" >&2; exit 1; }; [ -f "$STUB/caller" ] && cat "$STUB/caller" || { echo "gh: Not Found (HTTP 404)" >&2; exit 1; } ;;
  *features.json?ref=*) f="$STUB/flags-${2##*ref=}"; f="${f%% *}"; [ -f "$f" ] && cat "$f" || { echo "gh: Not Found (HTTP 404)" >&2; exit 1; } ;;
  *) echo "unexpected: $*" >&2; exit 1 ;;
esac
"""


@pytest.fixture
def world(tmp_path):
    stub, repo = tmp_path / "stub", tmp_path / "repo"
    stub.mkdir(); (repo / ".shipquick").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (stub / "gh").write_text(GH); (stub / "gh").chmod(0o755)
    (stub / "issue").write_text(BAD)

    def run(script, body, flags=None, ci=None, caller=None, title="feat: x"):
        """flags: the local file. ci: {branch: file} on GitHub, which turns the run into an Actions run."""
        f = repo / ".shipquick" / "features.json"
        f.write_text(flags) if flags else f.unlink(missing_ok=True)
        for old in stub.glob("flags-*"):
            old.unlink()
        env = {k: v for k, v in os.environ.items() if k not in ("GITHUB_BASE_REF", "GH_REPO")}
        env.update(PATH=f"{stub}:{env['PATH']}", STUB=str(stub))
        if ci is not None:
            env.update(GITHUB_BASE_REF="main", GH_REPO="o/r")
            for branch, text in ci.items():
                (stub / f"flags-{branch}").write_text(base64.b64encode(text.encode()).decode())
        (stub / "caller").unlink(missing_ok=True)
        if caller:
            (stub / "caller").write_text(caller)
        pr = tmp_path / "body.md"
        pr.write_text(body)
        args = {"check_intent_verify.py": ["--reviewers", "qa"], "check_ac_trace.py": ["--root", str(repo)]}.get(script, [])
        stdin = None
        if script == "check_closes.py":
            args, stdin = ["--title", title, "--author", "dev"], body
        else:
            args += ["--pr-body-file", str(pr)]
        return subprocess.run(["python3", str(SCRIPTS / script), *args], cwd=repo, env={**env, "PR_AUTHOR": "dev"},
                              input=stdin, capture_output=True, text=True)
    return run


@pytest.mark.parametrize("script", STORY_CHECKS)
def test_refs_is_read_by_the_story_checks_when_closing_is_off(world, script):
    for word in ("Refs", "ref", "References"):
        r = world(script, f"{word} #9\n", flags=OFF)
        assert r.returncode == 1 and "#9" in r.stdout + r.stderr, (word, r.stdout, r.stderr)
    r = world(script, "Refs #9\n", ci={"main": OFF})
    assert r.returncode == 1, (r.stdout, r.stderr)
    caller = "with:\n  kit_branch: documents\n"   # a rule-24 child: the flag lives on the kit branch
    r = world(script, "Refs #9\n", ci={"documents": OFF}, caller=caller)
    assert r.returncode == 1, (r.stdout, r.stderr)


def test_no_issue_line_fails_when_closing_is_off(world):
    r = world("check_closes.py", "no link\n", flags=OFF)
    assert r.returncode == 1 and "Refs #" in r.stdout, r.stdout
    for body in ("Refs #9\n", "Closes #9\n"):
        assert world("check_closes.py", body, flags=OFF).returncode == 0
    assert world("check_closes.py", "no link\n", flags=OFF, title="chore: x").returncode == 0


@pytest.mark.parametrize("script", STORY_CHECKS)
def test_refs_alone_is_no_link_when_closing_is_on(world, script):
    assert world(script, "Refs #9\n", flags=ON).returncode == 0
    assert world(script, "Refs #9\n", ci={"main": ON}).returncode == 0
    assert world(script, "Refs #9\n", ci={}).returncode == 0   # no file anywhere: on
    assert world("check_closes.py", "Refs #9\n", flags=ON).returncode == 1


def test_the_closer_closes_nothing_when_closing_is_off(tmp_path):
    (tmp_path / "gh").write_text(GH); (tmp_path / "gh").chmod(0o755)
    (tmp_path / "flags-dev").write_text(base64.b64encode(OFF.encode()).decode())
    env = {**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}", "STUB": str(tmp_path)}
    r = subprocess.run(["python3", str(SCRIPTS / "close_linked_issues.py"), "12", "--yes"], env=env, capture_output=True, text=True)
    assert r.returncode == 0 and "closing nothing" in r.stdout, (r.stdout, r.stderr)
    assert "issue" not in (tmp_path / "calls").read_text()


@pytest.mark.parametrize("script", STORY_CHECKS)
def test_an_unknown_flag_fails_and_never_passes(world, script, tmp_path):
    def failed(r, why):
        assert r.returncode == 1 and why in r.stdout + r.stderr and "Traceback" not in r.stderr, (r.stdout, r.stderr)
    failed(world(script, "Refs #9\n", flags="{oops"), "cannot tell")
    failed(world(script, "Refs #9\n", ci={"main": OFF}, caller="x: 1\n  kit_branch: ${{ inputs.k }}\n"), "kit_branch")
    failed(world(script, "Refs #9\n", ci={"main": OFF}, caller="  kit_branch: gone\n"), "gone")   # named and missing
    (tmp_path / "stub" / "caller_500").write_text("1")
    failed(world(script, "Refs #9\n", ci={"main": OFF}), "shipquick-call.yml")


@pytest.mark.parametrize("script", STORY_CHECKS)
def test_refs_needs_a_hash_and_says_when_nothing_was_checked(world, script, tmp_path):
    r = world(script, "Refs 9\n", flags=OFF)
    assert r.returncode == 0 and "nothing was checked" in r.stdout, (r.stdout, r.stderr)
    (tmp_path / "stub" / "issue").write_text(BAD.replace("user-story", "bug"))
    r = world(script, "Refs #9\n", flags=OFF)
    assert r.returncode == 0 and "nothing was checked" in r.stdout, (r.stdout, r.stderr)
    assert "nothing was checked" not in world(script, "Closes #9\n", flags=ON).stdout


@pytest.mark.parametrize("script", STORY_CHECKS)
def test_the_flag_is_not_read_for_a_story_named_with_closes(world, script, tmp_path):
    world(script, "Closes #9\n", ci={"main": OFF})
    assert "features.json" not in (tmp_path / "stub" / "calls").read_text()
