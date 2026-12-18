"""Resolve an alias or a project name to a Clockify project."""

from __future__ import annotations

import difflib
import re


class ResolveError(Exception):
    pass


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def resolve(target: str, projects: list[dict], aliases: dict[str, str]) -> tuple[str, dict]:
    """Return (key, project). key is the alias when one was used, else the project's slug."""
    by_id = {p["id"]: p for p in projects}
    if target in aliases:
        project = by_id.get(aliases[target])
        if project is None:
            raise ResolveError(f"alias '{target}' points at a project that is missing or archived; run `clocktower sync`")
        return target, project
    wanted = target.lower()
    exact = [p for p in projects if p["name"].lower() == wanted]
    if len(exact) == 1:
        return slug(exact[0]["name"]), exact[0]
    words = wanted.split()
    hits = [p for p in projects if all(w in f"{p['name']} {p.get('clientName') or ''}".lower() for w in words)]
    if len(hits) == 1:
        return slug(hits[0]["name"]), hits[0]
    if len(hits) > 1:
        names = ", ".join(sorted(f"{p['name']} ({p.get('clientName') or 'no client'})" for p in hits))
        raise ResolveError(f"'{target}' matches several projects: {names}")
    close = difflib.get_close_matches(wanted, [p["name"].lower() for p in projects], n=3)
    hint = f" Did you mean: {', '.join(close)}?" if close else ""
    raise ResolveError(f"no project matches '{target}'.{hint}")


def label(project: dict) -> str:
    client = project.get("clientName")
    return f"{project['name']} ({client})" if client else project["name"]
