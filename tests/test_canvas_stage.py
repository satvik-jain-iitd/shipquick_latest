# The canvas layout tool: every board once, no overlap, nothing outside its section's board, tiles under 8000, the same input gives the same layout.
import json, os, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import canvas_stage as cs


def board(): return {"x": 0, "y": 0, "w": 390, "h": 844, "title": "x"}


def canvas(names, notes=None):
    return {"v": 3, "boards": {n: board() for n in names}, "order": list(names), "notes": notes or {}, "pages": [], "title": "t"}


TINTS = {"sage": "#bfcfb4", "teal": "#cfd998", "yellow": "#ffde59"}   # fixture values only; a project's own come from its manifest


def manifest(rows, start=True):
    return {"start_here": "read me" if start else None, "tints": TINTS, "ink": "#263528", "remove_notes": ["old-title"], "sections": [
        {"id": "a", "title": "Section 1 · A", "purpose": "p", "prefix": "LIVE", "tint": "sage", "rows": rows[0]},
        {"id": "b", "title": "Section 2 · B", "purpose": "p", "prefix": "DESIGN", "tint": "teal", "rows": rows[1]},
        {"id": "c", "title": "Section 3 · C", "purpose": "p", "prefix": "IN TALK", "tint": "yellow", "rows": rows[2]}]}


