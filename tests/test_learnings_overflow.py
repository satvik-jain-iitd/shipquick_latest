"""Story #697 (feedback #512): a long kind on the Design learnings board continues in a new column."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import canvas_stage as cs  # noqa: E402

TH = cs.theme({})[0]
TINT = "#d9e7d6"
LABELS = ("The owner's taste", "Craft rules", "What testing taught")


def rows(kind, n):
    return [{"date": f"2026-11-{i % 28 + 1:02d}", "kind": kind, "text": f"row{i:03d} " + "word " * 39} for i in range(n)]


def board(data):
    return cs.learnings_board(data, "Design learnings", TINT, TH)


def lefts(html):
    return {int(x) for x in re.findall(r"<p style=\"position: absolute; left: (\d+)px", html)}


def test_a_long_kind_continues_in_a_new_column():
    html, w, h, problems = board(rows("owner", 60) + rows("craft", 2))
    assert problems == [] and h < cs.MAX_SIDE and w <= cs.MAX_SIDE, (h, w, problems)
    assert "The owner&#x27;s taste, more" in html or "The owner's taste, more" in html
    assert all(f"row{i:03d} " in html for i in range(60))
    assert w > board(rows("owner", 2))[1] and len(lefts(html)) >= 3


def test_a_short_board_keeps_one_column_per_kind():
    html, w, h, problems = board(rows("owner", 2) + rows("craft", 2) + rows("testing", 2))
    assert problems == [] and w == 2 * cs.LEARN_PAD + 3 * cs.LEARN_COL + 80 and ", more" not in html
    assert lefts(html) == {cs.LEARN_PAD + i * (cs.LEARN_COL + 40) for i in range(3)}


def test_a_board_too_wide_to_draw_is_a_problem():
    _, _, _, problems = board(rows("owner", 600))
    assert any("wider than" in p for p in problems), problems


def test_one_row_taller_than_the_limit_stays_in_its_own_column():
    data = [{"date": "2026-11-01", "kind": "owner", "text": "word " * 3000}]
    html, _, h, _ = board(data)
    assert h > cs.LEARN_MAX_H and ", more" not in html and lefts(html) == {cs.LEARN_PAD}, (h, lefts(html))
