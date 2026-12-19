"""End-to-end CLI contracts for build analysis and SPICE export."""

import contextlib
import io
import json
import math
import re
import sys
from argparse import ArgumentParser

import pytest

from filter_lib.cli import lowpass_cmd, main
from filter_lib.shared.cli_helpers import make_build_config
from filter_lib.shared.q_labels import RESONATOR_AND_COMPONENT_Q_MESSAGE

_LOWPASS = ("lp", "bw", "pi", "10MHz")
_SIM_BUILD_JSON_ARGS = ("--sim-build", "--inductor-suggestions", "none", "--analysis-points", "101")
_BANDPASS_EDGE_COMMAND = ("bp", "bw", "top", "-n", "2", "--fl", "14MHz", "--fh", "14.35MHz")


def _run(monkeypatch, *arguments: str) -> None:
    monkeypatch.setattr(sys, "argv", ["filter-calc", *arguments])
    main()


def _reject_constant(value: str):
    raise AssertionError(f"non-standard JSON constant: {value}")


def _deck_values(deck: str) -> dict[str, float]:
    """Map each SPICE element name to its value (the last field of its card)."""
    return {
        line.split()[0]: float(line.split()[-1])
        for line in deck.splitlines()
        if line[:1].isalpha() and line.split()[0] != "VINPUT"
    }


def test_cli_parser_keeps_offline_build_maxima():
    parser = ArgumentParser()
    lowpass_cmd.setup_parser(parser)
    args = parser.parse_args(
        [
            "butterworth",
            "pi",
            "10MHz",
            "--sim-build",
            "--sample-count",
            "10000",
            "--analysis-points",
            "5001",
        ]
    )

    config = make_build_config(args)

    assert (config.sample_count, config.grid_points) == (10_000, 5001)


@pytest.fixture(scope="module")
def sim_build_json():
    """Run each ``--sim-build --format json`` command once per module.

    Every call returns a freshly parsed payload, so tests share only the expensive
    bandpass simulation, not mutable state.
    """
    outputs: dict[tuple[str, ...], str] = {}

    def run(*command: str) -> dict:
        if command not in outputs:
            stdout = io.StringIO()
            with pytest.MonkeyPatch.context() as patch, contextlib.redirect_stdout(stdout):
                patch.setattr(
                    sys,
                    "argv",
                    ["filter-calc", *command, *_SIM_BUILD_JSON_ARGS, "--format", "json"],
                )
                main()
            outputs[command] = stdout.getvalue()
        return json.loads(outputs[command], parse_constant=_reject_constant)

    return run


@pytest.mark.parametrize(
    "command",
    [_LOWPASS, ("hp", "bw", "t", "10MHz"), _BANDPASS_EDGE_COMMAND],
    ids=["lowpass", "highpass", "bandpass"],
)
def test_sim_build_json_has_category_parity(sim_build_json, command):
    payload = sim_build_json(*command)

    assert {"target", "simulated", "nominal_build", "tolerance_analysis"} <= payload.keys()
    assert payload["simulated"]["realization"] == "calculated_exact_values"
    assert payload["nominal_build"]["substitutions"]
    assert payload["tolerance_analysis"]["grid_points"] == 101
    assert payload["evaluation"]["gain_metric"] == "transducer_power_gain_db"


def test_sim_build_uses_accuracy_safe_default_grid(monkeypatch, capsys):
    _run(
        monkeypatch,
        "lp",
        "bw",
        "pi",
        "10MHz",
        "--sim-build",
        "--inductor-suggestions",
        "none",
        "--format",
        "json",
    )

    payload = json.loads(capsys.readouterr().out, parse_constant=_reject_constant)
    tolerance = payload["tolerance_analysis"]
    assert tolerance["grid_points"] == 601
    # The defaults advertised by --help: each capacitor at its standard-grade tolerance,
    # 10% inductors, no screening samples, equal 50-ohm ports, and a lossless build.
    assert tolerance["tolerance_source"] == "each_part"
    assert (tolerance["capacitor_grade"], tolerance["capacitor_tolerance_override_pct"]) == (
        "standard",
        None,
    )
    # No inductor tolerance entered: toroid windings and calculated values use the fallback.
    assert tolerance["inductor_tolerance_pct"] is None
    assert tolerance["inductor_fallback_tolerance_pct"] == 10
    assert (tolerance["sample_count"], tolerance["seed"]) == (0, 0)
    assert [case["case_id"] for case in tolerance["cases"]][0] == "nominal"
    assert not any(case["case_id"].startswith("sample:") for case in tolerance["cases"])
    evaluation = payload["evaluation"]
    assert (evaluation["source_resistance_ohm"], evaluation["load_resistance_ohm"]) == (50, 50)
    assert payload["build_model"]["effective_loss_model"]["is_lossless"] is True
    assert payload["build_model"]["eseries"] == "E24"


