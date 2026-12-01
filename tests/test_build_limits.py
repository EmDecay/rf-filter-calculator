"""The build simulation's limits (spec section 13): Z, the preset mask per built case, and each
case's single classification.

A band-pass case misses Z when an edge is displaced by more than ten percent of the reference
bandwidth, or its bandwidth is off by more than that; a ladder when its landmark (a Chebyshev
ladder's ripple edge, else its -3 dB cutoff) moves by more than ten percent of the reference
cutoff. A split passband within the qualified frequencies misses; an unusable measurement is
not checked. Judged here on hand-built measurements, so every branch is pinned exactly, and on
real builds for the named regressions (a margin-only miss that passes, a miss beside an
unresolved case, a clamped setting) and the reference peak each kind is judged against.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from filter_lib.shared.build_limits import (
    AT_SWEEP_END,
    BANDWIDTH_OFF,
    CASE_MASK_NOT_CHECKED,
    CASE_PASSBAND_MOVED,
    CASE_TRIMMER_OUT_OF_RANGE,
    CASE_UNRESOLVED,
    CUTOFF_DISPLACED,
    EDGE_DISPLACED,
    MASK_NOT_CONVERGED,
    MASK_NOT_MEASURED,
    MET,
    MISSED,
    NO_EDGES,
    NO_REFERENCE_PEAK,
    NOT_CHECKED,
    NOT_CONVERGED,
    OUTSIDE_QUALIFIED_RANGE,
    REFERENCE_NOT_MEASURED,
    SPLIT_OUTSIDE_QUALIFIED_RANGE,
    SPLIT_PASSBAND,
    TRIMMER_CLAMPED,
    Z_FRACTION,
    BuildLimits,
    bandpass_z,
    build_limits,
    build_z,
    case_limits,
    case_mask,
    case_z,
    ladder_z,
    reached_cases,
)
from filter_lib.shared.build_types import (
    CaseTuning,
    CircuitMeasurement,
    MaskMeasurement,
    ScreeningCase,
)

RESULT = {"f_low": 141.5e6, "f_high": 146.5e6, "bw": 5.0e6}
LIMIT = Z_FRACTION * RESULT["bw"]


def _measured(low, high, **fields) -> CircuitMeasurement:
    region = ((low, high),)
    return CircuitMeasurement(low, high, -0.1, False, threshold_regions=region, **fields)


def test_z_is_ten_percent_of_the_reference_bandwidth():
    assert bandpass_z(_measured(141.5e6, 146.5e6), RESULT, None).limit_hz == 0.5e6


def test_a_case_with_both_edges_and_its_bandwidth_inside_z_meets_it():
    outcome = bandpass_z(_measured(141.6e6, 146.3e6), RESULT, None, "nominal")

    assert outcome.status == MET and outcome.reasons == ()
    assert outcome.low_shift_hz == pytest.approx(0.1e6)
    assert outcome.high_shift_hz == pytest.approx(-0.2e6)
    assert outcome.bandwidth_error_hz == pytest.approx(-0.3e6)
    assert outcome.largest_fraction == pytest.approx(0.06)


@pytest.mark.parametrize(
    ("low", "high", "status"),
    [
        (141.5e6 + LIMIT * 0.999, 146.5e6 + LIMIT * 0.999, MET),
        (141.5e6 + LIMIT * 1.001, 146.5e6 + LIMIT * 1.001, MISSED),
    ],
    ids=["just-inside", "just-outside"],
)
def test_an_edge_displaced_by_z_is_on_its_boundary(low, high, status):
    outcome = bandpass_z(_measured(low, high), RESULT, None)

    assert outcome.status == status
    assert outcome.reasons == (() if status == MET else (EDGE_DISPLACED,))


def test_a_bandwidth_off_by_more_than_z_misses_with_its_edges_inside():
    # Each edge moves by 0.3 MHz inward: inside Z alone, but the bandwidth is 0.6 MHz short.
    outcome = bandpass_z(_measured(141.8e6, 146.2e6), RESULT, None)

    assert outcome.status == MISSED
    assert outcome.reasons == (BANDWIDTH_OFF,)


def test_a_split_passband_misses_z():
    measurement = CircuitMeasurement(
        141.5e6,
        146.5e6,
        -6.0,
        False,
        threshold_regions=((141.5e6, 143e6), (145e6, 146.5e6)),
    )

    outcome = bandpass_z(measurement, RESULT, None)

    assert outcome.status == MISSED and outcome.reasons == (SPLIT_PASSBAND,)


def test_a_split_held_without_convergence_misses_and_otherwise_is_not_checked():
    regions = ((141.5e6, 143e6), (145e6, 146.5e6))
    held = CircuitMeasurement(
        141.5e6,
        146.5e6,
        -6.0,
        False,
        threshold_regions=regions,
        measurement_converged=False,
        split_held=True,
    )
    unsettled = CircuitMeasurement(
        141.5e6, 146.5e6, -6.0, False, threshold_regions=regions, measurement_converged=False
    )

    assert bandpass_z(held, RESULT, None).reasons == (SPLIT_PASSBAND,)
    assert bandpass_z(unsettled, RESULT, None).status == NOT_CHECKED


@pytest.mark.parametrize(
    ("measurement", "qualified", "reason"),
    [
        (_measured(141.5e6, 146.5e6, measurement_converged=False), None, NOT_CONVERGED),
        (
            CircuitMeasurement(141.5e6, 146.5e6, -0.1, True, threshold_regions=((1, 2),)),
            None,
            AT_SWEEP_END,
        ),
        (CircuitMeasurement(None, 146.5e6, -0.1, False), None, NO_EDGES),
        (_measured(141.5e6, 146.5e6), (142e6, 150e6), OUTSIDE_QUALIFIED_RANGE),
    ],
    ids=["not-converged", "at-sweep-end", "no-edges", "outside-qualified-range"],
)
def test_an_unusable_measurement_is_not_checked(measurement, qualified, reason):
    outcome = bandpass_z(measurement, RESULT, qualified)

    assert outcome.status == NOT_CHECKED and outcome.reasons == (reason,)
    assert outcome.largest_fraction is None


def test_a_case_is_judged_after_retuning_its_trimmers():
    untuned = _measured(140e6, 148e6)
    tuned = _measured(141.5e6, 146.5e6)
    case = ScreeningCase("coherent:low", (), untuned, CaseTuning((), tuned))

    assert case_z(case, RESULT, None).status == MET
    assert case_z(ScreeningCase("coherent:low", (), untuned), RESULT, None).status == MISSED


class _Build:
    def __init__(self, cases, category="bandpass"):
        self.cases = cases
        self.category = category
        self.qualified_range_hz = None


def test_a_build_is_judged_case_by_case():
    cases = (
        ScreeningCase("nominal", (), _measured(141.5e6, 146.5e6)),
        ScreeningCase("coherent:low", (), _measured(142.2e6, 146.5e6)),
    )

    outcomes = build_z(_Build(cases), RESULT)

    assert [(item.case_id, item.status) for item in outcomes] == [
        ("nominal", MET),
        ("coherent:low", MISSED),
    ]


def test_the_reached_cases_leave_out_a_case_whose_trimmer_could_not_reach_its_setting():
    from filter_lib.shared.build_types import TrimmerSetting

    reached = TrimmerSetting("CK1", 1e-12, 1e-12, 1e-12, True, role="coupling")
    clamped = TrimmerSetting("CK1", 9e-12, 4e-12, 4e-12, False, role="coupling")
    measurement = _measured(141.5e6, 146.5e6)
    cases = (
        ScreeningCase("nominal", (), measurement, CaseTuning((reached,), measurement)),
        ScreeningCase("coherent:low", (), measurement, CaseTuning((clamped,), measurement)),
        ScreeningCase("coherent:high", (), measurement),
    )

    kept = reached_cases(_Build(cases))

    assert [case.case_id for case in kept] == ["nominal", "coherent:high"]


def test_a_case_whose_trimmer_is_clamped_misses_z_even_on_the_reference_edges():
    from filter_lib.shared.build_types import TrimmerSetting

    clamped = TrimmerSetting("CK1", 9e-12, 4e-12, 4e-12, False, role="coupling")
    measurement = _measured(141.5e6, 146.5e6)
    case = ScreeningCase("coherent:low", (), measurement, CaseTuning((clamped,), measurement))

    outcome = case_z(case, RESULT, None)
    [built] = build_z(_Build((case,)), RESULT)

    assert outcome.status == built.status == MISSED
    assert outcome.reasons == (TRIMMER_CLAMPED,)
    assert outcome.low_shift_hz == 0.0 and outcome.bandwidth_error_hz == 0.0


# --- Ladders (PD28): the -3 dB cutoff against the calculated design's own -3 dB cutoff ------
EXACT_CUTOFF = 113e6


def _ladder(cutoff, **fields) -> CircuitMeasurement:
    return CircuitMeasurement(
        None,
        cutoff,
        -0.1,
        False,
        threshold_regions=((None, cutoff),),
        reference_peak_frequency_hz=50e6,
        reference_peak_gain_db=0.0,
        **fields,
    )


def test_a_ladder_is_judged_by_its_cutoff_against_the_calculated_design_s_own():
    """A Chebyshev ladder's -3 dB point lies beyond its entered cutoff (its ripple edge); Z
    compares like with like, so a case at the calculated design's -3 dB point has not moved."""
    on_it = ladder_z(_ladder(EXACT_CUTOFF), "lowpass", EXACT_CUTOFF, None)
    moved = ladder_z(_ladder(EXACT_CUTOFF * 1.3), "lowpass", EXACT_CUTOFF, None)

    assert on_it.status == MET and on_it.cutoff_shift_hz == 0.0
    assert on_it.limit_hz == pytest.approx(Z_FRACTION * EXACT_CUTOFF)
    assert moved.status == MISSED and moved.reasons == (CUTOFF_DISPLACED,)
    assert moved.largest_fraction == pytest.approx(0.3)


