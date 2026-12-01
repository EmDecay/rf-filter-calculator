"""High-level orchestration for calibrated Top-C bandpass designs."""

import math

from ..design.preset_targets import prototype_fbw, prototype_half_power_fbw
from ..shared.band_presets import (
    PASSBAND_REFERENCE_DB,
    band_preset,
    passband_limit_db,
    preset_record,
)
from ..shared.calibration_budget import CalibrationBudget, CalibrationLimitReached
from ..shared.cancellation import (
    CancellationCheck,
    raise_if_cancelled,
    require_cancellation_check,
)
from ..shared.cli_aliases import DEFAULT_RIPPLE_DB
from ..shared.end_coupling import (
    AUTO_TAPPED_BELOW_F,
    DEFAULT_END_COUPLING,
    END_SERIES,
    END_TAPPED,
    INPUT,
    OUTPUT,
    end_kind,
    require_end_coupling,
    synthesis_end_coupling,
)
from ..shared.numeric import positive_geometric_mean, require_positive_finite
from ..shared.response_refinement import refine_response
from .coupling_math import TankTooLowError, require_end_coupling_resonator
from .design_constants import LANDMARK_POINTS, THREE_DB_DOWN, VALIDATION_POINTS
from .design_result import (
    _finalize_validation,
    _parameter_fields,
    _quality_fields,
    _validation_warnings,
)
from .g_values import get_g_values
from .ideal_response import chebyshev_3db_deviation
from .input_validation import BANDWIDTH_NOT_BELOW_CENTER, _validate_inputs
from .model_diagnostics import model_diagnostics
from .numeric_validation import _validate_chebyshev_ripple
from .passband_measurement import _deviation_grid, netlist_gain_db, require_resolvable_bandwidth
from .preset_containment import NO_REMEDY, search_mask
from .resonator_math import (
    _resolve_resonator_components,
    combine_resonator_q,
    compute_bandpass_3db_edges,
)
from .response_verification import response_check_status, validate_netlist_shape
from .tapped_end import (
    TAPPED_LIMIT_REASON,
    TAPPED_SOLVER_FAILED_REASON,
    DividerInfeasible,
    no_exact_tapped_reason,
    series_kept_note,
    tank_too_low_for_tap_message,
    tapped_calibration_failure_message,
)
from .top_c_calibration import (
    CalibrationInfeasible,
    TappedEndInfeasible,
    TopCCalibrationError,
    _calibrate_top_c,
    calibrate_level_crossings,
    calibration_failure_message,
)
from .top_c_synthesis import SERIES_ENDS, BandpassResult, _synthesize_top_c_raw

TAPPED_ENDS = (END_TAPPED, END_TAPPED)


def _require_resonator_for_ends(
    mode: str,
    g_values: list[float],
    fbw: float,
    z0: float,
    f0: float,
    resonator_impedance: float | None,
    resonator_inductance: float | None,
) -> None:
    """A supplied tank too low to couple the ports (``require_end_coupling_resonator``).

    A tapped end steps the port resistance up as a series end does, so the same limit holds;
    for a forced tapped design it is reported as the tapped existence test's first condition,
    keeping the tank's minimum.
    """
    try:
        require_end_coupling_resonator(
            g_values, fbw, z0, f0, resonator_impedance, resonator_inductance
        )
    except TankTooLowError as exc:
        if mode != END_TAPPED:
            raise
        raise TankTooLowError(
            tank_too_low_for_tap_message(str(exc)), exc.minimum_inductance_h
        ) from exc


def _auto_end_kinds(reference: BandpassResult) -> tuple[str, str]:
    """``auto``'s frozen decision: an end is tapped when the calibrated series reference's end
    capacitor there is below 1 pF (plan decision PD8)."""
    return tuple(
        END_TAPPED if reference[key] < AUTO_TAPPED_BELOW_F else END_SERIES
        for key in ("c_end_in", "c_end_out")
    )


def _coordinates(candidate: BandpassResult) -> tuple[float, float]:
    """A candidate's solver coordinates: log tank frequency and log prototype bandwidth."""
    return math.log(candidate["f_tank_hz"]), math.log(candidate["fbw_synth"])


