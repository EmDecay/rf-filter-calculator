"""Run ``filter-calc`` in-process and capture what it prints.

Parity tests compare another surface (the shared dispatcher, the wizard, the web UI)
with live CLI output rather than stored fixtures, so a formatter change is checked
everywhere at once.
"""

from __future__ import annotations

import pytest

from filter_lib import cli
from filter_lib.design.render import BUILD_TARGET_NOTE
from filter_lib.shared.build_output_formatting import BUILD_SIMULATION_HEADING


def cli_stdout(monkeypatch, capsys, *argv: str) -> str:
    """Run ``filter-calc *argv`` and return its standard output."""
    monkeypatch.setattr("sys.argv", ["filter-calc", *argv])
    capsys.readouterr()
    cli.main()
    return capsys.readouterr().out


def cli_full_report(monkeypatch, capsys, *argv: str) -> str:
    """Run ``filter-calc *argv --detail full`` (the table's full report) and return its
    standard output."""
    return cli_stdout(monkeypatch, capsys, *argv, "--detail", "full")


def wizard_screen_text(cli_table: str, build: bool) -> str:
    """The CLI's table (either level) as the wizard shows it.

    The wizard shows the document without the one line feed ``print`` adds; with the build
    it puts ``BUILD_TARGET_NOTE`` and a blank line between the table and the build
    simulation, which the CLI separates with one blank line.
    """
    text = cli_table.removesuffix("\n")
    if not build:
        return text
    cli_gap = f"\n\n{BUILD_SIMULATION_HEADING}\n"
    assert text.count(cli_gap) == 1
    return text.replace(cli_gap, f"\n\n{BUILD_TARGET_NOTE}\n\n{BUILD_SIMULATION_HEADING}\n")


def cli_stderr(monkeypatch, capsys, *argv: str) -> str:
    """Run a failing ``filter-calc *argv`` and return its standard error."""
    monkeypatch.setattr("sys.argv", ["filter-calc", *argv])
    capsys.readouterr()
    with pytest.raises(SystemExit) as excinfo:
        cli.main()
    assert excinfo.value.code != 0
    return capsys.readouterr().err


def cli_error_message(monkeypatch, capsys, *argv: str) -> str:
    """Return the message of the ``Error: ...`` line a failing command prints."""
    lines = [line for line in cli_stderr(monkeypatch, capsys, *argv).splitlines() if line.strip()]
    assert lines and lines[-1].startswith("Error: "), lines
    return lines[-1].removeprefix("Error: ")
