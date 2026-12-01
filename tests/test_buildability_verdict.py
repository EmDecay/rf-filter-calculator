"""The buildability verdict's truth table (spec section 13): headlines, lines and precedence.

Designs come from ``design()`` wherever a real one shows the state; a state no maintained
design reaches (an unknown status, a build case the build cannot be made to give) is built by
replacing one record of a real result.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import replace

import pytest

from filter_lib.design import DesignRequest, RenderOptions, design, render_lines
from filter_lib.design import buildability_text as text
from filter_lib.design.buildability import (
    BUILD_NOT_RUN,
    CSV_NO_BUILD,
    RAW_UNITS,
    SELECTION_OFF_CODES,
    Finding,
    buildability_verdict,
    collect_findings,
    headline,
)
from filter_lib.shared.build_types import (
    BuildConfig,
    CaseTuning,
    CircuitMeasurement,
    ScreeningCase,
    TrimmerSetting,
)
from filter_lib.shared.buildability_display import VERDICT_CSV_HEADER, verdict_table_lines
from filter_lib.shared.eseries import MatchPolicy, match_component

TABLE = RenderOptions()
RAW = RenderOptions(raw=True)
JSON = RenderOptions(output_format="json")
CSV = RenderOptions(output_format="csv")
FAST_BUILD = BuildConfig(grid_points=201)


def _lp(**kwargs) -> DesignRequest:
    return DesignRequest("lowpass", "chebyshev", "pi", 30e6, 50.0, 5, 0.1, **kwargs)


def _verdict(outcome, options=TABLE):
    return buildability_verdict(outcome, options)


def _codes(verdict) -> list[tuple[str, str, tuple[str, ...]]]:
    return [(line.kind, line.code, line.parts) for line in verdict.lines]


def _headline(outcome, options=TABLE) -> str:
    return _verdict(outcome, options).headline


# The HF stress design: every coupler and end below 0.5 pF, two of them without a tolerance;
# its couplers stay direct parts and its ends series (a capacitor T and a tapped end would
# replace them).
@pytest.fixture(scope="module")
def stress():
    return design(
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            28e6,
            50.0,
            3,
            0.1,
            bandwidth_hz=500,
            coupler_parts="direct",
            end_coupling="series",
        )
    )


@pytest.fixture(scope="module")
def ladder():
    """An HF ladder whose every part is catalogued (toroid windings)."""
    return design(_lp())


def test_headline_1_names_every_part_without_a_catalogued_choice(stress):
    verdict = _verdict(stress)

    assert verdict.headline == text.CANNOT_BE_BUILT
    because = {code: parts for kind, code, parts in _codes(verdict) if kind == text.BECAUSE}
    assert because == {
        "fit_not_demonstrated": ("Cp1", "Cp2", "Cp3"),
        "below_smallest_sourced": ("Ce_in", "Cs12", "Cs23", "Ce_out"),
        "tolerance_unavailable": ("Cs12", "Cs23"),
    }
    # The build that did not run is still listed after the causes.
    assert BUILD_NOT_RUN in [line.code for line in verdict.lines]


def test_a_missing_coil_and_an_omitted_build_are_both_listed():
    """Mixed outcomes: a missing coil (headline 1) next to a check that did not run."""
    outcome = design(DesignRequest("highpass", "bessel", "pi", None, 50.0, 5, band="2m"))
    verdict = _verdict(outcome)

    assert verdict.headline == text.CANNOT_BE_BUILT
    assert _codes(verdict) == [
        (text.BECAUSE, "no_inductor", ("L1",)),
        (text.NOT_CHECKED, BUILD_NOT_RUN, ()),
    ]
    lines = verdict_table_lines(verdict)
    assert lines[1] == f"Verdict: {text.HEADLINES[text.CANNOT_BE_BUILT]}"
    assert lines[2].startswith("  Because: no catalogued inductor for L1")


def test_headline_1_comes_before_a_missed_limit():
    """Precedence: an unfitted tank and failed response checks give headline 1, both listed."""
    outcome = design(DesignRequest("bandpass", "chebyshev", "top", None, 50.0, 3, 0.1, band="80m"))
    verdict = _verdict(outcome)

    assert verdict.headline == text.CANNOT_BE_BUILT
    assert [code for kind, code, _ in _codes(verdict) if kind != text.ASSUMES] == [
        "no_trimmer_fit",
        "passband_shape",
        "ripple",
        # Its toroid's maker states no Q, so its loss is not checked.
        "loss_not_stated",
        BUILD_NOT_RUN,
    ]


def test_headline_2_names_what_turned_selection_off():
    outcome = design(_lp(eseries=None))
    verdict = _verdict(outcome)

    assert verdict.headline == text.SELECTION_OFF
    assert verdict.lines[0].text == text.NO_STANDARD_VALUES_LINE
    assert "(--no-match)" in verdict.lines[0].text
    # The build needs standard values, and its line says so.
    [build] = [line for line in verdict.lines if line.code == BUILD_NOT_RUN]
    assert build.text == text.build_not_run_line("lowpass", standard_values=False)
    assert "needs standard capacitor values" in build.text
    # CSV still gives its own hint.
    csv_codes = [line.code for line in _verdict(outcome, CSV).lines]
    assert CSV_NO_BUILD in csv_codes and BUILD_NOT_RUN not in csv_codes


def test_no_inductor_suggestions_turn_selection_off():
    outcome = design(_lp(inductor_suggestions="none"))
    verdict = _verdict(outcome)

    assert verdict.headline == text.SELECTION_OFF
    assert [line.code for line in verdict.lines] == ["no_inductor_suggestions", BUILD_NOT_RUN]


def test_calculated_inductors_in_the_build_turn_selection_off():
    request = _lp(build_inductors="calculated", run_build_analysis=True, realization=FAST_BUILD)
    verdict = _verdict(design(request))

    assert verdict.headline == text.SELECTION_OFF
    assert verdict.lines[0].text == text.CALCULATED_INDUCTORS_LINE


def test_a_forced_kind_without_a_part_falls_back_and_cannot_be_built():
    request = DesignRequest(
        "lowpass",
        "chebyshev",
        "pi",
        None,
        50.0,
        5,
        0.1,
        band="2m",
        build_inductors="toroid",
        run_build_analysis=True,
        realization=FAST_BUILD,
    )
    verdict = _verdict(design(request))

    assert verdict.headline == text.CANNOT_BE_BUILT
    [line] = [line for line in verdict.lines if line.kind == text.BECAUSE]
    assert (line.code, line.parts) == ("forced_kind_fallback", ("L1", "L2"))
    assert '"Inductors in the build" (--build-inductors toroid) is Toroid windings' in line.text
    assert "Choose Auto (--build-inductors auto)" in line.text


def test_a_forced_kind_says_when_no_other_kind_qualifies_either():
    request = DesignRequest(
        "highpass",
        "bessel",
        "pi",
        None,
        50.0,
        5,
        band="2m",
        build_inductors="toroid",
        run_build_analysis=True,
        realization=FAST_BUILD,
    )
    lines = [line for line in _verdict(design(request)).lines if line.kind == text.BECAUSE]

    by_parts = {line.parts: line.text for line in lines}
    assert by_parts[("L1",)].endswith("No other kind qualifies either.")
    assert "Choose Auto (--build-inductors auto)" in by_parts[("L2", "L3")]


def test_both_inductor_switches_are_named_when_both_are_off():
    request = _lp(
        inductor_suggestions="none",
        build_inductors="calculated",
        run_build_analysis=True,
        realization=FAST_BUILD,
    )
    codes = [line.code for line in _verdict(design(request)).lines]

    assert codes[:2] == ["no_inductor_suggestions", "calculated_inductors"]


def test_an_unmade_pair_member_is_not_catalogued(ladder):
    """E96 1.52 pF is chosen as 0.50 + 1.02 pF; 1.02 pF is not in the sourced data."""
    policy = MatchPolicy(allow_sub_pf=True)
    unmade = match_component(1.52e-12, "E96", parallel_mode="additive", policy=policy)
    assert unmade.selected_components == (5e-13, 1.02e-12)
    parts = replace(ladder.parts, capacitors={**ladder.parts.capacitors, "C2": unmade})

    findings = collect_findings(ladder.request, ladder.result, parts, None)

    [line] = [line for line in findings if line.kind == text.BECAUSE]
    assert (line.code, line.parts) == ("part_not_catalogued", ("C2",))
    assert "500.00 fF || 1.02 pF" in line.text


def test_a_trimmer_alone_is_a_fit_not_a_failure():
    """Every tank fits with its trimmer alone (no fixed part): no tank is named as a cause."""
    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        300e6,
        50.0,
        3,
        0.1,
        bandwidth_hz=30e6,
        resonator_impedance=200.0,
    )
    outcome = design(request)
    tanks = outcome.parts.tanks.values()
    assert all(not tank.split.fixed_parts_f and tank.need.demonstrated for tank in tanks)

    verdict = _verdict(outcome)

    tanks_named = [
        part
        for line in verdict.lines
        if line.kind == text.BECAUSE
        for part in line.parts
        if part.startswith("Cp")
    ]
    assert tanks_named == []
    assumes = [line for line in verdict.lines if line.code == "trimmer_series_inductance"]
    assert [line.parts for line in assumes] == [("Cp1", "Cp2", "Cp3")]


def test_headline_3_reports_a_failed_response_check_once_per_check():
    outcome = design(DesignRequest("bandpass", "chebyshev", "top", None, 50.0, 3, 0.5, band="6m"))
    verdict = _verdict(outcome)

    assert verdict.headline == text.MISSES_A_LIMIT
    missed = [line for line in verdict.lines if line.kind == text.MISSED_LIMIT]
    # The ripple once, then the loss with its coil at its stated minimum Q (1.94 dB).
    assert [line.code for line in missed] == ["ripple", "loss_limit"]
    assert missed[0].text.startswith("Missed limit: passband ripple not confirmed: ripple ")
    assert "(limit 0.70 dB" in missed[0].text


def test_headline_4_without_a_build(ladder):
    verdict = _verdict(ladder)

    assert verdict.headline == text.SOME_CHECKS_NOT_RUN
    assert [(line.kind, line.code) for line in verdict.lines] == [
        (text.NOT_CHECKED, BUILD_NOT_RUN),
        (text.ASSUMES, "toroid_winding"),
    ]
    assert verdict.lines[0].text == text.build_not_run_line("lowpass")


def test_headline_5_needs_every_check_to_run_and_pass():
    """Assumptions never block it; a built ladder whose every case meets Z reaches it."""
    assumption = Finding(text.ASSUMES, "toroid_winding", "Assumes: L1.", ("L1",))
    assert headline((assumption,)) == text.EVERY_CHECK_PASSED
    assert headline(()) == text.EVERY_CHECK_PASSED
    built = design(_lp(eseries="E24", run_build_analysis=True, realization=FAST_BUILD))
    assert _headline(built) == text.EVERY_CHECK_PASSED
    skipped = Finding(text.NOT_CHECKED, BUILD_NOT_RUN, "Not checked: x. Y.")
    assert headline((assumption, skipped)) == text.SOME_CHECKS_NOT_RUN


def test_precedence_runs_from_headline_1_to_5():
    because = Finding(text.BECAUSE, "no_inductor", "Because: L1.", ("L1",))
    off = Finding(text.NOT_CHECKED, "no_standard_values", "Not checked: x. Y.")
    missed = Finding(text.MISSED_LIMIT, "ripple", "Missed limit: 1.")
    skipped = Finding(text.NOT_CHECKED, BUILD_NOT_RUN, "Not checked: x. Y.")

    assert headline((skipped, missed, off, because)) == text.CANNOT_BE_BUILT
    assert headline((skipped, missed, off)) == text.SELECTION_OFF
    assert headline((skipped, missed)) == text.MISSES_A_LIMIT
    assert headline((skipped,)) == text.SOME_CHECKS_NOT_RUN
    assert {"no_standard_values", RAW_UNITS} <= SELECTION_OFF_CODES


def test_one_stored_result_gives_each_document_its_own_verdict(ladder):
    """Table, raw table and CSV from one result without a build (PD14)."""
    assert _headline(ladder, TABLE) == text.SOME_CHECKS_NOT_RUN
    assert _headline(ladder, RAW) == text.SELECTION_OFF
    assert [line.code for line in _verdict(ladder, RAW).lines] == [RAW_UNITS, "toroid_winding"]
    csv_verdict = _verdict(ladder, CSV)
    assert csv_verdict.headline == text.SOME_CHECKS_NOT_RUN
    assert CSV_NO_BUILD in [line.code for line in csv_verdict.lines]
    assert BUILD_NOT_RUN not in [line.code for line in csv_verdict.lines]
    assert _verdict(ladder, RenderOptions(output_format="quiet")) is None


def test_a_raw_table_leaves_out_the_capacitor_findings_it_does_not_show(stress):
    verdict = _verdict(stress, RAW)

    assert verdict.headline == text.SELECTION_OFF
    assert not any(line.kind == text.BECAUSE for line in verdict.lines)
    assert "trimmer_series_inductance" not in [line.code for line in verdict.lines]
    assert "toroid_winding" in [line.code for line in verdict.lines]


def test_a_raw_table_is_the_same_with_or_without_standard_values(ladder):
    """The CLI keeps its E-series with --raw, the wizard and web drop it: one verdict."""
    without = design(_lp(eseries=None))

    assert _verdict(without, RAW) == _verdict(ladder, RAW)


def test_a_raw_table_names_every_step_that_restores_the_parts():
    """Turning raw off is not enough with --no-match, so the line names both."""
    line = next(line for line in _verdict(design(_lp(eseries=None)), RAW).lines)

    assert line.code == RAW_UNITS
    assert '"Standard capacitor values" (not --no-match)' in line.text


def test_an_unfitted_tank_also_judges_the_part_the_build_uses():
    """No trimmer fits, so the build uses the plain choice, which is judged too."""
    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        1e6,
        50.0,
        3,
        0.1,
        bandwidth_hz=10e3,
        resonator_impedance=10.0,
    )
    verdict = _verdict(design(request))

    because = {line.code: line.parts for line in verdict.lines if line.kind == text.BECAUSE}
    assert because["no_trimmer_fit"] == ("Cp1", "Cp2", "Cp3")
    assert because["part_not_catalogued"] == ("Cp1", "Cp3")


def test_a_tank_with_no_part_is_judged_from_its_own_choice():
    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        3e9,
        50.0,
        3,
        0.1,
        bandwidth_hz=3e6,
        resonator_impedance=600.0,
    )
    because = {line.code: line.parts for line in _verdict(design(request)).lines}

    assert {"Cp1", "Cp2", "Cp3"} <= set(because["below_smallest_sourced"])
    assert {"Cp1", "Cp2", "Cp3"} <= set(because["tolerance_unavailable"])
    assert "no_trimmer_fit" not in because


def test_tank_fits_that_rest_on_assumed_tolerances_name_them(stress):
    [line] = [line for line in _verdict(stress).lines if line.code == "trimmer_assumed_tolerances"]

    assert line.kind == text.ASSUMES and line.parts == ("Cp1", "Cp2", "Cp3")
    assert "L1–L3 (toroid winding; ±10% assumed)" in line.text
    assert "Ce_in, Ce_out (no standard part chosen" in line.text


def test_each_tank_is_named_with_its_own_assumed_inputs():
    """Cp1 rests on Cs12 alone and Cp3 on Cs23 alone, as the tank sizing records them."""
    outcome = design(
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            146e6,
            50.0,
            3,
            0.5,
            bandwidth_hz=4e6,
            coupler_parts="direct",
        )
    )
    [line] = [line for line in _verdict(outcome).lines if line.code == "trimmer_assumed_tolerances"]
    for name, tank in outcome.parts.tanks.items():
        own = ", ".join(part for part, _ in tank.need.assumptions)
        assert f"{name.replace('CT', 'Cp')}: {own}" in line.text
    assert "(Cp1: Cs12; Cp2: Cs12, Cs23; Cp3: Cs23)" in line.text


def test_a_mask_check_that_did_not_finish_gives_its_own_reason():
    from filter_lib.bandpass.bandpass_design import calculate_bandpass_preset
    from filter_lib.design.buildability import _design_findings
    from filter_lib.shared.calibration_budget import CalibrationBudget

    result = calculate_bandpass_preset(
        band="2m",
        z0=50.0,
        n_resonators=3,
        filter_type="chebyshev",
        coupling="top",
        ripple_db=0.1,
        budget=CalibrationBudget(3),
    )
    reason = result["band_preset"]["containment"]["reason"]
    assert "3 calibrations" in reason

    _missed, not_checked = _design_findings(result)

    [line] = not_checked
    assert line.code == "mask_not_checked"
    assert line.text == text.mask_not_checked_line(reason)
    assert "(3 calibrations per design)" in line.text


@pytest.mark.parametrize(
    ("status", "failed"),
    [
        ("new", []),
        ("validated", ["ripple"]),
        ("not_confirmed", []),
        # Above the tested range only the circuit checks are judged.
        ("outside_tested_range", ["passband_shape"]),
    ],
)
def test_an_unknown_response_check_fails_loudly(status, failed):
    from filter_lib.design.buildability import _design_findings

    result = {
        "response_validation_status": status,
        "synthesis_validation": {"failed_checks": failed},
    }
    with pytest.raises(ValueError, match="unclassified response check"):
        _design_findings(result)


def test_an_unknown_mask_check_fails_loudly(ladder):
    from filter_lib.design.buildability import _design_findings

    result = {"band_preset": {"containment": {"status": "new"}, "passband_limit_db": 0.1}}
    with pytest.raises(ValueError, match="unclassified mask check"):
        _design_findings(result)


def test_a_raw_table_keeps_the_inductor_causes():
    outcome = design(DesignRequest("highpass", "bessel", "pi", None, 50.0, 5, band="2m"))
    assert _headline(outcome, RAW) == text.CANNOT_BE_BUILT


def test_a_result_with_a_build_keeps_its_verdict_as_a_raw_table():
    outcome = design(_lp(run_build_analysis=True, realization=FAST_BUILD))
    table = _verdict(outcome, TABLE)

    # Every case meets Z, so the build adds no line: headline 5 as a table and as a raw table.
    assert table.headline == text.EVERY_CHECK_PASSED
    assert _verdict(outcome, RAW) == table
    assert [line.code for line in table.lines] == ["toroid_winding"]


def _measurement(
    regions: int, converged: bool = True, spans=None, peak_hz: float = 5e4, held: bool = False
) -> CircuitMeasurement:
    if spans is None:
        spans = tuple((1e6 * index, 1e6 * index + 1e5) for index in range(regions))
    return CircuitMeasurement(
        f_low=1e6,
        f_high=2e6,
        worst_passband_db=-0.1,
        at_grid_edge=False,
        threshold_regions=tuple(spans),
        measurement_converged=converged,
        reference_peak_frequency_hz=peak_hz,
        split_held=held,
    )


def _tuning(
    regions: int, in_range: bool = True, converged: bool = True, held: bool = False
) -> CaseTuning:
    setting = TrimmerSetting("CT1", 1e-12, 1e-12, 1e-12, in_range)
    return CaseTuning((setting,), _measurement(regions, converged, held=held))


def _with_cases(outcome, cases):
    analysis = replace(outcome.build_analysis, cases=tuple(cases))
    return collect_findings(outcome.request, outcome.result, outcome.parts, analysis)


def test_build_cases_are_judged_after_retuning_and_unresolved_ones_are_not_checked():
    outcome = design(_lp(run_build_analysis=True, realization=FAST_BUILD))
    cases = [
        # The nominal case and one case split only before retuning: neither counts.
        ScreeningCase("nominal", (), _measurement(1), _tuning(1)),
        ScreeningCase("a", (), _measurement(2), _tuning(1)),
        # Split after retuning: counted.
        ScreeningCase("b", (), _measurement(1), _tuning(2)),
        # Did not converge, one range: not checked, never counted as passing.
        ScreeningCase("c", (), _measurement(2), _tuning(1, converged=False)),
        # A trimmer that cannot reach its setting.
        ScreeningCase("d", (), _measurement(1), _tuning(1, in_range=False)),
        # Did not converge, but its last two passes both found the split: counted.
        ScreeningCase("e", (), _measurement(1), _tuning(2, converged=False, held=True)),
        # Did not converge, and the split did not hold across passes: not checked.
        ScreeningCase("f", (), _measurement(1), _tuning(2, converged=False)),
    ]
    findings = _with_cases(outcome, cases)

    by_code = {line.code: line for line in findings}
    assert by_code["split_passband"].text == text.split_passband_line(2, 7, False)
    assert by_code["trimmer_out_of_range"].text == text.trimmer_out_of_range_line(1, 7)
    assert by_code["unresolved_cases"].text == text.unresolved_cases_line(2, 7)
    assert headline(findings) == text.MISSES_A_LIMIT


def _split_codes(measurement: CircuitMeasurement, qualified) -> list[str]:
    outcome = design(_lp(run_build_analysis=True, realization=FAST_BUILD))
    analysis = replace(
        outcome.build_analysis,
        cases=(ScreeningCase("nominal", (), measurement),),
        qualified_range_hz=qualified,
    )
    findings = collect_findings(outcome.request, outcome.result, outcome.parts, analysis)
    return [line.code for line in findings if "split" in line.code]


def test_a_split_shown_only_beyond_the_qualified_frequencies_is_not_checked():
    """Only one range reaches the qualified 0.5 MHz; the second (1 to 1.1 MHz) lies beyond."""
    assert _split_codes(_measurement(2), (0.0, 0.5e6)) == ["split_outside_qualified_range"]
    assert text.split_outside_range_line(1, 1).startswith("Not checked: a single passband")


def test_a_split_shown_inside_stays_a_miss_whatever_lies_beyond():
    """Two ranges inside the qualified 110 MHz show the split; a third beyond changes nothing,
    and a range open at the sweep's end still reaches into the range."""
    spans = ((80e6, 85e6), (90e6, 95e6), (115e6, 120e6))
    assert _split_codes(_measurement(3, spans=spans, peak_hz=82e6), (0.0, 110e6)) == [
        "split_passband"
    ]
    open_end = ((80e6, 85e6), (90e6, None))
    assert _split_codes(_measurement(2, spans=open_end, peak_hz=82e6), (0.0, 110e6)) == [
        "split_passband"
    ]