class TappedCalibrationFailed(ValueError):
    """A forced tapped design whose calibration did not converge (a solver failure)."""


def _calibrate_ends(mode, calibrate, start, filter_type, requested=None):
    """Calibrate with each end's kind as ``mode`` decides; return the outcome and its record.

    ``calibrate(end_kinds, start)`` returns ``(outcome, candidate)``. ``series`` and
    ``tapped`` freeze both ends. ``auto`` calibrates the series reference first and freezes
    each end from it (``_auto_end_kinds``); only when an end is tapped does it calibrate
    again, from the reference's solution. When that tapped design has no exact design, does
    not converge or meets the calculation limit, ``auto`` keeps the reference and says why.
    A forced tapped design with no exact design raises ``TappedEndInfeasible``; one that
    does not converge raises ``TappedCalibrationFailed``.
    """
    record = {
        "requested": mode if requested is None else requested,
        "series_reference_f": None,
        "series_kept_reason": None,
    }
    if mode == END_SERIES:
        outcome, _candidate = calibrate(SERIES_ENDS, start)
        return outcome, record
    if mode == END_TAPPED:
        try:
            outcome, _candidate = calibrate(TAPPED_ENDS, start)
        except TopCCalibrationError as exc:
            raise TappedCalibrationFailed(tapped_calibration_failure_message(filter_type)) from exc
        return outcome, record
    reference, candidate = calibrate(SERIES_ENDS, start)
    record["series_reference_f"] = {
        "input": candidate["c_end_in"],
        "output": candidate["c_end_out"],
    }
    kinds = _auto_end_kinds(candidate)
    if kinds == SERIES_ENDS:
        return reference, record
    try:
        outcome, _tapped = calibrate(kinds, _coordinates(candidate))
    except TappedEndInfeasible as exc:
        reason = no_exact_tapped_reason(exc.condition)
    except CalibrationLimitReached:
        reason = TAPPED_LIMIT_REASON
    except ValueError:
        # A solver failure (``TopCCalibrationError``) or a design-level refusal of the start.
        reason = TAPPED_SOLVER_FAILED_REASON
    else:
        return outcome, record
    record["series_kept_reason"] = reason
    return reference, record


def _end_coupling_record(result: BandpassResult, record: dict) -> dict:
    """The result's ``end_coupling`` record: what was asked, each end's kind, the series
    reference ``auto`` decided from, and why ``auto`` kept series ends, if it did."""
    return {
        "requested": record["requested"],
        "input": end_kind(result, INPUT),
        "output": end_kind(result, OUTPUT),
        "series_reference_f": record["series_reference_f"],
        "series_kept_reason": record["series_kept_reason"],
    }


def _finish_result(
    result: BandpassResult,
    validation: BandpassResult,
    calibration_iterations: int,
    q_safety: float,
    qu: float | None,
    ql: float | None,
    qc: float | None,
    resonator_qu: float | None,
    *,
    preset: bool = False,
    should_cancel: CancellationCheck | None = None,
) -> None:
    """Attach validation, Q, and requested-versus-internal metadata."""
    _finalize_validation(validation, calibration_iterations, preset=preset)
    result.update(
        _quality_fields(
            f0=result["f0"],
            bw=result["bw"],
            q_safety=q_safety,
            qu=qu,
            ql=ql,
            qc=qc,
            resonator_qu=resonator_qu,
            g_values=result["g_values"],
            fbw_synth=result["fbw_synth"],
        )
    )
    result.update(
        _parameter_fields(
            result,
            f0=result["f0"],
            bw=result["bw"],
            f_low=result["f_low"],
            f_high=result["f_high"],
            fbw=result["fbw"],
            initial_fbw=result["fbw_synth_initial"],
        )
    )
    result.update(
        {
            "synthesis_validation": validation,
            "response_validation_status": response_check_status(validation),
            "warnings": _validation_warnings(
                result["fbw"], validation, result["ripple_db"], preset=preset
            ),
        }
    )
    result.update(model_diagnostics(result, should_cancel))


