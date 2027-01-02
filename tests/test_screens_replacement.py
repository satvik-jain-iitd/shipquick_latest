"""Story #663: a declared replacement for the screens check needs no fake `screens.sh --check` line. No network."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_screens_wired as csw  # noqa: E402
from test_gate_contract import job
from test_mandatory_checks import policy
from test_visual_contract import GOOD, merge, no, src

ROOT = Path(__file__).resolve().parents[1]
LINE = ("screens: a replacement is declared; it is proven only at a gate merge (review_merge.sh). "
        "This project is not fully qualified until a gate merge is seen.")
NOT_WIRED = "no workflow in .github/workflows runs"
DECLARED = policy({"dev": {"jobs": ["browser"], "visual": GOOD}})


def adopt(tmp_path, capsys, text, branch="dev", screens="Home | / | 1x1 | h\n"):
    (tmp_path / "screens.txt").write_text(screens, encoding="utf-8")
    argv = ["--screens-file", str(tmp_path / "screens.txt"), "--workflows-dir", str(tmp_path / "wf"), "--branch", branch,
            "--policy-file", str(tmp_path / "policy.json")]
    if text is not None:
        (tmp_path / "policy.json").write_text(text, encoding="utf-8")
    return csw.main(argv), capsys.readouterr().out


def test_s663_a_declared_replacement_needs_no_fake_wiring(tmp_path, capsys):
    code, out = adopt(tmp_path, capsys, DECLARED)
    assert code == 0 and NOT_WIRED not in out


def test_s663_an_accepted_replacement_says_it_is_not_fully_qualified(tmp_path, capsys):
    assert adopt(tmp_path, capsys, DECLARED)[1].strip() == LINE


@pytest.mark.parametrize("text", [None, policy({"dev": {"jobs": ["browser"]}}), policy({"main": {"jobs": ["browser"], "visual": GOOD}}),
                                  policy({"dev": {"not_applicable": "docs"}})])
def test_s663_without_a_replacement_the_current_rule_stays(tmp_path, capsys, text):
    code, out = adopt(tmp_path, capsys, text)
    assert code == 1 and NOT_WIRED in out


@pytest.mark.parametrize("text", ["", "not json", "[]", json.dumps({"version": 1}), policy({"dev": {"visual": GOOD}}),
                                  policy({"dev": {"jobs": ["browser"], "visual": {}}})])
def test_s663_a_policy_that_cannot_be_read_fails(tmp_path, capsys, text):
    code, out = adopt(tmp_path, capsys, text)
    assert code == 1 and "required-checks.json cannot be read" in out


def test_s663_the_policy_is_read_from_the_base():
    step = (ROOT / ".github/workflows/checks.yml").read_text(encoding="utf-8").split("check_screens_wired.py")[0]
    step = step.rsplit("- name:", 1)[1]
    assert "inputs.kit_branch || github.event.pull_request.base.sha" in step and "head" not in step
    assert "HTTP 404" in step and "exit 1" in step


def test_s663_a_missing_browser_job_blocks_the_merge():
    two = {**GOOD, "jobs": ["browser (chromium)", "browser (webkit)"]}
    source = src(entry={"jobs": two["jobs"], "visual": two})
    assert merge(source, jobs=[job(n) for n in two["jobs"]]) == 1
    no("webkit", source, jobs=(job("browser (chromium)"),))
    no("webkit", source, jobs=(job("browser (chromium)"), job("browser (webkit)", "skipped")))


def test_s663_a_branch_that_differs_only_in_case_has_no_replacement(tmp_path, capsys):
    code, out = adopt(tmp_path, capsys, DECLARED, branch="Dev")
    assert code == 1 and NOT_WIRED in out, out