def test_a_split_measured_from_an_unqualified_peak_is_not_checked():
    """The ranges are measured 3 dB below the reference peak, which is beyond the range."""
    spans = ((80e6, 85e6), (90e6, 95e6))
    measurement = _measurement(2, spans=spans, peak_hz=150e6)
    assert _split_codes(measurement, (0.0, 110e6)) == ["split_outside_qualified_range"]


def test_a_split_nominal_case_is_named():
    outcome = design(_lp(run_build_analysis=True, realization=FAST_BUILD))
    findings = _with_cases(outcome, [ScreeningCase("nominal", (), _measurement(2))])

    [line] = [line for line in findings if line.code == "split_passband"]
    assert line.text == text.split_passband_line(1, 1, True)


def test_an_unknown_part_state_fails_loudly(ladder):
    """The truth table never defaults to a pass for a status it does not know."""
    match = ladder.parts.capacitors["C1"]
    parts = replace(
        ladder.parts, capacitors={**ladder.parts.capacitors, "C1": replace(match, status="new")}
    )
    with pytest.raises(ValueError, match="unclassified capacitor status"):
        collect_findings(ladder.request, ladder.result, parts, None)

    no_part = replace(match, recommended_kind="none", status="new")
    parts = replace(ladder.parts, capacitors={**ladder.parts.capacitors, "C1": no_part})
    with pytest.raises(ValueError, match="unclassified capacitor status"):
        collect_findings(ladder.request, ladder.result, parts, None)

    inductor = replace(ladder.parts.inductors["L1"], build_pick=None, build_status="new")
    parts = replace(ladder.parts, inductors={**ladder.parts.inductors, "L1": inductor})
    with pytest.raises(ValueError, match="unclassified inductor status"):
        collect_findings(ladder.request, ladder.result, parts, None)

    # A part the inductor is built as must carry a known status, and the same one.
    inductor = replace(ladder.parts.inductors["L1"], build_status="new")
    parts = replace(ladder.parts, inductors={**ladder.parts.inductors, "L1": inductor})
    with pytest.raises(ValueError, match="unclassified inductor status"):
        collect_findings(ladder.request, ladder.result, parts, None)

    # A toroid carries the toroid status, never a catalog part's.
    from filter_lib.shared.chip_selection import CATALOG_STATUS

    original = ladder.parts.inductors["L1"]
    assert original.build_pick.kind == "toroid"
    pick = replace(original.build_pick, status=CATALOG_STATUS)
    inductor = replace(original, build_pick=pick, build_status=CATALOG_STATUS)
    parts = replace(ladder.parts, inductors={**ladder.parts.inductors, "L1": inductor})
    with pytest.raises(ValueError, match="unclassified inductor status"):
        collect_findings(ladder.request, ladder.result, parts, None)


