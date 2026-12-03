"""Small-capacitor rules: fine-step values, the 0.5 pF limit and absolute tolerance floors.

Below 1 pF every series chooses from the sourced fine steps (0.5–0.9 pF); below 0.5 pF no
part is chosen, even with "Allow capacitors below 1 pF". A value without a sourced part (a
part the table does not list, or a calculated value used without a part) varies by the
larger of its grade floor and p% of it, where p is the entered tolerance or 5%; an explicit
0 is the floor alone. Its tolerance is unavailable when the floor is at least the value.

Expected values come from ``tests/capacitor_interval_oracle.py`` and hand calculation,
never from production code.
"""

from __future__ import annotations

import csv
import io
import json
import re
from fractions import Fraction

import pytest

from filter_lib.design import DesignRequest, RenderOptions, design, render_lines
from filter_lib.shared.build_types import BuildConfig
from filter_lib.shared.capacitor_choice import capacitor_tolerance_pf, unsourced_tolerance_pf
from filter_lib.shared.capacitor_grades import (
    BELOW_SMALLEST_SOURCED_REASON,
    FINE_STEP_LABEL,
    FINE_STEP_PARTS_TEXT,
    SMALLEST_SOURCED_PF,
    fine_step_values_pf,
    grade_floor_pf,
)
from filter_lib.shared.eseries import (
    BELOW_SMALLEST_SOURCED_STATUS,
    TOLERANCE_NOT_SOURCED,
    MatchPolicy,
    match_component,
)
from filter_lib.shared.nominal_realization import grouped_part_warnings
from tests.capacitor_interval_oracle import (
    FINE_STEPS,
    best_choice,
    grade_floor,
    unsourced_tolerance,
)
from tests.cli_parity_helpers import cli_full_report, cli_stdout

F = Fraction
PF = 1e-12
GRADES = ("standard", "tight")

# Couplers between resonators stay direct parts here, as phase 2 judged them; capacitor Ts
# are tested in tests/test_coupler_tee.py.
DIRECT = ("--coupler-parts", "direct", "--end-coupling", "series")


def _pf(value_f: float) -> Fraction:
    return F(repr(value_f)) * 10**12


def _match(target_pf: str, series: str = "E24", **policy):
    return match_component(
        float(F(target_pf)) * PF, series, parallel_mode="additive", policy=MatchPolicy(**policy)
    )


# -- The grade floors ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("value", "standard", "tight"),
    [
        ("0.04", "0.1", "0.05"),  # below 0.5 pF: the 0.5–0.9 pF row
        ("0.5", "0.1", "0.05"),
        ("0.9", "0.1", "0.05"),
        ("0.95", "0.25", "0.1"),  # between rows: the looser neighbour
        ("1", "0.25", "0.1"),
        ("5", "0.25", "0.1"),
        ("5.05", "0.5", "0.25"),
        ("5.1", "0.5", "0.25"),
        ("9.9", "0.5", "0.25"),
        ("9.95", "0.5", "0.25"),  # 5% of 9.95 pF is 0.4975 pF, under ±0.5 pF
        ("10", "0.5", "0.2"),
        ("910", "45.5", "18.2"),
        ("950", "47.5", "47.5"),  # tight: 2% or 5%, the looser
        ("1000", "50", "50"),
        ("10000", "500", "500"),
        ("22700", "1135", "1135"),  # above 10 nF: 5%
    ],
)
def test_floors_follow_the_table_for_both_grades(value, standard, tight):
    assert grade_floor_pf(F(value), "standard") == F(standard) == grade_floor(F(value), "standard")
    assert grade_floor_pf(F(value), "tight") == F(tight) == grade_floor(F(value), "tight")


def test_floors_equal_the_independent_statement_over_a_dense_sweep():
    values = [F(hundredths, 100) for hundredths in range(1, 2001)]
    values += [F(value) for value in range(20, 20001, 7)]
    for grade in GRADES:
        for value in values:
            assert grade_floor_pf(value, grade) == grade_floor(value, grade), (grade, value)


