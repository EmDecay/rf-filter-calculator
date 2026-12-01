"""An explicit ``auto`` on the command line is the option left out, as in the wizard and web.

``--coupler-parts``, ``--end-coupling`` and ``--build-inductors`` each have an ``auto`` choice
that is what leaving the option out means. The wizard and web never refuse Auto (it is the
unset choice); the CLI now does the same, so ``--coupler-parts auto`` beside ``--no-match``
prints exactly what the command prints without it. Any other choice is still refused where
it cannot apply.
"""

from __future__ import annotations

import pytest

from tests.cli_parity_helpers import cli_stderr, cli_stdout

BANDPASS = ("bp", "ch", "top", "-f", "14MHz", "-b", "500kHz", "-r", "0.1")
LOWPASS = ("lp", "bw", "pi", "10MHz", "-n", "3")
EXACT_DECK = ("--format", "spice", "--spice-realization", "exact")

# (command, the contexts where the option cannot apply, the option, another of its choices)
CASES = [
    *(
        (BANDPASS, context, "--coupler-parts", "tee")
        for context in (
            ("--no-match",),
            ("-q",),
            ("--raw",),
            ("--plot-data", "json"),
            EXACT_DECK,
        )
    ),
    (("bp", "bw", "--explain"), (), "--end-coupling", "series"),
    (("bp", "bw", "--explain"), (), "--coupler-parts", "tee"),
    *(
        (LOWPASS, context, "--build-inductors", "chip")
        for context in (("--format", "csv"), ("-q",), ("--plot-data", "csv"), EXACT_DECK)
    ),
]
IDS = [f"{option}-{'-'.join(context) or command[-1]}" for command, context, option, _ in CASES]


@pytest.mark.parametrize(("command", "context", "option", "other"), CASES, ids=IDS)
def test_auto_prints_what_the_command_prints_without_the_option(
    monkeypatch, capsys, command, context, option, other
):
    without = cli_stdout(monkeypatch, capsys, *command, *context)

    assert cli_stdout(monkeypatch, capsys, *command, *context, option, "auto") == without


@pytest.mark.parametrize(("command", "context", "option", "other"), CASES, ids=IDS)
def test_another_choice_is_still_refused_where_it_cannot_apply(
    monkeypatch, capsys, command, context, option, other
):
    stderr = cli_stderr(monkeypatch, capsys, *command, *context, option, other)

    assert option in stderr.strip().splitlines()[-1]


def test_auto_where_the_option_applies_is_the_default_design(monkeypatch, capsys):
    """Given where it applies, ``auto`` is the default choice, as before."""
    argv = (*BANDPASS, "-e", "E24", "--format", "json")
    without = cli_stdout(monkeypatch, capsys, *argv)

    given = cli_stdout(
        monkeypatch, capsys, *argv, "--coupler-parts", "auto", "--end-coupling", "auto"
    )

    assert given == without
