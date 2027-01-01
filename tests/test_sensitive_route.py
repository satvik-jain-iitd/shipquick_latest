"""Story #664: one owner yes for a protected diff, none for routine work. The page and the gate agree."""
from pathlib import Path

from test_review_merge import PROTECTED, YES, env, refused, with_review  # noqa: F401 (env is a fixture)

ROOT = Path(__file__).resolve().parents[1]
HEADING = "## When the owner's yes is needed (story #664)"


def section():
    return (ROOT / "docs" / "MODES.md").read_text(encoding="utf-8").partition(HEADING)[2].partition("\n## ")[0]


def rows():
    return {tuple(c.strip() for c in line.strip("|").split("|")[:2]): line
            for line in section().splitlines() if line.startswith("| ") and not line.startswith("| Diff")}


def test_s664_the_matrix_names_every_mode_and_risk():
    for diff in ("Routine", "Protected", "Owner-only"):
        for mode in ("Manual or Semi", "Auto"):
            assert (diff, mode) in rows(), (diff, mode)
    assert "no owner step" in rows()[("Routine", "Auto")]
    assert "one yes" in rows()[("Protected", "Auto")]
    for diff in ("Routine", "Protected", "Owner-only"):
        assert "the owner merges" in rows()[(diff, "Manual or Semi")]


def test_s664_an_unclear_mode_stays_manual(env):  # noqa: F811
    assert "unclear is treated as Manual" in section()
    r, merged = env(mode=None)
    assert r.returncode == 1 and "pr merge" not in merged, r.stdout + r.stderr


def test_s664_a_yes_on_an_older_commit_does_not_merge_the_new_one(env):  # noqa: F811
    assert "A new commit needs a new approval and a new yes" in section()
    pr = with_review(YES)
    pr["headRefOid"] = "def456"
    r, merged = env(pr=pr, pr_files=PROTECTED)
    assert r.returncode == 1 and "pr merge" not in merged, r.stdout + r.stderr