# -- Tolerance of a value without a sourced part -------------------------------------------


@pytest.mark.parametrize(
    ("value", "grade", "override", "expected"),
    [
        ("1.02", "standard", None, "0.25"),  # 5% is 0.051 pF, under the floor
        ("1.02", "standard", 0.0, "0.25"),  # explicit 0: the floor alone
        ("1.02", "standard", 3.0, "0.25"),  # smaller than the floor
        ("1.02", "standard", 30.0, "0.306"),  # larger: the percentage
        ("1.02", "tight", None, "0.1"),
        ("31.6", "standard", None, "1.58"),
        ("31.6", "standard", 0.0, "1.58"),  # the floor is 5% here
        ("31.6", "tight", 0.0, "0.632"),  # the tight floor is 2%
        ("31.6", "tight", None, "1.58"),
        ("22700", "standard", None, "1135"),  # above 10 nF
        ("22700", "standard", 8.0, "1816"),
        ("22700", "tight", 0.0, "1135"),
        ("0.40133", "standard", None, "0.1"),
        ("0.04", "standard", None, "0.1"),  # at least the value: unavailable (see below)
    ],
)
def test_unsourced_tolerance_is_the_larger_of_the_floor_and_the_percentage(
    value, grade, override, expected
):
    policy = MatchPolicy(grade=grade, tolerance_override_pct=override)
    pct = None if override is None else F(repr(override))

    got = unsourced_tolerance_pf(F(value), policy)

    assert got == F(expected) == unsourced_tolerance(F(value), grade, pct)
    assert capacitor_tolerance_pf(F(value), policy) == got  # 1.02 pF and the rest are not made


@pytest.mark.parametrize(
    ("value", "override", "expected"),
    [("0.5", None, "0.1"), ("4.3", 10.0, "0.43"), ("100", 3.0, "5"), ("100", 8.0, "8")],
)
def test_a_sourced_part_keeps_the_larger_of_the_override_and_its_sourced_tolerance(
    value, override, expected
):
    assert capacitor_tolerance_pf(F(value), MatchPolicy(tolerance_override_pct=override)) == F(
        expected
    )


# -- Fine-step values below 1 pF ------------------------------------------------------------


def test_the_fine_steps_are_the_sourced_values_below_one_picofarad():
    assert fine_step_values_pf() == FINE_STEPS == tuple(F(n, 10) for n in range(5, 10))
    assert SMALLEST_SOURCED_PF == F(1, 2)
    assert BELOW_SMALLEST_SOURCED_REASON == "below the smallest sourced value (0.5 pF)"


@pytest.mark.parametrize("series", ["E12", "E24", "E96"])
@pytest.mark.parametrize(
    ("target", "parts"),
    [("0.63662", ("0.6",)), ("0.5", ("0.5",)), ("0.86", ("0.9",)), ("0.507097", ("0.5",))],
)
def test_every_series_chooses_the_fine_steps_below_one_picofarad(series, target, parts):
    match = _match(target, series, allow_sub_pf=True)

    assert tuple(_pf(value) for value in match.selected_components) == tuple(F(p) for p in parts)
    assert match.status == "recommended" and match.tolerance_sourced is True
    assert match.part_tolerances_f == pytest.approx((0.1 * PF,) * len(parts), rel=1e-12, abs=0)


@pytest.mark.parametrize("target", ["1.07", "1.37", "1.62", "2.2"])
def test_pairs_with_a_fine_step_member_equal_the_brute_force(target):
    expected, score = best_choice(F(target), allow_sub_pf=True)

    match = _match(target, allow_sub_pf=True)

    assert tuple(_pf(value) for value in match.selected_components) == expected
    assert _pf(match.worst_case_error_f) == pytest.approx(score, rel=1e-12)


