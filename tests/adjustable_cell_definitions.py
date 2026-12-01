"""The coupling-limited and end-limited cell definitions of spec sections 6 and 8, as test helpers.

A band-pass cell is **coupling-limited** when its fixed-T build (its command with
``--coupler-parts tee``, so every coupler between resonators is a fixed capacitor T where one
fits) fails Z or X_CK, and the same build with every inter-resonator coupler held at its
nominal value (every other part at its case value) meets them: every case meets Z, and every
held coupler's nominal error (its parts at nominal, the junction or pair stray at its entered
value) is within X_CK. It is **end-limited** when its own build fails X_end or Z, and holding
the end parts at nominal meets them: every case meets Z, and every held end's nominal
external-Q error is within X_end. A build *meets Z* when every case is measured and meets it; it
*fails Z* when a case misses it.

Z (spec section 13, band-pass): a case misses Z when an edge is displaced by more than Z, or its
bandwidth is off by more than Z, with Z ten percent of the reference bandwidth and the reference
the design's own edges (the requested ones, or a preset's calculated half-power landmarks; the
result's ``f_low``, ``f_high`` and ``bw`` hold them in both cases). A split passband misses Z. A
case is *not checked* when its measurement did not converge, an edge lies at the end of the sweep
or outside the qualified range, or it has no edges. Each case is judged after retuning its
trimmers when it has any. This module computes Z on its own, so it is an independent check of
the product's ``build_limits``.

Holding parts at nominal re-runs the build's own cases (``case_factors``) with the held parts'
factors set to one, then retunes and measures each case as the build does.
"""

from __future__ import annotations

import sys
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction
from unittest import mock

from filter_lib.cli import main as cli_main
from filter_lib.design import DesignRequest, design
from filter_lib.design.design_result import DesignResult
from filter_lib.shared.build_response import measure_circuit
from filter_lib.shared.build_types import BuildConfig, CircuitMeasurement
from filter_lib.shared.end_coupling import end_coupler_of
from filter_lib.shared.tank_tuning import tune
from filter_lib.shared.tolerance_screening import case_factors, perturb_circuit, screened_elements

Z_FRACTION = 0.1
X_CK = Fraction(1, 10)
X_END = Fraction(1, 5)

MET = "met"
MISSED = "missed"
NOT_CHECKED = "not_checked"


@dataclass(frozen=True)
class CaseZ:
    """One case's Z outcome and the figures it rests on (hertz)."""

    case_id: str
    status: str
    low_shift_hz: float | None = None
    high_shift_hz: float | None = None
    bandwidth_error_hz: float | None = None


def z_outcome(
    measurement: CircuitMeasurement,
    result: dict,
    qualified_range: tuple[float, float] | None,
    case_id: str = "",
) -> CaseZ:
    """The Z outcome of one measured case against the design's reference edges.

    A split misses when two of its ranges, measured from a qualified reference peak, reach into
    the qualified frequencies; a split shown only beyond them is not checked.
    """
    split = len(measurement.threshold_regions) > 1
    if split and (measurement.measurement_converged or measurement.split_held):
        return CaseZ(
            case_id, MISSED if _split_inside(measurement, qualified_range) else NOT_CHECKED
        )
    if not measurement.measurement_converged or measurement.at_grid_edge:
        return CaseZ(case_id, NOT_CHECKED)
    low, high = measurement.f_low, measurement.f_high
    if low is None or high is None:
        return CaseZ(case_id, NOT_CHECKED)
    if qualified_range is not None and not (
        qualified_range[0] <= low and high <= qualified_range[1]
    ):
        return CaseZ(case_id, NOT_CHECKED)
    reference_low, reference_high = float(result["f_low"]), float(result["f_high"])
    reference_bw = float(result["bw"])
    limit = Z_FRACTION * reference_bw
    low_shift = low - reference_low
    high_shift = high - reference_high
    bw_error = (high - low) - reference_bw
    within = all(abs(value) <= limit for value in (low_shift, high_shift, bw_error))
    return CaseZ(case_id, MET if within else MISSED, low_shift, high_shift, bw_error)


def _split_inside(measurement: CircuitMeasurement, qualified_range) -> bool:
    if qualified_range is None:
        return True
    low, high = qualified_range
    peak = measurement.reference_peak_frequency_hz
    if peak is None or not low <= peak <= high:
        return False
    reaching = [
        (start is None or start <= high) and (end is None or end >= low)
        for start, end in measurement.threshold_regions
    ]
    return sum(reaching) > 1


def _judged(case) -> CircuitMeasurement:
    return case.tuning.measurement if case.tuning is not None else case.measurement