class Layout(unittest.TestCase):
    def setUp(self):
        self.c = canvas(["A.dc.html", "B.dc.html", "C.dc.html", "D.dc.html", "E.dc.html", "F.dc.html"], {"n1": {"w": 360, "x": 9, "y": 9, "text": "one"}, "n2": {"w": 360, "x": 9, "y": 9, "text": "two"}, "cs-old": {"w": 360, "x": 0, "y": 0, "text": "mine"}, "old-title": {"w": 360, "x": 0, "y": 0, "text": "named"}, "owner-note": {"w": 360, "x": 5000, "y": 5000, "text": "his"}})
        self.m = manifest([[{"id": "1a", "title": "1a", "boards": ["A.dc.html", "B.dc.html"], "notes": ["n1"]}, {"id": "1b", "title": "1b", "boards": ["C.dc.html"], "notes": []}],
                           [{"id": "2a", "title": "2a", "boards": ["D.dc.html", "E.dc.html"], "notes": ["n2"]}],
                           [{"id": "3a", "title": "3a", "boards": ["F.dc.html"], "notes": []}]])

    def test_S1_every_board_placed_once_prefixed_and_nothing_overlaps(self):
        new, bg, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])
        self.assertEqual(new["boards"]["A.dc.html"]["title"], "LIVE · x")
        self.assertEqual(new["boards"]["D.dc.html"]["title"], "DESIGN · x")
        self.assertLess(new["boards"]["A.dc.html"]["y"], new["boards"]["C.dc.html"]["y"])     # row 1a above row 1b
        self.assertEqual(new["boards"]["B.dc.html"]["x"], 470)
        self.assertEqual(cs.check_existing(new), [])

    def test_S2_a_background_board_per_section_listed_first_and_holding_everything(self):
        new, bg, _ = cs.layout(self.c, self.m)
        bgs = [k for k in new["boards"] if k.startswith("bg/")]
        self.assertEqual(sorted(bgs), ["bg/section-1-1.dc.html", "bg/section-2-1.dc.html", "bg/section-3-1.dc.html", "bg/start.dc.html"])
        self.assertEqual(sorted(new["order"][:4]), sorted(bgs))
        s1 = new["boards"]["bg/section-1-1.dc.html"]
        for k in ["A.dc.html", "B.dc.html", "C.dc.html"]:
            e = new["boards"][k]
            self.assertTrue(cs.inside(cs.box(e["x"], e["y"], e["w"], e["h"], k), cs.box(s1["x"], s1["y"], s1["w"], s1["h"], "s1"), cs.PAD - 1), k)
        n1 = new["notes"]["n1"]
        self.assertTrue(cs.inside(cs.box(n1["x"], n1["y"], 360, 480, "n1"), cs.box(s1["x"], s1["y"], s1["w"], s1["h"], "s1"), cs.PAD - 1))
        self.assertIn("Section 1 · A", bg["project/bg/section-1-1.dc.html"])

    def test_S3_a_board_the_manifest_forgets_lands_in_the_unsorted_row_of_section_3(self):
        self.c["boards"]["G.dc.html"] = board()
        new, bg, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])
        self.assertEqual(new["boards"]["G.dc.html"]["title"], "UNSORTED · x")
        self.assertIn("Unsorted", bg["project/bg/section-3-1.dc.html"])   # the row title is painted on section 3's board

    def test_S4_a_board_in_two_rows_or_missing_is_a_problem_and_nothing_is_written(self):
        self.assertTrue(any("no sections" in p for p in cs.layout(self.c, {"tints": TINTS, "ink": "#263528", "sections": []})[2]))
        self.m["sections"][2]["rows"][0]["boards"].append("A.dc.html")
        self.m["sections"][2]["rows"][0]["boards"].append("Z.dc.html")
        _, _, problems = cs.layout(self.c, self.m)
        self.assertTrue(any("two rows" in p for p in problems) and any("not on the canvas" in p for p in problems))
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "project").mkdir(); (Path(d) / "project" / "canvas.json").write_text(json.dumps(self.c)); mp = Path(d) / "m.json"; mp.write_text(json.dumps(self.m))
            self.assertEqual(cs.main(["--manifest", str(mp), "--canvas", d, "--apply"]), 1)
            self.assertFalse((Path(d) / "project" / "bg").exists())

    def test_S5_a_section_taller_than_8000_splits_into_stacked_tiles(self):
        names = [f"T{i}.dc.html" for i in range(9)]
        c = canvas(names); rows = [[{"id": f"1{chr(97 + i)}", "title": "r", "boards": [names[i]], "notes": []} for i in range(9)], [{"id": "2a", "title": "2a", "boards": [], "notes": []}], [{"id": "3a", "title": "3a", "boards": [], "notes": []}]]
        new, bg, problems = cs.layout(c, manifest(rows))
        self.assertEqual(problems, [])
        tiles = sorted(k for k in new["boards"] if k.startswith("bg/section-1-"))
        self.assertGreaterEqual(len(tiles), 2)
        for t in tiles: self.assertLessEqual(new["boards"][t]["h"], 8000)
        self.assertEqual(new["boards"][tiles[0]]["y"] + new["boards"][tiles[0]]["h"], new["boards"][tiles[1]]["y"])   # stacked, no gap
        second = bg["project/" + tiles[1]]
        self.assertNotIn("<h1", second)   # a continued tile has no band, so its first row title cannot sit on one
        self.assertIn("<h2", second)      # but it carries the row titles of its rows

    def test_S6_the_same_input_gives_the_same_layout_twice(self):
        a, _, _ = cs.layout(self.c, self.m); b, _, _ = cs.layout(a, self.m)
        self.assertEqual({k: (v["x"], v["y"], v["title"]) for k, v in a["boards"].items()}, {k: (v["x"], v["y"], v["title"]) for k, v in b["boards"].items()})

    def test_S8_every_word_on_a_board_is_ink_on_its_fill_at_4_5_to_1_and_titles_live_on_the_board(self):
        for tint in TINTS.values(): self.assertGreaterEqual(cs.contrast("#263528", cs.tile_fill(tint)), 4.5, tint)
        new, bg, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])
        self.assertFalse([k for k, n in new["notes"].items() if n.get("kind") == "title1"])   # no title note: the editor picks its colour, we cannot
        self.assertIn(">1a<", bg["project/bg/section-1-1.dc.html"])
        self.assertIn("color: #263528", bg["project/bg/section-1-1.dc.html"])
        self.assertIn("read me", bg["project/bg/start.dc.html"])   # the start text is painted on its board too, not a sticky
        self.assertNotIn("start-here", new["notes"])

    def test_S9_the_colours_come_from_the_manifest_and_a_missing_or_low_contrast_one_stops_the_run(self):
        m = json.loads(json.dumps(self.m)); m.pop("tints"); m.pop("ink")
        _, _, problems = cs.layout(self.c, m)
        self.assertTrue(any("no tints" in p for p in problems) and any("no ink" in p for p in problems))
        m = json.loads(json.dumps(self.m)); m["ink"] = "#f0f0f0"   # light ink on a light fill
        _, _, problems = cs.layout(self.c, m)
        self.assertTrue(any("under 4.5:1" in p for p in problems))
        self.assertNotIn("#bfcfb4", open(cs.__file__).read())   # no project colour in the tool itself

    def test_S10_the_tool_removes_only_its_own_notes_and_the_ones_the_manifest_names(self):
        new, _, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])
        self.assertNotIn("cs-old", new["notes"]); self.assertNotIn("old-title", new["notes"])
        self.assertIn("owner-note", new["notes"])
        self.assertEqual(new["notes"]["owner-note"]["x"], 5000)   # an unnamed note of the owner keeps its place

    def test_S7_check_existing_finds_an_overlap(self):
        new, _, _ = cs.layout(self.c, self.m)
        new["boards"]["B.dc.html"]["x"] = new["boards"]["A.dc.html"]["x"] + 10
        self.assertTrue(any("overlaps" in p for p in cs.check_existing(new)))

    def test_S11_a_production_board_with_no_provenance_refuses_and_writes_nothing(self):
        self.m["sections"][0]["id"] = "production"   # section "a" becomes Production for this test
        _, _, problems = cs.layout(self.c, self.m)
        self.assertTrue(any("A.dc.html" in p and "no PR and approved date" in p for p in problems), problems)
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "project").mkdir(); (Path(d) / "project" / "canvas.json").write_text(json.dumps(self.c)); mp = Path(d) / "m.json"; mp.write_text(json.dumps(self.m))
            self.assertEqual(cs.main(["--manifest", str(mp), "--canvas", d, "--apply"]), 1)
            self.assertFalse((Path(d) / "project" / "bg").exists())

    def test_S12_a_production_board_with_pr_and_approved_is_fine_a_plain_string_outside_production_still_works(self):
        self.m["sections"][0]["id"] = "production"
        self.m["sections"][0]["rows"][0]["boards"] = [{"board": "A.dc.html", "pr": "#142", "approved": "2026-10-28"}]
        self.m["sections"][0]["rows"][1]["boards"] = [{"board": "C.dc.html", "pr": "#140", "approved": "2026-10-20"}]
        self.m["sections"][1]["rows"][0]["boards"] = ["B.dc.html", "D.dc.html", "E.dc.html"]   # section "b" is not Production: plain strings are fine
        _, _, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])

    def test_S13_a_production_board_entry_missing_only_approved_still_refuses(self):
        self.m["sections"][0]["id"] = "production"
        self.m["sections"][0]["rows"][0]["boards"] = [{"board": "A.dc.html", "pr": "#142"}, "B.dc.html"]
        self.m["sections"][0]["rows"][1]["boards"] = [{"board": "C.dc.html", "pr": "#140", "approved": "2026-10-20"}]
        _, _, problems = cs.layout(self.c, self.m)
        self.assertTrue(any("A.dc.html" in p and "no PR and approved date" in p for p in problems), problems)

    def test_S14_a_non_production_section_never_needs_provenance(self):
        new, _, problems = cs.layout(self.c, self.m)   # sections "b" and "c" in setUp, plain strings throughout
        self.assertEqual(problems, [])

    # ---- review blocker on PR #129: a "baseline" pr is a fake provenance escape hatch unless gated by date ----
    def test_S15_a_baseline_pr_approved_on_or_before_provenance_since_passes(self):
        self.m["provenance_since"] = "2026-10-01"
        self.m["sections"][0]["id"] = "production"
        self.m["sections"][0]["rows"][0]["boards"] = [{"board": "A.dc.html", "pr": "baseline", "approved": "2026-09-15"}]
        self.m["sections"][0]["rows"][1]["boards"] = [{"board": "C.dc.html", "pr": "baseline", "approved": "2026-10-01"}]   # on the cutoff: still fine
        self.m["sections"][1]["rows"][0]["boards"] = ["B.dc.html", "D.dc.html", "E.dc.html"]
        _, _, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])

    def test_S16_a_baseline_pr_approved_after_provenance_since_refuses(self):
        self.m["provenance_since"] = "2026-10-01"
        self.m["sections"][0]["id"] = "production"
        self.m["sections"][0]["rows"][0]["boards"] = [{"board": "A.dc.html", "pr": "baseline", "approved": "2026-10-02"}]
        self.m["sections"][0]["rows"][1]["boards"] = [{"board": "C.dc.html", "pr": "#140", "approved": "2026-10-20"}]
        _, _, problems = cs.layout(self.c, self.m)
        self.assertTrue(any("A.dc.html" in p and "baseline" in p for p in problems), problems)

    def test_S17_a_baseline_pr_with_no_provenance_since_set_refuses(self):
        self.m["sections"][0]["id"] = "production"
        self.m["sections"][0]["rows"][0]["boards"] = [{"board": "A.dc.html", "pr": "baseline", "approved": "2026-09-15"}]
        self.m["sections"][0]["rows"][1]["boards"] = [{"board": "C.dc.html", "pr": "#140", "approved": "2026-10-20"}]
        _, _, problems = cs.layout(self.c, self.m)
        self.assertTrue(any("A.dc.html" in p and "baseline" in p and "not set" in p for p in problems), problems)

    def test_S18_a_plain_filename_or_free_text_as_pr_refuses(self):
        self.m["provenance_since"] = "2026-10-01"
        self.m["sections"][0]["id"] = "production"
        self.m["sections"][0]["rows"][0]["boards"] = [{"board": "A.dc.html", "pr": "Checkout.dc.html", "approved": "2026-09-15"}]
        self.m["sections"][0]["rows"][1]["boards"] = [{"board": "C.dc.html", "pr": "approved by Satvik", "approved": "2026-10-20"}]
        _, _, problems = cs.layout(self.c, self.m)
        self.assertTrue(any("A.dc.html" in p and "is not" in p for p in problems), problems)
        self.assertTrue(any("C.dc.html" in p and "is not" in p for p in problems), problems)