def test_bandpass_edge_targets_preserve_exact_requested_values(sim_build_json):
    payload = sim_build_json(*_BANDPASS_EDGE_COMMAND)

    assert payload["target"]["frequency_specification"] == "edge_frequencies"
    assert payload["target"]["order"] == 2
    assert payload["target"]["f_low_hz"] == 14_000_000.0
    assert payload["target"]["f_high_hz"] == 14_350_000.0
    assert payload["target"]["f_low_hz"] == payload["requested_parameters"]["f_low_hz"]
    assert payload["target"]["f_high_hz"] == payload["requested_parameters"]["f_high_hz"]


def test_calculated_build_inductors_keep_calculated_inductance_as_disclosed_fallback(
    monkeypatch, capsys
):
    _run(
        monkeypatch,
        "lp",
        "bw",
        "pi",
        "10MHz",
        "--sim-build",
        "--build-inductors",
        "calculated",
        "--analysis-points",
        "51",
        "--format",
        "json",
    )

    payload = json.loads(capsys.readouterr().out, parse_constant=_reject_constant)
    inductor = next(
        item for item in payload["nominal_build"]["substitutions"] if item["kind"] == "L"
    )
    assert payload["build_model"]["build_inductor_choice"] == "calculated"
    assert payload["build_model"]["suggested_inductors_used"] is False
    assert (inductor["method"], inductor["status"]) == ("exact_fallback", "suggestions_not_used")
    assert inductor["nominal_value_si"] == inductor["calculated_value_si"]
    # Unlike --inductor-suggestions none, the build-only choice leaves the suggestions visible.
    kinds = payload["components"]["inductors"][0]["inductor_suggestions"]["kinds"]
    assert next(kind for kind in kinds if kind["kind"] == "toroid")["suggestions"]


def test_build_controls_are_forwarded_to_analysis_json(monkeypatch, capsys):
    _run(
        monkeypatch,
        "hp",
        "bw",
        "t",
        "10MHz",
        "--sim-build",
        "--inductor-suggestions",
        "none",
        "--cap-tolerance",
        "2.5",
        "--ind-tolerance",
        "7.5",
        "--inductor-q",
        "80",
        "--capacitor-q",
        "300",
        "--source-resistance",
        "25ohm",
        "--load-resistance",
        "100ohm",
        "--samples",
        "2",
        "--seed",
        "73",
        "--analysis-points",
        "101",
        "--format",
        "json",
    )

    payload = json.loads(capsys.readouterr().out, parse_constant=_reject_constant)
    tolerance = payload["tolerance_analysis"]
    assert tolerance["capacitor_tolerance_override_pct"] == 2.5
    assert tolerance["inductor_tolerance_pct"] == 7.5
    assert tolerance["sample_count"] == 2
    assert tolerance["seed"] == 73
    assert [case["case_id"] for case in tolerance["cases"]][-2:] == [
        "sample:0001",
        "sample:0002",
    ]
    assert payload["evaluation"]["source_resistance_ohm"] == 25
    assert payload["evaluation"]["load_resistance_ohm"] == 100
    assert payload["build_model"]["inductor_q"] == 80
    assert payload["build_model"]["capacitor_q"] == 300