def _clamped(case_z: CaseZ) -> CaseZ:
    """A case with a trimmer clamped at a stop never meets Z (spec section 13)."""
    return CaseZ(case_z.case_id, MISSED, *_shifts(case_z))


def _shifts(case_z: CaseZ) -> tuple:
    return case_z.low_shift_hz, case_z.high_shift_hz, case_z.bandwidth_error_hz


def build_z(outcome: DesignResult) -> tuple[CaseZ, ...]:
    """Every case of the design's own build, judged against Z (a clamped trimmer misses)."""
    build = outcome.build_analysis
    assert build is not None, "the design has no build"
    judged = []
    for case in build.cases:
        found = z_outcome(_judged(case), outcome.result, build.qualified_range_hz, case.case_id)
        if case.tuning is not None and not all(s.in_range for s in case.tuning.settings):
            found = _clamped(found)
        judged.append(found)
    return tuple(judged)


def held_build_z(outcome: DesignResult, hold) -> tuple[CaseZ, ...]:
    """The design's build with every part whose logical name ``hold`` accepts held at nominal.

    ``hold`` is a predicate on a circuit element (its logical name decides).
    """
    build = outcome.build_analysis
    assert build is not None, "the design has no build"
    nominal = build.nominal_realization
    circuit = nominal.circuit
    result, category = outcome.result, outcome.category
    from filter_lib.shared.build_response import build_frequency_grid

    freqs = build_frequency_grid(result, category, build.config.grid_points)
    source, load = build.source_resistance_ohm, build.load_resistance_ohm
    held_names = {element.name for element in circuit.elements if hold(element)}
    judged = []
    for case_id, factors in case_factors(screened_elements(circuit), build.config):
        factors = tuple((name, 1.0 if name in held_names else value) for name, value in factors)
        perturbed = perturb_circuit(circuit, factors)
        settings = ()
        if nominal.tuning is not None:
            perturbed, settings = tune(perturbed, nominal.tuning)
        measurement = measure_circuit(
            perturbed,
            result,
            category,
            freqs,
            source,
            load,
            build.passband_top_hz,
            build.peak_range_hz,
        )
        found = z_outcome(measurement, result, build.qualified_range_hz, case_id)
        if not all(setting.in_range for setting in settings):
            found = _clamped(found)
        judged.append(found)
    return tuple(judged)


def is_inter_resonator_coupler(element) -> bool:
    return (element.logical_name or element.name).startswith("CK")


def is_end_part(element) -> bool:
    return end_coupler_of(element.logical_name or element.name) is not None


def meets_z(cases: Iterable[CaseZ]) -> bool:
    return all(case.status == MET for case in cases)


def fails_z(cases: Iterable[CaseZ]) -> bool:
    return any(case.status == MISSED for case in cases)


def fails_x_ck(outcome: DesignResult) -> bool:
    """Some inter-resonator coupler with parts may be off by more than X_CK."""
    return any(
        coupler.worst_case is not None and coupler.worst_case > X_CK
        for coupler in outcome.parts.couplers.values()
    )


def fails_x_end(outcome: DesignResult) -> bool:
    """Some end with parts may set its external Q off by more than X_end."""
    return any(
        end.worst_case is not None and end.worst_case > X_END for end in outcome.parts.ends.values()
    )


def _pf(value_f: float) -> float:
    return value_f * 1e12


def held_coupler_errors(outcome: DesignResult) -> dict[str, float]:
    """Each inter-resonator coupler's error with its parts at nominal (relative to its
    calculated value): a T's ``a^2 / (2a + b + stray)``, a direct part's sum plus the pair
    stray. A coupler with no part has none."""
    parts = outcome.parts
    stray = parts.match_policy.stray_capacitance_f
    errors = {}
    for name, coupler in parts.couplers.items():
        target = coupler.target_f
        if coupler.kind == "tee":
            arm, shunt = coupler.tee.arm_f, coupler.tee.shunt_f
            value = arm * arm / (2 * arm + shunt + stray)
        elif coupler.kind == "adjustable-tee":
            value = target
        else:
            selected = parts.capacitor(name).selected_components
            if selected is None:
                continue
            value = sum(selected) + (stray if len(selected) > 1 else 0.0)
        errors[name] = abs(value / target - 1.0)
    return errors


