"""`clocktower`: init, aliases and sync with Clockify's project list."""

from __future__ import annotations

import argparse
import getpass
import sys

from . import config as cfgmod
from .api import ApiError, Clockify
from .projects import ResolveError, label, resolve, slug


def _client(cfg: cfgmod.Config) -> Clockify:
    return Clockify(cfgmod.api_key(cfg))


def cmd_init(args) -> int:
    path = cfgmod.config_path()
    cfg = cfgmod.Config.load() if path.exists() else cfgmod.Config()
    cfg.keyring_service = args.keyring_service or cfg.keyring_service
    cfg.keyring_user = cfg.keyring_user or getpass.getuser()
    user = _client(cfg).user()
    cfg.user_id = user["id"]
    cfg.workspace_id = args.workspace or user["activeWorkspace"]
    settings = user.get("settings", {})
    cfg.timezone = settings.get("timeZone") or cfg.timezone
    cfg.week_start = (settings.get("weekStart") or cfg.week_start).lower()
    print(f"Wrote {cfg.save()}  (workspace {cfg.workspace_id}, timezone {cfg.timezone}, week starts {cfg.week_start})")
    print("Next: `clocktower projects` to list projects, `clocktower alias add <alias> <project>` for shortcuts.")
    return 0


def cmd_projects(cfg: cfgmod.Config, _args) -> int:
    reverse = {v: k for k, v in cfg.aliases.items()}
    for p in sorted(_client(cfg).projects(cfg.workspace_id), key=lambda p: (p.get("clientName") or "", p["name"])):
        alias = reverse.get(p["id"], "")
        print(f"{alias:<16} {label(p)}")
    return 0


def cmd_alias(cfg: cfgmod.Config, args) -> int:
    if args.action == "list":
        for k, v in sorted(cfg.aliases.items()):
            print(f"{k:<16} {v}")
        return 0
    if args.action == "remove":
        cfg.aliases.pop(args.alias, None)
    else:
        _, project = resolve(" ".join(args.project), _client(cfg).projects(cfg.workspace_id), {})
        cfg.aliases[args.alias] = project["id"]
        print(f"{args.alias} → {label(project)}")
    cfg.save()
    return 0


def cmd_sync(cfg: cfgmod.Config, _args) -> int:
    projects = _client(cfg).projects(cfg.workspace_id)
    active = {p["id"]: p for p in projects}
    stale = [k for k, v in cfg.aliases.items() if v not in active]
    for k in stale:
        print(f"alias '{k}' points at an archived or deleted project; `clocktower alias remove {k}`")
    aliased = set(cfg.aliases.values())
    taken = set(cfg.aliases)
    for p in projects:
        if p["id"] not in aliased:
            words = slug(p["name"]).split("-")
            suggestion = next((s for s in ("-".join(words[:n]) for n in range(1, len(words) + 1)) if s not in taken),
                              slug(p["name"]))
            taken.add(suggestion)
            print(f"no alias: {label(p)}  → e.g. `clocktower alias add {suggestion} \"{p['name']}\"`")
    if not stale and len(aliased) >= len(projects):
        print("Aliases are in sync.")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="clocktower", description="Set up clocktower and manage aliases.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("init", help="write the config from your Clockify account")
    p.add_argument("--workspace", help="workspace id (default: your active workspace)")
    p.add_argument("--keyring-service", help="keychain service holding the API key (default: clocktower)")
    sub.add_parser("projects", help="list active Clockify projects and their aliases")
    p = sub.add_parser("alias", help="manage shortcuts")
    p.add_argument("action", choices=["add", "remove", "list"])
    p.add_argument("alias", nargs="?")
    p.add_argument("project", nargs="*")
    sub.add_parser("sync", help="find stale aliases and projects without one")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        if args.command == "init":
            return cmd_init(args)
        cfg = cfgmod.Config.load()
        if args.command == "alias" and args.action in ("add", "remove") and not args.alias:
            parser.error("alias name required")
        if args.command == "alias" and args.action == "add" and not args.project:
            parser.error("project name required")
        return {"projects": cmd_projects, "alias": cmd_alias, "sync": cmd_sync}[args.command](cfg, args)
    except (cfgmod.ConfigError, ApiError, ResolveError) as exc:
        print(f"clocktower: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