@pytest.mark.parametrize(
    "command, expected_element",
    [
        (("lp", "bw", "pi", "10MHz"), "C1"),
        (("hp", "bw", "t", "10MHz"), "C1"),
        (("bp", "bw", "top", "-f", "10MHz", "-b", "500kHz"), "CT1"),
    ],
)
@pytest.mark.parametrize("realization", ["exact", "nominal-build"])
def test_spice_export_covers_every_category_and_realization(
    monkeypatch, capsys, command, expected_element, realization
):
    arguments = [*command, "--format", "spice", "--spice-realization", realization]
    if realization == "exact":
        arguments.append("--no-match")
    _run(monkeypatch, *arguments)

    deck = capsys.readouterr().out
    expected_values = (
        "calculated, lossless (exact)" if realization == "exact" else "chosen parts (nominal-build)"
    )
    assert f"* values: {expected_values}" in deck
    assert re.search(rf"(?m)^{expected_element}\w*\s", deck)
    sweep = r"lin \d+" if command[0] == "bp" else "dec 200"
    assert re.search(rf"(?m)^\.ac {sweep} [0-9.e+-]+ [0-9.e+-]+$", deck)
    assert deck.endswith(".end\n")
    assert not re.search(r"(?i)(?<![a-z])(?:nan|[+-]?inf(?:inity)?)(?![a-z])", deck)


def test_nominal_spice_uses_physical_parallel_caps_and_q_loss(monkeypatch, capsys):
    _run(
        monkeypatch,
        "lp",
        "bw",
        "pi",
        "10MHz",
        "--format",
        "spice",
        "--spice-realization",
        "nominal-build",
        "--capacitor-q",
        "200",
        "--inductor-suggestions",
        "none",
    )

    deck = capsys.readouterr().out
    values = _deck_values(deck)
    assert "* part used: C1 E24 parallel pair calculated=" in deck
    assert "* part used: L1 calculated value (inductor suggestions not used) calculated=" in deck
    # 318.31 pF is realized as the selected E24 pair 47 pF || 270 pF (see sample output).
    assert (values["C1A"], values["C1B"]) == (47e-12, 270e-12)
    assert "calculated=3.18309886184e-10 nominal=3.17e-10" in deck
    # Capacitor Q becomes series R = 1/(w*C*Q) at the default (design) reference frequency.
    omega = 2 * math.pi * 10e6
    for name in ("C1A", "C1B", "C2A", "C2B"):
        expected = 1 / (omega * values[name] * 200)
        assert values[f"RLOSS{name}"] == pytest.approx(expected, rel=1e-9, abs=0)
    assert "RLOSSL1" not in values


@pytest.mark.parametrize(
    "command, cutoff_key, absent_skirt_key",
    [
        (("lp", "bw", "pi", "10MHz"), "f_high_hz", "f_low_hz"),
        (("hp", "bw", "t", "10MHz"), "f_low_hz", "f_high_hz"),
    ],
    ids=["lowpass", "highpass"],
)
def test_ladder_build_json_measures_one_cutoff_edge(
    sim_build_json, command, cutoff_key, absent_skirt_key
):
    payload = sim_build_json(*command)

    inductors = [item for item in payload["nominal_build"]["substitutions"] if item["kind"] == "L"]
    assert inductors
    for inductor in inductors:
        assert (inductor["method"], inductor["status"]) == (
            "exact_fallback",
            "suggestions_not_used",
        )
    for side in ("simulated", "nominal_build"):
        measurement = payload[side]["measurement"]
        assert measurement["cutoff_hz"] == measurement[cutoff_key]
        assert measurement["cutoff_hz"] == pytest.approx(10e6, rel=0.05)
        assert measurement[absent_skirt_key] is None
        assert measurement["f0_hz"] is None
        assert measurement["bandwidth_hz"] is None