def test_every_capacitor_status_is_classified():
    """Each status a capacitor choice can have is either a part or a no-part reason."""
    from filter_lib.design.buildability import _CHOSEN_STATUSES, _NO_PART_STATUSES
    from filter_lib.shared.eseries import (
        BELOW_FLOOR_STATUS,
        BELOW_SMALLEST_SOURCED_STATUS,
        TOLERANCE_NOT_SOURCED,
    )

    statuses = {"recommended", TOLERANCE_NOT_SOURCED, BELOW_SMALLEST_SOURCED_STATUS}
    statuses.add(BELOW_FLOOR_STATUS)
    assert _CHOSEN_STATUSES | _NO_PART_STATUSES == statuses
    assert not _CHOSEN_STATUSES & _NO_PART_STATUSES
    for value, policy in (
        (0.3e-12, MatchPolicy()),
        (0.7e-12, MatchPolicy()),
        (0.7e-12, MatchPolicy(allow_sub_pf=True)),
        (47e-12, MatchPolicy()),
        (22e-9, MatchPolicy()),
    ):
        status = match_component(value, "E24", parallel_mode="additive", policy=policy).status
        assert status in statuses, (value, status)


def test_every_output_but_values_only_carries_the_verdict(ladder):
    table = "\n".join(render_lines(ladder, TABLE))
    assert f"Verdict: {text.HEADLINES[text.SOME_CHECKS_NOT_RUN]}" in table

    data = json.loads(render_lines(ladder, JSON)[0])
    assert data["buildability"]["headline"] == text.SOME_CHECKS_NOT_RUN
    assert data["buildability"]["headline_text"] == text.HEADLINES[text.SOME_CHECKS_NOT_RUN]
    assert [line["code"] for line in data["buildability"]["lines"]] == [
        BUILD_NOT_RUN,
        "toroid_winding",
    ]

    rows = list(csv.reader(io.StringIO(render_lines(ladder, CSV)[0])))
    assert rows[0][-3:] == VERDICT_CSV_HEADER
    hint = text.csv_no_build_line("lowpass")
    for row in rows[1:]:
        assert row[-3] == text.HEADLINES[text.SOME_CHECKS_NOT_RUN]
        assert row[-2] == hint
    by_name = {row[0]: row for row in rows[1:]}
    assert by_name["C1"][-1] == ""
    assert by_name["L1"][-1].startswith("Assumes: L1, L2 are toroid windings")

    quiet = render_lines(ladder, RenderOptions(output_format="quiet"))
    assert "Verdict" not in "\n".join(quiet)


