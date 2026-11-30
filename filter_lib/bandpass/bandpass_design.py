"""High-level orchestration for calibrated Top-C bandpass designs."""

import math

from ..design.preset_targets import prototype_fbw, prototype_half_power_fbw
from ..shared.band_presets import (
    PASSBAND_REFERENCE_DB,
    band_preset,
    passband_limit_db,
    preset_record,
)
from ..shared.calibration_budget import CalibrationBudget
from ..shared.cancellation import (
    CancellationCheck,
    raise_if_cancelled,
    require_cancellation_check,
)
from ..shared.cli_aliases import DEFAULT_RIPPLE_DB
from ..shared.numeric import positive_geometric_mean, require_positive_finite
from ..shared.response_refinement import refine_response
from .coupling_math import require_end_coupling_resonator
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
from .preset_containment import search_mask
from .resonator_math import (
    _resolve_resonator_components,
    combine_resonator_q,
    compute_bandpass_3db_edges,
)
from .response_verification import response_check_status, validate_netlist_shape
from .top_c_calibration import (
    CalibrationInfeasible,
    TopCCalibrationError,
    _calibrate_top_c,
    calibrate_level_crossings,
    calibration_failure_message,
)
from .top_c_synthesis import BandpassResult, _synthesize_top_c_raw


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
    result.update(model_diagnostics(result))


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
) -> BandpassResult:
    """Calculate a calibrated Top-C bandpass filter and response validation.

    ``bw`` is the true -3 dB bandwidth for every filter family. ``qu`` is the
    complete resonator unloaded Q; alternatively ``ql`` and ``qc`` combine by
    reciprocal loss. Tank impedance or inductance may be selected independently
    of the source/load impedance. ``should_cancel`` is polled before each circuit
    evaluation of the calibration and before the response check; it raises
    ``DesignCancelled``. ``budget`` is the design's calibration budget (one unit spent).

    Raises:
        ValueError: If inputs are invalid or the requested circuit is unrealizable.
    """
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
    require_end_coupling_resonator(
        g_values, initial_fbw, z0, f0, resonator_impedance, resonator_inductance
    )

    try:
        result, calibration_iterations = _calibrate_top_c(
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
        )
    except TopCCalibrationError as exc:
        # One plain message for users; the solver's specific reason stays on __cause__.
        raise ValueError(calibration_failure_message(filter_type)) from exc
    return result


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
) -> tuple[float, float, float, list[float]]:
    """Step 1: the prototype estimate, judged before any calibration.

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
    require_end_coupling_resonator(
        g_values, start_fbw, z0, f0, resonator_impedance, resonator_inductance
    )
    _synthesize_top_c_raw(
        f0, start_fbw, z0, n_resonators, g_values, resonator_impedance, resonator_inductance
    )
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
) -> BandpassResult:
    """Calculate a Top-C band-pass filter that keeps the mask of band preset ``band`` inside.

    The four steps of spec section 14: start from the prototype scaling; calibrate the two
    outward crossings of the passband limit onto the mask edges; check containment over the
    whole mask; on a miss, try the two bounded remedies (``preset_containment``). ``f_low``,
    ``f_high``, ``bw`` and ``fbw`` hold the calculated half-power landmarks of the final
    circuit and ``f0`` their geometric centre; the response check compares the shape with the
    ideal response there, at the requested ripple. ``ripple_db`` is the requested ripple; an
    internal ripple from remedy 4b is a synthesis field only (``band_preset``).

    Raises:
        ValueError: If an input is invalid, the starting estimate is refused, or the
            passband edges cannot be placed on the mask.
    """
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
        )

        def calibrate(trial, start):
            ripple = trial.internal_ripple_db
            g = g_values if ripple is None else get_g_values(filter_type, n_resonators, ripple)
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
            )

        try:
            search = search_mask(
                calibrate,
                (math.log(mask_center), math.log(start_fbw)),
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
    return result
