"""CLI coverage for bandpass resonator and Q-model controls."""

import json
import math
from unittest.mock import patch

import pytest

from filter_lib import cli


def test_component_q_and_resonator_impedance_reach_result(capsys) -> None:
    argv = [
        "filter-calc",
        "bp",
        "bw",
        "top",
        "-f",
        "14.2MHz",
        "-b",
        "500kHz",
        "--format",
        "json",
        "--inductor-suggestions",
        "none",
        "--ql",
        "180",
        "--qc",
        "500",
        "--resonator-impedance",
        "100ohm",
    ]
    with patch("sys.argv", argv):
        cli.main()
    data = json.loads(capsys.readouterr().out)

    assert data["q_model"]["inductor_ql"] == 180.0
    assert data["q_model"]["capacitor_qc"] == 500.0
    assert data["q_model"]["resonator_qu"] == pytest.approx(1 / (1 / 180 + 1 / 500))
    assert data["internal_synthesis_parameters"]["resonator_impedance_ohms"] == 100.0
    assert data["internal_synthesis_parameters"]["resonator_selection"] == "fixed_impedance"


def test_fixed_resonator_inductance_accepts_units(capsys) -> None:
    argv = [
        "filter-calc",
        "bp",
        "bw",
        "top",
        "-f",
        "14.2MHz",
        "-b",
        "500kHz",
        "--format",
        "json",
        "--inductor-suggestions",
        "none",
        "--resonator-inductance",
        "1.2uH",
    ]
    with patch("sys.argv", argv):
        cli.main()
    data = json.loads(capsys.readouterr().out)

    assert data["components"]["inductors"][0]["value_henries"] == pytest.approx(
        1.2e-6, rel=1e-9, abs=0
    )
    assert data["internal_synthesis_parameters"]["resonator_selection"] == "fixed_inductance"


def test_explicit_edge_metadata_preserves_parsed_requested_values(capsys) -> None:
    argv = [
        "filter-calc",
        "bp",
        "bw",
        "top",
        "--fl",
        "14MHz",
        "--fh",
        "14.35MHz",
        "--format",
        "json",
        "--inductor-suggestions",
        "none",
    ]
    with patch("sys.argv", argv):
        cli.main()
    data = json.loads(capsys.readouterr().out)

    requested = data["requested_parameters"]
    assert requested["frequency_specification"] == "edge_frequencies"
    assert requested["f_low_hz"] == 14_000_000.0
    assert requested["f_high_hz"] == 14_350_000.0
    # The band-pass response is geometrically symmetric, so the design center is the
    # geometric mean of the requested edges and the bandwidth is their difference.
    assert data["center_frequency_hz"] == pytest.approx(math.sqrt(14e6 * 14.35e6), rel=1e-12)
    assert data["bandwidth_hz"] == pytest.approx(350e3, rel=1e-9)


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        (
            ["--qu", "200", "--ql", "180"],
            "Give either Qu or the resonator inductor and capacitor Q, not both",
        ),
        (
            ["--resonator-impedance", "100", "--resonator-inductance", "1uH"],
            "Set either the resonator impedance or the resonator inductance, not both",
        ),
    ],
)
def test_mutually_exclusive_advanced_controls_fail_cleanly(extra, message, capsys) -> None:
    argv = [
        "filter-calc",
        "bp",
        "bw",
        "top",
        "-f",
        "14.2MHz",
        "-b",
        "500kHz",
        "--inductor-suggestions",
        "none",
        *extra,
    ]
    with patch("sys.argv", argv), pytest.raises(SystemExit) as exc_info:
        cli.main()

    assert exc_info.value.code == 1
    assert capsys.readouterr().err == f"Error: {message}\n"


@pytest.mark.parametrize(
    ("q_flags", "expected_lines"),
    [
        (
            ["--ql", "180", "--qc", "500"],
            ["Your Qu: 132.4 (from inductor Q 180 and capacitor Q 500 at f₀)"],
        ),
        (
            ["--ql", "180"],
            ["Your Qu: 180 (from inductor Q 180 at f₀)"],
        ),
        (
            ["--qc", "500"],
            ["Your Qu: 500 (from capacitor Q 500 at f₀)"],
        ),
    ],
)
def test_table_explains_component_q_behind_resonator_q(q_flags, expected_lines, capsys) -> None:
    argv = [
        "filter-calc",
        "bp",
        "bw",
        "top",
        "-f",
        "14.2MHz",
        "-b",
        "500kHz",
        "--inductor-suggestions",
        "none",
        "--no-match",
        *q_flags,
        "--detail",
        "full",
    ]
    with patch("sys.argv", argv):
        cli.main()
    lines = capsys.readouterr().out.splitlines()

    start = lines.index(expected_lines[0])
    assert lines[start : start + len(expected_lines)] == expected_lines


def test_help_describes_q_semantics_and_hides_legacy_q_safety(capsys) -> None:
    with patch("sys.argv", ["filter-calc", "bp", "--help"]), pytest.raises(SystemExit):
        cli.main()

    output = capsys.readouterr().out
    assert "inductor and capacitor losses together" in " ".join(output.split())
    assert "inductor q" in output.lower()
    assert "capacitor q" in output.lower()
    assert "--q-safety" not in output


@pytest.mark.parametrize(
    "extra, expected_err",
    [
        (
            ("-n", "4", "--q-safety", "3", "--format", "json"),
            "Warning: --q-safety is deprecated; it only changes q_min in JSON output\n"
            "Error: Chebyshev needs an odd number of resonators (3, 5, 7, or 9) for equal source and "
            "load impedance\n",
        ),
        (
            ("--q-safety", "3", "--resonator-impedance", "-5", "--format", "json"),
            "Warning: --q-safety is deprecated; it only changes q_min in JSON output\n"
            "Error: Resonator impedance must be positive: -5\n",
        ),
        (
            ("--q-safety", "0", "--resonator-impedance", "-5"),
            "Error: Q safety factor must be positive\n",
        ),
    ],
    ids=["warning-before-design-error", "warning-before-tank-error", "q-safety-checked-first"],
)
def test_legacy_q_safety_is_checked_and_warned_before_other_inputs(
    monkeypatch, capsys, extra, expected_err
):
    monkeypatch.setattr(
        "sys.argv", ["filter-calc", "bp", "ch", "top", "-f", "10MHz", "-b", "500kHz", *extra]
    )
    with pytest.raises(SystemExit) as excinfo:
        cli.main()

    assert excinfo.value.code == 1
    assert capsys.readouterr().err == expected_err