@pytest.mark.parametrize(
    ("edge", "status"),
    [
        (EXACT_CUTOFF * (1 + Z_FRACTION * 0.999), MET),
        (EXACT_CUTOFF * (1 - Z_FRACTION * 1.001), MISSED),
    ],
    ids=["just-inside", "just-outside"],
)
def test_a_ladder_cutoff_moved_by_z_is_on_its_boundary(edge, status):
    assert ladder_z(_ladder(edge), "lowpass", EXACT_CUTOFF, None).status == status


def test_a_high_pass_ladder_is_judged_by_its_lower_edge():
    measured = CircuitMeasurement(
        EXACT_CUTOFF * 0.85,
        None,
        -0.1,
        False,
        threshold_regions=((EXACT_CUTOFF * 0.85, None),),
        reference_peak_frequency_hz=300e6,
        reference_peak_gain_db=0.0,
    )
    outcome = ladder_z(measured, "highpass", EXACT_CUTOFF, None)

    assert outcome.status == MISSED and outcome.landmark_hz == EXACT_CUTOFF * 0.85


def test_a_ladder_landmark_or_reference_not_measured_is_not_checked():
    no_edge = ladder_z(_ladder(None), "lowpass", EXACT_CUTOFF, None)
    beyond = ladder_z(_ladder(EXACT_CUTOFF), "lowpass", EXACT_CUTOFF, (0.0, 104e6))
    no_reference = ladder_z(_ladder(EXACT_CUTOFF), "lowpass", None, None)

    assert no_edge.status == NOT_CHECKED and no_edge.reasons == (NO_EDGES,)
    assert beyond.status == NOT_CHECKED and beyond.reasons == (OUTSIDE_QUALIFIED_RANGE,)
    assert no_reference.status == NOT_CHECKED
    assert no_reference.reasons == (REFERENCE_NOT_MEASURED,)
    assert no_reference.limit_hz is None and no_reference.largest_fraction is None