def calculate_bandpass_filter(
    f0: float,
    bw: float,
    z0: float,
    n_resonators: int,
    filter_type: str,
    coupling: str,
    ripple_db: float = DEFAULT_RIPPLE_DB,
    q_safety: float = 2.0,
    qu: float | None = None,
    ql: float | None = None,
    qc: float | None = None,
    resonator_impedance: float | None = None,
    resonator_inductance: float | None = None,
    should_cancel: CancellationCheck | None = None,
    budget: CalibrationBudget | None = None,
    end_coupling: str = DEFAULT_END_COUPLING,
) -> BandpassResult:
    """Calculate a calibrated Top-C bandpass filter and response validation.

    ``bw`` is the true -3 dB bandwidth for every filter family. ``qu`` is the
    complete resonator unloaded Q; alternatively ``ql`` and ``qc`` combine by
    reciprocal loss. Tank impedance or inductance may be selected independently
    of the source/load impedance. ``should_cancel`` is polled before each circuit
    evaluation of the calibration and before the response check; it raises
    ``DesignCancelled``. ``budget`` is the design's calibration budget (one unit spent per
    calibration). ``end_coupling`` is ``auto``, ``series`` or ``tapped``
    (``shared/end_coupling.py``; ``_calibrate_ends`` says how ``auto`` decides).

    Raises:
        ValueError: If inputs are invalid or the requested circuit is unrealizable.
    """
    requested = require_end_coupling(end_coupling)
    mode = synthesis_end_coupling(requested)
    _validate_inputs(f0, bw, z0, n_resonators, filter_type, coupling)
    require_positive_finite(q_safety, "q_safety")
    require_cancellation_check(should_cancel)
    resonator_qu = combine_resonator_q(qu=qu, ql=ql, qc=qc)
    _resolve_resonator_components(f0, z0, resonator_impedance, resonator_inductance)
    if filter_type == "chebyshev":
        _validate_chebyshev_ripple(ripple_db)

    fbw = bw / f0
    f_low, f_high = compute_bandpass_3db_edges(f0, bw)
    require_resolvable_bandwidth(f0, bw)
    g_values = get_g_values(filter_type, n_resonators, ripple_db)
    initial_fbw = fbw
    if filter_type == "chebyshev":
        initial_fbw = fbw / chebyshev_3db_deviation(n_resonators, ripple_db)
    _require_resonator_for_ends(
        mode, g_values, initial_fbw, z0, f0, resonator_impedance, resonator_inductance
    )

    def calibrate(end_kinds, start):
        candidate, iterations, _coordinates = _calibrate_top_c(
            f0,
            bw,
            f_low,
            f_high,
            initial_fbw,
            z0,
            n_resonators,
            g_values,
            resonator_impedance,
            resonator_inductance,
            should_cancel,
            budget,
            end_kinds=end_kinds,
            start=start,
        )
        return (candidate, iterations), candidate

    try:
        (result, calibration_iterations), ends = _calibrate_ends(
            mode, calibrate, None, filter_type, requested
        )
        result.update(
            {
                "f0": f0,
                "f_low": f_low,
                "f_high": f_high,
                "bw": bw,
                "fbw": fbw,
                "fbw_synth_initial": initial_fbw,
                "f0_synth": result["f_tank_hz"],
                "filter_type": filter_type,
                "coupling": coupling,
                "ripple_db": ripple_db if filter_type == "chebyshev" else None,
            }
        )

        raise_if_cancelled(should_cancel)
        validation = validate_netlist_shape(
            result, f0, bw, points=VALIDATION_POINTS, should_cancel=should_cancel
        )
        _finish_result(
            result,
            validation,
            calibration_iterations,
            q_safety,
            qu,
            ql,
            qc,
            resonator_qu,
            should_cancel=should_cancel,
        )
    except TappedEndInfeasible as exc:
        raise ValueError(str(exc)) from exc
    except TopCCalibrationError as exc:
        # One plain message for users; the solver's specific reason stays on __cause__.
        raise ValueError(calibration_failure_message(filter_type)) from exc
    _finish_end_coupling(result, ends)
    return result


