"""Story #655: a hold, a standing objection or a stale base stops the merge gate."""
import pytest

from test_review_merge import env, good  # noqa: F401 (env is a fixture)


def stops(result, merged, words):
    assert result.returncode == 1 and "pr merge" not in merged, (result.stdout, result.stderr)
    assert words in result.stderr, result.stderr


def test_s655_a_clean_pr_still_merges(env):  # noqa: F811
    r, merged = env(pr={**good(), "labels": [{"name": "size:S"}]})
    assert r.returncode == 0 and "pr merge" in merged, r.stderr


@pytest.mark.parametrize("label", ["do-not-merge", "hold", "Do-Not-Merge"])
def test_s655_a_hold_label_refuses(env, label):  # noqa: F811
    stops(*env(pr={**good(), "labels": [{"name": label}]}), "held by the label")


def verdicts(*rows):
    """good() plus one review per (login, state), in time order, after the reviewer's approval."""
    pr = good()
    pr["reviews"] += [{"author": {"login": who} if who else None, "state": state, "commit": {"oid": "old"}, "body": ""} for who, state in rows]
    return pr


@pytest.mark.parametrize("rows", [
    [("owner", "CHANGES_REQUESTED"), ("owner", "COMMENTED")],
    [("owner", "APPROVED"), ("owner", "CHANGES_REQUESTED")],                     # the latest counts, not the first
    [("a-first", "APPROVED"), ("z-last", "CHANGES_REQUESTED")],                  # every account, not the first one
    [(None, "CHANGES_REQUESTED")],                                                # no account name still objects
    [(None, "CHANGES_REQUESTED"), (None, "APPROVED")],
], ids=["comment-after", "later-than-approval", "second-account", "no-login", "no-login-then-approval"])
def test_s655_a_standing_change_request_refuses(env, rows):  # noqa: F811
    stops(*env(pr=verdicts(*rows)), "1 change request(s) still standing")


@pytest.mark.parametrize("later", ["APPROVED", "DISMISSED"])
def test_s655_a_cleared_change_request_merges(env, later):  # noqa: F811
    r, merged = env(pr=verdicts(("owner", "CHANGES_REQUESTED"), ("owner", later)))
    assert r.returncode == 0 and "pr merge" in merged, r.stderr


def test_s655_labels_that_cannot_be_read_refuse(env):  # noqa: F811
    stops(*env(pr={**good(), "labels": [{"name": None}]}), "cannot read the labels")


def test_s655_a_draft_still_refuses(env):  # noqa: F811
    stops(*env(pr={**good(), "isDraft": True}), "draft")


def test_s655_a_head_behind_its_base_refuses(env):  # noqa: F811
    r, merged = env(behind="2")
    stops(r, merged, "2 commit(s) behind dev")
    assert merged.calls.rstrip().splitlines()[-1].find("compare/dev...abc123") >= 0, merged.calls


@pytest.mark.parametrize("answer", ["", "null"])
def test_s655_an_unreadable_compare_refuses(env, answer):  # noqa: F811
    stops(*env(behind=answer), "cannot tell whether")
