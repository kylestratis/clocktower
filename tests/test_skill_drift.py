"""The agent skill must mention every subcommand and option the CLIs accept."""

from __future__ import annotations

import argparse
from pathlib import Path

import pytest

from clocktower import admin_cli, hours_cli, timer_cli

SKILL = (Path(__file__).resolve().parents[1] / "skills" / "clocktower" / "SKILL.md").read_text(encoding="utf-8")


def _surface(parser: argparse.ArgumentParser):
    prog = parser.prog
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    for name, subparser in sub.choices.items():
        yield prog, name, None
        for action in subparser._actions:
            if action.option_strings and "--help" not in action.option_strings:
                yield prog, name, action.option_strings


@pytest.mark.parametrize("builder", [timer_cli.build_parser, hours_cli.build_parser, admin_cli.build_parser])
def test_skill_mentions_every_subcommand_and_option(builder):
    missing = []
    for prog, name, options in _surface(builder()):
        if options is None:
            if f"{prog} {name}" not in SKILL and not (prog == "clocktower" and f"`{name}`" in SKILL):
                missing.append(f"{prog} {name}")
        elif not any(opt in SKILL for opt in options):
            missing.append(f"{prog} {name} {'/'.join(options)}")
    assert not missing, f"SKILL.md does not mention: {missing}"
