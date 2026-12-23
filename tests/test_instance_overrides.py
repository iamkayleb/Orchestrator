"""A second instance names its own repositories and seats, and nothing else changes.

The tool's repository list and its agent table describe the first owner's instance. A second
instance (another owner's fork, run from a scheduled Action on a machine with no usage data) needs
two answers of its own:

1. WHICH REPOSITORIES to discover work in: `ORCH_SUPPORTED_REPOS` replaces `backlog.SUPPORTED_REPOS`
   at import, so every reader follows it;
2. WHICH SEATS it holds: `ORCH_SEATS` sheds every other agent in the capacity snapshot, so the router
   never labels work for an agent whose runs cannot authenticate there.

Unset, both change nothing. These tests pin that, and pin that a malformed value fails loudly.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest

import backlog
import capacity

SRC = Path(__file__).resolve().parents[1] / "src"
if not (SRC / "backlog.py").exists():  # the flat mirror keeps modules beside the tests' parent
    SRC = Path(backlog.__file__).resolve().parent


def test_repos_from_env_unset_or_blank_keeps_the_default():
    default = ["a/b", "c/d"]
    assert backlog.repos_from_env(None, default) == default
    assert backlog.repos_from_env("  ", default) == default


def test_repos_from_env_replaces_the_list():
    assert backlog.repos_from_env(" x/one , y/two ,", ["a/b"]) == ["x/one", "y/two"]


def test_repos_from_env_refuses_a_malformed_entry():
    with pytest.raises(ValueError, match="owner/repo"):
        backlog.repos_from_env("x/one,not-a-repo", ["a/b"])


def test_the_override_reaches_every_reader_at_import():
    """Readers use `backlog.SUPPORTED_REPOS`, so the name itself must carry the override."""
    env = {**os.environ, "ORCH_SUPPORTED_REPOS": "owner/app,owner/pipeline"}
    out = subprocess.run(
        [sys.executable, "-c", "import backlog; print(','.join(backlog.SUPPORTED_REPOS))"],
        cwd=SRC,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert out.stdout.strip() == "owner/app,owner/pipeline"


def _agents():
    return {name: {"state": "ok", "reason": "ok until 429"} for name in capacity.AGENTS}


def test_seats_unset_changes_nothing():
    agents = _agents()
    assert capacity.apply_seats(agents, None) == []
    assert capacity.apply_seats(agents, "") == []
    assert all(row["state"] == "ok" for row in agents.values())


def test_seats_shed_every_agent_not_named():
    agents = _agents()
    shed = capacity.apply_seats(agents, "claude, Gemini")
    assert agents["claude"]["state"] == "ok"
    assert agents["gemini"]["state"] == "ok"
    assert set(shed) == set(capacity.AGENTS) - {"claude", "gemini"}
    for name in shed:
        assert agents[name]["state"] == "shed"
        assert "no seat on this instance" in agents[name]["reason"]


def test_seats_refuse_an_unknown_agent():
    with pytest.raises(ValueError, match="does not know"):
        capacity.apply_seats(_agents(), "claude,gemnii")


def test_build_applies_seats_after_pacing(monkeypatch):
    """The wiring: `build` itself sheds the seats, so a router reading the snapshot never sees them
    open. Pacing runs before it and cannot re-open a shed seat."""
    monkeypatch.setenv("ORCH_SEATS", "claude,gemini")

    def fake_integrate(agents, **_kwargs):
        for row in agents.values():
            row["state"] = "ok"
        return []

    import pacing_usage

    monkeypatch.setattr(pacing_usage, "integrate", fake_integrate)
    snap = capacity.build(ccusage_block={})
    states = {name: row["state"] for name, row in snap["agents"].items()}
    assert states["claude"] == "ok"
    assert states["gemini"] == "ok"
    assert all(
        state == "shed" for name, state in states.items() if name not in {"claude", "gemini"}
    )


def test_reserve_unset_keeps_the_default():
    import router

    assert router.reserve_from_env(None, {"claude"}) == {"claude"}
    assert router.reserve_from_env(" ", {"claude"}) == {"claude"}


def test_reserve_none_reserves_nothing_and_a_list_replaces_it():
    import router

    assert router.reserve_from_env("none", {"claude"}) == set()
    assert router.reserve_from_env("Codex, claude", {"claude"}) == {"codex", "claude"}


def test_reserve_refuses_an_agent_with_no_remote_lane():
    import router

    with pytest.raises(ValueError, match="no remote lane"):
        router.reserve_from_env("claude,cluade", {"claude"})


def test_reserve_override_reaches_the_name_every_reader_uses():
    """`roles`, review routing and the weights export read `router.RESERVE_AGENTS`."""
    env = {**os.environ, "ORCH_RESERVE_AGENTS": "none"}
    out = subprocess.run(
        [sys.executable, "-c", "import router; print(sorted(router.RESERVE_AGENTS))"],
        cwd=SRC,
        env=env,
        capture_output=True,
        text=True,
        check=True,
    )
    assert out.stdout.strip().splitlines()[-1] == "[]"
