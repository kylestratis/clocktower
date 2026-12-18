"""`hours`: hours used against weekly or monthly caps.

Counts every Clockify entry in the period, whatever created it (the Clockify app,
manual entries, `timer`), plus running timers: the app's and local ones.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

from . import config as cfgmod
from .api import ApiError, Clockify, parse_iso
from .timeutil import period_bounds, tz, workdays_left


class BudgetError(Exception):
    pass


def load_budgets(path: str) -> list[dict]:
    text = sys.stdin.read() if path == "-" else Path(path).read_text(encoding="utf-8")
    data = json.loads(text)
    budgets = data.get("budgets", data) if isinstance(data, dict) else data
    for b in budgets:
        if not (b.get("client") or b.get("project")) or "cap" not in b or b.get("period") not in ("week", "month"):
            raise BudgetError(f"budget needs client or project, cap, and period week|month: {b}")
        b.setdefault("name", b.get("project") or b.get("client"))
    return budgets


def _matches(budget: dict, project: dict | None) -> bool:
    if project is None:
        return False
    if budget.get("project"):
        return budget["project"] in (project["id"], project["name"])
    return budget["client"] in (project.get("clientId"), project.get("clientName"))


def report(cfg: cfgmod.Config, client: Clockify, budgets: list[dict], now: dt.datetime) -> list[dict]:
    if not budgets:
        return []
    bounds = [period_bounds(b["period"], now, cfg.week_start) for b in budgets]
    earliest = min(start for start, _ in bounds)
    projects = {p["id"]: p for p in client.projects(cfg.workspace_id) + client.projects(cfg.workspace_id, archived=True)}

    spans: list[tuple[dt.datetime, dt.datetime, dict | None]] = []
    entries = client.time_entries(cfg.workspace_id, cfg.user_id, earliest, now)
    app_running = client.running_entry(cfg.workspace_id, cfg.user_id)
    if app_running and all(e.get("id") != app_running.get("id") for e in entries):
        entries.append(app_running)
    for e in entries:
        interval = e["timeInterval"]
        start = parse_iso(interval["start"])
        end = parse_iso(interval["end"]) if interval.get("end") else now  # the app's running timer
        spans.append((start, min(end, now), projects.get(e.get("projectId"))))
    for t in cfgmod.running_state().read().values():  # local timers not yet sent
        spans.append((parse_iso(t["start"]), now, projects.get(t["project_id"])))

    rows = []
    for b, (start, end) in zip(budgets, bounds):
        used = sum(max(0.0, (min(e, end) - max(s, start)).total_seconds())
                   for s, e, p in spans if _matches(b, p)) / 3600
        left = b["cap"] - used
        days = workdays_left(now, end, cfg.days_off)
        rows.append({
            "name": b.get("name") or b.get("project") or b.get("client"), "period": b["period"], "cap": b["cap"],
            "used": round(used, 2),
            "left": round(left, 2), "workdays_left": days,
            "per_day": round(left / days, 2) if days and left > 0 else 0.0,
            "over": left < 0, "period_start": start.date().isoformat(),
            "period_end": (end - dt.timedelta(days=1)).date().isoformat(),
        })
    return rows


def render(rows: list[dict]) -> str:
    lines = []
    for r in rows:
        status = f"{-r['left']:.1f} h OVER" if r["over"] else f"{r['left']:.1f} left"
        pace = f" · ~{r['per_day']:.1f} h/day over {r['workdays_left']} workdays" if r["per_day"] else ""
        lines.append(f"{r['name']} ({r['period']}): {r['used']:.1f} / {r['cap']:g} h · {status}{pace}")
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="hours", description="Hours used against caps.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("report")
    p.add_argument("--budgets", required=True, help="JSON file, or - for stdin")
    p.add_argument("--json", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        cfg = cfgmod.Config.load()
        budgets = load_budgets(args.budgets)
        rows = report(cfg, Clockify(cfgmod.api_key(cfg)), budgets, dt.datetime.now(tz(cfg.timezone)))
    except (cfgmod.ConfigError, ApiError, BudgetError, OSError, ValueError) as exc:
        print(f"hours: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(rows, indent=2) if args.json else render(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
