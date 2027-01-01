"""Story #665: one evidence record. Progress goes in comments; the body changes only for required evidence."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def guide():
    text = (ROOT / "docs" / "PR_RULES.md").read_text(encoding="utf-8")
    return text.partition("## 3. Draft and Ready")[2].partition("\n## ")[0]


def template():
    return (ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md").read_text(encoding="utf-8")


def test_s665_progress_goes_in_comments():
    for words in ("Keep the PR Draft until your self-review passes", "Ask for the review early",
                  "Progress goes in a PR comment, not in the body"):
        assert words in guide(), words
    assert "Progress goes in a PR comment, not in this body" in template()


def test_s665_new_evidence_needs_fresh_checks_and_review():
    for words in ("Edit the body only to add or correct required evidence", "wait for the new check results",
                  "An approval does not carry over to new code", "one review with one verdict",
                  "Answer each point in its thread"):
        assert words in guide(), words