def test_an_e96_pair_with_an_unmade_member_keeps_the_not_sourced_handling():
    """1.52 pF: the nominal rule's 0.50 + 1.02 pF; 1.02 pF is not in the sourced table."""
    match = _match("1.52", "E96", allow_sub_pf=True)

    assert match.status == TOLERANCE_NOT_SOURCED and match.tolerance_sourced is False
    assert tuple(_pf(value) for value in match.selected_components) == (F("0.5"), F("1.02"))
    # 0.50 pF keeps its sourced ±0.1 pF; 1.02 pF gets the 1–5 pF floor, ±0.25 pF.
    assert match.part_tolerances_f == pytest.approx((0.1 * PF, 0.25 * PF), rel=1e-12, abs=0)


def test_without_the_switch_no_fine_step_is_chosen():
    match = _match("0.63662")

    assert (match.status, match.selected_components) == ("expert_override_required", None)


# -- Below 0.5 pF --------------------------------------------------------------------------


@pytest.mark.parametrize("allow_sub_pf", [False, True])
@pytest.mark.parametrize("target", ["0.49", "0.0899", "0.00134338"])
def test_no_part_below_the_smallest_sourced_value(target, allow_sub_pf):
    match = _match(target, allow_sub_pf=allow_sub_pf)

    assert match.selected_components is None
    assert match.status == BELOW_SMALLEST_SOURCED_STATUS
    assert any(BELOW_SMALLEST_SOURCED_REASON in warning for warning in match.warnings)
    assert not any("--allow-sub-pf" in warning for warning in match.warnings)


def test_a_band_pass_coupler_below_half_a_picofarad_names_the_reason_in_every_output(
    monkeypatch, capsys
):
    argv = ("bp", "bw", "top", "-f", "500MHz", "-b", "10MHz", "--allow-sub-pf", *DIRECT)
    table = cli_full_report(monkeypatch, capsys, *argv, "--inductor-suggestions", "none")
    document = json.loads(cli_stdout(monkeypatch, capsys, *argv, "--format", "json"))
    rows = list(
        csv.DictReader(io.StringIO(cli_stdout(monkeypatch, capsys, *argv, "--format", "csv")))
    )

    assert re.search(
        r"Cs12 calculated 89\.95 fF\n  Use: +none \(below 0\.5 pF; see warning\)", table
    )
    [coupler] = document["components"]["coupling_capacitors"][:1]
    assert coupler["standard_match"]["selected"] is None
    assert BELOW_SMALLEST_SOURCED_REASON in " ".join(coupler["standard_match"]["warnings"])
    row = next(row for row in rows if row["Component"] == "Cs12")
    assert BELOW_SMALLEST_SOURCED_REASON in row["RecommendationWarnings"]


# -- Tolerance unavailable ------------------------------------------------------------------


def _hf_stress(**overrides) -> DesignRequest:
    """The 28 MHz, 500 Hz band-pass: 0.00134 pF couplers and 0.401 pF end capacitors."""
    fields = {
        "category": "bandpass",
        # The direct parts and series ends these tests judge (a capacitor T and a tapped end
        # would replace them).
        "coupler_parts": "direct",
        "end_coupling": "series",
        "filter_type": "chebyshev",
        "topology": "top",
        "frequency_hz": 28e6,
        "bandwidth_hz": 500.0,
        "impedance": 50.0,
        "order": 3,
        "ripple_db": 0.1,
        "eseries": "E24",
        "inductor_suggestions": "none",
    }
    return DesignRequest(**{**fields, **overrides})


def test_a_part_level_run_reports_an_unavailable_tolerance():
    """A calculated 0.0013 pF coupler against the 0.1 pF floor; the 0.401 pF end has one."""
    outcome = design(_hf_stress())
    coupler, end = outcome.parts.capacitor("CK1"), outcome.parts.capacitor("CIN")

    assert coupler.tolerance_unavailable is True and coupler.fallback_tolerance_f is None
    assert any("Tolerance unavailable" in warning for warning in coupler.warnings)
    assert end.tolerance_unavailable is False
    assert end.fallback_tolerance_f == pytest.approx(0.1 * PF, rel=1e-12, abs=0)
    table = "\n".join(render_lines(outcome, RenderOptions(detail="full")))
    assert "Tolerance unavailable" in table