LEARN = [{"date": "2026-11-01", "kind": "craft", "text": "Main button last"},
         {"date": "2026-11-09", "kind": "owner", "text": "He likes warm words", "link": "https://example.com/1"},
         {"date": "2026-11-05", "kind": "owner", "text": "No grey on grey"},
         {"date": "2026-11-03", "kind": "testing", "text": "Thumbs miss the top"}]


class Columns(unittest.TestCase):
    """Story #165: stages as columns, left to right, ending on a Design learnings board."""

    def setUp(self):
        self.c = canvas(["A.dc.html", "B.dc.html", "C.dc.html", "D.dc.html"])
        self.m = manifest([[{"id": "1a", "title": "1a", "boards": ["A.dc.html", "B.dc.html"], "notes": []}],
                           [{"id": "2a", "title": "2a", "boards": ["C.dc.html"], "notes": []}],
                           [{"id": "3a", "title": "3a", "boards": ["D.dc.html"], "notes": []}]])
        self.m["layout"] = "columns"
        self.m["sections"].append({"id": "learnings", "title": "Section 4 · Design learnings", "purpose": "p", "prefix": "LEARNINGS",
                                   "tint": "sage", "rows": [], "learnings": LEARN})

    def first_tiles(self, new):
        return [new["boards"][f"bg/section-{n}-1.dc.html"] for n in range(1, 5)]

    def test_S22_columns_mode_puts_each_section_right_of_the_one_before_on_one_top_line(self):
        new, _, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])
        tiles = self.first_tiles(new)
        for a, b in zip(tiles, tiles[1:]):
            self.assertGreater(b["x"], a["x"] + a["w"])   # fully right of the column before it
            self.assertEqual(a["y"], b["y"])               # every column starts on the same line
        self.assertEqual(cs.check_existing(new), [])

    def test_S23_columns_mode_without_a_learnings_section_is_a_problem(self):
        self.m["sections"].pop()
        _, _, problems = cs.layout(self.c, self.m)
        self.assertTrue(any("learnings" in p for p in problems), problems)

    def test_S24_the_learnings_board_has_three_columns_newest_on_top_and_sits_in_its_section(self):
        new, files, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])
        html = files["project/design-learnings.dc.html"]
        for head in ("The owner's taste", "Craft rules", "What testing taught"): self.assertIn(head, html)
        self.assertLess(html.index("He likes warm words"), html.index("No grey on grey"))   # newest on top
        e = new["boards"]["design-learnings.dc.html"]; s4 = new["boards"]["bg/section-4-1.dc.html"]
        self.assertTrue(cs.inside(cs.box(e["x"], e["y"], e["w"], e["h"], "l"), cs.box(s4["x"], s4["y"], s4["w"], s4["h"], "s4"), cs.PAD - 1))
        self.assertTrue(e["title"].startswith("LEARNINGS · "))

    def test_s_a_tall_learnings_row_opens_no_empty_column(self):
        """Story #705: a new column starts only when the column already holds a row."""
        self.m["sections"][3]["learnings"] = [{"date": "2026-11-09", "kind": "craft", "text": "word " * 2100}]
        _, files, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])
        html = files["project/design-learnings.dc.html"]
        self.assertIn("word word", html)
        self.assertNotIn(", more", html)

    def test_S25_a_learnings_row_with_an_unknown_kind_is_a_problem(self):
        self.m["sections"][3]["learnings"] = LEARN + [{"date": "2026-11-09", "kind": "vibes", "text": "x"}]
        _, _, problems = cs.layout(self.c, self.m)
        self.assertTrue(any("vibes" in p for p in problems), problems)

    def test_S33_layout_twice_on_one_manifest_object_leaves_the_manifest_as_it_was(self):
        before = json.dumps(self.m, sort_keys=True)
        cs.layout(self.c, self.m); new, _, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])
        self.assertEqual(json.dumps(self.m, sort_keys=True), before)   # the learnings row goes into a copy, never the manifest's own rows
        self.assertEqual(self.m["sections"][3]["rows"], [])

    def test_S26_columns_mode_gives_the_same_layout_twice(self):
        a, _, _ = cs.layout(self.c, self.m); b, _, problems = cs.layout(a, self.m)
        self.assertEqual(problems, [])
        self.assertEqual({k: (v["x"], v["y"]) for k, v in a["boards"].items()}, {k: (v["x"], v["y"]) for k, v in b["boards"].items()})


