"""An option given as its default on the command line is the option left out, as in the
wizard and web.

Each option's default choice (every ``auto``, ``--capacitor-grade standard``,
``--inductor-suggestions best`` and ``--detail summary``, whose cases are in
``tests/test_cli_detail_option.py``) is what leaving the option out means, and so is
``--build-inductors calculated`` where no build or chosen-parts deck runs. The wizard and web
never refuse such a choice (it is the unset one); the CLI now does the same, so
``--capacitor-grade standard`` beside ``--no-match`` prints exactly what the command prints
without it. Any other choice is still refused where it cannot apply.
"""

from __future__ import annotations

import pytest

from tests.cli_parity_helpers import cli_stderr, cli_stdout

BANDPASS = ("bp", "ch", "top", "-f", "14MHz", "-b", "500kHz", "-r", "0.1")
LOWPASS = ("lp", "bw", "pi", "10MHz", "-n", "3")
EXACT_DECK = ("--format", "spice", "--spice-realization", "exact")

# (command, a context where the option cannot apply, the option, its default, another choice)
CASES = [
    *(
        (BANDPASS, context, "--coupler-parts", "auto", "tee")
        for context in (
            ("--no-match",),
            ("-q",),
            ("--raw",),
            ("--plot-data", "json"),
            EXACT_DECK,
        )
    ),
    (("bp", "bw", "--explain"), (), "--end-coupling", "auto", "series"),
    (("bp", "bw", "--explain"), (), "--coupler-parts", "auto", "tee"),
    *(
        (LOWPASS, context, "--build-inductors", "auto", "chip")
        for context in (("--format", "csv"), ("-q",), ("--plot-data", "csv"), EXACT_DECK)
    ),
    *(
        (LOWPASS, context, "--build-inductors", "calculated", "chip")
        for context in (("--format", "csv"), ("-q",), ("--plot-data", "csv"), EXACT_DECK)
    ),
    *(
        (LOWPASS, context, "--capacitor-grade", "standard", "tight")
        for context in (("--no-match",), ("-q",), ("--raw",), ("--plot-data", "json"), EXACT_DECK)
    ),
    (("lp", "bw", "--explain"), (), "--capacitor-grade", "standard", "tight"),
    (("lp", "bw", "--explain"), (), "--inductor-suggestions", "best", "full"),
]
IDS = [
    f"{option}-{default}-{'-'.join(context) or command[-1]}"
    for command, context, option, default, _ in CASES
]


@pytest.mark.parametrize(("command", "context", "option", "default", "other"), CASES, ids=IDS)
def test_the_default_prints_what_the_command_prints_without_the_option(
    monkeypatch, capsys, command, context, option, default, other
):
    without = cli_stdout(monkeypatch, capsys, *command, *context)

    assert cli_stdout(monkeypatch, capsys, *command, *context, option, default) == without


@pytest.mark.parametrize(("command", "context", "option", "default", "other"), CASES, ids=IDS)
def test_another_choice_is_still_refused_where_it_cannot_apply(
    monkeypatch, capsys, command, context, option, default, other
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


@pytest.mark.parametrize(
    "context",
    [("--format", "spice"), ("--sim-build", "--analysis-points", "101", "--format", "json")],
    ids=["chosen-parts-deck", "build"],
)
def test_calculated_build_inductors_still_apply_where_the_parts_are_built(
    monkeypatch, capsys, context
):
    """Where a build or a chosen-parts deck runs, calculated is a choice of its own: the
    inductors are simulated at their calculated values, not as the suggested parts."""
    argv = ("lp", "ch", "pi", "146MHz", "-n", "5", "-r", "0.1", *context)
    default = cli_stdout(monkeypatch, capsys, *argv)

    calculated = cli_stdout(monkeypatch, capsys, *argv, "--build-inductors", "calculated")

    assert calculated != default
