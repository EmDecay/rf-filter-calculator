"""Z, the build simulation's limit on how far a built case's passband may move (spec section 13).

A case misses Z when an edge is displaced by more than ten percent of the reference bandwidth,
or its bandwidth is off by more than that; a split passband misses; an unusable measurement is
not checked. Judged here on hand-built measurements, so every branch is pinned exactly.
"""

from __future__ import annotations

import pytest

from filter_lib.shared.build_limits import (
    AT_SWEEP_END,
    BANDWIDTH_OFF,
    EDGE_DISPLACED,
    MET,
    MISSED,
    NO_EDGES,
    NOT_CHECKED,
    NOT_CONVERGED,
    OUTSIDE_QUALIFIED_RANGE,
    SPLIT_PASSBAND,
    TRIMMER_CLAMPED,
    Z_FRACTION,
    bandpass_z,
    build_z,
    case_z,
    reached_cases,
)
from filter_lib.shared.build_types import CaseTuning, CircuitMeasurement, ScreeningCase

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


def test_a_build_is_judged_case_by_case_and_only_for_band_pass():
    cases = (
        ScreeningCase("nominal", (), _measured(141.5e6, 146.5e6)),
        ScreeningCase("coherent:low", (), _measured(142.2e6, 146.5e6)),
    )

    outcomes = build_z(_Build(cases), RESULT)

    assert [(item.case_id, item.status) for item in outcomes] == [
        ("nominal", MET),
        ("coherent:low", MISSED),
    ]
    with pytest.raises(ValueError, match="band-pass"):
        build_z(_Build(cases, "lowpass"), RESULT)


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
