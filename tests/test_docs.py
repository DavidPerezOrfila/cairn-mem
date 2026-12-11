"""F7: la tabla de comandos del README no puede separarse del parser."""

import re
from pathlib import Path

from cairn_mem.cli import _parser

README = Path(__file__).resolve().parent.parent / "README.md"


def _documented_commands() -> set[str]:
    text = README.read_text(encoding="utf-8")
    section = text.split("## Commands", 1)[1].split("\n## ", 1)[0]
    return set(re.findall(r"^\| `cairn (\w+)", section, re.MULTILINE))


def _parser_commands() -> set[str]:
    action = next(a for a in _parser()._actions if a.dest == "command")
    return set(action.choices)


def test_readme_lists_exactly_the_cli_commands():
    assert _documented_commands() == _parser_commands()