def test_band_pass_csv_rows_carry_their_own_parts_lines(stress):
    rows = list(csv.reader(io.StringIO(render_lines(stress, CSV)[0])))
    by_name = {row[0]: row for row in rows[1:]}

    assert "no catalogued part for Ce_in, Cs12, Cs23, Ce_out" in by_name["Cs12"][-1]
    assert "no tolerance can be given for Cs12, Cs23" in by_name["Cs12"][-1]
    assert "no tolerance" not in by_name["Ce_in"][-1]
    assert by_name["Cp1"][-1].startswith("Because: the trimmer fits of Cp1–Cp3")
    assert by_name["L1"][-1].startswith("Assumes: L1–L3 are toroid windings")
    assert all(row[-3] == text.HEADLINES[text.CANNOT_BE_BUILT] for row in rows[1:])


# --- The adjustable offers (spec sections 6 and 8) --------------------------------------------


def _bp(**overrides):
    from filter_lib.design import DesignRequest, design

    values = dict(ripple_db=0.1, bandwidth_hz=5e6)
    values.update(overrides)
    frequency = values.pop("frequency_hz", 144e6)
    return design(DesignRequest("bandpass", "chebyshev", "top", frequency, 50.0, 3, **values))


def _line(outcome, code):
    return next(finding.text for finding in outcome.findings if finding.code == code)