def _finish_end_coupling(result: BandpassResult, ends: dict) -> None:
    """Record how the ends were decided, and warn when ``auto`` kept series ends."""
    result["end_coupling"] = _end_coupling_record(result, ends)
    if ends["series_kept_reason"] is not None:
        result["warnings"] = [*result["warnings"], series_kept_note(ends["series_kept_reason"])]


def preset_initialization_message(filter_type: str, half_power_fbw: float, reason: str) -> str:
    """Why a band preset's starting estimate was refused, and what to try instead.

    The estimate is the prototype scaling of spec section 14, step 1; refusing it does not
    prove that no circuit meets the mask.
    """
    remedy = _preset_remedy(filter_type)
    return (
        f"This band preset's starting estimate was refused: {reason.rstrip('.')} (an estimated "
        f"-3 dB bandwidth of {half_power_fbw * 100:.2f}% of the center frequency). That does not "
        f"prove the filter is impossible; try {remedy}."
    )


def preset_calibration_failure_message(filter_type: str) -> str:
    """User message for a band preset whose passband edges could not be placed on its mask."""
    remedy = (
        "Try a smaller ripple or a different number of resonators."
        if filter_type == "chebyshev"
        else "Try a different number of resonators."
    )
    return (
        "Could not place the passband edges on this band preset's mask for this response "
        f"type and resonator count. {remedy}"
    )


def _preset_start(
    filter_type: str,
    n_resonators: int,
    ripple_db: float,
    mask: tuple[float, float],
    limit_db: float,
    z0: float,
    resonator_impedance: float | None,
    resonator_inductance: float | None,
    end_kinds: tuple[str, str] = SERIES_ENDS,
) -> tuple[float, float, float, list[float]]:
    """Step 1: the prototype estimate, judged before any calibration.

    ``end_kinds`` are the ends the first calibration uses: a forced tapped design is judged
    by the existence test here (``TappedEndInfeasible``), ``auto``'s series reference as
    series.

    A bandwidth estimate the input checks refuse gets the plain "starting estimate"
    message. The physical checks of the starting circuit (an end tank too low to couple the
    ports, a resonator capacitor that would be negative) keep their own messages and
    types, as for a hand-entered design: the coupling advice reads ``TankTooLowError``.
    Returns the estimated half-power FBW, the -3 dB bandwidth estimate, the prototype FBW the
    calibration starts from and the g-values.
    """
    f0 = positive_geometric_mean(*mask)
    half_power_fbw = prototype_half_power_fbw(filter_type, n_resonators, ripple_db, mask, limit_db)
    start_fbw = prototype_fbw(filter_type, n_resonators, ripple_db, mask, limit_db)
    bw = half_power_fbw * f0
    try:
        if bw >= f0:
            raise ValueError(BANDWIDTH_NOT_BELOW_CENTER)
        require_resolvable_bandwidth(f0, bw)
    except ValueError as exc:
        raise CalibrationInfeasible(
            preset_initialization_message(filter_type, half_power_fbw, str(exc))
        ) from exc
    g_values = get_g_values(filter_type, n_resonators, ripple_db)
    _require_resonator_for_ends(
        END_TAPPED if end_kinds == TAPPED_ENDS else END_SERIES,
        g_values,
        start_fbw,
        z0,
        f0,
        resonator_impedance,
        resonator_inductance,
    )
    try:
        _synthesize_top_c_raw(
            f0,
            start_fbw,
            z0,
            n_resonators,
            g_values,
            resonator_impedance,
            resonator_inductance,
            end_kinds,
        )
    except DividerInfeasible as exc:
        raise TappedEndInfeasible(exc.condition) from exc
    return half_power_fbw, bw, start_fbw, g_values


def _preset_remedy(filter_type: str) -> str:
    """What to change for a preset that is too wide: only Chebyshev has a ripple to change."""
    if filter_type == "chebyshev":
        return "a larger ripple or more resonators"
    return "more resonators"