@pytest.mark.parametrize(
    ("target", "grade", "unavailable"),
    [
        ("0.1", "standard", True),  # equal to its ±0.1 pF floor: held fixed
        ("0.1000001", "standard", False),
        ("0.05", "tight", True),
        ("0.0500001", "tight", False),
    ],
)
def test_a_value_equal_to_its_floor_has_no_tolerance(target, grade, unavailable):
    match = _match(target, grade=grade)

    assert match.tolerance_unavailable is unavailable
    assert (match.fallback_tolerance_f is None) is unavailable
    if unavailable:
        assert match.tolerance_unavailable_reason.startswith("tolerance unavailable")
        assert match.fallback_tolerance_fraction is None


def test_a_tolerance_just_below_100_percent_keeps_every_end_positive():
    """R1 with 0.5 pF couplers at 99.99999999999999%: no end of any interval reaches zero."""
    outcome = design(
        _hf_stress(
            frequency_hz=144e6,
            bandwidth_hz=5e6,
            allow_sub_pf=True,
            capacitor_tolerance_pct=99.99999999999999,
            run_build_analysis=True,
            realization=BuildConfig(grid_points=51),
        )
    )

    for element in outcome.build_analysis.nominal_realization.circuit.elements:
        assert element.tolerance is None or element.tolerance < 1, element.name
    assert all(tank.split is not None for tank in outcome.parts.tanks.values())


def test_a_tank_below_half_a_picofarad_gets_no_trimmer_either():
    """Tanks of 0.468-0.482 pF (6600 ohm tanks, 50 MHz, 500 Hz) get no part, a trimmer included."""
    for allow_sub_pf in (False, True):
        outcome = design(
            _hf_stress(
                frequency_hz=50e6,
                resonator_impedance=6600.0,
                allow_sub_pf=allow_sub_pf,
                run_build_analysis=True,
                realization=BuildConfig(grid_points=51),
            )
        )
        for tank in outcome.parts.tanks.values():
            assert tank.splits == () and tank.reason_none == BELOW_SMALLEST_SOURCED_REASON
        substitutions = outcome.build_analysis.nominal_realization.substitutions
        tanks = [item for item in substitutions if item.logical_name.startswith("CT")]
        assert {item.method for item in tanks} == {"exact_fallback"}
        table = "\n".join(render_lines(outcome, RenderOptions(detail="full")))
        assert "Cp1: no part is chosen: the tank is below the smallest sourced value" in table
        assert "trimmer KP" not in table


def test_every_output_labels_a_fine_step_fixed_part_beside_a_trimmer(monkeypatch, capsys):
    """300 MHz, 10%: Cp1 is 0.7 pF || 4.3 pF plus a trimmer with sub-pF parts allowed."""
    argv = ("bp", "ch", "top", "-f", "300MHz", "-b", "30MHz", "-n", "3", "-r", "0.5", *DIRECT)
    argv += ("--allow-sub-pf",)
    table = cli_full_report(monkeypatch, capsys, *argv, "--sim-build", "--analysis-points", "51")
    deck = cli_stdout(monkeypatch, capsys, *argv, "--format", "spice")

    assert re.search(r"Use: +700\.00 fF \|\| 4\.30 pF \+ trimmer KP4HV", table)
    assert f"700.00 fF is a {FINE_STEP_LABEL}" in table
    assert f"700.00 fF || 4.30 pF ({FINE_STEP_PARTS_TEXT}) + trimmer KP4HV" in table
    assert f"CT1 E24 fixed part {FINE_STEP_PARTS_TEXT} plus trimmer" in deck