def test_a_coupler_over_its_limit_offers_the_adjustable_t_when_it_fits():
    from filter_lib.design.buildability_text import adjustable_tee_offer

    outcome = _bp()

    assert outcome.parts.offers == frozenset({"adjustable-tee"})
    assert _line(outcome, "coupler_error").endswith(adjustable_tee_offer(2))


def test_an_end_over_its_limit_offers_the_adjustable_tapped_end_when_it_fits():
    from filter_lib.design.buildability_text import ADJUSTABLE_END_OFFER

    outcome = _bp(frequency_hz=145e6, bandwidth_hz=1.5e6)

    assert "adjustable-tapped" in outcome.parts.offers
    assert _line(outcome, "end_error").endswith(ADJUSTABLE_END_OFFER)


def test_with_the_adjustable_options_nothing_is_offered_and_no_limit_is_missed():
    outcome = _bp(
        frequency_hz=145e6,
        bandwidth_hz=1.5e6,
        coupler_parts="adjustable-tee",
        end_coupling="adjustable-tapped",
    )

    assert outcome.parts.offers == frozenset()
    codes = {finding.code for finding in outcome.findings}
    assert not codes & {"coupler_error", "end_error"}
    assert "trimmer_series_inductance" in codes


def test_no_offer_without_a_missed_part_level_limit():
    outcome = _bp(coupler_parts="direct", frequency_hz=14.2e6, bandwidth_hz=1e6)

    assert not any(finding.code == "coupler_error" for finding in outcome.findings)
    assert "adjustable-tee" not in outcome.parts.offers


