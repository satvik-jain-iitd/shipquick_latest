"""Story #662: one source for who reviews and who merges (docs/MODES.md); every other copy agrees or points to it."""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
COPIES = ["CLAUDE.md", "plugin/rules-dense.md", "docs/TEAM_PROTOCOL.md", "README.md", "docs/development-flow.md", "docs/PLAN.md"]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def mergers():
    rows = re.findall(r"^\| (Manual|Semi|Auto) \|[^|]*\|[^|]*\|([^|]*)\|", read("docs/MODES.md"), re.M)
    return {mode: cell.strip() for mode, cell in rows}


def test_s662_every_copy_names_the_same_merger_for_each_mode():
    table = mergers()
    assert table["Manual"] == table["Semi"] == "the owner" and table["Auto"].startswith("a reviewer account")
    for name in COPIES:
        text = read(name)
        assert "docs/MODES.md" in text, f"{name} does not point to the one source"
        for old in ("The owner merges in the GitHub UI. No agent merges unless", "Owner merges the pull request", "Only the owner merges.",
                    "**The owner merges.**", "gates → owner merges", "The owner merges.", "merged by Claude after CI"):
            assert old not in text, f"{name} still says the owner always merges: {old!r}"


def test_s662_an_unset_mode_is_manual():
    assert "A mode that is not set or cannot be read is treated as manual" in read("docs/MODES.md")


@pytest.mark.parametrize("old", ["Agents never talk to each other directly", "The owner is the gate between the agents", "The owner is the only relay"])
def test_s662_no_copy_makes_the_owner_the_relay(old):
    for name in COPIES:
        assert old not in read(name), name


def test_s662_the_review_loop_keeps_full_reading_without_ritual_comments():
    for name in ("CLAUDE.md", "plugin/rules-dense.md"):
        text = read(name)
        assert "leaves comments on every changed file" not in text, name
        assert "reads every changed file" in text and "the summary lists the files read" in text, name