class Options(unittest.TestCase):
    """Story #148: options put to the owner differ in their words; a rejected board carries the owner's reason."""

    def setUp(self):
        self.c = canvas(["A.dc.html", "B.dc.html", "C.dc.html"])
        self.m = manifest([[{"id": "1a", "title": "1a", "boards": ["C.dc.html"], "notes": []}],
                           [{"id": "2a", "title": "2a", "options": True, "boards": [{"board": "A.dc.html", "copy": "Your street, your cook"},
                                                                                     {"board": "B.dc.html", "copy": "Hot food from next door"}], "notes": []}],
                           [{"id": "3a", "title": "3a", "boards": [], "notes": []}]])

    def test_S27_an_options_row_whose_boards_name_different_copy_passes(self):
        self.assertEqual(cs.layout(self.c, self.m)[2], [])

    def test_S28_an_option_board_with_no_copy_line_is_a_problem(self):
        self.m["sections"][1]["rows"][0]["boards"][1] = "B.dc.html"
        problems = cs.layout(self.c, self.m)[2]
        self.assertTrue(any("B.dc.html" in p and "copy" in p for p in problems), problems)

    def test_S29_two_options_with_the_same_copy_are_a_problem(self):
        self.m["sections"][1]["rows"][0]["boards"][1]["copy"] = " your street, your cook "
        problems = cs.layout(self.c, self.m)[2]
        self.assertTrue(any("same copy" in p for p in problems), problems)

    def test_S30_a_rejected_board_with_no_reason_is_a_problem_and_with_one_passes(self):
        self.m["sections"][2]["rows"][0].update({"prefix": "REJECTED", "boards": ["C.dc.html"]})
        self.m["sections"][0]["rows"][0]["boards"] = []
        problems = cs.layout(self.c, self.m)[2]
        self.assertTrue(any("C.dc.html" in p and "reason" in p for p in problems), problems)
        self.m["sections"][2]["rows"][0]["boards"] = [{"board": "C.dc.html", "reason": "Looked like every other app"}]
        self.assertEqual(cs.layout(self.c, self.m)[2], [])

    def reject_two(self):
        self.m["sections"][2]["rows"][0].update({"prefix": "REJECTED", "boards": ["C.dc.html", "B.dc.html"]})
        self.m["sections"][0]["rows"][0]["boards"] = []
        self.m["sections"][1]["rows"][0].update({"options": False, "boards": ["A.dc.html"]})

    def test_S31_an_old_rejected_board_on_the_baseline_passes_a_new_one_still_stops(self):
        self.reject_two(); self.m["rejected_baseline"] = ["C.dc.html"]
        problems = cs.layout(self.c, self.m)[2]
        self.assertFalse(any("C.dc.html" in p for p in problems), problems)
        self.assertTrue(any("B.dc.html" in p and "reason" in p for p in problems), problems)

    def test_S32_write_rejected_baseline_fills_the_list_once_then_apply_passes_and_warns(self):
        import io, contextlib
        self.reject_two()
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "project").mkdir(); (Path(d) / "project" / "canvas.json").write_text(json.dumps(self.c)); mp = Path(d) / "m.json"; mp.write_text(json.dumps(self.m))
            self.assertEqual(cs.main(["--manifest", str(mp), "--canvas", d, "--write-rejected-baseline"]), 0)
            self.assertEqual(json.loads(mp.read_text())["rejected_baseline"], ["B.dc.html", "C.dc.html"])
            out = io.StringIO()
            with contextlib.redirect_stdout(out): code = cs.main(["--manifest", str(mp), "--canvas", d, "--apply"])
            self.assertEqual(code, 0, out.getvalue())
            self.assertIn("WARN B.dc.html", out.getvalue())


