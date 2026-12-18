---
name: clocktower
description: Read hours used against client or project caps in Clockify, and, only when the person asks, start, stop or correct their parallel timers. Use when someone asks how many hours they have left for a client this week or month, whether they are close to an hour cap, what timers are running, or asks to start, stop or fix a timer.
---

# clocktower

`clocktower` wraps Clockify with three commands. They are on PATH after `uv tool install` (see the repo README).

| Command | Effect | When an agent may run it |
|---|---|---|
| `hours report --budgets <file> --json` | Reads Clockify; prints used, left, workdays left and hours per day needed for each cap | Any time |
| `timer status --json` | Reads local timers and the Clockify app's running timer | Any time |
| `timer start` / `stop` / `fix` | Writes time entries to Clockify | Only when the person asks for that exact action |
| `clocktower projects`, `clocktower sync`, `clocktower alias list` | Read the project list and aliases (sync also suggests new aliases and flags stale ones) | Any time |
| `clocktower alias add/remove`, `clocktower init [--workspace ID] [--keyring-service NAME]` | Changes the local config | Only when the person asks |

## Reading hours

1. Find the budgets. If the person's setup provides a budgets file or a wrapper (for example a notes vault script that builds one from its notes), use that. Otherwise write a temporary file:

   ```json
   {"budgets": [{"name": "Acme", "client": "Acme Corp", "cap": 20, "period": "week"}]}
   ```

   `client` caps every project of a Clockify client; `project` caps one project. `period` is `week` or `month`.
2. Run `hours report --budgets <file> --json`.
3. Report each row in one line: used / cap, left (or over), and hours per day needed. Call out any row with `"over": true` and any row whose `per_day` exceeds a normal working day.

The report already counts Clockify app entries, the app's running timer, and local timers not yet sent. Overlapping time counts on every project it was logged to, by design.

## Timers (only on request)

- `timer start <alias or project name> [-d "description"] [--at HH:MM]`: other timers keep running.
- `timer stop <alias> | --all [--at HH:MM]`: sends one entry to Clockify. A timer longer than the configured limit is refused in a non-interactive shell; tell the person and suggest `timer fix <alias> --ended HH:MM` or `timer stop <alias> -y`.
- `timer fix <alias> [--started T] [--ended T]`; add `--last` to edit the last entry the CLI sent. It cannot edit entries made in the Clockify app.
- A project name that matches several projects is refused with the list; ask which one instead of guessing.

## Errors

Exit code 2 with a message on stderr: no config (`clocktower init`), no API key (`CLOCKIFY_API_KEY` or the keychain service in the config), unknown project, bad time, or a Clockify API error. Report the message; do not retry writes.
