"""The build simulation's limits: Z, how far a built case's passband may move (spec section 13).

**Z, band-pass.** Ten percent of the reference -3 dB bandwidth. A case misses Z when either
-3 dB edge is displaced by more than Z from the reference edge, or its bandwidth is off by more
than Z. The reference is the design's own edges and bandwidth: the requested ones, or a band
preset's calculated half-power landmarks (plan decision PD12; the result's ``f_low``,
``f_high`` and ``bw`` hold them in both cases). Each case is judged after retuning its trimmers
when it has any (its tuned measurement), else as built.

**Each outcome is classified once.** A case whose trimmer had to be clamped misses Z. A split passband (separate ranges above half power, when
the measurement converged or its last two refinement passes both found them) misses Z. A case
is *not checked* when its measurement did not converge, an edge lies at the end of the sweep,
an edge lies outside the qualified range (the frequencies at which every built part with a
checked SRF is within its allowances), or it has no edges. Unavailable data never passes.

Phase 10's build-level verdict reads these outcomes; it extends this module to ladders (whose
Chebyshev landmark is the ripple edge, a measurement the build does not make yet).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from .build_types import BuildAnalysisResult, CircuitMeasurement, ScreeningCase

# Z: a fraction of the reference bandwidth (spec section 13).
Z_FRACTION = 0.1

MET = "met"
MISSED = "missed"
NOT_CHECKED = "not_checked"

# Why a case missed Z or was not checked (JSON values).
SPLIT_PASSBAND = "split_passband"
EDGE_DISPLACED = "edge_displaced"
BANDWIDTH_OFF = "bandwidth_off"
NOT_CONVERGED = "not_converged"
AT_SWEEP_END = "edge_at_sweep_end"
OUTSIDE_QUALIFIED_RANGE = "outside_qualified_range"
NO_EDGES = "no_edges"
TRIMMER_CLAMPED = "trimmer_clamped"


@dataclass(frozen=True)
class ZOutcome:
    """One case's outcome against Z.

    ``status`` is ``met``, ``missed`` or ``not_checked``; ``reasons`` say why a case missed or
    was not checked (empty when met). The shifts are the measured edges and bandwidth less the
    reference (hertz; ``None`` when not measured), and ``limit_hz`` is Z.
    """

    case_id: str
    status: str
    limit_hz: float
    low_shift_hz: float | None = None
    high_shift_hz: float | None = None
    bandwidth_error_hz: float | None = None
    reasons: tuple[str, ...] = ()

    @property
    def largest_fraction(self) -> float | None:
        """The largest of the three shifts as a fraction of the reference bandwidth."""
        shifts = (self.low_shift_hz, self.high_shift_hz, self.bandwidth_error_hz)
        if any(shift is None for shift in shifts):
            return None
        return max(abs(shift) for shift in shifts) / (self.limit_hz / Z_FRACTION)


def reference_edges(result: Mapping) -> tuple[float, float, float]:
    """The band-pass reference: the lower and upper edges and the bandwidth (hertz)."""
    return float(result["f_low"]), float(result["f_high"]), float(result["bw"])


def bandpass_z(
    measurement: CircuitMeasurement,
    result: Mapping,
    qualified_range: tuple[float, float] | None,
    case_id: str = "",
) -> ZOutcome:
    """One band-pass measurement against Z (see the module docstring)."""
    reference_low, reference_high, reference_bw = reference_edges(result)
    limit = Z_FRACTION * reference_bw
    split = len(measurement.threshold_regions) > 1
    if split and (measurement.measurement_converged or measurement.split_held):
        return ZOutcome(case_id, MISSED, limit, reasons=(SPLIT_PASSBAND,))
    if not measurement.measurement_converged:
        return ZOutcome(case_id, NOT_CHECKED, limit, reasons=(NOT_CONVERGED,))
    if measurement.at_grid_edge:
        return ZOutcome(case_id, NOT_CHECKED, limit, reasons=(AT_SWEEP_END,))
    low, high = measurement.f_low, measurement.f_high
    if low is None or high is None:
        return ZOutcome(case_id, NOT_CHECKED, limit, reasons=(NO_EDGES,))
    if qualified_range is not None and not (
        qualified_range[0] <= low and high <= qualified_range[1]
    ):
        return ZOutcome(case_id, NOT_CHECKED, limit, reasons=(OUTSIDE_QUALIFIED_RANGE,))
    low_shift = low - reference_low
    high_shift = high - reference_high
    bandwidth_error = (high - low) - reference_bw
    reasons = []
    if abs(low_shift) > limit or abs(high_shift) > limit:
        reasons.append(EDGE_DISPLACED)
    if abs(bandwidth_error) > limit:
        reasons.append(BANDWIDTH_OFF)
    return ZOutcome(
        case_id,
        MISSED if reasons else MET,
        limit,
        low_shift,
        high_shift,
        bandwidth_error,
        tuple(reasons),
    )


def judged_measurement(case: ScreeningCase) -> CircuitMeasurement:
    """The measurement a case is judged by: after retuning its trimmers, if it has any."""
    return case.tuning.measurement if case.tuning is not None else case.measurement


def case_z(
    case: ScreeningCase, result: Mapping, qualified_range: tuple[float, float] | None
) -> ZOutcome:
    """One band-pass tolerance case against Z.

    A case in which a trimmer could not reach its setting (it is clamped at a stop) never
    counts as meeting Z (spec section 13: a clamped setting is a failure): it misses, with
    ``trimmer_clamped`` first among its reasons and its measured shifts kept.
    """
    outcome = bandpass_z(judged_measurement(case), result, qualified_range, case.case_id)
    if case.tuning is None or case.tuning.all_in_range:
        return outcome
    return replace(outcome, status=MISSED, reasons=(TRIMMER_CLAMPED, *outcome.reasons))


def build_z(analysis: BuildAnalysisResult, result: Mapping) -> tuple[ZOutcome, ...]:
    """Every case of a band-pass build against Z, in case order (the nominal build first)."""
    if analysis.category != "bandpass":
        raise ValueError("Z is measured for band-pass builds only until ladders gain theirs")
    return tuple(case_z(case, result, analysis.qualified_range_hz) for case in analysis.cases)


def reached_cases(analysis: BuildAnalysisResult) -> tuple[ScreeningCase, ...]:
    """The cases in which every trimmer reached its setting (all of them without trimmers)."""
    return tuple(case for case in analysis.cases if case.tuning is None or case.tuning.all_in_range)