def test_a_split_shown_only_beyond_the_qualified_frequencies_is_not_checked():
    measurement = CircuitMeasurement(
        141.5e6,
        146.5e6,
        -6.0,
        False,
        threshold_regions=((141.5e6, 143e6), (155e6, 156e6)),
        reference_peak_frequency_hz=142e6,
    )

    outcome = bandpass_z(measurement, RESULT, (0.0, 150e6))

    assert outcome.status == NOT_CHECKED
    assert outcome.reasons == (SPLIT_OUTSIDE_QUALIFIED_RANGE,)


# --- The preset mask over the sourced band, against each case's reference peak -----------
PRESET = {**RESULT, "band_preset": {"band_hz": [142e6, 146e6], "passband_limit_db": 0.1}}


def _masked(minimum_db, peak_db=-0.05, converged=True, measurement_converged=True):
    measurement = _measured(
        141.5e6,
        146.5e6,
        reference_peak_frequency_hz=144e6,
        reference_peak_gain_db=peak_db,
        measurement_converged=measurement_converged,
    )
    mask = MaskMeasurement((142e6, 146e6), (-0.1, -0.1), minimum_db, 145e6, converged)
    return ScreeningCase("one:CT1:low", (), measurement, mask=mask)


def test_the_mask_is_judged_against_the_case_s_own_reference_peak():
    # The level is the peak (-0.05 dB) less the limit: -0.15 dB. A built case has no allowance
    # (the exact design's 0.001 dB is for its calibration placing the mask edge on the limit).
    met = case_mask(_masked(-0.15), PRESET, None)
    missed = case_mask(_masked(-0.1505), PRESET, None)

    assert met.status == MET and met.level_db == pytest.approx(-0.15)
    assert met.margin_db == pytest.approx(0.0, abs=1e-12)
    assert missed.status == MISSED and missed.margin_db == pytest.approx(-0.0005)
    assert met.minimum_hz == 145e6
    assert case_mask(_masked(-0.2), RESULT, None) is None