def preset_bandwidth_message(filter_type: str, fbw: float) -> str:
    """A calibrated preset whose calculated -3 dB bandwidth is not below its center."""
    return (
        "Cannot calculate this design: its calculated -3 dB bandwidth is "
        f"{fbw * 100:.2f}% of its center frequency, and it must be less than the center "
        f"frequency. Try {_preset_remedy(filter_type)}."
    )


def _half_power_landmarks(
    result: BandpassResult,
    center: float,
    bw_estimate: float,
    mask: tuple[float, float],
    should_cancel: CancellationCheck | None,
) -> tuple[float, float]:
    """The calculated -3 dB edges of the final design, about the peak nearest the centre."""
    gain_db = netlist_gain_db(result, should_cancel)
    freqs = _deviation_grid(center, bw_estimate, LANDMARK_POINTS)
    refined = refine_response(
        gain_db,
        freqs,
        mask,
        reference_frequency=center,
        frequency_scale=bw_estimate,
        drop_db=THREE_DB_DOWN,
    )
    if refined.selected_region is None:
        raise CalibrationInfeasible(
            "Cannot calculate this design: its passband has no -3 dB region around the center."
        )
    f_low, f_high = refined.regions[refined.selected_region]
    if f_low is None or f_high is None:
        raise CalibrationInfeasible(
            "Cannot calculate this design: the circuit's -3 dB edges fall outside the "
            "simulated frequency range."
        )
    return f_low, f_high


