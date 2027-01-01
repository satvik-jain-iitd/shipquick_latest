"""Story #146 (PR #152 review): a project whose docs/screens.txt names a real screen must also run
`screens.sh --check` somewhere in its own CI, or the render gate is configured but never actually
run -- the screen can drift forever with every check still green.

Story #663: a target branch whose policy (the base copy of `.shipquick/required-checks.json`) declares a `visual`
replacement needs no `screens.sh --check` line. The replacement is proven only at a gate merge, and the output says so.

Usage: python3 scripts/check_screens_wired.py --screens-file <path> --workflows-dir <path>
       [--policy-file <base copy> --branch <target branch>]
Exit 0 and "screens wired OK" (or "no screens configured: check skipped"), or exit 1 and the reason.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_gate_contract as gate   # noqa: E402  (the one reader of the policy)

REPLACED = ("screens: a replacement is declared; it is proven only at a gate merge (review_merge.sh). "
            "This project is not fully qualified until a gate merge is seen.")
CHECK_CALL = re.compile(r"screens\.sh\s+--check")


def real_lines(screens_text: str) -> list:
    return [l for l in screens_text.splitlines() if l.strip() and not l.strip().startswith("#")]


def replaced(policy_text: str, branch: str) -> bool:
    """True when the policy declares a visual replacement for this branch. An unlisted branch has none; a policy that
    cannot be read is a refusal, never "no policy"."""
    try:
        if branch not in json.loads(policy_text)["branches"]:
            return False
    except (ValueError, KeyError, TypeError, RecursionError):
        raise gate.Refuse(f"{gate.POLICY} cannot be read")
    return gate.required_for(policy_text, branch)[2] is not None


def decide(screens_text: str, workflow_texts: list) -> str | None:
    if not real_lines(screens_text):
        return None
    if any(CHECK_CALL.search(text) for text in workflow_texts):
        return None
    return ("docs/screens.txt names a screen, but no workflow in .github/workflows runs "
            "`screens.sh --check` -- add that step to your own ci.yml (docs/SCREENS.md, section \"Wiring CI\"), or the "
            "render gate is configured but never run")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--screens-file", required=True)
    ap.add_argument("--workflows-dir", required=True)
    ap.add_argument("--policy-file")
    ap.add_argument("--branch")
    a = ap.parse_args(argv)
    p = Path(a.screens_file)
    screens_text = p.read_text(encoding="utf-8") if p.is_file() else ""
    wf_dir = Path(a.workflows_dir)
    workflow_texts = [f.read_text(encoding="utf-8") for f in sorted(wf_dir.glob("*.yml"))] if wf_dir.is_dir() else []
    policy = Path(a.policy_file) if a.policy_file else None
    if policy and policy.is_file() and a.branch and real_lines(screens_text):
        try:
            if replaced(policy.read_text(encoding="utf-8"), a.branch):
                print(REPLACED)
                return 0
        except (gate.Refuse, UnicodeDecodeError) as e:
            print(e)
            return 1
    why = decide(screens_text, workflow_texts)
    if why is None:
        print("screens wired OK" if real_lines(screens_text) else "no screens configured: check skipped")
        return 0
    print(why)
    return 1


if __name__ == "__main__":
    sys.exit(main())
