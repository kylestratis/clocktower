"""`timer`: run several Clockify timers at once.

Running timers live in a local state file. Stopping one sends a single finished
time entry to Clockify, so overlapping entries are fine.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys

from . import config as cfgmod
from .api import ApiError, Clockify, parse_iso
from .projects import ResolveError, label, resolve
from .timeutil import parse_when, tz

HISTORY_PER_ALIAS = 20


class TimerError(Exception):
    pass


class Timer:
    def __init__(self, cfg: cfgmod.Config, client: Clockify, now: dt.datetime | None = None):
        self.cfg = cfg
        self.client = client
        self.now = now or dt.datetime.now(tz(cfg.timezone))
        self.running = cfgmod.running_state()
        self.history = cfgmod.history_state()

    # -- helpers ---------------------------------------------------------------
    def _projects(self) -> list[dict]:
        return self.client.projects(self.cfg.workspace_id)

    def _when(self, text: str | None) -> dt.datetime:
        if not text:
            return self.now
        moment = parse_when(text, self.now)
        if moment > self.now + dt.timedelta(minutes=1):
            raise TimerError(f"{text} is in the future")
        return moment

    def _key_for(self, target: str, running: dict) -> str:
        if target in running:
            return target
        _, project = resolve(target, self._projects(), self.cfg.aliases)
        keys = [k for k, t in running.items() if t["project_id"] == project["id"]]
        if not keys:
            raise TimerError(f"no running timer for '{target}'")
        return keys[0]

    def _send(self, key: str, t: dict, end: dt.datetime, confirm) -> dict:
        start = parse_iso(t["start"])
        if end <= start:
            raise TimerError(f"end {end:%H:%M} is not after start {start.astimezone(self.now.tzinfo):%H:%M}")
        hours = (end - start).total_seconds() / 3600
        if hours > self.cfg.stale_hours and not confirm(f"'{key}' ran {hours:.1f} h. Send it anyway?"):
            raise TimerError(f"not sent; fix it with `timer fix {key} --ended HH:MM`")
        entry = self.client.create_entry(self.cfg.workspace_id, project_id=t["project_id"], start=start,
                                         end=end, description=t.get("description", ""),
                                         billable=t.get("billable"))
        history = self.history.read()
        history.setdefault(key, []).append({"entry_id": entry["id"], **t, "end": end.isoformat()})
        history[key] = history[key][-HISTORY_PER_ALIAS:]
        self.history.write(history)
        return {"key": key, "project": t["project"], "hours": round(hours, 2), "entry_id": entry["id"]}

    # -- commands --------------------------------------------------------------
    def start(self, target: str, description: str = "", at: str | None = None) -> dict:
        key, project = resolve(target, self._projects(), self.cfg.aliases)
        running = self.running.read()
        if key in running:
            return {"key": key, "status": "already running", "since": running[key]["start"]}
        start = self._when(at)
        running[key] = {"project_id": project["id"], "project": label(project), "start": start.isoformat(),
                        "description": description, "billable": project.get("billable")}
        self.running.write(running)
        return {"key": key, "status": "started", "project": label(project), "since": start.isoformat()}

    def stop(self, target: str | None, everything: bool = False, at: str | None = None, confirm=None) -> list[dict]:
        confirm = confirm or (lambda _msg: False)
        running = self.running.read()
        keys = list(running) if everything else [self._key_for(target, running)]
        end = self._when(at)
        results = []
        for key in keys:
            results.append(self._send(key, running[key], end, confirm))
            del running[key]
            self.running.write(running)
        return results

    def status(self) -> dict:
        running = self.running.read()
        timers = [{"key": k, "project": t["project"], "since": t["start"],
                   "hours": round((self.now - parse_iso(t["start"])).total_seconds() / 3600, 2)}
                  for k, t in running.items()]
        app = self.client.running_entry(self.cfg.workspace_id, self.cfg.user_id)
        app_info = None
        warnings = []
        if app:
            app_info = {"project_id": app.get("projectId"), "since": app["timeInterval"]["start"],
                        "description": app.get("description", "")}
            dupes = [k for k, t in running.items() if t["project_id"] == app.get("projectId")]
            if dupes:
                warnings.append(f"the Clockify app is also timing the project of '{dupes[0]}'; that time would count twice")
        return {"timers": timers, "app_timer": app_info, "warnings": warnings}

    def fix(self, target: str, started: str | None = None, ended: str | None = None, last: bool = False) -> dict:
        if not started and not ended:
            raise TimerError("give --started and/or --ended")
        if last:
            history = self.history.read()
            key = target if target in history else None
            if key is None:
                _, project = resolve(target, self._projects(), self.cfg.aliases)
                key = next((k for k, v in history.items() if v and v[-1]["project_id"] == project["id"]), None)
            if not key or not history.get(key):
                raise TimerError(f"no entry sent by timer for '{target}'")
            rec = history[key][-1]
            start = self._when(started) if started else parse_iso(rec["start"])
            end = self._when(ended) if ended else parse_iso(rec["end"])
            if end <= start:
                raise TimerError("end must be after start")
            self.client.update_entry(self.cfg.workspace_id, rec["entry_id"], project_id=rec["project_id"],
                                     start=start, end=end, description=rec.get("description", ""),
                                     billable=rec.get("billable"))
            rec.update(start=start.isoformat(), end=end.isoformat())
            self.history.write(history)
            return {"key": key, "status": "entry updated", "entry_id": rec["entry_id"],
                    "start": rec["start"], "end": rec["end"]}
        running = self.running.read()
        key = self._key_for(target, running)
        if started:
            running[key]["start"] = self._when(started).isoformat()
            self.running.write(running)
        if ended:
            result = self.stop(key, at=ended, confirm=lambda _m: True)[0]
            return {**result, "status": "stopped at fixed time"}
        return {"key": key, "status": "start updated", "since": running[key]["start"]}


def _print(result, as_json: bool) -> None:
    if as_json:
        print(json.dumps(result, indent=2))
        return
    items = result if isinstance(result, list) else [result]
    for item in items:
        if "timers" in item:
            if not item["timers"]:
                print("No local timers running.")
            for t in item["timers"]:
                print(f"{t['key']:<18} {t['hours']:>5.2f} h  {t['project']}")
            if item["app_timer"]:
                print(f"Clockify app timer running since {item['app_timer']['since']}")
            for w in item["warnings"]:
                print(f"warning: {w}")
        else:
            print("  ".join(f"{k}: {v}" for k, v in item.items()))


def _confirm(message: str) -> bool:
    if not sys.stdin.isatty():
        return False
    return input(f"{message} [y/N] ").strip().lower() in {"y", "yes"}


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print JSON")
    parser = argparse.ArgumentParser(prog="timer", description="Run several Clockify timers at once.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("start", parents=[common], help="start a timer (others keep running)")
    p.add_argument("target", help="alias or project name")
    p.add_argument("-d", "--description", default="")
    p.add_argument("--at", help="backdate the start, e.g. 10:15")
    p = sub.add_parser("stop", parents=[common], help="stop a timer and send it to Clockify")
    p.add_argument("target", nargs="?")
    p.add_argument("--all", action="store_true")
    p.add_argument("--at", help="stop as of an earlier time, e.g. 11:40")
    p.add_argument("-y", "--yes", action="store_true", help="send long timers without asking")
    sub.add_parser("status", parents=[common], help="running timers, local and in the Clockify app")
    p = sub.add_parser("fix", parents=[common], help="correct a start or end time")
    p.add_argument("target")
    p.add_argument("--started")
    p.add_argument("--ended")
    p.add_argument("--last", action="store_true", help="edit the last entry timer sent for this alias")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        cfg = cfgmod.Config.load()
        timer = Timer(cfg, Clockify(cfgmod.api_key(cfg)))
        if args.command == "start":
            result = timer.start(args.target, args.description, args.at)
        elif args.command == "stop":
            if not args.target and not args.all:
                parser.error("give a timer or --all")
            confirm = (lambda _m: True) if args.yes else _confirm
            result = timer.stop(args.target, args.all, args.at, confirm)
        elif args.command == "status":
            result = timer.status()
        else:
            result = timer.fix(args.target, args.started, args.ended, args.last)
    except (cfgmod.ConfigError, ApiError, ResolveError, TimerError, ValueError) as exc:
        print(f"timer: {exc}", file=sys.stderr)
        return 2
    _print(result, args.json)
    return 0


if __name__ == "__main__":
    sys.exit(main())
