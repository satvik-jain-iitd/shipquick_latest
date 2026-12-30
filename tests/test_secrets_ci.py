"""Story SQ-CI-008C: the framework and every child scan a PR's commits with the same fail-closed script, and the gate needs it."""
import re
from pathlib import Path

WF = Path(__file__).resolve().parents[1] / ".github/workflows"


def job(name, wf):
    return re.search(rf"^  {name}:\n(.*?)(?=^  [a-z][a-z-]*:$|\Z)", (WF / wf).read_text(), re.M | re.S).group(1)


def test_a_child_has_a_secret_scan_that_no_switch_turns_off():
    j = job("secret-scan", "checks.yml")
    assert "check_secrets_push.sh" in j and "fromJSON" not in j and "sha256sum -c" in j


def test_the_child_gate_needs_the_secret_scan():
    assert re.search(r"needs: \[[^]]*\bsecret-scan\b", job("gate", "checks.yml"))


def test_the_framework_scans_a_pr_with_the_same_script():
    assert "scripts/check_secrets_push.sh -" in job("secret-scan", "ci.yml")


def test_the_framework_tests_have_the_scanner():
    assert "gitleaks" in job("test", "ci.yml")
