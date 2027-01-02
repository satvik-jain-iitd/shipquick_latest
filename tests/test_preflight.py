"""Story #659: a read-only preflight before a required check is turned on. No network: `gh` is a fake."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import preflight   # noqa: E402

POLICY = json.dumps({"version": 1, "branches": {"dev": {"jobs": ["gate", "browser"]},
                                                "documents": {"not_applicable": "documents only"}}})


class Gh:
    """Answers by path. `fail` maps a path part to the stderr of a failed call."""

    def __init__(self, required=("gate",), rules=(), seen=(("gate", "github-actions"), ("browser", "github-actions")),
                 policy=POLICY, fail=None):
        self.calls, self.fail = [], fail or {}
        self.answers = {"/branches/": json.dumps({"protection": {"required_status_checks": {"contexts": list(required)}}}),
                        "/rules/": "".join(json.dumps(r) + "\n" for r in rules),
                        "/pulls?": json.dumps({"head": {"sha": "a" * 40}}) + "\n",
                        "/check-runs": "".join(json.dumps({"name": n, "app": {"slug": a}}) + "\n" for n, a in seen),
                        "/contents/": policy}

    def __call__(self, args, **kw):
        self.calls.append(args)
        path = args[2].replace("/rules/branches/", "/rules/")
        for part, err in self.fail.items():
            if part.replace("/rules/branches/", "/rules/") in path:
                return subprocess.CompletedProcess(args, 1, "", err)
        out = next(v for part, v in self.answers.items() if part in path)
        if out is None:
            return subprocess.CompletedProcess(args, 1, "", "gh: Not Found (HTTP 404)")
        return subprocess.CompletedProcess(args, 0, out, "")


def report(monkeypatch, capsys, gh, branch="dev", *extra):
    monkeypatch.setattr(subprocess, "run", gh)
    code = preflight.main(["--repo", "o/r", "--branch", branch, *extra])
    return code, capsys.readouterr().out


def test_s659_current_and_proposed_checks_are_listed(monkeypatch, capsys):
    rule = {"type": "required_status_checks", "parameters": {"required_status_checks": [{"context": "lint"}]}}
    code, out = report(monkeypatch, capsys, Gh(rules=[rule]))
    assert code == 0, out
    assert "required now: gate, lint" in out and "required after: browser, gate, lint" in out
    assert "1. require `browser`" in out


@pytest.mark.parametrize("fail", [{"/branches/": "gh: Not Found (HTTP 404)"}, {"/branches/": "HTTP 403"},
                                  {"/rules/branches/": "HTTP 500"}, {"/pulls?": "HTTP 500"}, {"/check-runs": "HTTP 500"},
                                  {"/contents/": "HTTP 403"}])
def test_s659_unreadable_rules_are_not_verified(monkeypatch, capsys, fail):
    code, out = report(monkeypatch, capsys, Gh(fail=fail))
    assert code == 1 and "not verified" in out and "require `" not in out and "required after" not in out


def test_s659_an_answer_with_no_protection_in_it_is_not_verified(monkeypatch, capsys):
    gh = Gh()
    gh.answers["/branches/"] = json.dumps({"protected": True})
    code, out = report(monkeypatch, capsys, gh)
    assert code == 1 and "not verified" in out


@pytest.mark.parametrize("seen", [[], [("Gate", "github-actions"), ("browser (webkit)", "github-actions")],
                                  [("gate", "github-actions"), ("browser", "some-bot")]])
def test_s659_a_check_never_seen_is_not_proposed_as_required(monkeypatch, capsys, seen):
    code, out = report(monkeypatch, capsys, Gh(required=(), seen=seen))
    assert "do not require `browser` yet" in out and "require `browser` (" not in out
    assert "browser" not in out.split("required after:")[1].split("\n")[0]


def test_s659_a_branch_with_nothing_to_check_proposes_nothing(monkeypatch, capsys):
    code, out = report(monkeypatch, capsys, Gh(), "documents")
    assert code == 0 and "documents only" in out and "require `" not in out


def test_s659_without_a_policy_the_names_must_be_given(monkeypatch, capsys):
    assert report(monkeypatch, capsys, Gh(policy=None))[0] == 1
    code, out = report(monkeypatch, capsys, Gh(policy=None), "dev", "--check", "browser")
    assert code == 0 and "1. require `browser`" in out
    assert report(monkeypatch, capsys, Gh(), "main")[0] == 1   # the policy does not list this branch


def test_s659_the_preflight_only_reads(monkeypatch, capsys):
    gh = Gh()
    report(monkeypatch, capsys, gh)
    assert gh.calls
    for args in gh.calls:
        assert args[:2] == ["gh", "api"] and args[2] != "graphql", args
        assert not [a for a in args[3:] if a.startswith(("-X", "--method", "-f", "-F", "--field", "--raw-field", "--input"))], args


def test_s659_a_branch_that_does_not_exist_is_not_blamed_on_the_policy_file(monkeypatch, capsys):
    gh = Gh(policy=None, fail={"/branches/": "gh: Not Found (HTTP 404)"})
    code, out = report(monkeypatch, capsys, gh, "nope")
    assert code == 1 and "nope cannot be read" in out and "required-checks.json" not in out, out
