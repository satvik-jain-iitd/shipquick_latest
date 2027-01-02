"""Story #689: on a protected change, the owner's yes is an approving review by the owner's own account on the head."""
import subprocess
from pathlib import Path

from test_review_merge import PROTECTED, REVIEWER, YES, env, good, refused   # noqa: F401 (env is a fixture)

OWNER = "owner-person"
ROLES = f"coder:\n  - klickbae8yt-star\nreviewer:\n  - {REVIEWER}\nowner: {REVIEWER}\n"
WITH = ROLES + f"owner_approver: {OWNER}\n"
SECOND = "Verdict: approve\nNot checked: nothing\nSecond review: fresh reviewer agent, 0 open findings\n"


def review(who, state="APPROVED", oid="abc123", body=""):
    return {"author": {"login": who}, "state": state, "commit": {"oid": oid}, "body": body}


def pr(*owner_reviews, body=SECOND):
    p = good()
    p["reviews"][0]["body"] = body
    p["reviews"] += list(owner_reviews)
    return p


def test_s689_the_owner_approver_review_on_the_head_may_merge(env):
    for name in (OWNER, OWNER.upper()):   # GitHub names are not case sensitive
        r, merged = env(pr=pr(review(name)), roles=WITH, pr_files=PROTECTED)
        assert r.returncode == 0, r.stderr
        assert "pr merge 12" in merged
    refused(*env(pr=pr(review(OWNER), body="Verdict: approve\nNot checked: nothing\n"), roles=WITH, pr_files=PROTECTED), "Second review:")


def test_s689_an_old_or_withdrawn_yes_is_refused(env):
    for reviews in ([review(OWNER, oid="old000")],
                    [review(OWNER), review(OWNER, "COMMENTED")],
                    [review(OWNER), review(OWNER, "DISMISSED")],
                    [review(OWNER, "DISMISSED")]):
        refused(*env(pr=pr(*reviews), roles=WITH, pr_files=PROTECTED), f"an approving review by {OWNER}")
    refused(*env(pr=pr(review(OWNER), review(OWNER, "CHANGES_REQUESTED")), roles=WITH, pr_files=PROTECTED), "change request")


def test_s689_a_yes_from_another_account_is_refused(env):
    refused(*env(pr=pr(review("someone-else")), roles=WITH, pr_files=PROTECTED), f"an approving review by {OWNER}")


def test_s689_a_text_yes_alone_is_refused_once_the_approver_is_set(env):
    refused(*env(pr=pr(body=YES), roles=WITH, pr_files=PROTECTED), f"an approving review by {OWNER}")


def test_s689_the_approver_name_comes_from_the_base_and_is_separate(env):
    r, merged = env(pr=pr(review(OWNER)), roles=WITH, pr_files=PROTECTED)
    assert "contents/.shipquick/roles.yml?ref=dev" in merged.calls
    for bad in (f"owner_approver: {REVIEWER}\n", "owner_approver: KLICKBAE8YT-STAR\n", "owner_approver:\n",
                f"  owner_approver: {OWNER}\n", f"owner_approver: {OWNER} extra\n"):
        r, merged = env(pr=pr(review(OWNER), body=YES), roles=ROLES + bad, pr_files=PROTECTED)
        assert r.returncode == 1 and "owner_approver must" in r.stderr and "refused: " in r.stderr, (bad, r.stderr)
        assert "pr merge" not in merged


def test_s689_shipquick_files_stay_an_owner_hand_merge(env):
    files = [{"filename": ".shipquick/roles.yml", "status": "modified"}]
    refused(*env(pr=pr(review(OWNER)), roles=WITH, pr_files=files), "mode, roles and freeze")


def test_s689_with_no_approver_the_old_route_stays(env):
    r, merged = env(pr=pr(body=YES), roles=ROLES, pr_files=PROTECTED)
    assert r.returncode == 0, r.stderr
    refused(*env(pr=pr(review(OWNER)), roles=ROLES, pr_files=PROTECTED), "Owner yes:")


def test_s689_a_mistyped_approver_line_never_brings_back_the_text_yes(env):
    n = OWNER
    for bad in (f'"owner_approver": {n}\n', f"Owner_Approver: {n}\n", f"owner-approver: {n}\n", f"owner_approvers: {n}\n",
                f"  - owner_approver: {n}\n", f"\ufeffowner_approver: {n}\n", f"owner_appro\u200bver: {n}\n",
                f"owner_approver : {n}\n", f"owner_approver: '{n}'\n", "owner_approver: -x\n", "owner_approver: a_b\n",
                f"owner_approver: {n}\nowner_approver: {n}\n"):
        r, merged = env(pr=pr(review(n), body=YES), roles=ROLES + bad, pr_files=PROTECTED)
        assert r.returncode == 1 and "owner_approver must" in r.stderr, (bad, r.stderr)
        assert "pr merge" not in merged
    r, merged = env(pr=pr(review(n)), roles=ROLES + f"# the approver is the owner\nowner_approver: {n}   # his own\n", pr_files=PROTECTED)
    assert r.returncode == 0, r.stderr


def test_s689_a_name_that_only_contains_the_approver_name_is_refused(env):
    for who in (OWNER[:-1], OWNER + "x", "x" + OWNER):
        refused(*env(pr=pr(review(who)), roles=WITH, pr_files=PROTECTED), f"an approving review by {OWNER}")


def test_s689_this_repo_names_its_owner_approver():
    """The kit's own roles.yml must keep the key: without it a typed `Owner yes:` line counts again."""
    root = Path(__file__).resolve().parent.parent
    r = subprocess.run(["python3", str(root / "scripts" / "roles.py"), "get", "owner_approver", "--file",
                        str(root / ".shipquick" / "roles.yml")], capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip(), (r.stdout, r.stderr)