class Publish(unittest.TestCase):
    """Story #163: the publish list comes from canvas.json, never from memory, and a listing is checked against it."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); root = Path(self.d.name)
        c = canvas(["A.dc.html", "B.dc.html"])
        c["boards"]["bg/section-3-1.dc.html"] = board(); c["boards"]["bg/section-3-2.dc.html"] = board()
        (root / "project").mkdir(); (root / "project" / "canvas.json").write_text(json.dumps(c))
        self.root = root

    def tearDown(self): self.d.cleanup()

    def run_main(self, *args):
        import io, contextlib
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = cs.main(["--canvas", str(self.root), *args])
        return code, out.getvalue()

    def test_S19_publish_list_prints_canvas_json_every_bg_tile_and_every_board(self):
        code, out = self.run_main("--publish-list")
        self.assertEqual(code, 0)
        self.assertEqual(sorted(out.split()), ["project/A.dc.html", "project/B.dc.html", "project/bg/section-3-1.dc.html",
                                               "project/bg/section-3-2.dc.html", "project/canvas.json"])

    def test_S20_verify_names_each_tile_or_board_missing_from_the_listing_and_fails(self):
        listing = self.root / "listing.txt"
        listing.write_text("project/canvas.json\nproject/A.dc.html  1.2 KB\nproject/B.dc.html\nproject/bg/section-3-1.dc.html\n")
        code, out = self.run_main("--verify", str(listing))
        self.assertEqual(code, 1)
        self.assertIn("project/bg/section-3-2.dc.html", out)
        self.assertNotIn("MISSING project/A.dc.html", out)

    def test_S21_verify_passes_when_the_listing_holds_every_named_file(self):
        listing = self.root / "listing.txt"
        _, full = self.run_main("--publish-list"); listing.write_text(full)
        code, _ = self.run_main("--verify", str(listing))
        self.assertEqual(code, 0)


REGISTRY = {"components": [   # fixture values only: made-up component names and issue numbers
    {"name": "Stepper", "platform": "android", "base": "Slider", "request": 12, "twin": 13, "doc": "ui/components/Stepper/Stepper.doc.mjs"},
    {"name": "Stepper", "platform": "ios", "base": "Slider", "request": 13, "twin": 12, "status": "building"},
    {"name": "RatingRow", "platform": "android", "base": "Row", "request": 20}]}


class DesignSystem(unittest.TestCase):
    """Story #188: a Design system board, made from the registry, right after the Design learnings board."""

    def setUp(self):
        self.d = tempfile.TemporaryDirectory(); root = Path(self.d.name)
        self.reg = root / "registry.json"; self.reg.write_text(json.dumps(REGISTRY))
        self.c = canvas(["A.dc.html", "B.dc.html", "C.dc.html", "D.dc.html"])
        self.m = manifest([[{"id": "1a", "title": "1a", "boards": ["A.dc.html", "B.dc.html"], "notes": []}],
                           [{"id": "2a", "title": "2a", "boards": ["C.dc.html"], "notes": []}],
                           [{"id": "3a", "title": "3a", "boards": ["D.dc.html"], "notes": []}]])
        self.m["layout"] = "columns"; self.m["registry"] = str(self.reg)
        self.m["sections"].append({"id": "learnings", "title": "Section 4 · Design learnings", "purpose": "p", "prefix": "LEARNINGS",
                                   "tint": "sage", "rows": [], "learnings": LEARN})

    def tearDown(self): self.d.cleanup()

    def test_S34_the_registry_renders_a_board_with_every_component_row_under_its_platform_right_after_learnings(self):
        new, files, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, [])
        html = files["project/design-system.dc.html"]
        for head in ("Android", "iOS"): self.assertIn(head, html)
        for word in ("Stepper", "RatingRow", "Slider", "ui/components/Stepper/Stepper.doc.mjs", "building", "twin #13", "no twin yet"): self.assertIn(word, html)
        self.assertEqual(html.count("<b>Stepper</b>"), 2)   # one row per platform
        self.assertEqual(html.count("ui/components/Stepper/Stepper.doc.mjs"), 2)   # the doc path given on android, the default on ios
        self.assertIn("color: #263528", html)      # ink on the fill, the same 4.5:1 the theme checks
        self.assertGreaterEqual(cs.contrast("#263528", cs.tile_fill(TINTS["sage"])), 4.5)
        ds, learn = new["boards"]["design-system.dc.html"], new["boards"]["design-learnings.dc.html"]
        self.assertEqual(ds["y"], learn["y"]); self.assertGreater(ds["x"], learn["x"] + learn["w"])   # the same row, right after it
        s4 = new["boards"]["bg/section-4-1.dc.html"]
        self.assertTrue(cs.inside(cs.box(ds["x"], ds["y"], ds["w"], ds["h"], "d"), cs.box(s4["x"], s4["y"], s4["w"], s4["h"], "s4"), cs.PAD - 1))
        self.assertTrue(ds["title"].startswith("LEARNINGS · "))
        self.assertEqual(cs.check_existing(new), [])

    def test_S35_a_missing_registry_or_an_unknown_platform_is_a_problem_and_no_registry_key_means_no_board(self):
        self.m["registry"] = str(self.reg.with_name("gone.json"))
        self.assertTrue(any("gone.json" in p for p in cs.layout(self.c, self.m)[2]))
        self.reg.write_text(json.dumps({"components": REGISTRY["components"] + [{"name": "Grid", "platform": "web", "base": "Box", "request": 30}]}))
        self.m["registry"] = str(self.reg)
        self.assertTrue(any("Grid" in p and "web" in p for p in cs.layout(self.c, self.m)[2]))
        self.m.pop("registry")
        new, files, problems = cs.layout(self.c, self.m)
        self.assertEqual(problems, []); self.assertNotIn("project/design-system.dc.html", files); self.assertNotIn("design-system.dc.html", new["boards"])

    def test_S37_a_registry_in_a_rows_layout_with_no_learnings_section_is_a_problem_not_silence(self):
        self.m.pop("layout"); self.m["sections"] = [s for s in self.m["sections"] if s.get("id") != "learnings"]
        new, files, problems = cs.layout(self.c, self.m)
        self.assertTrue(any("registry" in p and "learnings" in p for p in problems), problems)
        self.assertNotIn("project/design-system.dc.html", files)

    def test_S38_a_registry_that_is_json_but_not_a_components_object_is_a_problem_not_a_traceback(self):
        for bad in ("[]", json.dumps({"components": ["Stepper"]}), json.dumps({"components": "x"})):
            self.reg.write_text(bad)
            problems = cs.layout(self.c, self.m)[2]   # no exception
            self.assertTrue(any(str(self.reg) in p and "components" in p for p in problems), (bad, problems))

    def test_S36_check_fails_naming_a_stale_design_system_board_until_apply_regenerates_it(self):
        import io, contextlib
        root = Path(self.d.name); (root / "project").mkdir(); (root / "project" / "canvas.json").write_text(json.dumps(self.c))
        mp = root / "m.json"; mp.write_text(json.dumps(self.m))
        def run(flag):
            out = io.StringIO()
            with contextlib.redirect_stdout(out): code = cs.main(["--manifest", str(mp), "--canvas", str(root), flag])
            return code, out.getvalue()
        self.assertEqual(run("--apply")[0], 0)
        self.assertEqual(run("--check")[0], 0)
        self.reg.write_text(json.dumps({"components": REGISTRY["components"][:1]}))   # the registry changed, the board did not
        code, out = run("--check")
        self.assertEqual(code, 1); self.assertIn("STALE project/design-system.dc.html", out)
        self.assertEqual(run("--apply")[0], 0)
        self.assertEqual(run("--check")[0], 0)


if __name__ == "__main__":
    unittest.main()