def held_end_errors(outcome: DesignResult) -> dict[str, float]:
    """Each end's external-Q error with its parts at nominal, from its lossless conductance at
    the tank frequency through the design's port resistance (a series end ``c^2/(1+(wRc)^2)``,
    a tapped end ``a^2/(h^2+(a+b)^2)``). An end with no part has none."""
    import math

    result = outcome.result
    parts = outcome.parts
    omega = 2 * math.pi * float(result.get("f_tank_hz") or result["f0"])
    resistance = float(result["z0"])
    h = 1.0 / (omega * resistance)
    stray = parts.match_policy.stray_capacitance_f

    def series(c: float) -> float:
        return c * c / (1.0 + (omega * resistance * c) ** 2)

    def tapped(a: float, b: float) -> float:
        return a * a / (h * h + (a + b) ** 2)

    errors = {}
    for name, end in parts.ends.items():
        if end.kind == "series":
            selected = parts.capacitor(name).selected_components
            if selected is None:
                continue
            value = sum(selected) + (stray if len(selected) > 1 else 0.0)
            errors[name] = abs(series(end.target_f) / series(value) - 1.0)
        elif end.adjustable is not None:
            errors[name] = 0.0
        elif end.tapped is not None:
            goal = tapped(end.target_f, end.shunt_target_f)
            errors[name] = abs(goal / tapped(end.tapped.series_f, end.tapped.shunt_f) - 1.0)
    return errors


@dataclass(frozen=True)
class CellClass:
    """A cell's classification and the facts it rests on (``tee_*``: its fixed-T build)."""

    fails_x_ck: bool
    fails_x_end: bool
    tee_fails_z: bool
    own_fails_z: bool
    couplers_held_meet_z: bool
    couplers_held_within_x_ck: bool
    ends_held_meet_z: bool
    ends_held_within_x_end: bool

    @property
    def coupling_limited(self) -> bool:
        return (
            (self.fails_x_ck or self.tee_fails_z)
            and self.couplers_held_meet_z
            and self.couplers_held_within_x_ck
        )

    @property
    def end_limited(self) -> bool:
        return (
            (self.fails_x_end or self.own_fails_z)
            and self.ends_held_meet_z
            and self.ends_held_within_x_end
        )


def classify(argv: list[str]) -> CellClass:
    """Classify the band-pass cell whose command is ``argv`` (its builds are run here)."""
    tee = built([*argv, "--coupler-parts", "tee"])
    own = built(argv)
    return CellClass(
        fails_x_ck=fails_x_ck(tee),
        fails_x_end=fails_x_end(own),
        tee_fails_z=fails_z(build_z(tee)),
        own_fails_z=fails_z(build_z(own)),
        couplers_held_meet_z=meets_z(held_build_z(tee, is_inter_resonator_coupler)),
        couplers_held_within_x_ck=all(error <= X_CK for error in held_coupler_errors(tee).values()),
        ends_held_meet_z=meets_z(held_build_z(own, is_end_part)),
        ends_held_within_x_end=all(error <= X_END for error in held_end_errors(own).values()),
    )


class _Captured(Exception):
    def __init__(self, request: DesignRequest) -> None:
        self.request = request


def request_for(argv: list[str]) -> DesignRequest:
    """The design request the CLI makes for ``argv`` (without running it)."""

    def capture(request: DesignRequest):
        raise _Captured(request)

    with mock.patch("filter_lib.cli.bandpass_cmd.design", capture):
        try:
            with mock.patch.object(sys, "argv", ["filter-calc", *argv]):
                cli_main()
        except _Captured as captured:
            return captured.request
    raise AssertionError(f"the CLI made no design request for {argv}")


def built(argv: list[str], config: BuildConfig | None = None) -> DesignResult:
    """The cell designed with its build (``--sim-build`` is added when missing)."""
    if "--sim-build" not in argv:
        argv = [*argv, "--sim-build"]
    request = request_for(argv)
    if config is not None:
        from dataclasses import replace

        request = replace(request, realization=config)
    return design(request)


@dataclass(frozen=True)
class AdjustableRun:
    """A cell built with adjustable options: its design, each case's Z and whether every
    trimmer of the case reached its setting."""

    outcome: DesignResult
    cases: tuple[CaseZ, ...]
    reached: tuple[bool, ...]

    @property
    def reachable(self) -> tuple[CaseZ, ...]:
        return tuple(case for case, ok in zip(self.cases, self.reached) if ok)


def adjustable_run(argv: list[str], extra: list[str]) -> AdjustableRun:
    """The cell's command with ``extra`` (the adjustable options) and its build."""
    outcome = built([*argv, *extra])
    build = outcome.build_analysis
    reached = tuple(case.tuning is None or case.tuning.all_in_range for case in build.cases)
    return AdjustableRun(outcome, build_z(outcome), reached)
