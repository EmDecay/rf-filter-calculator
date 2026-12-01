"""Bounded two-variable calibration for raw Top-C component designs."""

import math
from collections.abc import Callable

from ..shared.calibration_budget import CalibrationBudget
from ..shared.cancellation import CancellationCheck, raise_if_cancelled
from ..shared.response_refinement import outward_crossings
from .design_constants import (
    CALIBRATION_MAX_ITERATIONS,
    CALIBRATION_POINTS,
    CALIBRATION_TOLERANCE,
    PRESET_CALIBRATION_TOLERANCE,
    PRESET_RETRY_FINITE_STEP,
)
from .passband_measurement import _deviation_grid, measure_netlist_passband, netlist_gain_db
from .tapped_end import DividerInfeasible, no_exact_tapped_message
from .top_c_synthesis import (
    SERIES_ENDS,
    BandpassResult,
    _synthesize_top_c_raw,
    tapped_existence_condition,
)

_Residual = tuple[float, float]
_Evaluator = Callable[[float, float], tuple[BandpassResult, _Residual]]


class CalibrationInfeasible(Exception):  # noqa: N818 - a design-level outcome
    """The design itself cannot be calibrated, judged at the start or at the converged point.

    Not a ``ValueError``: the step search rejects a step on a ``ValueError`` (an inadmissible
    probe), so a design-level failure raised from inside a probe still reaches the caller.
    The message is the plain text for users.
    """


class TappedEndInfeasible(CalibrationInfeasible):
    """A tapped end fails the existence test at the calibration's start or converged point.

    ``condition`` is the failed condition (``tapped_end``); the message is the plain "no
    exact tapped design" text. A probe that crosses the existence boundary mid-solve raises
    ``DividerInfeasible`` instead, a ``ValueError`` the step search rejects.
    """

    def __init__(self, condition: int) -> None:
        super().__init__(no_exact_tapped_message(condition))
        self.condition = condition


def judge_tapped_existence(candidate: BandpassResult) -> None:
    """Raise ``TappedEndInfeasible`` when a tapped end of ``candidate`` fails the existence
    test (a converged point is judged as the start is)."""
    condition = tapped_existence_condition(candidate)
    if condition is not None:
        raise TappedEndInfeasible(condition)


class TopCCalibrationError(ValueError):
    """The solver could not place both -3 dB edges; the message names the solver reason.

    ``calculate_bandpass_filter`` replaces it with :func:`calibration_failure_message`
    and chains this error as ``__cause__``, so developers keep the specific reason
    while users see one plain message.
    """


def calibration_failure_message(filter_type: str) -> str:
    """User message for a design whose -3 dB edges could not be placed.

    In the maintained matrix and a wider scan (0.5% to 40% fractional bandwidth), this
    happens only for Chebyshev with ripple of 2.9 dB or more, and a smaller ripple
    fixed every such case; fewer resonators or a wider bandwidth did not reliably help.
    """
    if filter_type == "chebyshev":
        return (
            "Could not place both -3 dB edges where requested for this ripple, resonator "
            "count and bandwidth. Try a smaller ripple: with ripple near 3 dB the passband "
            "dips almost to -3 dB, so the edges are hard to place."
        )
    return (
        "Could not place both -3 dB edges where requested for this response type, "
        "resonator count and bandwidth. Try a different bandwidth or number of resonators."
    )


def _jacobian_columns(
    evaluate: _Evaluator,
    coordinates: list[float],
    residual: _Residual,
    finite_step: float = 1e-3,
) -> list[_Residual]:
    """Estimate bounded-solver Jacobian columns with a feasible one-sided step."""
    columns: list[_Residual] = []
    for axis in range(2):
        perturbed = coordinates.copy()
        perturbed[axis] += finite_step
        try:
            _candidate, trial_residual = evaluate(*perturbed)
            derivative = tuple(
                (trial - base) / finite_step for trial, base in zip(trial_residual, residual)
            )
        except ValueError:
            perturbed[axis] = coordinates[axis] - finite_step
            try:
                _candidate, trial_residual = evaluate(*perturbed)
            except ValueError as exc:
                # Both one-sided probes are inadmissible: a solver failure, never a bare error.
                raise TopCCalibrationError(
                    "Top-C calibration could not probe either side of the current point"
                ) from exc
            derivative = tuple(
                (base - trial) / finite_step for trial, base in zip(trial_residual, residual)
            )
        columns.append(derivative)
    return columns


