"""Independent build-level outcomes of a matrix cell (spec section 13, phase 10).

Each build case is rebuilt here from the build's own case factors (perturbed, then retuned when
the build has trimmers, as the build does) and judged against the build limits with this
module's own landmark searches:

- **Z, band-pass:** an edge displaced by more than Z, or the bandwidth off by more than Z, with
  Z ten percent of the reference bandwidth and the reference the design's own edges (the
  requested ones, or a preset's calculated half-power landmarks).
- **Z, ladders** (plan decision PD28): the case's half-power cutoff displaced by more than ten
  percent of the calculated design's own half-power cutoff, which this module measures on the
  exact circuit itself (a dense log sweep about the cutoff, its highest gain as the peak, the
  outermost crossing 3.0103 dB below it, then bisection), for every family.
- **Preset mask per built case:** over the sourced band, the lowest gain (a dense sweep with
  every sampled minimum refined) must be at least the case's reference peak less the passband
  limit (no allowance).

Every case is classified exactly once: a **failure** when its trimmer had to be clamped, its
passband splits within the qualified frequencies, its landmark misses Z or it misses the mask;
otherwise **not checked** when its measurement did not converge, its split shows only beyond the
qualified frequencies, its landmark could not be measured (none, at the sweep's end, or outside
the qualified range) or its mask could not be judged; otherwise **met**. The record counts the
cases of each reason within their class, and names the limiting case of Z and of the mask.

The case measurement itself (the half-power regions, the reference peak, convergence) is the
build's existing ``measure_circuit``, as ``tests/adjustable_cell_definitions.py`` uses it; the
ripple edge, the mask minimum and the classification are this module's own.
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from unittest import mock

from filter_lib.cli import main as cli_main
from filter_lib.design import DesignRequest, design
from filter_lib.design.design_result import DesignResult
from filter_lib.shared.build_response import build_frequency_grid, measure_circuit
from filter_lib.shared.nodal_solver import make_transducer_gain_evaluator
from filter_lib.shared.tank_tuning import tune
from filter_lib.shared.tolerance_screening import case_factors, perturb_circuit, screened_elements

Z_FRACTION = 0.1
_EDGE_POINTS = 4001
_MASK_POINTS = 2001

FAILURES = ("trimmer_out_of_range", "split_passband", "passband_moved", "built_mask_missed")
NOT_CHECKED = (
    "unresolved_cases",
    "split_outside_qualified_range",
    "landmark_not_measured",
    "built_mask_not_checked",
)


class _Captured(Exception):
    def __init__(self, request: DesignRequest) -> None:
        self.request = request


def request_for(argv: list[str]) -> DesignRequest:
    """The design request the CLI makes for ``argv`` (without running it)."""

    def capture(request: DesignRequest):
        raise _Captured(request)

    with (
        mock.patch("filter_lib.cli.bandpass_cmd.design", capture),
        mock.patch("filter_lib.cli.ladder_command.design", capture),
        mock.patch.object(sys, "argv", ["filter-calc", *argv]),
    ):
        try:
            cli_main()
        except _Captured as captured:
            return captured.request
    raise AssertionError(f"the CLI made no design request for {argv}")


def _gain_db(circuit, source: float, load: float):
    gain = make_transducer_gain_evaluator(
        circuit.n_nodes, circuit.branches(), source, load, circuit.in_node, circuit.out_node
    )
    return lambda frequency: 10 * math.log10(gain(frequency))


def _bisect(fn, low: float, high: float, level: float) -> float:
    """The crossing of ``level`` between ``low`` (above it) and ``high`` (below), or the reverse."""
    low_above = fn(low) >= level
    for _ in range(200):
        middle = (low + high) / 2
        if middle in (low, high) or high - low <= 1e-12 * high:
            break
        if (fn(middle) >= level) == low_above:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def exact_cutoff(outcome: DesignResult) -> float | None:
    """The calculated design's half-power cutoff, measured here on the exact circuit.

    Like the build's own cases (like for like): between the build's simulation ports, over the
    build's sweep (a decade either side of the cutoff), and, for a high-pass build that takes
    its peak only within its peak range (the coils' qualified range), with the peak taken
    there too, the range's ends included; the crossing is searched over the whole sweep.
    """
    from filter_lib.shared.circuit_builders import build_named_circuit

    result, category = outcome.result, outcome.category
    build = outcome.build_analysis
    circuit = build_named_circuit(result, category)
    fn = _gain_db(circuit, build.source_resistance_ohm, build.load_resistance_ohm)
    centre = float(result["freq_hz"])
    points = [centre / 10 * 100 ** (i / (_EDGE_POINTS - 1)) for i in range(_EDGE_POINTS)]
    window = build.peak_range_hz
    if window is not None:
        points = sorted({*points, *(end for end in window if points[0] <= end <= points[-1])})
    values = [fn(frequency) for frequency in points]
    eligible = [
        value
        for frequency, value in zip(points, values)
        if window is None or window[0] <= frequency <= window[1]
    ]
    level = max(eligible) - 10 * math.log10(2)
    above = [index for index, value in enumerate(values) if value >= level]
    if category == "lowpass":
        last = above[-1]
        if last == len(points) - 1:
            return None
        return _bisect(fn, points[last], points[last + 1], level)
    first = above[0]
    if first == 0:
        return None
    return _bisect(fn, points[first - 1], points[first], level)


def _golden_minimum(fn, low: float, high: float) -> tuple[float, float]:
    ratio = (math.sqrt(5) - 1) / 2
    a, b = high - ratio * (high - low), low + ratio * (high - low)
    fa, fb = fn(a), fn(b)
    for _ in range(80):
        if high - low <= 1e-10 * high:
            break
        if fa < fb:
            high, b, fb = b, a, fa
            a = high - ratio * (high - low)
            fa = fn(a)
        else:
            low, a, fa = a, b, fb
            b = low + ratio * (high - low)
            fb = fn(b)
    return (fa, a) if fa <= fb else (fb, b)


def band_minimum(fn, low: float, high: float) -> tuple[float, float]:
    """The lowest gain over ``[low, high]`` and where it is."""
    points = [low + (high - low) * i / (_MASK_POINTS - 1) for i in range(_MASK_POINTS)]
    points[-1] = high
    values = [fn(frequency) for frequency in points]
    best = min(zip(values, points))
    for i in range(1, len(points) - 1):
        if values[i] <= values[i - 1] and values[i] <= values[i + 1]:
            best = min(best, _golden_minimum(fn, points[i - 1], points[i + 1]))
    return best


@dataclass(frozen=True)
class CaseOutcome:
    case_id: str
    status: str
    failures: tuple[str, ...]
    not_checked: tuple[str, ...]
    z_fraction: float | None = None
    mask_margin_db: float | None = None


def _qualified(value: float | None, qualified: tuple[float, float] | None) -> bool:
    return value is not None and (qualified is None or qualified[0] <= value <= qualified[1])


def _shown_inside(measurement, qualified) -> bool:
    if qualified is None:
        return True
    low, high = qualified
    peak = measurement.reference_peak_frequency_hz
    if peak is None or not low <= peak <= high:
        return False
    inside = sum(
        (start is None or start <= high) and (end is None or end >= low)
        for start, end in measurement.threshold_regions
    )
    return inside > 1


def _z(outcome: DesignResult, measurement, fn) -> tuple[str, float | None]:
    """``(status, fraction)``: ``met``, ``missed`` or ``not_measured`` and the largest shift."""
    result, category = outcome.result, outcome.category
    qualified = outcome.build_analysis.qualified_range_hz
    if measurement.at_grid_edge or not _qualified(
        measurement.reference_peak_frequency_hz, qualified
    ):
        return "not_measured", None
    if category == "bandpass":
        low, high = measurement.f_low, measurement.f_high
        if not (_qualified(low, qualified) and _qualified(high, qualified)):
            return "not_measured", None
        reference_low, reference_high = float(result["f_low"]), float(result["f_high"])
        bandwidth = float(result["bw"])
        shifts = (low - reference_low, high - reference_high, (high - low) - bandwidth)
        fraction = max(abs(shift) for shift in shifts) / bandwidth
    else:
        edge = measurement.ladder_cutoff(category)
        reference = exact_cutoff(outcome)
        if edge is None or reference is None or not _qualified(edge, qualified):
            return "not_measured", None
        fraction = abs(edge - reference) / reference
    return ("missed" if fraction > Z_FRACTION else "met"), fraction


def _mask(outcome: DesignResult, measurement, fn) -> tuple[str, float | None]:
    """``(status, margin)``: the preset mask over the sourced band for one case, if a preset."""
    preset = outcome.result.get("band_preset")
    if preset is None:
        return "none", None
    qualified = outcome.build_analysis.qualified_range_hz
    low, high = preset["band_hz"]
    if (
        not measurement.measurement_converged
        or not _qualified(measurement.reference_peak_frequency_hz, qualified)
        or not (_qualified(low, qualified) and _qualified(high, qualified))
    ):
        return "not_checked", None
    level = measurement.reference_peak_gain_db - float(preset["passband_limit_db"])
    minimum, _where = band_minimum(fn, low, high)
    margin = minimum - level
    return ("missed" if margin < 0 else "met"), margin


def judged_cases(outcome: DesignResult):
    """Each case of the build, rebuilt: ``(case_id, circuit, settings, measurement)``."""
    build = outcome.build_analysis
    nominal = build.nominal_realization
    result, category = outcome.result, outcome.category
    freqs = build_frequency_grid(result, category, build.config.grid_points)
    for case_id, factors in case_factors(screened_elements(nominal.circuit), build.config):
        circuit = perturb_circuit(nominal.circuit, factors)
        settings = ()
        if nominal.tuning is not None:
            if case_id == "nominal":
                settings = nominal.trimmer_settings
            else:
                circuit, settings = tune(circuit, nominal.tuning)
        measurement = measure_circuit(
            circuit,
            result,
            category,
            freqs,
            build.source_resistance_ohm,
            build.load_resistance_ohm,
            build.passband_top_hz,
            build.peak_range_hz,
        )
        yield case_id, circuit, settings, measurement


def classify_case(outcome: DesignResult, case_id, circuit, settings, measurement) -> CaseOutcome:
    build = outcome.build_analysis
    fn = _gain_db(circuit, build.source_resistance_ohm, build.load_resistance_ohm)
    failures: list[str] = []
    not_checked: list[str] = []
    if not all(setting.in_range for setting in settings):
        failures.append("trimmer_out_of_range")
    split = len(measurement.threshold_regions) > 1 and (
        measurement.measurement_converged or measurement.split_held
    )
    fraction = None
    if split:
        if _shown_inside(measurement, build.qualified_range_hz):
            failures.append("split_passband")
        else:
            not_checked.append("split_outside_qualified_range")
    elif not measurement.measurement_converged:
        not_checked.append("unresolved_cases")
    else:
        status, fraction = _z(outcome, measurement, fn)
        if status == "missed":
            failures.append("passband_moved")
        elif status == "not_measured":
            not_checked.append("landmark_not_measured")
    mask, margin = _mask(outcome, measurement, fn)
    if mask == "missed":
        failures.append("built_mask_missed")
    elif mask == "not_checked" and "unresolved_cases" not in not_checked:
        not_checked.append("built_mask_not_checked")
    status = "missed" if failures else "not_checked" if not_checked else "met"
    return CaseOutcome(case_id, status, tuple(failures), tuple(not_checked), fraction, margin)


def build_record(outcome: DesignResult, product_cases=None) -> dict:
    """The fixture's ``build`` value: the count of cases of each reason within their class, and
    the limiting case of Z (its largest shift, percent) and of the mask (its margin, dB)."""
    cases = []
    product = product_cases or outcome.build_analysis.cases
    for (case_id, circuit, settings, measurement), built in zip(judged_cases(outcome), product):
        judged = built.tuning.measurement if built.tuning is not None else built.measurement
        assert built.case_id == case_id
        assert (judged.f_low, judged.f_high) == (measurement.f_low, measurement.f_high), case_id
        cases.append(classify_case(outcome, case_id, circuit, settings, measurement))

    def count(reason: str) -> int:
        status = "missed" if reason in FAILURES else "not_checked"
        found = (
            (lambda case: case.failures) if status == "missed" else (lambda case: case.not_checked)
        )
        return sum(case.status == status and reason in found(case) for case in cases)

    # The phase 6 facts first, in their order, then the phase 10 ones.
    record = {
        "cases": len(cases),
        "split_passband_cases": count("split_passband"),
        "nominal_split": "split_passband" in cases[0].failures,
        "split_outside_qualified_range_cases": count("split_outside_qualified_range"),
        "trimmer_out_of_range_cases": count("trimmer_out_of_range"),
        "unresolved_cases": count("unresolved_cases"),
        "passband_moved_cases": count("passband_moved"),
        "landmark_not_measured_cases": count("landmark_not_measured"),
        "mask_missed_cases": count("built_mask_missed"),
        "mask_not_checked_cases": count("built_mask_not_checked"),
    }
    measured = [case for case in cases if case.z_fraction is not None]
    record["z_limiting_case"] = (
        None
        if not measured
        else {
            "case": (worst := max(measured, key=lambda case: case.z_fraction)).case_id,
            "largest_shift_pct": round(worst.z_fraction * 100, 4),
        }
    )
    if outcome.result.get("band_preset") is not None:
        judged = [case for case in cases if case.mask_margin_db is not None]
        record["mask_limiting_case"] = (
            None
            if not judged
            else {
                "case": (worst := min(judged, key=lambda case: case.mask_margin_db)).case_id,
                "margin_db": round(worst.mask_margin_db, 4),
            }
        )
    else:
        del record["mask_missed_cases"], record["mask_not_checked_cases"]
    return record


def built(argv: list[str]) -> DesignResult:
    """The cell designed with its build (``--sim-build`` is added when missing)."""
    if "--sim-build" not in argv:
        argv = [*argv, "--sim-build"]
    return design(request_for(argv))