def calculate_bandpass_preset(
    band: str,
    z0: float,
    n_resonators: int,
    filter_type: str,
    coupling: str,
    ripple_db: float = DEFAULT_RIPPLE_DB,
    q_safety: float = 2.0,
    qu: float | None = None,
    ql: float | None = None,
    qc: float | None = None,
    resonator_impedance: float | None = None,
    resonator_inductance: float | None = None,
    should_cancel: CancellationCheck | None = None,
    budget: CalibrationBudget | None = None,
    end_coupling: str = DEFAULT_END_COUPLING,
) -> BandpassResult:
    """Calculate a Top-C band-pass filter that keeps the mask of band preset ``band`` inside.

    The four steps of spec section 14: start from the prototype scaling; calibrate the two
    outward crossings of the passband limit onto the mask edges; check containment over the
    whole mask; on a miss, try the two bounded remedies (``preset_containment``). ``f_low``,
    ``f_high``, ``bw`` and ``fbw`` hold the calculated half-power landmarks of the final
    circuit and ``f0`` their geometric centre; the response check compares the shape with the
    ideal response there, at the requested ripple. ``ripple_db`` is the requested ripple; an
    internal ripple from remedy 4b is a synthesis field only (``band_preset``).
    ``end_coupling`` decides each end as for a hand-entered design (``_calibrate_ends``):
    under ``auto`` a tapped design runs the whole search again, from the series design's
    solution.

    Raises:
        ValueError: If an input is invalid, the starting estimate is refused, or the
            passband edges cannot be placed on the mask.
    """
    requested = require_end_coupling(end_coupling)
    mode = synthesis_end_coupling(requested)
    preset = band_preset(band)
    mask = preset.mask_hz
    mask_center = positive_geometric_mean(*mask)
    # The mask's own width always satisfies bw < f0; the derived bandwidth is checked below.
    _validate_inputs(mask_center, mask[1] - mask[0], z0, n_resonators, filter_type, coupling)
    require_positive_finite(q_safety, "q_safety")
    require_cancellation_check(should_cancel)
    resonator_qu = combine_resonator_q(qu=qu, ql=ql, qc=qc)
    _resolve_resonator_components(mask_center, z0, resonator_impedance, resonator_inductance)
    if filter_type == "chebyshev":
        _validate_chebyshev_ripple(ripple_db)
    budget = CalibrationBudget() if budget is None else budget
    used_before = budget.used
    limit_db = passband_limit_db(filter_type, ripple_db)
    level_db = PASSBAND_REFERENCE_DB - limit_db

    try:
        half_power_fbw, bw_estimate, start_fbw, g_values = _preset_start(
            filter_type,
            n_resonators,
            ripple_db,
            mask,
            limit_db,
            z0,
            resonator_impedance,
            resonator_inductance,
            TAPPED_ENDS if mode == END_TAPPED else SERIES_ENDS,
        )

        def search_for(end_kinds, start):
            def calibrate(trial, start):
                ripple = trial.internal_ripple_db
                g = g_values if ripple is None else get_g_values(filter_type, n_resonators, ripple)
                try:
                    return calibrate_level_crossings(
                        trial.targets_hz,
                        level_db,
                        (mask_center, bw_estimate),
                        start,
                        z0,
                        n_resonators,
                        g,
                        resonator_impedance,
                        resonator_inductance,
                        should_cancel,
                        budget,
                        end_kinds=end_kinds,
                    )
                except TappedEndInfeasible as exc:
                    if trial.remedy == NO_REMEDY:
                        raise
                    # A remedy whose tap has no exact design is one more trial that cannot be
                    # calibrated: skipped, keeping the designs already found.
                    raise ValueError(str(exc)) from exc

            try:
                search = search_mask(
                    calibrate,
                    start,
                    mask,
                    limit_db,
                    filter_type,
                    ripple_db if filter_type == "chebyshev" else None,
                    should_cancel,
                )
            except CalibrationInfeasible:
                raise
            except ValueError as exc:
                raise TopCCalibrationError(str(exc)) from exc
            return search, search.candidate

        search, ends = _calibrate_ends(
            mode, search_for, (math.log(mask_center), math.log(start_fbw)), filter_type, requested
        )
        result = search.candidate
        f_low, f_high = _half_power_landmarks(result, mask_center, bw_estimate, mask, should_cancel)
        f0 = positive_geometric_mean(f_low, f_high)
        bw = f_high - f_low
        if bw >= f0:
            # Judged again at the converged point: a design-level failure, not the estimate.
            raise CalibrationInfeasible(preset_bandwidth_message(filter_type, bw / f0))
        result.update(
            {
                "f0": f0,
                "f_low": f_low,
                "f_high": f_high,
                "bw": bw,
                "fbw": bw / f0,
                "fbw_synth_initial": start_fbw,
                "f0_synth": result["f_tank_hz"],
                "filter_type": filter_type,
                "coupling": coupling,
                "ripple_db": ripple_db if filter_type == "chebyshev" else None,
                "band_preset": {
                    **preset_record(preset, limit_db),
                    "internal_ripple_db": search.trial.internal_ripple_db,
                    "estimated_half_power_fbw": half_power_fbw,
                    "remedy": {
                        "kind": search.trial.remedy,
                        "step": search.trial.step,
                        "widening": search.trial.widening,
                        "targets_hz": list(search.trial.targets_hz),
                    },
                    # Every calibration this design spent, a solver retry included.
                    "calibrations": budget.used - used_before,
                    "containment": search.containment,
                    "half_power_hz": [f_low, f_high],
                },
            }
        )
        raise_if_cancelled(should_cancel)
        validation = validate_netlist_shape(
            result,
            f0,
            bw,
            points=VALIDATION_POINTS,
            level_crossings=(search.trial.targets_hz, level_db),
            should_cancel=should_cancel,
        )
        _finish_result(
            result,
            validation,
            search.iterations,
            q_safety,
            qu,
            ql,
            qc,
            resonator_qu,
            preset=True,
            should_cancel=should_cancel,
        )
    except CalibrationInfeasible as exc:
        raise ValueError(str(exc)) from exc
    except TopCCalibrationError as exc:
        raise ValueError(preset_calibration_failure_message(filter_type)) from exc
    result["requested_parameters"] = {
        "frequency_specification": "band_preset",
        "band": preset.name,
        "band_hz": [preset.low_hz, preset.high_hz],
        "mask_hz": list(mask),
        "passband_limit_db": limit_db,
    }
    _finish_end_coupling(result, ends)
    return result