def _newton_step(columns: list[_Residual], residual: _Residual) -> list[float]:
    """Solve the two-by-two Newton system and clamp both log-coordinate steps."""
    a, c = columns[0]
    b, d = columns[1]
    determinant = a * d - b * c
    if not math.isfinite(determinant) or abs(determinant) < 1e-8:
        raise TopCCalibrationError("Top-C calibration Jacobian is singular")
    step = [
        (-d * residual[0] + b * residual[1]) / determinant,
        (c * residual[0] - a * residual[1]) / determinant,
    ]
    return [max(-0.25, min(0.25, value)) for value in step]


def _reducing_step(
    evaluate: _Evaluator,
    coordinates: list[float],
    residual: _Residual,
    step: list[float],
) -> tuple[list[float], BandpassResult, _Residual]:
    """Backtrack until the maximum edge residual decreases."""
    base_norm = max(abs(value) for value in residual)
    scale = 1.0
    for _attempt in range(9):
        trial_coordinates = [
            coordinate + scale * delta for coordinate, delta in zip(coordinates, step)
        ]
        try:
            candidate, trial_residual = evaluate(*trial_coordinates)
        except ValueError:
            scale /= 2.0
            continue
        if max(abs(value) for value in trial_residual) < base_norm:
            return trial_coordinates, candidate, trial_residual
        scale /= 2.0
    raise TopCCalibrationError("Top-C calibration could not find a reducing bounded step")


def _solve(
    evaluate: _Evaluator,
    coordinates: list[float],
    tolerance: float,
    failure: str,
    finite_step: float = 1e-3,
) -> tuple[BandpassResult, int, list[float]]:
    """Run the bounded log-Newton solve from ``coordinates`` until the residual is within
    ``tolerance``; return the candidate, the iteration count and the final coordinates.
    ``finite_step`` is the log-coordinate step of the finite-difference Jacobian."""
    try:
        candidate, residual = evaluate(*coordinates)
    except DividerInfeasible as exc:
        # The start is judged, not probed: a tapped end with no exact design is the
        # design's outcome, never a rejected step.
        raise TappedEndInfeasible(exc.condition) from exc
    iterations = 0
    while max(abs(value) for value in residual) > tolerance:
        if iterations >= CALIBRATION_MAX_ITERATIONS:
            raise TopCCalibrationError(failure)
        columns = _jacobian_columns(evaluate, coordinates, residual, finite_step)
        step = _newton_step(columns, residual)
        coordinates, candidate, residual = _reducing_step(evaluate, coordinates, residual, step)
        iterations += 1
    return candidate, iterations, coordinates


def _calibrate_top_c(
    target_f0: float,
    target_bw: float,
    target_f_low: float,
    target_f_high: float,
    initial_fbw_synth: float,
    z0: float,
    n_resonators: int,
    g_values: list[float],
    resonator_impedance: float | None,
    resonator_inductance: float | None,
    should_cancel: CancellationCheck | None = None,
    budget: CalibrationBudget | None = None,
    *,
    end_kinds: tuple[str, str] = SERIES_ENDS,
    start: tuple[float, float] | None = None,
) -> tuple[BandpassResult, int, tuple[float, float]]:
    """Calibrate tank frequency and prototype FBW to both requested skirts.

    ``should_cancel`` is polled before each circuit evaluation (the unit of work);
    ``DesignCancelled`` is not a ``ValueError``, so the step search never swallows it.
    ``budget`` is the design's calibration budget; this calibration spends one unit.
    ``end_kinds`` freezes each end as series or tapped; a tapped end is judged by the
    existence test at ``start`` (log tank frequency and log prototype bandwidth; by default
    the requested centre and ``initial_fbw_synth``) and at the converged point
    (``TappedEndInfeasible``). Returns the candidate, the iteration count and the final
    coordinates.
    """
    if budget is not None:
        budget.spend()

    def evaluate(log_f_tank: float, log_fbw: float) -> tuple[BandpassResult, _Residual]:
        raise_if_cancelled(should_cancel)
        candidate = _synthesize_top_c_raw(
            math.exp(log_f_tank),
            math.exp(log_fbw),
            z0,
            n_resonators,
            g_values,
            resonator_impedance,
            resonator_inductance,
            end_kinds,
        )
        measurement = measure_netlist_passband(
            candidate, target_f0, target_bw, points=CALIBRATION_POINTS
        )
        residual = (
            math.log(measurement["f_low"] / target_f_low),
            math.log(measurement["f_high"] / target_f_high),
        )
        return candidate, residual

    first = [math.log(target_f0), math.log(initial_fbw_synth)] if start is None else list(start)
    candidate, iterations, coordinates = _solve(
        evaluate,
        first,
        CALIBRATION_TOLERANCE,
        "Top-C calibration did not converge on both requested -3 dB edges",
    )
    judge_tapped_existence(candidate)
    return candidate, iterations, (coordinates[0], coordinates[1])