def test_a_tank_need_that_holds_a_part_fixed_is_not_a_demonstrated_fit():
    tanks = design(_hf_stress()).parts.tanks

    assert [part for part, _reason in tanks["CT1"].need.held_fixed] == ["Cs12"]
    assert [part for part, _reason in tanks["CT2"].need.held_fixed] == ["Cs12", "Cs23"]
    assert tanks["CT2"].need.demonstrated is False


def test_table_json_and_csv_agree_that_such_a_fit_is_not_demonstrated(monkeypatch, capsys):
    argv = ("bp", "ch", "top", "-f", "28MHz", "-b", "500Hz", "-n", "3", "-r", "0.1", *DIRECT)
    argv += ("--inductor-suggestions", "none")
    table = " ".join(cli_full_report(monkeypatch, capsys, *argv).split())
    data = json.loads(cli_stdout(monkeypatch, capsys, *argv, "--format", "json"))
    rows = {
        row["Component"]: row
        for row in csv.DictReader(
            io.StringIO(cli_stdout(monkeypatch, capsys, *argv, "--format", "csv"))
        )
    }

    cp2 = next(tank for tank in data["tank_trimmers"]["tanks"] if tank["name"] == "Cp2")
    assert cp2["need_basis"] == "not_demonstrated" and cp2["fits"] is False
    assert cp2["splits"] and {split["fit"] for split in cp2["splits"]} == {"not_demonstrated"}
    assert [item["part"] for item in cp2["held_fixed"]] == ["Cs12", "Cs23"]
    assert rows["Cp2"]["TrimmerFit"] == "not_demonstrated"
    assert rows["Cp2"]["TankNeedBasis"] == "not_demonstrated"
    assert "Not a demonstrated fit: the need holds at its calculated value Cs12, Cs23" in table


def test_a_need_with_no_split_that_holds_a_part_fixed_is_still_not_demonstrated(
    monkeypatch, capsys
):
    """3.6 MHz, 100 Hz: Cp2 has no split; its CSV fit is not_demonstrated, not no_fit."""
    argv = ("bp", "ch", "top", "-f", "3.6MHz", "-b", "100Hz", "-n", "3", "-r", "0.1", *DIRECT)
    text = cli_stdout(
        monkeypatch, capsys, *argv, "--inductor-suggestions", "none", "--format", "csv"
    )
    cp2 = next(row for row in csv.DictReader(io.StringIO(text)) if row["Component"] == "Cp2")

    assert cp2["TrimmerPart"] == "" and cp2["TrimmerFit"] == "not_demonstrated"


def test_the_build_holds_an_unavailable_tolerance_at_its_value_and_names_it():
    outcome = design(_hf_stress(run_build_analysis=True))
    realization = outcome.build_analysis.nominal_realization
    elements = {element.name: element for element in realization.circuit.elements}

    assert elements["CK1"].fixed is True and "tolerance unavailable" in elements["CK1"].fixed_reason
    assert elements["CK1"].tolerance is None
    # The 0.401 pF end has no part but a tolerance: the ±0.1 pF floor of its value.
    assert elements["CIN"].tolerance == pytest.approx(0.1 * PF / elements["CIN"].value, rel=1e-12)
    assert any(
        warning.startswith("Cs12, Cs23: Tolerance unavailable")
        for warning in grouped_part_warnings(realization.substitutions)
    )
    # No simulated element has a tolerance fraction of 1 or more.
    for element in realization.circuit.elements:
        assert element.tolerance is None or 0 <= element.tolerance < 1