@pytest.mark.parametrize(
    "arguments, expected",
    [
        (
            (*_LOWPASS, "--sim-build", "--no-match"),
            "--sim-build uses standard E-series capacitor values; remove --no-match",
        ),
        (
            (*_LOWPASS, "--sim-build", "--format", "csv"),
            "--sim-build is supported only with table or JSON output",
        ),
        (
            (*_LOWPASS, "--format", "spice", "--sim-build"),
            "--sim-build is supported only with table or JSON output",
        ),
        (
            (*_LOWPASS, "--sim-matched", "--format", "csv"),
            "unrecognized arguments: --sim-matched",
        ),
        (
            (*_LOWPASS, "--sim-matched", "--sim-build"),
            "unrecognized arguments: --sim-matched",
        ),
        ((*_LOWPASS, "--sim-build", "--quiet"), "--quiet and --sim-build cannot be used together"),
        (
            (*_LOWPASS, "--sim-matched", "--quiet"),
            "unrecognized arguments: --sim-matched",
        ),
        (
            (*_LOWPASS, "--ind-tolerance", "5"),
            "error: --inductor-tolerance requires --sim-build\n",
        ),
        (
            (*_LOWPASS, "--ind-tolerance", "5", "--inductor-q", "50"),
            "--inductor-tolerance requires --sim-build; --inductor-q requires --sim-build or "
            "--format spice",
        ),
        (
            (*_LOWPASS, "--inductor-q", "50", "--capacitor-q", "60"),
            "--inductor-q, --capacitor-q require --sim-build or --format spice",
        ),
        (
            (*_LOWPASS, "--ind-tolerance", "5", "--seed", "7"),
            "error: --inductor-tolerance, --seed require --sim-build\n",
        ),
        (
            (*_LOWPASS, "--sim-build", "--seed", "7"),
            "--seed requires a positive --sample-count",
        ),
        (
            (*_LOWPASS, "--spice-realization", "exact"),
            "--spice-realization requires --format spice",
        ),
        (
            (*_LOWPASS, "--format", "spice", "--ind-tolerance", "5"),
            "--inductor-tolerance applies only to --sim-build, not to a SPICE deck; remove it or "
            "use --sim-build instead of --format spice",
        ),
        (
            (*_LOWPASS, "--format", "spice", "--ind-tolerance", "5", "--seed", "7"),
            "--inductor-tolerance, --seed apply only to --sim-build, not to a SPICE deck; remove "
            "them or use --sim-build instead of --format spice",
        ),
        (
            (
                *_LOWPASS,
                "--format",
                "spice",
                "--spice-realization",
                "exact",
                "--cap-tolerance",
                "5",
            ),
            "--capacitor-tolerance has no effect on an exact SPICE deck",
        ),
        (
            (*_LOWPASS, "--no-match", "--capacitor-grade", "tight"),
            "--capacitor-grade cannot be combined with --no-match",
        ),
        (
            (*_LOWPASS, "--sim-matched", "--capacitor-grade", "tight", "--stray-capacitance", "0"),
            "unrecognized arguments: --sim-matched",
        ),
        (
            (*_LOWPASS, "--sim-matched", "--cap-tolerance", "8"),
            "unrecognized arguments: --sim-matched",
        ),
        (
            (*_LOWPASS, "-q", "--stray-capacitance", "0pF"),
            "--stray-capacitance has no effect with --quiet",
        ),
        (
            (*_LOWPASS, "--plot-data", "json", "--cap-tolerance", "3"),
            "--plot-data prints only frequency-response data; remove --capacitor-tolerance",
        ),
        (
            (*_LOWPASS, "--format", "spice", "--no-match"),
            "a nominal-build SPICE deck uses standard E-series capacitor values; remove "
            "--no-match or use --spice-realization exact",
        ),
        (
            (*_LOWPASS, "--sim-build", "--loss-reference-frequency", "1MHz"),
            "--loss-reference-frequency needs a Q option: --inductor-q or --capacitor-q\n",
        ),
        (
            (*_LOWPASS, "--format", "spice", "--loss-reference-frequency", "1MHz"),
            "--loss-reference-frequency needs a Q option: --inductor-q or --capacitor-q\n",
        ),
        (
            (
                "bp",
                "bw",
                "top",
                "-f",
                "10MHz",
                "-b",
                "500kHz",
                "--sim-build",
                "--loss-reference-frequency",
                "10MHz",
            ),
            "--loss-reference-frequency needs a Q option: --inductor-q, --capacitor-q, --qu, "
            "--ql, or --qc\n",
        ),
        (
            (
                *_LOWPASS,
                "--format",
                "spice",
                "--spice-realization",
                "exact",
                "--inductor-q",
                "100",
            ),
            "--inductor-q has no effect on an exact SPICE deck, which uses the calculated values "
            "without losses; remove it or use --spice-realization nominal-build",
        ),
        (
            (
                "bp",
                "bw",
                "top",
                "-f",
                "10MHz",
                "-b",
                "500kHz",
                "--sim-build",
                "--qu",
                "100",
                "--inductor-q",
                "100",
            ),
            RESONATOR_AND_COMPONENT_Q_MESSAGE,
        ),
    ],
)
def test_incompatible_or_ignored_options_are_usage_errors(monkeypatch, capsys, arguments, expected):
    with pytest.raises(SystemExit) as exc_info:
        _run(monkeypatch, *arguments)

    assert exc_info.value.code == 2
    assert expected in capsys.readouterr().err