def calibrate_level_crossings(
    targets_hz: tuple[float, float],
    level_db: float,
    grid_hz: tuple[float, float],
    start: tuple[float, float],
    z0: float,
    n_resonators: int,
    g_values: list[float],
    resonator_impedance: float | None,
    resonator_inductance: float | None,
    should_cancel: CancellationCheck | None = None,
    budget: CalibrationBudget | None = None,
    *,
    end_kinds: tuple[str, str] = SERIES_ENDS,
) -> tuple[BandpassResult, int, tuple[float, float]]:
    """Calibrate the two outward crossings of ``level_db`` onto ``targets_hz``.

    A band preset's calibration: the same bounded solve as the -3 dB one, but each probe's
    residual is where its response crosses ``level_db`` (absolute, 0 dB is full transmission)
    on each skirt (``response_refinement.outward_crossings``), measured on a sweep uniform in
    band-pass deviation about ``grid_hz`` (centre, bandwidth). ``start`` is the log tank
    frequency and log prototype bandwidth to start from (a remedy reuses the previous
    solution's coordinates, never its targets). A probe whose crossing is not bracketed on
    its skirt, or whose slope does not fall outward, is a rejected step. A solve that does
    not converge is retried once with a finer derivative step. Returns the candidate, the
    iteration count and the final coordinates. ``end_kinds`` freezes the ends, as for
    ``_calibrate_top_c``.
    """
    if budget is not None:
        budget.spend()
    target_low, target_high = targets_hz
    grid_center, grid_bw = grid_hz
    freqs = _deviation_grid(grid_center, grid_bw, CALIBRATION_POINTS)

    def evaluate(log_f_tank: float, log_fbw: float) -> tuple[BandpassResult, _Residual]:
        raise_if_cancelled(should_cancel)
        candidate = _synthesize_top_c_raw(
            math.exp(log_f_tank),
            math.exp(log_fbw),
            z0,
            n_resonators,
            g_values,
            resonator_impedance,
            resonator_inductance,
            end_kinds,
        )
        gain_db = netlist_gain_db(candidate, should_cancel)
        low, high = outward_crossings(gain_db, freqs, level_db, values=gain_db.sweep(freqs))
        return candidate, (math.log(low / target_low), math.log(high / target_high))

    failure = "Top-C calibration did not converge on both mask edges"
    try:
        candidate, iterations, coordinates = _solve(
            evaluate, list(start), PRESET_CALIBRATION_TOLERANCE, failure
        )
    except TopCCalibrationError:
        # A narrow, steep design can defeat the standard derivative step: one retry from the
        # same start with a finer step. It is a second solve, so it spends a second unit.
        if budget is not None:
            budget.spend()
        candidate, iterations, coordinates = _solve(
            evaluate,
            list(start),
            PRESET_CALIBRATION_TOLERANCE,
            failure,
            finite_step=PRESET_RETRY_FINITE_STEP,
        )
    judge_tapped_existence(candidate)
    return candidate, iterations, (coordinates[0], coordinates[1])
