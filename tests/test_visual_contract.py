"""Story #657: a reviewed replacement for the default screens check, carried by required-checks.json. No network."""
import pytest

from test_gate_contract import BASE, GREEN, REPO, SHA, files, job, refused, run, verify
from test_mandatory_checks import P, policy, with_policy

SCREENS = "docs/screens.txt"
GOOD = {"jobs": ["browser"], "guard": ["docs/look.spec.ts", "docs/baselines/"], "covers": ["Home", "Cart"]}
LIST = "# screens\nHome\nCart\n"


def src(visual=GOOD, entry=None, screens=LIST):
    entry = entry if entry is not None else {"jobs": ["browser"], "visual": visual}
    s = with_policy(policy({"dev": entry}))
    s = {**s, (REPO, "docs/look.spec.ts", BASE): "test", (REPO, "docs/baselines", BASE): "[]"}
    if screens is not None:
        s = {**s, (REPO, SCREENS, BASE): screens, (REPO, SCREENS, SHA): screens}
    return s


def merge(source, changed=("docs/x.md",), jobs=(job("browser"),)):
    return verify([run()], [*GREEN, *jobs], source, changed=changed)


def no(match, source, **kw):
    from test_gate_contract import gc
    with pytest.raises(gc.Refuse, match=match):
        merge(source, **kw)


def test_s657_a_complete_replacement_passes():
    assert merge(src()) == 1
    assert merge(files(), jobs=()) == 1   # no policy: the default stays as it is


@pytest.mark.parametrize("visual", [
    {**GOOD, "jobs": []}, {**GOOD, "jobs": ["other"]}, {**GOOD, "guard": []}, {**GOOD, "covers": []},
    {**GOOD, "guard": [""]}, {**GOOD, "guard": "tests/"}, {**GOOD, "skip": True},
    {k: v for k, v in GOOD.items() if k != "covers"}, [], None])
def test_s657_a_replacement_with_a_gap_is_refused(visual):
    no("required-checks", src(visual))


def test_s657_a_replacement_with_a_gap_is_refused_when_a_screen_or_job_is_not_covered():
    no("Checkout", src(screens=LIST + "Checkout\n"))
    no("browser", src(), jobs=(job("browser", "skipped"),))
    no("screens.txt", src(screens=None))
    # a screen the base lists cannot be dropped to get past the coverage check
    dropped = {**src({**GOOD, "covers": ["Home"]}), (REPO, SCREENS, SHA): "Home\n"}
    no("Cart", dropped)


def test_s657_a_pull_request_cannot_declare_its_own_replacement():
    own = policy({"dev": {"jobs": ["browser"], "visual": GOOD}})
    no("required-checks", {**files(), (REPO, P, SHA): own})


@pytest.mark.parametrize("path", ["docs/look.spec.ts", "docs/baselines/home.png"])
def test_s657_a_changed_baseline_or_spec_is_refused(path):
    no("owner", src(), changed=("docs/x.md", path))
    assert merge(src(), changed=("docs/look.spec.ts.md",)) == 1


def test_s657_an_unreadable_list_of_changed_files_is_refused():
    from test_gate_contract import gc

    def broken():
        raise OSError("no list")

    source = src()
    with pytest.raises(gc.Refuse, match="changed"):
        gc.verify([run()], lambda i, n: [*GREEN, job("browser")], lambda r, p, ref: source.get((r, p, ref)), changed=broken,
                  repo=REPO, sha=SHA, event="pull_request", pr=7, base_ref="dev", base_sha=BASE)


@pytest.mark.parametrize("entry", ["./docs/baselines/", "/docs/baselines/", "docs/baselines//", "docs/../docs/baselines/",
                                   "docs\\baselines\\", "docs/baselines/ ", "*.png", "docs/baselines/*.png", "docs/[ab]", "/", " ", "."])
def test_s657_a_guard_entry_that_can_never_match_is_refused(entry):
    no("cannot be read", src({**GOOD, "guard": [entry]}))   # refused by its shape, not because nothing is there at the base


@pytest.mark.parametrize("guard", ["docs/baselines", "docs/baselines/"])
def test_s657_a_folder_guard_holds_with_or_without_the_end_slash(guard):
    source = src({**GOOD, "guard": [guard]})
    no("owner", source, changed=("docs/baselines/home.png",))
    no("owner", source, changed=("docs/Baselines/home.png",))
    assert merge(source, changed=("docs/baselines-old.md",)) == 1


def test_s657_a_guard_that_names_nothing_at_the_base_is_refused():
    no("not there", src({**GOOD, "guard": ["docs/baselnes/"]}))


def test_s657_a_real_screens_line_is_read_by_its_name():
    assert merge(src(screens="# c\nHome | /customer/ | 412x915 | home\nCart|/c/|1x1|cart\n")) == 1
    no("Cart", src(screens="Home | /a | 1x1 | h\nCart | /c | 1x1 | c\n", visual={**GOOD, "covers": ["Home"]}))
    no("cart", src(screens="Home\ncart\n"))
    no("Home", src(screens="Home\u2028Cart\n"))


def test_s657_a_screen_the_pull_request_adds_must_be_covered():
    no("Checkout", {**src(), (REPO, SCREENS, SHA): LIST + "Checkout | /k | 1x1 | k\n"})