@pytest.mark.parametrize("q_flag", ["--qu", "--ql", "--qc"])
def test_exact_bandpass_spice_rejects_loss_model_q(monkeypatch, capsys, q_flag):
    with pytest.raises(SystemExit) as exc_info:
        _run(
            monkeypatch,
            "bp",
            "bw",
            "top",
            "-f",
            "10MHz",
            "-b",
            "500kHz",
            "--format",
            "spice",
            "--spice-realization",
            "exact",
            q_flag,
            "100",
        )

    assert exc_info.value.code == 2
    assert f"{q_flag} has no effect on this output." in capsys.readouterr().err


@pytest.mark.parametrize(
    "mode_args, expected_error",
    [
        (("--format", "csv"), "--qu has no effect on this output."),
        (("--quiet",), "--qu has no effect on this output."),
        (("--plot-data", "json"), "--qu has no effect on this output."),
        (("--explain",), "--explain prints only a description of the response type"),
    ],
)
def test_bandpass_q_rejects_modes_that_cannot_show_it(
    monkeypatch, capsys, mode_args, expected_error
):
    with pytest.raises(SystemExit) as exc_info:
        _run(
            monkeypatch,
            "bp",
            "bw",
            "top",
            "-f",
            "10MHz",
            "-b",
            "500kHz",
            "--qu",
            "100",
            *mode_args,
        )

    assert exc_info.value.code == 2
    assert expected_error in capsys.readouterr().err


def test_legacy_q_safety_is_limited_to_compatibility_json(monkeypatch, capsys):
    with pytest.raises(SystemExit) as exc_info:
        _run(
            monkeypatch,
            "bp",
            "bw",
            "top",
            "-f",
            "10MHz",
            "-b",
            "500kHz",
            "--q-safety",
            "3",
        )

    assert exc_info.value.code == 2
    assert "--q-safety only changes q_min in JSON output" in capsys.readouterr().err


def test_legacy_q_safety_remains_available_in_json(monkeypatch, capsys):
    _run(
        monkeypatch,
        "bp",
        "bw",
        "top",
        "-f",
        "10MHz",
        "-b",
        "500kHz",
        "--q-safety",
        "3",
        "--format",
        "json",
        "--inductor-suggestions",
        "none",
    )

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["q_min"] == pytest.approx(60)
    assert "deprecated" in captured.err
    assert "--q-safety is deprecated; it only changes q_min in JSON output" in captured.err


def test_nominal_bandpass_spice_applies_complete_resonator_q(monkeypatch, capsys):
    _run(
        monkeypatch,
        "bp",
        "bw",
        "top",
        "-f",
        "10MHz",
        "-b",
        "500kHz",
        "--qu",
        "100",
        "--format",
        "spice",
        "--inductor-suggestions",
        "none",
    )

    deck = capsys.readouterr().out
    values = _deck_values(deck)
    assert "* limitation: The resonator Qu from the design" in deck
    # One equivalent inductor loss per tank: R = w0*L/Qu at the 10 MHz center.
    for tank in (1, 2, 3):
        expected = 2 * math.pi * 10e6 * values[f"LT{tank}"] / 100
        assert values[f"RLOSSLT{tank}"] == pytest.approx(expected, rel=1e-9, abs=0)
    assert not any(name.startswith("RLOSSC") for name in values)


