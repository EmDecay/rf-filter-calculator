"""The build simulation's limits (spec section 13): Z, the preset mask per built case, and each
case's single classification.

**Z, band-pass.** Ten percent of the reference -3 dB bandwidth. A case misses Z when either
-3 dB edge is displaced by more than Z from the reference edge, or its bandwidth is off by more
than Z. The reference is the design's own edges and bandwidth: the requested ones, or a band
preset's calculated half-power landmarks (plan decision PD12; the result's ``f_low``,
``f_high`` and ``bw`` hold them in both cases).

**Z, ladders** (plan decision PD28). Ten percent of the reference cutoff, like for like: the
case's -3 dB cutoff against the calculated (exact) design's own -3 dB cutoff, measured by the
build (``BuildAnalysisResult.calculated``), for every family and for presets and entered
cutoffs alike. A Chebyshev ladder's entered cutoff is its ripple edge, and a high-pass Bessel
ladder's exact -3 dB point lies below its entered cutoff, so neither is compared with the
-3 dB point it does not stand for.

**Preset mask per built case.** Over the sourced band (the margin to the mask is the allowance
for tolerance), the case's lowest gain must be at least its own reference peak less the
passband limit; no further allowance (the exact design's 0.001 dB allows for its calibration
placing the mask edges exactly on the limit, which a built case does not do).
The reference peak is the measurement's: band-pass, the qualified peak nearest the centre;
ladders, the highest eligible peak.

**Each case is judged after retuning its trimmers** when it has any (its tuned measurement),
else as built, and **classified exactly once**: a *failure* when a trimmer had to be clamped
(``trimmer_out_of_range``), its passband splits within the qualified frequencies
(``split_passband``), its landmark misses Z (``passband_moved``) or it misses the mask
(``built_mask_missed``); otherwise *not checked* when its measurement did not converge
(``unresolved_cases``), its split shows only beyond the qualified frequencies
(``split_outside_qualified_range``), its landmark could not be measured (none, at the sweep's
end, or outside the qualified range: ``landmark_not_measured``) or its mask could not be judged
(``built_mask_not_checked``); otherwise it *met* every limit. Unavailable data never passes. The
codes are the verdict's line codes.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from .build_types import BuildAnalysisResult, CircuitMeasurement, ScreeningCase

# Z: a fraction of the reference bandwidth or cutoff (spec section 13).
Z_FRACTION = 0.1

MET = "met"
MISSED = "missed"
NOT_CHECKED = "not_checked"

# Why a case missed Z or was not checked against it (JSON values).
SPLIT_PASSBAND = "split_passband"
EDGE_DISPLACED = "edge_displaced"
BANDWIDTH_OFF = "bandwidth_off"
CUTOFF_DISPLACED = "cutoff_displaced"
REFERENCE_NOT_MEASURED = "reference_not_measured"
NOT_CONVERGED = "not_converged"
AT_SWEEP_END = "edge_at_sweep_end"
OUTSIDE_QUALIFIED_RANGE = "outside_qualified_range"
SPLIT_OUTSIDE_QUALIFIED_RANGE = "split_outside_qualified_range"
NO_EDGES = "no_edges"
TRIMMER_CLAMPED = "trimmer_clamped"
# Why a case's mask was not judged (JSON values; also ``NOT_CONVERGED`` and
# ``OUTSIDE_QUALIFIED_RANGE``).
MASK_NOT_CONVERGED = "minimum_not_converged"
NO_REFERENCE_PEAK = "no_reference_peak"
MASK_NOT_MEASURED = "band_not_measured"

# A case's classification: its failures and the checks it could not run (the verdict's codes).
CASE_TRIMMER_OUT_OF_RANGE = "trimmer_out_of_range"
CASE_SPLIT_PASSBAND = "split_passband"
CASE_PASSBAND_MOVED = "passband_moved"
CASE_MASK_MISSED = "built_mask_missed"
CASE_UNRESOLVED = "unresolved_cases"
CASE_SPLIT_OUTSIDE = "split_outside_qualified_range"
CASE_LANDMARK_NOT_MEASURED = "landmark_not_measured"
CASE_MASK_NOT_CHECKED = "built_mask_not_checked"
CASE_FAILURES = (
    CASE_SPLIT_PASSBAND,
    CASE_TRIMMER_OUT_OF_RANGE,
    CASE_PASSBAND_MOVED,
    CASE_MASK_MISSED,
)
CASE_NOT_CHECKED = (
    CASE_SPLIT_OUTSIDE,
    CASE_UNRESOLVED,
    CASE_LANDMARK_NOT_MEASURED,
    CASE_MASK_NOT_CHECKED,
)


@dataclass(frozen=True)
class ZOutcome:
    """One case's outcome against Z.

    ``status`` is ``met``, ``missed`` or ``not_checked``; ``reasons`` say why a case missed or
    was not checked (empty when met). The shifts are the measured landmarks less the reference
    (hertz; ``None`` when not measured): a band-pass case's edges and bandwidth, a ladder's
    cutoff landmark. ``limit_hz`` is Z and ``reference_hz`` what it is a fraction of (the
    reference bandwidth or cutoff).
    """

    case_id: str
    status: str
    limit_hz: float | None
    low_shift_hz: float | None = None
    high_shift_hz: float | None = None
    bandwidth_error_hz: float | None = None
    reasons: tuple[str, ...] = ()
    cutoff_shift_hz: float | None = None
    landmark_hz: float | None = None

    @property
    def reference_hz(self) -> float | None:
        return None if self.limit_hz is None else self.limit_hz / Z_FRACTION

    @property
    def largest_fraction(self) -> float | None:
        """The largest shift as a fraction of the reference (bandwidth or cutoff)."""
        if self.limit_hz is None:
            return None
        if self.cutoff_shift_hz is not None:
            return abs(self.cutoff_shift_hz) / self.reference_hz
        shifts = (self.low_shift_hz, self.high_shift_hz, self.bandwidth_error_hz)
        if any(shift is None for shift in shifts):
            return None
        return max(abs(shift) for shift in shifts) / self.reference_hz


def reference_edges(result: Mapping) -> tuple[float, float, float]:
    """The band-pass reference: the lower and upper edges and the bandwidth (hertz)."""
    return float(result["f_low"]), float(result["f_high"]), float(result["bw"])


def _qualified(value: float | None, qualified_range: tuple[float, float] | None) -> bool:
    if value is None:
        return False
    return qualified_range is None or qualified_range[0] <= value <= qualified_range[1]


def split_shown_inside(
    measurement: CircuitMeasurement, qualified_range: tuple[float, float] | None
) -> bool:
    """Whether a split is shown within the qualified frequencies alone.

    The ranges are measured from the case's reference peak, so that peak must be qualified;
    then two ranges that reach into the qualified frequencies are separate there. An open end
    continues past the sweep.
    """
    if qualified_range is None:
        return True
    low, high = qualified_range
    peak = measurement.reference_peak_frequency_hz
    if peak is None or not low <= peak <= high:
        return False
    inside = sum(
        (start is None or start <= high) and (end is None or end >= low)
        for start, end in measurement.threshold_regions
    )
    return inside > 1


def is_split(measurement: CircuitMeasurement) -> bool:
    """Separate ranges above half power that stand: converged, or held over the last two
    refinement passes."""
    return len(measurement.threshold_regions) > 1 and (
        measurement.measurement_converged or measurement.split_held
    )


def _unusable(
    measurement: CircuitMeasurement,
    case_id: str,
    limit: float | None,
    qualified_range: tuple[float, float] | None,
) -> ZOutcome | None:
    """The outcome of a split or an unusable measurement, else ``None`` (measure the landmark)."""
    if is_split(measurement):
        if split_shown_inside(measurement, qualified_range):
            return ZOutcome(case_id, MISSED, limit, reasons=(SPLIT_PASSBAND,))
        return ZOutcome(case_id, NOT_CHECKED, limit, reasons=(SPLIT_OUTSIDE_QUALIFIED_RANGE,))
    if not measurement.measurement_converged:
        return ZOutcome(case_id, NOT_CHECKED, limit, reasons=(NOT_CONVERGED,))
    if measurement.at_grid_edge:
        return ZOutcome(case_id, NOT_CHECKED, limit, reasons=(AT_SWEEP_END,))
    return None


def bandpass_z(
    measurement: CircuitMeasurement,
    result: Mapping,
    qualified_range: tuple[float, float] | None,
    case_id: str = "",
) -> ZOutcome:
    """One band-pass measurement against Z (see the module docstring)."""
    reference_low, reference_high, reference_bw = reference_edges(result)
    limit = Z_FRACTION * reference_bw
    unusable = _unusable(measurement, case_id, limit, qualified_range)
    if unusable is not None:
        return unusable
    low, high = measurement.f_low, measurement.f_high
    if low is None or high is None:
        return ZOutcome(case_id, NOT_CHECKED, limit, reasons=(NO_EDGES,))
    if qualified_range is not None and not (
        _qualified(measurement.reference_peak_frequency_hz, qualified_range)
        and qualified_range[0] <= low
        and high <= qualified_range[1]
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


def ladder_reference(analysis: BuildAnalysisResult) -> float | None:
    """A ladder's Z reference: the calculated design's -3 dB cutoff (``None`` if unmeasured)."""
    calculated = analysis.calculated
    if not calculated.measurement_converged or calculated.at_grid_edge:
        return None
    return calculated.ladder_cutoff(analysis.category)


def ladder_z(
    measurement: CircuitMeasurement,
    category: str,
    reference_hz: float | None,
    qualified_range: tuple[float, float] | None,
    case_id: str = "",
) -> ZOutcome:
    """One ladder measurement against Z: its -3 dB cutoff against ``reference_hz`` (the
    calculated design's own -3 dB cutoff; see the module docstring)."""
    # A split or an unusable measurement is classified first: it needs no reference.
    limit = None if reference_hz is None else Z_FRACTION * reference_hz
    unusable = _unusable(measurement, case_id, limit, qualified_range)
    if unusable is not None:
        return unusable
    if reference_hz is None:
        return ZOutcome(case_id, NOT_CHECKED, None, reasons=(REFERENCE_NOT_MEASURED,))
    landmark = measurement.ladder_cutoff(category)
    if landmark is None:
        return ZOutcome(case_id, NOT_CHECKED, limit, reasons=(NO_EDGES,))
    if qualified_range is not None and not (
        _qualified(measurement.reference_peak_frequency_hz, qualified_range)
        and _qualified(landmark, qualified_range)
    ):
        return ZOutcome(case_id, NOT_CHECKED, limit, reasons=(OUTSIDE_QUALIFIED_RANGE,))
    shift = landmark - reference_hz
    missed = abs(shift) > limit
    return ZOutcome(
        case_id,
        MISSED if missed else MET,
        limit,
        reasons=(CUTOFF_DISPLACED,) if missed else (),
        cutoff_shift_hz=shift,
        landmark_hz=landmark,
    )


def measurement_z(
    measurement: CircuitMeasurement,
    result: Mapping,
    category: str,
    qualified_range: tuple[float, float] | None,
    case_id: str = "",
    reference_hz: float | None = None,
) -> ZOutcome:
    """One measurement against Z: band-pass against the result's edges, a ladder against
    ``reference_hz`` (``ladder_reference``)."""
    if category == "bandpass":
        return bandpass_z(measurement, result, qualified_range, case_id)
    return ladder_z(measurement, category, reference_hz, qualified_range, case_id)


def judged_measurement(case: ScreeningCase) -> CircuitMeasurement:
    """The measurement a case is judged by: after retuning its trimmers, if it has any."""
    return case.tuning.measurement if case.tuning is not None else case.measurement


def _clamped(case: ScreeningCase) -> bool:
    return case.tuning is not None and not case.tuning.all_in_range


def case_z(
    case: ScreeningCase,
    result: Mapping,
    qualified_range: tuple[float, float] | None,
    category: str = "bandpass",
    reference_hz: float | None = None,
) -> ZOutcome:
    """One tolerance case against Z.

    A case in which a trimmer could not reach its setting (it is clamped at a stop) never
    counts as meeting Z (spec section 13: a clamped setting is a failure): it misses, with
    ``trimmer_clamped`` first among its reasons and its measured shifts kept.
    """
    outcome = measurement_z(
        judged_measurement(case), result, category, qualified_range, case.case_id, reference_hz
    )
    if not _clamped(case):
        return outcome
    return replace(outcome, status=MISSED, reasons=(TRIMMER_CLAMPED, *outcome.reasons))


def build_z(analysis: BuildAnalysisResult, result: Mapping) -> tuple[ZOutcome, ...]:
    """Every case of a build against Z, in case order (the nominal build first)."""
    reference = None if analysis.category == "bandpass" else ladder_reference(analysis)
    return tuple(
        case_z(case, result, analysis.qualified_range_hz, analysis.category, reference)
        for case in analysis.cases
    )


def reached_cases(analysis: BuildAnalysisResult) -> tuple[ScreeningCase, ...]:
    """The cases in which every trimmer reached its setting (all of them without trimmers)."""
    return tuple(case for case in analysis.cases if not _clamped(case))


@dataclass(frozen=True)
class MaskOutcome:
    """One case's outcome against a band preset's mask over the sourced band.

    ``level_db`` is the case's reference peak less the passband limit, ``margin_db`` its lowest
    gain over the band less that level (negative below it); both ``None`` when not judged.
    """

    status: str
    limit_db: float
    level_db: float | None = None
    margin_db: float | None = None
    reasons: tuple[str, ...] = ()
    minimum_hz: float | None = None


def case_mask(
    case: ScreeningCase, result: Mapping, qualified_range: tuple[float, float] | None
) -> MaskOutcome | None:
    """One case against its band preset's mask; ``None`` without a preset."""
    preset = result.get("band_preset")
    if preset is None:
        return None
    limit = float(preset["passband_limit_db"])
    measurement = judged_measurement(case)
    mask = case.mask
    if mask is None:
        # A preset case without its band measured is never judged as passing.
        return MaskOutcome(NOT_CHECKED, limit, reasons=(MASK_NOT_MEASURED,))
    if not measurement.measurement_converged:
        return MaskOutcome(NOT_CHECKED, limit, reasons=(NOT_CONVERGED,))
    if measurement.reference_peak_gain_db is None:
        return MaskOutcome(NOT_CHECKED, limit, reasons=(NO_REFERENCE_PEAK,))
    if not (
        _qualified(measurement.reference_peak_frequency_hz, qualified_range)
        and _qualified(mask.band_hz[0], qualified_range)
        and _qualified(mask.band_hz[1], qualified_range)
    ):
        return MaskOutcome(NOT_CHECKED, limit, reasons=(OUTSIDE_QUALIFIED_RANGE,))
    if not mask.converged:
        return MaskOutcome(NOT_CHECKED, limit, reasons=(MASK_NOT_CONVERGED,))
    level = measurement.reference_peak_gain_db - limit
    margin = mask.minimum_db - level
    status = MISSED if margin < 0 else MET
    return MaskOutcome(status, limit, level, margin, minimum_hz=mask.minimum_hz)


@dataclass(frozen=True)
class CaseLimits:
    """One case judged against every build limit, and its single classification.

    ``status`` is ``missed`` when ``failures`` is not empty, else ``not_checked`` when
    ``not_checked`` is not empty, else ``met``. ``z`` is its measurement against Z (without the
    trimmer; ``trimmer_clamped`` is a failure of its own) and ``mask`` against the preset's
    mask (``None`` without a preset).
    """

    case_id: str
    status: str
    failures: tuple[str, ...]
    not_checked: tuple[str, ...]
    z: ZOutcome
    mask: MaskOutcome | None = None


def case_limits(
    case: ScreeningCase,
    result: Mapping,
    category: str,
    qualified_range: tuple[float, float] | None,
    reference_hz: float | None = None,
) -> CaseLimits:
    """One case against Z and the mask, classified once (see the module docstring)."""
    failures: list[str] = []
    not_checked: list[str] = []
    if _clamped(case):
        failures.append(CASE_TRIMMER_OUT_OF_RANGE)
    z = measurement_z(
        judged_measurement(case), result, category, qualified_range, case.case_id, reference_hz
    )
    if z.status == MISSED:
        failures.append(CASE_SPLIT_PASSBAND if SPLIT_PASSBAND in z.reasons else CASE_PASSBAND_MOVED)
    elif z.status == NOT_CHECKED:
        if NOT_CONVERGED in z.reasons:
            not_checked.append(CASE_UNRESOLVED)
        elif SPLIT_OUTSIDE_QUALIFIED_RANGE in z.reasons:
            not_checked.append(CASE_SPLIT_OUTSIDE)
        else:
            not_checked.append(CASE_LANDMARK_NOT_MEASURED)
    mask = case_mask(case, result, qualified_range)
    if mask is not None:
        if mask.status == MISSED:
            failures.append(CASE_MASK_MISSED)
        elif mask.status == NOT_CHECKED and CASE_UNRESOLVED not in not_checked:
            not_checked.append(CASE_MASK_NOT_CHECKED)
    status = MISSED if failures else NOT_CHECKED if not_checked else MET
    return CaseLimits(case.case_id, status, tuple(failures), tuple(not_checked), z, mask)


@dataclass(frozen=True)
class BuildLimits:
    """Every case of a build judged against the build limits, in case order."""

    cases: tuple[CaseLimits, ...]

    def count(self, code: str) -> int:
        """The cases of ``code`` within their class (a failure, or a check not run)."""
        if code in CASE_FAILURES:
            return sum(case.status == MISSED and code in case.failures for case in self.cases)
        return sum(case.status == NOT_CHECKED and code in case.not_checked for case in self.cases)

    def cases_of(self, code: str) -> tuple[CaseLimits, ...]:
        if code in CASE_FAILURES:
            return tuple(c for c in self.cases if c.status == MISSED and code in c.failures)
        return tuple(c for c in self.cases if c.status == NOT_CHECKED and code in c.not_checked)

    @property
    def z_limiting(self) -> CaseLimits | None:
        """The case whose landmark moved the most, of those measured against Z."""
        measured = [case for case in self.cases if case.z.largest_fraction is not None]
        return max(measured, key=lambda case: case.z.largest_fraction, default=None)

    @property
    def mask_limiting(self) -> CaseLimits | None:
        """The case closest to (or furthest past) the mask, of those judged against it."""
        judged = [
            case for case in self.cases if case.mask is not None and case.mask.margin_db is not None
        ]
        return min(judged, key=lambda case: case.mask.margin_db, default=None)


def build_limits(analysis: BuildAnalysisResult, result: Mapping) -> BuildLimits:
    """Every case of ``analysis`` judged against the build limits."""
    reference = None if analysis.category == "bandpass" else ladder_reference(analysis)
    return BuildLimits(
        tuple(
            case_limits(case, result, analysis.category, analysis.qualified_range_hz, reference)
            for case in analysis.cases
        )
    )