def test_the_build_json_names_why_an_element_is_held(monkeypatch, capsys):
    argv = ("bp", "ch", "top", "-f", "28MHz", "-b", "500Hz", "-n", "3", "-r", "0.1", *DIRECT)
    data = json.loads(
        cli_stdout(
            monkeypatch, capsys, *argv, "--sim-build", "--analysis-points", "51", "--format", "json"
        )
    )
    elements = {item["name"]: item for item in data["nominal_build"]["circuit_elements"]}

    assert elements["CK1"]["fixed"] is True and elements["CK1"]["tolerance_fraction"] is None
    assert elements["CK1"]["fixed_reason"].startswith("tolerance unavailable")
    assert elements["CIN"]["fixed_reason"] is None
    case_parts = {
        factor["physical_element_name"]
        for case in data["tolerance_analysis"]["cases"]
        for factor in case["component_factors"]
    }
    assert "CK1" not in case_parts and "CIN" in case_parts


def test_no_simulated_element_ever_has_a_tolerance_of_one_or_more():
    for overrides in ({}, {"capacitor_grade": "tight"}, {"capacitor_tolerance_pct": 99.0}):
        outcome = design(_hf_stress(run_build_analysis=True, **overrides))
        for element in outcome.build_analysis.nominal_realization.circuit.elements:
            assert element.tolerance is None or element.tolerance < 1, element.name


# -- Acceptance criterion 3 (R1) ------------------------------------------------------------


def test_r1_with_sub_pf_parts_gets_half_picofarad_couplers_at_a_sourced_tenth():
    """``bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1 --allow-sub-pf``, standard grade."""
    outcome = design(_hf_stress(frequency_hz=144e6, bandwidth_hz=5e6, allow_sub_pf=True))
    for name in ("CK1", "CK2"):
        match = outcome.parts.capacitor(name)
        assert match.selected_components == (0.5 * PF,)
        assert match.part_tolerances_f == pytest.approx((0.1 * PF,), rel=1e-12, abs=0)
        assert match.tolerance_sourced is True and match.status == "recommended"
    for name in ("CIN", "COUT"):
        assert outcome.parts.capacitor(name).selected_components == (3.6 * PF,)


def test_the_table_labels_a_fine_step_part(monkeypatch, capsys):
    table = cli_full_report(
        monkeypatch,
        capsys,
        "lp",
        "bw",
        "pi",
        "5GHz",
        "-n",
        "3",
        "--allow-sub-pf",
        "--inductor-suggestions",
        "none",
    )

    assert "  Use:            600.00 fF (-5.8%)" in table
    assert f"600.00 fF is a {FINE_STEP_LABEL}" in table


# -- Policy fields and texts state the floor ------------------------------------------------


def test_policy_fields_keep_the_percentage_and_add_the_floors(monkeypatch, capsys):
    argv = ("lp", "bw", "pi", "146MHz", "-n", "5", "-e", "E96")
    document = json.loads(cli_stdout(monkeypatch, capsys, *argv, "--format", "json"))
    row = cli_stdout(monkeypatch, capsys, *argv, "--format", "csv").splitlines()[1]
    table = cli_full_report(monkeypatch, capsys, *argv)

    policy = document["components"]["capacitors"][0]["standard_match"]["policy"]
    assert policy["assumed_tolerance_pct_when_not_sourced"] == 5.0
    assert policy["grade_floors"].startswith("±0.1 pF (up to 0.9 pF), ±0.25 pF (1–5 pF)")
    assert "not-sourced-tolerance=5%(assumed)" in row
    assert "not-sourced-floor=" in row
    assert "the larger of its grade floor and 5%" in " ".join(table.split())


def test_no_part_either_rule_can_choose_has_an_unavailable_tolerance():
    """Every candidate of every series, sourced or not, has a tolerance below its value."""
    from filter_lib.shared.eseries import capacitor_candidates

    for series in ("E12", "E24", "E96"):
        values = [
            F(count, 100) * F(10) ** (decade + 12)
            for _value, (count, decade) in capacitor_candidates(series, range(-13, -6))
        ]
        for grade in GRADES:
            for override in (None, 0.0, 50.0, 99.99):
                policy = MatchPolicy(grade=grade, tolerance_override_pct=override)
                for value in values:
                    assert capacitor_tolerance_pf(value, policy) < value, (series, value)