def test_the_offer_is_not_searched_inside_a_coupling_advice_trial(monkeypatch):
    from filter_lib.design import part_resolution

    calls = []
    real = part_resolution._adjustable_offers

    def counting(*args, **kwargs):
        calls.append(args)
        return real(*args, **kwargs)

    monkeypatch.setattr(part_resolution, "_adjustable_offers", counting)
    # 430-440 MHz at 200 ohm tanks: the advice runs trials.
    outcome = _bp(frequency_hz=435e6, bandwidth_hz=10e6, resonator_impedance=200.0)

    assert outcome.coupling_advice is not None and outcome.coupling_advice.trials
    assert len(calls) <= 1


def test_the_offer_searches_let_the_neighbours_be_chosen_again(monkeypatch):
    """Choosing an adjustable option chooses its neighbours again, so each offer search sees
    the other positions' own options, not only the ones the chain chose (430-440 MHz: tapped
    ends with many catalogued pairs, Ts with several candidates)."""
    from filter_lib.design import part_resolution

    calls = []
    real = part_resolution.select_chain

    def spy(positions, fit, should_cancel=None, *, ends=False):
        calls.append([[option.kind for option in options] for options in positions])
        return real(positions, fit, should_cancel, ends=ends)

    monkeypatch.setattr(part_resolution, "select_chain", spy)
    outcome = _bp(frequency_hz=435e6, bandwidth_hz=10e6)

    assert outcome.parts.offers == frozenset({"adjustable-tee", "adjustable-tapped"})
    tee_offer, end_offer = calls[-2:]
    assert all(kind == "adjustable-tee" for kind in tee_offer[1])
    assert len(tee_offer[0]) > 1 and len(tee_offer[-1]) > 1
    assert all(kind == "adjustable-tapped" for kind in end_offer[0])
    assert len(end_offer[1]) > 1 and "tee" in end_offer[1]
