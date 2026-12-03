"""``--detail summary|full``: the table's detail, on every subcommand, table output only."""

from __future__ import annotations

import argparse

import pytest

from filter_lib.cli import bandpass_cmd, highpass_cmd, lowpass_cmd
from filter_lib.design import (
    DEFAULT_DETAIL,
    DETAIL_FLAG,
    DETAILS,
    FULL_REPORT_LABEL,
    DesignRequest,
    RenderOptions,
    design,
    render_lines,
)
from filter_lib.design.render import MORE_DETAIL_LINE
from filter_lib.shared.report_detail import DETAIL_HELP
from tests.cli_parity_helpers import cli_stderr, cli_stdout

_SUBCOMMANDS = [
    (lowpass_cmd.setup_parser, ["bw", "pi", "10MHz"]),
    (highpass_cmd.setup_parser, ["bw", "t", "10MHz"]),
    (bandpass_cmd.setup_parser, ["bw", "top", "-f", "10MHz", "-b", "500kHz"]),
]
_LOWPASS = ("lp", "bw", "pi", "10MHz")


def test_the_option_names_its_choices_and_default():
    assert DETAILS == ("summary", "full")
    assert DEFAULT_DETAIL == "summary"
    assert DETAIL_FLAG == "--detail"
    assert FULL_REPORT_LABEL == "Full report"
    assert MORE_DETAIL_LINE == 'More detail: "Full report" (--detail full)'
    assert "(default: summary)" in DETAIL_HELP


@pytest.mark.parametrize(("setup", "base"), _SUBCOMMANDS)
def test_every_subcommand_parses_the_option(setup, base):
    parser = argparse.ArgumentParser()
    setup(parser)

    assert parser.parse_args(base).detail is None
    for detail in DETAILS:
        assert parser.parse_args([*base, DETAIL_FLAG, detail]).detail == detail
    with pytest.raises(SystemExit):
        parser.parse_args([*base, DETAIL_FLAG, "brief"])


def test_summary_is_what_the_table_prints_without_the_option(monkeypatch, capsys):
    default = cli_stdout(monkeypatch, capsys, *_LOWPASS)

    assert cli_stdout(monkeypatch, capsys, *_LOWPASS, DETAIL_FLAG, "summary") == default
    assert default.endswith(f"{MORE_DETAIL_LINE}\n")


def test_the_full_report_is_another_document_without_the_pointer(monkeypatch, capsys):
    full = cli_stdout(monkeypatch, capsys, *_LOWPASS, DETAIL_FLAG, "full")
    summary = cli_stdout(monkeypatch, capsys, *_LOWPASS)

    assert full != summary
    assert MORE_DETAIL_LINE not in full
    assert summary.splitlines()[-1] == MORE_DETAIL_LINE


_NO_TABLE = [
    ((*_LOWPASS, "--format", "json"), "--detail full cannot be used with --format json"),
    ((*_LOWPASS, "--format", "csv"), "--detail full cannot be used with --format csv"),
    ((*_LOWPASS, "--format", "spice"), "--detail full cannot be used with --format spice"),
    ((*_LOWPASS, "--quiet"), "--detail full cannot be used with --quiet"),
    (
        (*_LOWPASS, "--plot-data", "json"),
        "--plot-data prints only frequency-response data; remove --detail full",
    ),
    (
        ("lp", "bw", "--explain"),
        "--explain prints only a description of the response type; remove --detail full",
    ),
]


@pytest.mark.parametrize(("command", "message"), _NO_TABLE)
def test_the_full_report_is_refused_where_there_is_no_table(monkeypatch, capsys, command, message):
    error = cli_stderr(monkeypatch, capsys, *command, DETAIL_FLAG, "full")

    assert f"error: {message}" in error


@pytest.mark.parametrize(("command", "message"), _NO_TABLE)
def test_the_summary_given_where_there_is_no_table_is_the_option_left_out(
    monkeypatch, capsys, command, message
):
    """The default, given, counts as left out (``DEFAULT_CHOICES``), so every document that
    runs without the option runs with ``--detail summary`` and prints the same."""
    without = cli_stdout(monkeypatch, capsys, *command)

    assert without
    assert cli_stdout(monkeypatch, capsys, *command, DETAIL_FLAG, "summary") == without


def test_render_options_check_the_detail():
    assert RenderOptions().detail == DEFAULT_DETAIL
    with pytest.raises(ValueError, match="Unknown detail: brief"):
        RenderOptions(detail="brief")


@pytest.mark.parametrize("output_format", ["json", "csv", "quiet"])
def test_the_detail_changes_only_the_table(output_format):
    outcome = design(DesignRequest("lowpass", "butterworth", "pi", 10e6, 50.0, 3))
    documents = {
        detail: render_lines(outcome, RenderOptions(output_format=output_format, detail=detail))
        for detail in DETAILS
    }

    assert documents["summary"] == documents["full"]