def test_a_preset_case_without_its_band_measured_is_not_checked():
    case = replace(_masked(-0.12), mask=None)
    judged = case_limits(case, PRESET, "bandpass", None)

    assert judged.mask.status == NOT_CHECKED and judged.mask.reasons == (MASK_NOT_MEASURED,)
    assert judged.status == NOT_CHECKED and judged.not_checked == (CASE_MASK_NOT_CHECKED,)


def test_the_band_minimum_keeps_its_interior_minimum_beside_a_lower_edge():
    from filter_lib.shared.build_response import band_minimum

    # Falls to -0.58 dB at the lower edge; a trough of -0.076 dB inside at 145 MHz.
    def response(frequency: float) -> float:
        x = (frequency - 145e6) / 1e6
        return (
            -0.0758
            + 0.02 * x * x
            - (0.6 if frequency < 142.1e6 else 0.0) * (142.1e6 - frequency) / 0.1e6
        )

    value, where, converged, interior = band_minimum(response, 142e6, 148e6, 101)

    assert where == 142e6 and value == pytest.approx(response(142e6))
    assert interior[1] == pytest.approx(145e6, rel=1e-6)
    assert interior[0] == pytest.approx(-0.0758, abs=1e-9)
    assert converged


def test_a_mask_that_cannot_be_judged_is_not_checked():
    no_peak = replace(_masked(-0.2), measurement=_measured(141.5e6, 146.5e6))
    assert case_mask(no_peak, PRESET, None).reasons == (NO_REFERENCE_PEAK,)
    assert case_mask(_masked(-0.2, measurement_converged=False), PRESET, None).reasons == (
        NOT_CONVERGED,
    )
    assert case_mask(_masked(-0.2, converged=False), PRESET, None).reasons == (MASK_NOT_CONVERGED,)
    assert case_mask(_masked(-0.2), PRESET, (143e6, 150e6)).reasons == (OUTSIDE_QUALIFIED_RANGE,)