def test_loss_reference_frequency_is_applied_when_q_is_supplied(monkeypatch, capsys):
    _run(
        monkeypatch,
        "lp",
        "bw",
        "pi",
        "10MHz",
        "--format",
        "spice",
        "--inductor-q",
        "100",
        "--loss-reference-frequency",
        "1MHz",
        "--inductor-suggestions",
        "none",
    )

    deck = capsys.readouterr().out
    values = _deck_values(deck)
    assert "gives that Q at 1 MHz; away from 1 MHz the modeled Q changes." in deck
    # R = w_ref*L/Q evaluated at the 1 MHz reference, not the 10 MHz cutoff.
    expected = 2 * math.pi * 1e6 * values["L1"] / 100
    assert values["RLOSSL1"] == pytest.approx(expected, rel=1e-9, abs=0)
    assert values["RLOSSL1"] == pytest.approx(0.1, rel=1e-9, abs=0)


# --- --inductor-q stated: each built part's stated minimum Q (spec section 11, PD7) --------
# L1 and L3 are a Coilcraft air coil stated at Q 95, L2 a Murata chip stated at Q 32.
_TWO_RATINGS = ("lp", "ch", "t", "100MHz", "-n", "5", "-r", "0.1", "-e", "E24")
_TOROIDS = ("bp", "ch", "top", "--band", "40m", "-n", "3", "-r", "0.1", "-e", "E24")


def _stdout(monkeypatch, capsys, *arguments: str) -> str:
    capsys.readouterr()
    _run(monkeypatch, *arguments)
    return capsys.readouterr().out


def _stated_json(monkeypatch, capsys, *command: str, extra=()) -> dict:
    text = _stdout(
        monkeypatch,
        capsys,
        *command,
        "--sim-build",
        "--analysis-points",
        "101",
        "--inductor-q",
        "stated",
        *extra,
        "--format",
        "json",
    )
    return json.loads(text, parse_constant=_reject_constant)


def test_stated_q_gives_each_coil_its_own_resistance_in_the_build_and_the_deck(monkeypatch, capsys):
    payload = _stated_json(monkeypatch, capsys, *_TWO_RATINGS)
    model = payload["build_model"]
    by_part = {item["name"]: item for item in model["inductor_q_by_part"]}
    assert [
        (name, item["part_name"], item["quality_factor"]) for name, item in by_part.items()
    ] == [
        ("L1", "132-09SMGLD", 95.0),
        ("L2", "LQW18ANR16G00D", 32.0),
        ("L3", "132-09SMGLD", 95.0),
    ]
    assert {item["source"] for item in by_part.values()} == {"stated"}
    assert by_part["L2"]["stated_q_test_frequency_hz"] == 150e6
    assert model["inductor_q"] is None and model["inductor_q_mode"] == "stated"
    assert model["effective_loss_model"]["source"] == "stated_minimum_q"
    elements = {
        element["name"]: element for element in payload["nominal_build"]["circuit_elements"]
    }
    resistances = {}
    for name, rating in (("L1", 95.0), ("L2", 32.0), ("L3", 95.0)):
        element = elements[name]
        # The ESR of L0 at the loss reference frequency (the cutoff here).
        want = 2 * math.pi * 100e6 * element["value_si"] / rating
        assert element["series_resistance_ohm"] == pytest.approx(want, rel=1e-12)
        resistances[name] = element["series_resistance_ohm"]
    assert resistances["L1"] == resistances["L3"] != resistances["L2"]

    deck = _deck_values(
        _stdout(monkeypatch, capsys, *_TWO_RATINGS, "--format", "spice", "--inductor-q", "stated")
    )
    assert deck["RLOSSL1"] == pytest.approx(resistances["L1"], rel=1e-10)
    assert deck["RLOSSL2"] == pytest.approx(resistances["L2"], rel=1e-10)
    assert deck["RLOSSL1"] != deck["RLOSSL2"]


def test_stated_q_leaves_a_toroid_lossless_with_its_reason(monkeypatch, capsys):
    payload = _stated_json(monkeypatch, capsys, *_TOROIDS)
    model = payload["build_model"]

    assert {item["source"] for item in model["inductor_q_by_part"]} == {"lossless"}
    assert {item["lossless_reason"] for item in model["inductor_q_by_part"]} == {
        "a toroid winding's maker states no Q"
    }
    assert model["effective_loss_model"]["is_lossless"]
    limitations = payload["nominal_build"]["limitations"]
    assert "L1–L3: lossless, because a toroid winding's maker states no Q." in limitations
    # Not every resonator has a Q, so the loss limit is the coils' to judge, and is not checked.
    codes = [line["code"] for line in payload["buildability"]["lines"]]
    assert "loss_not_stated" in codes and "loss_limit" not in codes


