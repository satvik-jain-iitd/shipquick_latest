"""Story #706: the review rules of feedback #511 are in docs/DESIGN_PROCESS.md, each one once."""
from pathlib import Path

PAGE = (Path(__file__).resolve().parents[1] / "docs" / "DESIGN_PROCESS.md").read_text(encoding="utf-8")
RULES = [
    "One thing per message in a design review",
    "Before and after for every case",
    "Remove first",
    "A tapped field shows its own border",
    "A list and its total agree",
    "what was picked in its place",                  # rule 6 of #511: the note on a rejected board
    "closes only after the fix is seen right on production",
    "A look is measured in a real browser",
    "is only a sample on a board",
]


def test_s511_the_review_rules_are_in_the_design_process():
    assert {rule: PAGE.count(rule) for rule in RULES} == {rule: 1 for rule in RULES}