# --- Each case classified once ------------------------------------------------------------


def _clamped_tuning(measurement) -> CaseTuning:
    from filter_lib.shared.build_types import TrimmerSetting

    clamped = TrimmerSetting("CT1", 9e-12, 4e-12, 4e-12, False)
    return CaseTuning((clamped,), measurement)


def test_a_clamped_setting_is_a_failure_even_when_every_limit_is_met():
    measurement = _measured(141.5e6, 146.5e6)
    case = ScreeningCase("coherent:low", (), measurement, _clamped_tuning(measurement))

    judged = case_limits(case, RESULT, "bandpass", None)

    assert judged.z.status == MET
    assert judged.status == MISSED and judged.failures == (CASE_TRIMMER_OUT_OF_RANGE,)


def test_a_case_with_a_failure_is_never_also_counted_as_not_checked():
    unresolved = _measured(141.5e6, 146.5e6, measurement_converged=False)
    clamped = ScreeningCase("one:CT1:low", (), unresolved, _clamped_tuning(unresolved))

    judged = case_limits(clamped, RESULT, "bandpass", None)

    assert judged.status == MISSED and judged.failures == (CASE_TRIMMER_OUT_OF_RANGE,)
    assert BuildLimits((judged,)).count(CASE_UNRESOLVED) == 0


def test_a_known_miss_beside_an_unresolved_case_gives_one_of_each():
    cases = (
        ScreeningCase("nominal", (), _measured(141.5e6, 146.5e6)),
        ScreeningCase("coherent:low", (), _measured(142.2e6, 146.5e6)),
        ScreeningCase(
            "coherent:high", (), _measured(141.5e6, 146.5e6, measurement_converged=False)
        ),
    )

    limits = BuildLimits(tuple(case_limits(case, RESULT, "bandpass", None) for case in cases))

    assert [case.status for case in limits.cases] == [MET, MISSED, NOT_CHECKED]
    assert limits.count(CASE_PASSBAND_MOVED) == 1
    assert limits.count(CASE_UNRESOLVED) == 1
    assert limits.z_limiting.case_id == "coherent:low"


def test_the_limiting_cases_are_the_largest_shift_and_the_lowest_margin():
    cases = tuple(
        case_limits(case, PRESET, "bandpass", None)
        for case in (
            _masked(-0.12),
            ScreeningCase(
                "coherent:low",
                (),
                _measured(
                    141.9e6,
                    146.5e6,
                    reference_peak_frequency_hz=144e6,
                    reference_peak_gain_db=-0.05,
                ),
                mask=MaskMeasurement((142e6, 146e6), (-0.1, -0.1), -0.3, 142e6, True),
            ),
        )
    )
    limits = BuildLimits(cases)

    assert limits.z_limiting.case_id == "coherent:low"
    assert limits.mask_limiting.case_id == "coherent:low"
    assert limits.mask_limiting.mask.minimum_hz == 142e6


# --- Real builds ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def two_metre_band_pass():
    from tests.build_limits_oracle import built

    return built(["bp", "ch", "top", "--band", "2m", "-n", "3", "-r", "0.1", "-e", "E24"])