def test_stated_q_combines_with_capacitor_q_and_the_q_frequency(monkeypatch, capsys):
    payload = _stated_json(
        monkeypatch,
        capsys,
        *_TWO_RATINGS,
        extra=("--capacitor-q", "500", "--loss-reference-frequency", "150MHz"),
    )
    elements = {
        element["name"]: element for element in payload["nominal_build"]["circuit_elements"]
    }
    l2 = elements["L2"]
    assert l2["series_resistance_ohm"] == pytest.approx(
        2 * math.pi * 150e6 * l2["value_si"] / 32.0, rel=1e-12
    )
    assert l2["loss_reference_frequency_hz"] == 150e6
    assert any(
        element["kind"] == "C" and element["quality_factor_at_reference"] == 500.0
        for element in elements.values()
    )


def test_stated_q_leaves_the_tank_sizing_and_parts_unchanged(monkeypatch, capsys):
    command = ("bp", "ch", "top", "--band", "2m", "-n", "3", "-r", "0.1", "-e", "E24")
    stated = _stated_json(monkeypatch, capsys, *command)
    lossless = json.loads(
        _stdout(
            monkeypatch,
            capsys,
            *command,
            "--sim-build",
            "--analysis-points",
            "101",
            "--format",
            "json",
        )
    )

    assert stated["tank_trimmers"] == lossless["tank_trimmers"]
    assert stated["components"] == lossless["components"]


@pytest.mark.parametrize(
    ("label", "extra", "accepted"),
    [
        ("table with the build", ("--sim-build", "--analysis-points", "51"), True),
        ("raw table with the build", ("--raw", "--sim-build", "--analysis-points", "51"), True),
        (
            "JSON with the build",
            ("--sim-build", "--analysis-points", "51", "--format", "json"),
            True,
        ),
        ("chosen-parts deck", ("--format", "spice"), True),
        ("table without the build", (), False),
        ("raw table without the build", ("--raw",), False),
        ("JSON without the build", ("--format", "json"), False),
        ("CSV", ("--format", "csv"), False),
        ("calculated-values deck", ("--format", "spice", "--spice-realization", "exact"), False),
        ("response data", ("--plot-data", "json"), False),
        ("values only", ("--quiet",), False),
    ],
)
def test_stated_q_applies_where_the_build_or_the_chosen_parts_deck_does(
    monkeypatch, capsys, label, extra, accepted
):
    """Spec section 16's column: with a build (table, raw table, JSON) and in the chosen-parts
    deck; nowhere else, where the CLI refuses it as it refuses a numeric inductor Q."""
    argv = (*_TWO_RATINGS, "--inductor-q", "stated", *extra)
    if accepted:
        assert _stdout(monkeypatch, capsys, *argv), label
        return
    with pytest.raises(SystemExit) as excinfo:
        _run(monkeypatch, *argv)
    assert excinfo.value.code == 2, label
    assert "--inductor-q" in capsys.readouterr().err, label


def test_the_json_states_how_each_inductor_q_was_given(monkeypatch, capsys):
    def model(*extra: str) -> dict:
        text = _stdout(
            monkeypatch,
            capsys,
            *_TWO_RATINGS,
            "--sim-build",
            "--analysis-points",
            "51",
            *extra,
            "--format",
            "json",
        )
        return json.loads(text)["build_model"]

    entered = model("--inductor-q", "80")
    lossless = model()

    assert entered["inductor_q"] == 80 and entered["inductor_q_mode"] == "entered"
    assert {item["source"] for item in entered["inductor_q_by_part"]} == {"entered"}
    assert {item["quality_factor"] for item in entered["inductor_q_by_part"]} == {80.0}
    assert lossless["inductor_q"] is None and lossless["inductor_q_mode"] is None
    assert {item["lossless_reason"] for item in lossless["inductor_q_by_part"]} == {
        "no inductor Q was given"
    }
    assert lossless["effective_loss_model"]["is_lossless"]
