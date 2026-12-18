# clocktower

Parallel timers and hour-cap reports for [Clockify](https://clockify.me).

Clockify's built-in timer runs one project at a time. `clocktower` runs any number of timers locally. When you stop a timer, it sends one finished time entry to Clockify. Clockify accepts overlapping entries, so parallel work (for example, two coding agents for two clients) is recorded against both projects. Keep using the Clockify app for calls, email, and manual entries.

`hours` reports how much of a weekly or monthly cap you have used. It counts every Clockify entry in the period (whatever created it) plus any running timers.

| Command | Purpose |
|---|---|
| `timer` | Start, stop, list, and correct parallel timers. Writes to Clockify on stop. |
| `hours` | Report hours used against caps you supply. Read-only. |
| `clocktower` | Set up the config and manage project aliases. |

## Requirements

- Python 3.11 or later
- [uv](https://docs.astral.sh/uv/) or `pip`
- A Clockify account and API key (Clockify -> Profile settings -> API)
- An OS credential store through the `keyring` package (macOS Keychain, Windows Credential Manager, or a Linux Secret Service such as GNOME Keyring or KWallet), or the `CLOCKIFY_API_KEY` environment variable

## Install

Clone the repository and install the CLI tools on your `PATH`:

```bash
git clone git@github.com:kylestratis/clocktower.git
uv tool install ./clocktower
```

This installs `timer`, `hours`, and `clocktower`.

To update after pulling new changes:

```bash
uv tool install --reinstall ./clocktower
```

## Setup

Store your Clockify API key and generate your configuration file before running timers.

1. Store your API key. Export `CLOCKIFY_API_KEY` or add the key to your OS credential store under service `clocktower` and your login name:

   ```bash
   # macOS: prompts for the key
   security add-generic-password -s clocktower -a "$USER" -w

   # Linux (Secret Service) or any OS: prompts for the key
   uvx keyring set clocktower "$USER"
   ```

   ```powershell
   # Windows (Credential Manager): prompts for the key
   uvx keyring set clocktower $env:USERNAME
   ```

   `CLOCKIFY_API_KEY` takes precedence if both are set. It's the simplest choice on a machine with no credential store, such as a headless Linux server. Keychain lookup requires the `keyring` package (installed automatically with `clocktower`).

2. Write the configuration file from your Clockify account:

   ```bash
   clocktower init
   ```

   `clocktower init` fetches your Clockify profile and records your `user_id`, `workspace_id`, `timezone`, `week_start`, and `keyring_user` (set to your login name if unset).

   Optional flags for `init`:
   - `--workspace WORKSPACE`: override your profile's active workspace ID.
   - `--keyring-service NAME`: read the API key from a keychain service name other than `clocktower`.

3. Add short aliases for projects you time often (optional; full project names also work):

   ```bash
   clocktower projects                              # list active projects and their aliases
   clocktower alias add bench "Benchmarking Tasks"  # map an alias to a project
   clocktower alias list                            # list configured aliases and project IDs
   clocktower alias remove bench                    # delete an alias
   clocktower sync                                  # check for stale aliases and unaliased projects
   ```

Create new clients and projects in Clockify as usual. `clocktower` reads the project list live, so new projects work by name right away. Run `clocktower sync` to see suggested `clocktower alias add` commands for unaliased projects and `clocktower alias remove` commands for archived or deleted projects.

## timer

Use `timer` to start, check, stop, and edit parallel timers. Every `timer` subcommand accepts `--json` to print JSON output.

### Start, check, and stop timers

```bash
timer start bench                              # start a timer; other timers keep running
timer start "globex scoping" -d "design notes" # start with a description (-d / --description)
timer start bench --at 09:40                   # start with a backdated time
timer status                                   # show local timers and the Clockify app's running timer
timer stop bench                               # stop and send one entry to Clockify
timer stop --all                               # stop and send all running local timers
timer stop bench --at 11:40                    # stop as of an earlier time
timer stop bench -y                            # skip confirmation for stale timers (-y / --yes)
```

A target can be an alias or a project name. Project names match case-insensitively against the project and client name. If a name matches multiple projects, `timer` refuses it and lists the matches. `timer stop` requires either a target or `--all`.

### Correct times

Use `timer fix` to adjust a running timer or edit the last entry sent by `timer`. You must pass `--started`, `--ended`, or both.

```bash
timer fix bench --started 10:15                # running timer: change start time
timer fix bench --ended 11:40                  # running timer: stop as of 11:40
timer fix bench --started 10:15 --ended 11:40  # running timer: set both start and end
timer fix bench --last --ended 11:40           # edit the last entry timer sent for bench
```

`--at`, `--started`, and `--ended` accept `HH:MM` (today), `yesterday HH:MM`, or `YYYY-MM-DD HH:MM`. `timer` rejects times more than 1 minute in the future and end times that are not after the start time. `--last` only edits entries created by `timer`; edit entries created in the Clockify app directly in Clockify.

### Safeguards

- Starting a timer that is already running changes nothing and reports it as already running.
- Stopping a timer that has run longer than `stale_hours` (default `4.0`) asks for confirmation before sending. Non-interactive shells refuse automatically and leave the timer running. Pass `-y` / `--yes` to send without asking, or run `timer fix <target> --ended HH:MM`.
- `timer status` warns if the Clockify app is timing the same project as a local timer, because that time would count twice.

## hours

Use `hours report` to check hours logged against weekly or monthly caps.

```bash
hours report --budgets budgets.json
hours report --budgets budgets.json --json
hours report --budgets -                  # read budgets JSON from stdin
```

### Budgets file format

`--budgets` is required and takes a file path or `-` for standard input. Each entry in the `budgets` array requires `client` or `project`, `cap`, and `period` (`week` or `month`). `name` is optional and defaults to the `project` or `client` value.

```json
{
  "budgets": [
    {"name": "Acme", "client": "Acme Corp", "cap": 25, "period": "week"},
    {"name": "Globex Migration", "project": "Globex Migration", "cap": 40, "period": "month"}
  ]
}
```

- `client`: caps all projects belonging to that Clockify client (name or ID).
- `project`: caps a single Clockify project (name or ID).
- `period`: `week` (starts on `week_start` from your config) or `month` (calendar month).

### Output and calculation

Plain output shows hours used, cap, hours remaining (or over), remaining workdays in the period (Monday through Friday, excluding `days_off`), and the daily pace needed to use the remaining budget:

```text
Acme (week): 12.0 / 25 h · 13.0 left · ~6.5 h/day over 2 workdays
```

Totals include every finished Clockify entry in the period, the Clockify app's currently running timer (up to now), and unsent local `timer` timers. Overlapping entries all count. If an entry crosses the start of the period, only the portion inside the period counts.

## Config and state

### Configuration file

`clocktower` looks for its configuration file in this order:
1. `$CLOCKTOWER_CONFIG`
2. `$XDG_CONFIG_HOME/clocktower/config.toml`
3. `~/.config/clocktower/config.toml`

If the file does not exist, commands fail and prompt you to run `clocktower init`.

Example `config.toml`:

```toml
workspace_id = "…"          # written by clocktower init
user_id = "…"               # written by clocktower init
timezone = "America/New_York"
week_start = "sunday"       # written by init from Clockify profile; default before init is "monday"
stale_hours = 4.0           # prompt before stopping timers longer than this
keyring_service = "clocktower"
keyring_user = "name"       # written by init from login name; default before init is ""
days_off = ["2026-12-24", "2026-12-25"]

[aliases]
"bench" = "<project id>"
```

Field defaults before `clocktower init` runs:
- `workspace_id`: `""`
- `user_id`: `""`
- `timezone`: `""`
- `week_start`: `"monday"` (any weekday name; `init` overwrites this if your Clockify profile defines one)
- `stale_hours`: `4.0`
- `keyring_service`: `"clocktower"`
- `keyring_user`: `""` (`init` sets this to your OS login name if unset; keychain lookup also falls back to your login name when empty)
- `days_off`: `[]`
- `aliases`: `{}`

### State directory

`clocktower` stores local timer state in:
1. `$CLOCKTOWER_STATE_DIR`
2. `$XDG_STATE_HOME/clocktower`
3. `~/.local/state/clocktower`

State files:
- `running.json`: currently running local timers.
- `history.json`: the last 20 entries sent by `timer` per alias, used by `timer fix --last`.

### Exit codes

- `0`: success.
- `2`: user-facing error (missing config, missing API key, unknown or ambiguous project, invalid time or budget, file read error, or Clockify API error). Error messages are printed to `stderr`.

## Agent skill

`skills/clocktower/SKILL.md` provides instructions for coding agents using `clocktower`. It documents the budgets schema, exit codes, and command safety rules:

- Read-only (safe for agents to run freely): `hours report`, `timer status`, `clocktower projects`, `clocktower sync`, and `clocktower alias list`.
- Write operations (run only when the user asks): `timer start`, `timer stop`, `timer fix`, `clocktower alias add`, `clocktower alias remove`, and `clocktower init`.

Install the skill by symlinking `skills/clocktower` into your agent's user-level skills directory (adjust the clone path to match yours):

```bash
ln -s ~/code/clocktower/skills/clocktower ~/.agents/skills/clocktower    # omp, Codex
ln -s ~/code/clocktower/skills/clocktower ~/.claude/skills/clocktower    # Claude Code
```

Symlinking keeps the skill updated when you run `git pull`. Place the link in your user-level directory rather than a synced project or notes repository where the target path may not exist on other machines.

The folder follows standard skill layout (`skills/clocktower/SKILL.md` with frontmatter `name: clocktower`). To build custom workflows (such as generating a budgets file from your notes before calling `hours report`), create a separate personal skill or script and keep `clocktower` for core CLI behavior.

## Development

Run the test suite with `uv`:

```bash
uv run --group dev pytest -q
```

Tests run offline using a fake Clockify client and temporary config and state directories. `tests/test_skill_drift.py` verifies that every CLI subcommand and option is documented in `skills/clocktower/SKILL.md`.
