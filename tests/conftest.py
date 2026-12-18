from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from clocktower import config as cfgmod

NY = ZoneInfo("America/New_York")
PROJECTS = [
    {"id": "p-bench", "name": "Benchmarking Tasks", "clientId": "c-acme", "clientName": "Acme Corp", "billable": True},
    {"id": "p-orgs", "name": "Research Library", "clientId": "c-acme", "clientName": "Acme Corp", "billable": True},
    {"id": "p-scope", "name": "Project Scoping", "clientId": "c-glx", "clientName": "Globex", "billable": False},
    {"id": "p-write", "name": "Writing", "clientId": "c-int", "clientName": "Internal", "billable": False},
]


class FakeClockify:
    def __init__(self):
        self.entries: list[dict] = []
        self.running: dict | None = None
        self.created: list[dict] = []
        self.updated: list[dict] = []

    def projects(self, workspace, archived=False):
        return [] if archived else PROJECTS

    def time_entries(self, workspace, user_id, start, end):
        return list(self.entries)

    def running_entry(self, workspace, user_id):
        return self.running

    def create_entry(self, workspace, **kw):
        entry = {"id": f"e{len(self.created) + 1}", **kw}
        self.created.append(entry)
        return entry

    def update_entry(self, workspace, entry_id, **kw):
        self.updated.append({"id": entry_id, **kw})
        return {"id": entry_id}


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("CLOCKTOWER_CONFIG", str(tmp_path / "config.toml"))
    monkeypatch.setenv("CLOCKTOWER_STATE_DIR", str(tmp_path / "state"))
    cfg = cfgmod.Config(workspace_id="w", user_id="u", timezone="America/New_York", week_start="sunday",
                        aliases={"bench": "p-bench"})
    cfg.save()
    return cfg


@pytest.fixture
def fake():
    return FakeClockify()


def at(day: int, hour: int, minute: int = 0) -> dt.datetime:
    """A moment in December 2026, New York time. Dec 3 2026 is a Thursday."""
    return dt.datetime(2026, 12, day, hour, minute, tzinfo=NY)