def test_a_margin_only_miss_passes(two_metre_band_pass):
    """With Ce_in alone at its high end, the case falls more than 0.1 dB below its reference peak
    at the mask's lower edge (143.6 MHz) but not over the sourced 144-148 MHz: it passes."""
    from filter_lib.shared.build_response import circuit_response_db
    from tests.build_limits_oracle import judged_cases

    outcome = two_metre_band_pass
    build = outcome.build_analysis
    limits = build_limits(build, outcome.result)
    [(case_id, circuit, _settings, measurement)] = [
        item for item in judged_cases(outcome) if item[0] == "one:CIN:high"
    ]
    response = circuit_response_db(circuit, build.source_resistance_ohm, build.load_resistance_ohm)
    level = measurement.reference_peak_gain_db - 0.1

    assert response(143.6e6) < level - 0.001
    [judged] = [case for case in limits.cases if case.case_id == case_id]
    assert judged.mask.status == MET and judged.status == MET


def test_a_band_pass_case_is_judged_against_its_peak_nearest_the_centre(two_metre_band_pass):
    build = two_metre_band_pass.build_analysis
    nominal = build.cases[0]
    measurement = nominal.tuning.measurement
    limits = build_limits(build, two_metre_band_pass.result)

    # The highest peak (near the upper edge) is not the reference peak.
    assert measurement.peak_frequency_hz != measurement.reference_peak_frequency_hz
    centre = two_metre_band_pass.result["f0"]
    assert abs(measurement.reference_peak_frequency_hz - centre) < abs(
        measurement.peak_frequency_hz - centre
    )
    assert limits.cases[0].mask.level_db == pytest.approx(measurement.reference_peak_gain_db - 0.1)


def test_a_ladder_case_is_judged_against_its_highest_peak_and_the_exact_cutoff():
    """Every case's reference is its highest peak; Z's reference is the calculated circuit's
    own -3 dB cutoff, which this test also measures independently (the build oracle)."""
    from tests.build_limits_oracle import built, exact_cutoff

    outcome = built(["lp", "ch", "pi", "--band", "2m", "-n", "5", "-r", "0.1", "-e", "E24"])
    build = outcome.build_analysis
    limits = build_limits(build, outcome.result)
    reference = exact_cutoff(outcome)

    # The 0.1 dB ripple edge is the entered cutoff (148.4 MHz); the -3 dB point lies 13 % above.
    assert reference == pytest.approx(168.39e6, rel=1e-3)
    assert build.calculated.ladder_cutoff("lowpass") == pytest.approx(reference, rel=1e-7)
    for case, judged in zip(build.cases, limits.cases):
        measurement = case.measurement
        assert measurement.reference_peak_frequency_hz == measurement.peak_frequency_hz
        assert judged.z.landmark_hz == measurement.f_high
        assert judged.z.limit_hz == pytest.approx(Z_FRACTION * reference, rel=1e-7)


def test_a_split_is_classified_even_when_the_exact_cutoff_was_not_measured():
    """Codex phase 10 pass 2: a split needs no reference, so it still misses."""
    split = CircuitMeasurement(
        None,
        90e6,
        -6.0,
        False,
        threshold_regions=((None, 40e6), (60e6, 90e6)),
        reference_peak_frequency_hz=30e6,
    )

    outcome = ladder_z(split, "lowpass", None, (0.0, 133e6))

    assert outcome.status == MISSED and outcome.reasons == (SPLIT_PASSBAND,)
    assert outcome.limit_hz is None


def test_a_trough_between_a_band_edge_and_its_first_sample_is_found():
    """Codex phase 10 pass 2: a -0.12 dB trough 4 kHz inside a 144-148 MHz band, between the
    edge and the first of the 101 samples, is the band's minimum, not the -0.06 dB edge."""
    import math

    from filter_lib.shared.build_response import band_minimum

    def response(frequency: float) -> float:
        x = (frequency - 144.004e6) / 0.003e6
        return -0.12 * math.exp(-x * x) - 0.06 * math.exp(-(((frequency - 144e6) / 1e3) ** 2))

    value, where, converged, interior = band_minimum(response, 144e6, 148e6, 101)

    assert value == pytest.approx(-0.12, abs=1e-6) and where == pytest.approx(144.004e6, rel=1e-6)
    assert interior == (value, where) and converged
