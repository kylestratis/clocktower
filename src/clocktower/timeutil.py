"""Time parsing, periods and workday counting."""

from __future__ import annotations

import datetime as dt
import re
from zoneinfo import ZoneInfo

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]


def tz(name: str) -> dt.tzinfo:
    return ZoneInfo(name) if name else dt.datetime.now().astimezone().tzinfo


def parse_when(text: str, now: dt.datetime) -> dt.datetime:
    """Parse '10:15', 'yesterday 17:30', '2026-12-03 10:15' or ISO, in now's timezone."""
    raw = text.strip().lower()
    base = now.date()
    if raw.startswith("yesterday"):
        base -= dt.timedelta(days=1)
        raw = raw.removeprefix("yesterday").strip()
    elif raw.startswith("today"):
        raw = raw.removeprefix("today").strip()
    if m := re.fullmatch(r"(\d{1,2}):(\d{2})", raw):
        return dt.datetime.combine(base, dt.time(int(m[1]), int(m[2])), tzinfo=now.tzinfo)
    try:
        moment = dt.datetime.fromisoformat(raw.replace(" ", "T"))
    except ValueError as exc:
        raise ValueError(f"can't read time '{text}' (use HH:MM, 'yesterday HH:MM' or YYYY-MM-DD HH:MM)") from exc
    return moment if moment.tzinfo else moment.replace(tzinfo=now.tzinfo)


def period_bounds(period: str, now: dt.datetime, week_start: str) -> tuple[dt.datetime, dt.datetime]:
    """Start (inclusive) and end (exclusive) of the week or month containing now."""
    day = now.date()
    if period == "week":
        offset = (day.weekday() - WEEKDAYS.index(week_start.lower())) % 7
        first = day - dt.timedelta(days=offset)
        last = first + dt.timedelta(days=7)
    elif period == "month":
        first = day.replace(day=1)
        last = (first + dt.timedelta(days=32)).replace(day=1)
    else:
        raise ValueError(f"unknown period '{period}' (use week or month)")
    start = dt.datetime.combine(first, dt.time(), tzinfo=now.tzinfo)
    return start, dt.datetime.combine(last, dt.time(), tzinfo=now.tzinfo)


def workdays_left(now: dt.datetime, period_end: dt.datetime, days_off: list[str]) -> int:
    """Mon-Fri days from today through the end of the period, minus days off."""
    off = {dt.date.fromisoformat(d) for d in days_off}
    day, end = now.date(), (period_end - dt.timedelta(seconds=1)).date()
    count = 0
    while day <= end:
        if day.weekday() < 5 and day not in off:
            count += 1
        day += dt.timedelta(days=1)
    return count
