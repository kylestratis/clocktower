from __future__ import annotations

import json

import pytest
import datetime as dt
from conftest import NY, at


def nov(day, hour, minute=0):
    return dt.datetime(2026, 11, day, hour, minute, tzinfo=NY)

from clocktower import config as cfgmod
from clocktower.hours_cli import BudgetError, load_budgets, render, report
from clocktower.timeutil import parse_when, period_bounds, workdays_left


def entry(pid, start, end, eid="x"):
    return {"id": eid, "projectId": pid, "timeInterval": {"start": start.isoformat(), "end": end and end.isoformat()}}


def test_weekly_client_cap_counts_all_its_projects_app_entries_and_running_timers(env, fake):
    # Week starts Sunday Nov 29. Dec 3 is a Thursday.
    fake.entries = [
        entry("p-bench", nov(30, 9), nov(30, 13)),          # 4 h, Monday
        entry("p-orgs", at(2, 9), at(2, 12)),               # 3 h, overlaps nothing else
        entry("p-bench", at(2, 10), at(2, 11)),             # 1 h, overlaps the line above: both count
        entry("p-scope", at(2, 9), at(2, 17)),              # other client
    ]
    fake.running = {"id": "app", "projectId": "p-orgs", "timeInterval": {"start": at(3, 9).isoformat(), "end": None}}
    cfgmod.running_state().write({"bench": {"project_id": "p-bench", "project": "B", "start": at(3, 10).isoformat()}})

    rows = report(env, fake, [{"name": "Acme", "client": "Acme Corp", "cap": 20, "period": "week"}], at(3, 11))

    assert rows[0]["used"] == 4 + 3 + 1 + 2 + 1
    assert rows[0]["left"] == 9 and rows[0]["workdays_left"] == 2   # Thu, Fri
    assert rows[0]["per_day"] == 4.5 and not rows[0]["over"]


def test_entries_before_the_period_are_cut_at_its_start(env, fake):
    fake.entries = [entry("p-bench", nov(28, 20), nov(29, 2))]  # Sat 20:00 to Sun 02:00, week starts Sunday
    rows = report(env, fake, [{"client": "Acme Corp", "cap": 20, "period": "week"}], at(3, 11))
    assert rows[0]["used"] == 2


def test_project_cap_counts_only_that_project_and_flags_overage(env, fake):
    fake.entries = [entry("p-scope", at(1, 9), at(1, 15)), entry("p-bench", at(1, 9), at(1, 17))]
    rows = report(env, fake, [{"name": "Scoping", "project": "Project Scoping", "cap": 5, "period": "month"}], at(3, 11))
    assert rows[0]["used"] == 6 and rows[0]["over"] and rows[0]["per_day"] == 0
    assert "1.0 h OVER" in render(rows)


def test_days_off_reduce_workdays_not_the_cap(env, fake):
    env.days_off = ["2026-12-04"]
    rows = report(env, fake, [{"client": "Acme Corp", "cap": 20, "period": "week"}], at(3, 11))
    assert rows[0]["cap"] == 20 and rows[0]["workdays_left"] == 1


def test_bad_budget_file_is_rejected(tmp_path):
    path = tmp_path / "b.json"
    path.write_text(json.dumps({"budgets": [{"client": "X", "cap": 5, "period": "year"}]}))
    with pytest.raises(BudgetError):
        load_budgets(str(path))


def test_month_bounds_and_week_start():
    start, end = period_bounds("month", at(3, 11), "sunday")
    assert (start.day, end.month, end.day) == (1, 1, 1)
    start, end = period_bounds("week", at(3, 11), "monday")
    assert (start.month, start.day, end.day) == (11, 30, 7)
    assert workdays_left(at(5, 11), end, []) == 0  # Saturday


def test_parse_when_forms():
    now = at(3, 11)
    assert parse_when("10:15", now) == at(3, 10, 15)
    assert parse_when("yesterday 17:30", now) == at(2, 17, 30)
    assert parse_when("2026-12-01 08:00", now) == at(1, 8)
    with pytest.raises(ValueError):
        parse_when("lunchtime", now)
