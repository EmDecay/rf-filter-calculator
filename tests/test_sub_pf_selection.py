"""The opt-in sub-1 pF capacitor selection: ``--allow-sub-pf`` and ``DesignRequest.allow_sub_pf``.

Without the switch no part is chosen below 1 pF and every output says how to turn it on.
With it, the table, CSV, JSON, build simulation, and chosen-parts SPICE deck all pick the
same sourced fine-step value (0.5–0.9 pF); below 0.5 pF no part is chosen even with it.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re

import pytest

from filter_lib.cli import bandpass_cmd, highpass_cmd, lowpass_cmd
from filter_lib.design import (
    DesignRequest,
    RenderOptions,
    design,
    export_spice,
    render_lines,
)
from filter_lib.design.render_options import SUB_PF_NEEDS_ESERIES_MESSAGE
from filter_lib.shared.build_types import BuildConfig
from filter_lib.shared.eseries import (
    DEFAULT_MATCH_POLICY,
    SUB_PF_CLI_FLAG,
    SUB_PF_OPTION_LABEL,
    MatchPolicy,
)
from tests.cli_parity_helpers import cli_full_report, cli_stderr, cli_stdout

# A 5 GHz 3-element Butterworth Pi low-pass has two 636.62 fF shunt capacitors.
SUB_PF_LOWPASS = ("lp", "bw", "pi", "5GHz", "-n", "3")
# A 500 MHz, 10 MHz wide bandpass has sub-pF coupling (90 fF, below the smallest sourced
# value) and end (909 fF) capacitors.
SUB_PF_BANDPASS = ("bp", "bw", "top", "-f", "500MHz", "-b", "10MHz")
# Leaves inductor suggestions out, so the table shows only the capacitor choices.
NO_SUGGESTIONS = ("--inductor-suggestions", "none")
SUB_PF_WARNING = (
    "Below 1 pF no part is chosen automatically. Choose one manually, or turn on "
    '"Allow capacitors below 1 pF" (--allow-sub-pf).'
)


def _request(**overrides) -> DesignRequest:
    fields = {
        "category": "lowpass",
        "filter_type": "butterworth",
        "topology": "pi",
        "frequency_hz": 5e9,
        "impedance": 50.0,
        "order": 3,
    }
    return DesignRequest(**{**fields, **overrides})


def _first_capacitor_match(document: str) -> dict:
    return json.loads(document)["components"]["capacitors"][0]["standard_match"]


class TestParser:
    @pytest.mark.parametrize(
        ("setup", "design_args"),
        [
            (lowpass_cmd.setup_parser, ["bw", "pi", "10MHz"]),
            (highpass_cmd.setup_parser, ["bw", "t", "10MHz"]),
            (bandpass_cmd.setup_parser, ["bw", "top", "-f", "10MHz", "-b", "1MHz"]),
        ],
        ids=["lowpass", "highpass", "bandpass"],
    )
    def test_flag_is_off_by_default_and_on_when_given(self, setup, design_args):
        parser = argparse.ArgumentParser()
        setup(parser)

        assert parser.parse_args(design_args).allow_sub_pf is False
        assert parser.parse_args([*design_args, SUB_PF_CLI_FLAG]).allow_sub_pf is True

    @pytest.mark.parametrize("command", ["lp", "hp", "bp"])
    def test_help_says_what_the_flag_does(self, monkeypatch, capsys, command):
        monkeypatch.setattr("sys.argv", ["filter-calc", command, "--help"])
        with pytest.raises(SystemExit):
            from filter_lib import cli

            cli.main()
        text = " ".join(capsys.readouterr().out.split())

        assert (
            "--allow-sub-pf Also choose capacitors below 1 pF, from the sourced fine-step values "
            "0.5–0.9 pF (whatever the E-series); below 0.5 pF no part is ever chosen." in text
        )


class TestDefaultChoosesNoSubPfPart:
    def test_table_names_both_ways_to_turn_selection_on(self, monkeypatch, capsys):
        out = cli_full_report(monkeypatch, capsys, *SUB_PF_LOWPASS, *NO_SUGGESTIONS)

        assert "  Use:            none (below 1 pF; see warning)" in out
        assert (
            "  Warning: Below 1 pF no part is chosen automatically. Choose one manually, or" in out
        )
        assert f'           turn on "{SUB_PF_OPTION_LABEL}" ({SUB_PF_CLI_FLAG}).' in out
        assert "expert" not in out.lower()

    def test_json_and_csv_keep_their_keys_and_report_the_policy(self, monkeypatch, capsys):
        match = _first_capacitor_match(
            cli_stdout(monkeypatch, capsys, *SUB_PF_LOWPASS, "--format", "json")
        )
        rows = list(
            csv.DictReader(
                io.StringIO(cli_stdout(monkeypatch, capsys, *SUB_PF_LOWPASS, "--format", "csv"))
            )
        )

        assert match["status"] == "expert_override_required"
        assert match["selected"] is None
        assert match["policy"]["allow_sub_pf"] is False
        assert match["warnings"] == [SUB_PF_WARNING]
        assert rows[0]["RecommendedStdKind"] == "none"
        assert rows[0]["RecommendationWarnings"] == SUB_PF_WARNING
        assert rows[0]["RecommendationPolicy"].endswith("minimum-cap=1pF")

    def test_build_and_spice_keep_the_calculated_value(self, monkeypatch, capsys):
        build = json.loads(
            cli_stdout(monkeypatch, capsys, *SUB_PF_LOWPASS, "--sim-build", "--format", "json")
        )
        deck = cli_stdout(monkeypatch, capsys, *SUB_PF_LOWPASS, "--format", "spice")

        substitution = build["nominal_build"]["substitutions"][0]
        assert substitution["method"] == "exact_fallback"
        assert SUB_PF_WARNING in substitution["warnings"]
        assert build["build_model"]["match_policy"]["allow_sub_pf"] is False
        # Once, naming the parts, as in the table's build block.
        assert deck.count(SUB_PF_WARNING) == 1
        assert f"* warning: C1, C2: {SUB_PF_WARNING}" in deck
        assert re.search(r"^C1 1 0 6\.36619772368e-13$", deck, re.M)


class TestFlagChoosesSubPfParts:
    def test_table_csv_json_build_and_spice_choose_the_same_parts(self, monkeypatch, capsys):
        table = cli_full_report(
            monkeypatch, capsys, *SUB_PF_LOWPASS, *NO_SUGGESTIONS, SUB_PF_CLI_FLAG
        )
        match = _first_capacitor_match(
            cli_stdout(monkeypatch, capsys, *SUB_PF_LOWPASS, "--format", "json", SUB_PF_CLI_FLAG)
        )
        row = next(
            csv.DictReader(
                io.StringIO(
                    cli_stdout(
                        monkeypatch, capsys, *SUB_PF_LOWPASS, "--format", "csv", SUB_PF_CLI_FLAG
                    )
                )
            )
        )
        build = json.loads(
            cli_stdout(
                monkeypatch,
                capsys,
                *SUB_PF_LOWPASS,
                "--sim-build",
                "--format",
                "json",
                SUB_PF_CLI_FLAG,
            )
        )
        deck = cli_stdout(
            monkeypatch, capsys, *SUB_PF_LOWPASS, "--format", "spice", SUB_PF_CLI_FLAG
        )

        assert "  Use:            600.00 fF (-5.8%)" in table
        assert "Warning" not in table
        assert match["status"] == "recommended"  # the 0.6 pF fine step is sourced
        assert match["tolerance_basis"] == "sourced"
        assert match["policy"]["allow_sub_pf"] is True
        assert match["selected"]["components"] == [
            {"value_farads": 6e-13, "tolerance_farads": 1e-13}
        ]
        assert row["RecommendedStdValues"] == "600.00 fF"
        assert row["RecommendationPolicy"].endswith("minimum-cap=0.5pF")
        substitution = build["nominal_build"]["substitutions"][0]
        assert substitution["physical_parts_si"] == [6e-13]
        assert build["build_model"]["match_policy"]["allow_sub_pf"] is True
        assert re.search(r"^C1 1 0 6e-13$", deck, re.M)
        assert SUB_PF_WARNING not in deck

    def test_bandpass_coupling_capacitors_follow_the_flag(self, monkeypatch, capsys):
        # Its couplers stay direct parts and its ends series, so the sub-pF rule decides them
        # (a T or a tapped end would not).
        argv = (*SUB_PF_BANDPASS, "--coupler-parts", "direct", "--end-coupling", "series")
        default = cli_full_report(monkeypatch, capsys, *argv, *NO_SUGGESTIONS)
        allowed = cli_full_report(monkeypatch, capsys, *argv, *NO_SUGGESTIONS, SUB_PF_CLI_FLAG)
        deck = cli_stdout(monkeypatch, capsys, *argv, "--format", "spice", SUB_PF_CLI_FLAG)

        # 89.95 fF is below the smallest sourced value: no part either way.
        below = "Cs12 calculated 89.95 fF\n  Use:            none (below 0.5 pF; see warning)"
        assert below in default and below in allowed
        assert "Ce_in calculated 909.08 fF\n  Use:            none (below 1 pF" in default
        assert "Ce_in calculated 909.08 fF\n  Use:            900.00 fF (-1.0%)" in allowed
        assert re.search(r"^CK1 1 2 8\.99\d*e-14$", deck, re.M)
        assert re.search(r"^CIN 4 1 9e-13$", deck, re.M)

    def test_capacitors_above_one_picofarad_are_unchanged(self, monkeypatch, capsys):
        design_args = ("lp", "bw", "pi", "10MHz", "--format", "json", *NO_SUGGESTIONS)

        assert cli_stdout(monkeypatch, capsys, *design_args).replace(
            '"allow_sub_pf": false', '"allow_sub_pf": true'
        ) == cli_stdout(monkeypatch, capsys, *design_args, SUB_PF_CLI_FLAG)


class TestCliRejectsTheFlagWhereItHasNoEffect:
    @pytest.mark.parametrize(
        ("extra", "message"),
        [
            (("--no-match",), "--allow-sub-pf cannot be combined with --no-match"),
            (
                ("-e", "E12", "--no-match"),
                "--eseries, --allow-sub-pf cannot be combined with --no-match",
            ),
            (
                ("--quiet",),
                "--allow-sub-pf has no effect with --quiet, which prints only calculated "
                "values; remove --allow-sub-pf",
            ),
            (
                ("--raw",),
                "--allow-sub-pf has no effect with --raw, which skips standard-value matching; "
                "remove --allow-sub-pf",
            ),
            (("--sim-matched",), "unrecognized arguments: --sim-matched"),
            (
                ("--plot-data", "json"),
                "--plot-data prints only frequency-response data; remove --allow-sub-pf",
            ),
            (
                ("--format", "spice", "--spice-realization", "exact"),
                "--allow-sub-pf has no effect on an exact SPICE deck, which uses the calculated "
                "values without losses; remove it or use --spice-realization nominal-build",
            ),
        ],
    )
    @pytest.mark.parametrize("design_args", [SUB_PF_LOWPASS, SUB_PF_BANDPASS], ids=["lp", "bp"])
    def test_usage_error(self, monkeypatch, capsys, design_args, extra, message):
        err = cli_stderr(monkeypatch, capsys, *design_args, SUB_PF_CLI_FLAG, *extra)

        assert err.rstrip().endswith(f"error: {message}")

    @pytest.mark.parametrize("command", ["lp", "bp"])
    def test_explain_rejects_it(self, monkeypatch, capsys, command):
        err = cli_stderr(monkeypatch, capsys, command, "bw", "--explain", SUB_PF_CLI_FLAG)

        assert err.rstrip().endswith(
            "error: --explain prints only a description of the response type; remove --allow-sub-pf"
        )

    def test_raw_table_with_build_simulation_accepts_it(self, monkeypatch, capsys):
        out = cli_full_report(
            monkeypatch, capsys, *SUB_PF_LOWPASS, "--raw", "--sim-build", SUB_PF_CLI_FLAG
        )

        # The build block lists the chosen parts; the raw table itself has no E-series rows.
        assert "600.00 fF" in out
        assert "Use:" not in out


class TestDesignLayer:
    def test_request_switch_defaults_off_and_must_be_a_boolean(self):
        assert _request().allow_sub_pf is False
        for value in (1, "yes", None):
            with pytest.raises(ValueError, match=f'^"{SUB_PF_OPTION_LABEL}" must be on or off$'):
                _request(allow_sub_pf=value)

    def test_result_carries_the_switch_as_a_match_policy(self):
        assert design(_request()).match_policy == DEFAULT_MATCH_POLICY
        policy = design(_request(allow_sub_pf=True)).match_policy

        assert policy.allow_sub_pf is True
        assert policy.minimum_capacitance_f == DEFAULT_MATCH_POLICY.minimum_capacitance_f

    def test_request_needs_an_eseries_when_the_switch_is_on(self):
        with pytest.raises(ValueError, match=f"^{re.escape(SUB_PF_NEEDS_ESERIES_MESSAGE)}$"):
            _request(allow_sub_pf=True, eseries=None)
        assert render_lines(design(_request(eseries=None)), RenderOptions())

    def test_build_table_and_spice_use_the_request_switch(self):
        outcome = design(_request(allow_sub_pf=True, run_build_analysis=True))

        assert outcome.allow_sub_pf is True
        assert outcome.build_analysis.match_policy.allow_sub_pf is True
        substitution = outcome.build_analysis.nominal_realization.substitutions[0]
        assert substitution.method == "e_series_single"
        assert substitution.physical_parts == (6e-13,)
        # The table and the chosen-parts deck pick the same capacitors as the build.
        table = "\n".join(render_lines(outcome, RenderOptions(detail="full")))
        assert re.search(r"Use: +600.00 fF", table)
        assert SUB_PF_WARNING not in export_spice(outcome, "nominal_build")
        assert SUB_PF_WARNING in export_spice(design(_request()), "nominal_build")

    def test_build_settings_no_longer_carry_a_second_part_policy(self):
        """The request is the one carrier: the old build-config policy and merge are gone."""
        import filter_lib.design as design_package
        from filter_lib.design import design_service

        for removed in ({"match_policy": MatchPolicy(allow_sub_pf=True)}, {"eseries": "E12"}):
            with pytest.raises(TypeError):
                BuildConfig(**removed)
        assert not hasattr(design_package, "with_build_analysis")
        assert not hasattr(design_service, "with_build_analysis")
        assert not hasattr(design_service, "apply_sub_pf_policy")
        with pytest.raises(TypeError):
            export_spice(design(_request()), "nominal_build", BuildConfig())
