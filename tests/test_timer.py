from __future__ import annotations

import pytest
from conftest import at

from clocktower import config as cfgmod
from clocktower.projects import ResolveError
from clocktower.timer_cli import Timer, TimerError


def test_two_timers_run_at_once_and_each_sends_one_entry(env, fake):
    Timer(env, fake, now=at(3, 9)).start("bench")
    Timer(env, fake, now=at(3, 9, 30)).start("globex scoping", description="design notes")

    results = Timer(env, fake, now=at(3, 11)).stop(None, everything=True)

    assert {r["key"] for r in results} == {"bench", "project-scoping"}
    sent = {e["project_id"]: e for e in fake.created}
    assert sent["p-bench"]["start"] == at(3, 9) and sent["p-bench"]["end"] == at(3, 11)
    assert sent["p-scope"]["start"] == at(3, 9, 30) and sent["p-scope"]["description"] == "design notes"
    assert sent["p-scope"]["billable"] is False
    assert cfgmod.running_state().read() == {}


def test_starting_a_running_timer_changes_nothing(env, fake):
    Timer(env, fake, now=at(3, 9)).start("bench")
    result = Timer(env, fake, now=at(3, 10)).start("bench")

    assert result["status"] == "already running"
    assert cfgmod.running_state().read()["bench"]["start"] == at(3, 9).isoformat()


def test_ambiguous_project_name_is_refused(env, fake):
    with pytest.raises(ResolveError, match="several projects"):
        Timer(env, fake, now=at(3, 9)).start("acme")


def test_long_timer_needs_confirmation_and_stays_running_if_refused(env, fake):
    Timer(env, fake, now=at(3, 8)).start("bench")

    with pytest.raises(TimerError, match="not sent"):
        Timer(env, fake, now=at(3, 14)).stop("bench")
    assert fake.created == [] and "bench" in cfgmod.running_state().read()

    Timer(env, fake, now=at(3, 14)).stop("bench", confirm=lambda _m: True)
    assert len(fake.created) == 1


def test_fix_started_then_ended_stops_at_the_fixed_time(env, fake):
    Timer(env, fake, now=at(3, 10)).start("bench")
    Timer(env, fake, now=at(3, 10, 5)).fix("bench", started="09:40")

    Timer(env, fake, now=at(3, 16)).fix("bench", ended="11:15")

    assert fake.created[0]["start"] == at(3, 9, 40) and fake.created[0]["end"] == at(3, 11, 15)


def test_fix_last_edits_the_entry_timer_sent(env, fake):
    Timer(env, fake, now=at(3, 9)).start("bench")
    Timer(env, fake, now=at(3, 10)).stop("bench")

    Timer(env, fake, now=at(3, 12)).fix("bench", ended="10:30", last=True)

    assert fake.updated == [{"id": "e1", "project_id": "p-bench", "start": at(3, 9), "end": at(3, 10, 30),
                             "description": "", "billable": True}]


def test_end_before_start_and_future_times_are_refused(env, fake):
    Timer(env, fake, now=at(3, 10)).start("bench")
    with pytest.raises(TimerError, match="not after start"):
        Timer(env, fake, now=at(3, 11)).fix("bench", ended="09:00")
    with pytest.raises(TimerError, match="future"):
        Timer(env, fake, now=at(3, 11)).fix("bench", started="13:00")


def test_status_warns_when_the_app_times_the_same_project(env, fake):
    Timer(env, fake, now=at(3, 9)).start("bench")
    fake.running = {"id": "app1", "projectId": "p-bench", "timeInterval": {"start": "2026-12-03T14:30:00Z"}}

    status = Timer(env, fake, now=at(3, 10)).status()

    assert status["timers"][0]["hours"] == 1.0
    assert "count twice" in status["warnings"][0]
