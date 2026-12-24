"""issue_readiness holds an issue while a dependency it names is open (2026-12-24).

A second instance released two issues that edited the same lines and the later PR conflicted; the
only hold was a person remembering. These pin the rule and the owner lookup a second instance needs.
"""

from __future__ import annotations

import issue_readiness as ir


def _issue(number, body, repo="app", **extra):
    return {
        "number": number,
        "title": f"t{number}",
        "labels": [],
        "body": body,
        "repository": {"name": repo},
        **extra,
    }


def _verdicts(issues):
    return {r["target"]: (r["verdict"], r["reason"]) for r in ir.assess(issues)["rows"]}


TASKS = "\n## Tasks\n- [ ] do it"


def test_waits_while_a_named_dependency_is_open_and_releases_when_it_closes():
    dependent = _issue(29, "Depends on #28 (add a person)." + TASKS)
    blocker = _issue(28, TASKS)
    assert _verdicts([dependent, blocker])["app#29"] == (
        "waiting_on_dependency",
        "waits on open #28",
    )
    assert _verdicts([dependent])["app#29"][0] == "auto_ready"


def test_every_named_dependency_must_close():
    dependent = _issue(30, "Blocked by #25 and #27." + TASKS)
    rows = _verdicts([dependent, _issue(27, TASKS)])
    assert rows["app#30"] == ("waiting_on_dependency", "waits on open #27")


def test_open_sets_are_per_repository():
    dependent = _issue(5, "Depends on #4." + TASKS, repo="app")
    same_number_elsewhere = _issue(4, TASKS, repo="other")
    assert _verdicts([dependent, same_number_elsewhere])["app#5"][0] == "auto_ready"


def test_a_truncated_listing_never_releases():
    dependent = _issue(29, "Depends on #28." + TASKS, _listing_complete=False)
    assert _verdicts([dependent])["app#29"][0] == "waiting_on_dependency"


def test_routed_and_ready_issues_are_untouched_by_the_rule():
    routed = _issue(29, "Depends on #28." + TASKS)
    routed["labels"] = [{"name": "agent:claude"}]
    assert _verdicts([routed, _issue(28, TASKS)])["app#29"][0] == "not_opener_work"


def test_full_repo_uses_the_instance_repository_list(monkeypatch):
    monkeypatch.setattr(ir.backlog, "SUPPORTED_REPOS", ["iamkayleb/splitwise"])
    assert ir.full_repo("splitwise") == "iamkayleb/splitwise"
    assert ir.full_repo("Splitwise") == "iamkayleb/splitwise"


def test_both_ready_spellings_prefer_the_canonical_label(monkeypatch):
    import json
    import subprocess

    class Done:
        returncode = 0
        stdout = json.dumps([{"name": "status:ready"}, {"name": "status: ready"}])

    monkeypatch.setattr(subprocess, "run", lambda *a, **k: Done())
    for _ in range(5):
        assert ir.repo_ready_label("app", {}) == "status: ready"
