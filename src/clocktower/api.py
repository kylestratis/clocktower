"""Minimal Clockify REST client (stdlib only)."""

from __future__ import annotations

import datetime as dt
import json
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = "https://api.clockify.me/api/v1"
TIMEOUT = 30


class ApiError(Exception):
    pass


def iso(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_iso(value: str) -> dt.datetime:
    return dt.datetime.fromisoformat(value.replace("Z", "+00:00"))


class Clockify:
    def __init__(self, api_key: str, base_url: str = BASE_URL):
        self.api_key = api_key
        self.base_url = base_url

    def _request(self, method: str, path: str, params: dict | None = None, body: dict | None = None):
        url = f"{self.base_url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(url, data=data, method=method, headers={
            "X-Api-Key": self.api_key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                raw = resp.read()
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode(errors="replace")[:200]
            raise ApiError(f"{method} {path}: HTTP {exc.code} {detail}") from exc
        except urllib.error.URLError as exc:
            raise ApiError(f"{method} {path}: {exc.reason}") from exc
        return json.loads(raw) if raw else None

    def _paged(self, path: str, params: dict) -> list[dict]:
        out: list[dict] = []
        page = 1
        while True:
            batch = self._request("GET", path, {**params, "page": page, "page-size": 200})
            out.extend(batch)
            if len(batch) < 200:
                return out
            page += 1

    def user(self) -> dict:
        return self._request("GET", "/user")

    def projects(self, workspace: str, archived: bool = False) -> list[dict]:
        return self._paged(f"/workspaces/{workspace}/projects", {"archived": str(archived).lower()})

    def time_entries(self, workspace: str, user_id: str, start: dt.datetime, end: dt.datetime) -> list[dict]:
        return self._paged(f"/workspaces/{workspace}/user/{user_id}/time-entries",
                           {"start": iso(start), "end": iso(end)})

    def running_entry(self, workspace: str, user_id: str) -> dict | None:
        entries = self._request("GET", f"/workspaces/{workspace}/user/{user_id}/time-entries",
                                {"in-progress": "true"})
        return entries[0] if entries else None

    def create_entry(self, workspace: str, *, project_id: str, start: dt.datetime, end: dt.datetime,
                     description: str = "", billable: bool | None = None) -> dict:
        body = {"projectId": project_id, "start": iso(start), "end": iso(end), "description": description}
        if billable is not None:
            body["billable"] = billable
        return self._request("POST", f"/workspaces/{workspace}/time-entries", body=body)

    def update_entry(self, workspace: str, entry_id: str, *, project_id: str, start: dt.datetime,
                     end: dt.datetime, description: str = "", billable: bool | None = None) -> dict:
        body = {"projectId": project_id, "start": iso(start), "end": iso(end), "description": description}
        if billable is not None:
            body["billable"] = billable
        return self._request("PUT", f"/workspaces/{workspace}/time-entries/{entry_id}", body=body)
