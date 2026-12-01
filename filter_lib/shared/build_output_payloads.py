"""Machine-readable payloads for realized-build analysis."""

from typing import Any

from .build_limits import Z_FRACTION, BuildLimits, CaseLimits, MaskOutcome, ZOutcome, build_limits
from .build_output_model import build_model_payload, realization_summary
from .build_types import (
    DEFAULT_INDUCTOR_TOLERANCE_PCT,
    BuildAnalysisResult,
    CaseTuning,
    CircuitMeasurement,
    ComponentSubstitution,
    MaskMeasurement,
    ScreeningCase,
    TrimmerSetting,
    TrimmerUse,
)
from .circuit_model import CircuitElement
from .response_refinement import (
    FREQUENCY_TOLERANCE_FRACTION,
    GAIN_TOLERANCE_DB,
    MAX_REFINEMENT_PASSES,
)
from .strict_json import validate_finite_tree


def _measurement_payload(
    measurement: CircuitMeasurement,
    category: str | None = None,
    qualified_range: tuple[float, float] | None = None,
    *,
    chosen_parts: bool = False,
) -> dict[str, Any]:
    """Return one response measurement without inventing missing skirt values.

    ``model`` says whether it is of the ideal circuit or the chosen parts; a chosen-parts
    measurement lists the landmarks outside the build's qualified range, which are
    predicted with the parasitic model, not qualified.
    """
    payload: dict[str, Any] = {
        "model": "chosen_parts" if chosen_parts else "ideal",
        "f_low_hz": measurement.f_low,
        "f_high_hz": measurement.f_high,
        "f0_hz": measurement.f0,
        "bandwidth_hz": measurement.bw,
        "worst_design_passband_gain_db": measurement.worst_passband_db,
        "peak_transducer_gain_db": measurement.peak_transducer_gain_db,
        "edge_at_simulation_grid_boundary": measurement.at_grid_edge,
        "measurement_converged": measurement.measurement_converged,
        "response_evaluations": measurement.response_evaluations,
        "peak_frequency_hz": measurement.peak_frequency_hz,
        "reference_peak_frequency_hz": measurement.reference_peak_frequency_hz,
        "reference_peak_gain_db": measurement.reference_peak_gain_db,
        "half_power_threshold_db": measurement.threshold_db,
        "connected_region_count": len(measurement.threshold_regions),
        # Separate ranges found by the last two refinement passes alike (a split that stands
        # though the measurement did not converge).
        "separate_ranges_held": measurement.split_held,
        "half_power_regions": [
            {"f_low_hz": low, "f_high_hz": high} for low, high in measurement.threshold_regions
        ],
        "selected_region_index": measurement.selected_region_index,
        "center_in_selected_region": measurement.center_in_selected_region,
    }
    if category in ("lowpass", "highpass"):
        payload["cutoff_hz"] = measurement.ladder_cutoff(category)
    if chosen_parts and category is not None:
        payload["outside_qualified_range"] = list(
            measurement.outside_range(category, qualified_range)
        )
    return payload


def trimmer_setting_payload(setting: TrimmerSetting) -> dict[str, Any]:
    """One trimmer's setting (capacitances at the tank frequency, in farads).

    A coupling or end knob also gives its role, its target and what it set (siemens), its
    normalized residual and the conductance left over (a coupling's transfer conductance, an
    end's dissipated loading); a tank's record keeps its five keys.
    """
    payload: dict[str, Any] = {
        "tank": setting.tank,
        "required_capacitance_f": setting.required_f,
        "setting_f": setting.setting_f,
        "effective_capacitance_f": setting.effective_f,
        "in_range": setting.in_range,
    }
    if setting.role != "tank":
        payload.update(
            {
                "role": setting.role,
                "target_s": setting.target_s,
                "achieved_s": setting.achieved_s,
                "residual": setting.residual,
                "leftover_conductance_s": setting.leftover_conductance_s,
            }
        )
    return payload


def _trimmer_payload(trimmer: TrimmerUse | None) -> dict[str, Any] | None:
    if trimmer is None:
        return None
    return {
        "maker": trimmer.maker,
        "family": trimmer.family,
        "part_numbers": list(trimmer.part_numbers),
        "series_inductance_h": trimmer.series_inductance_h,
        "series_inductance_basis": (
            "assumed" if trimmer.series_inductance_assumed else "bound_from_minimum_srf"
        ),
        "range_at_tuning_frequency_f": None if trimmer.range_f is None else list(trimmer.range_f),
        "tuning_frequency_hz": trimmer.tuning_frequency_hz,
        "nominal_setting": trimmer_setting_payload(trimmer.setting),
    }


def _case_tuning_payload(
    tuning: CaseTuning | None, category: str, qualified_range: tuple[float, float] | None
) -> dict[str, Any] | None:
    if tuning is None:
        return None
    return {
        "settings": [trimmer_setting_payload(setting) for setting in tuning.settings],
        "all_trimmers_in_range": tuning.all_in_range,
        "measurement": _measurement_payload(
            tuning.measurement, category, qualified_range, chosen_parts=True
        ),
    }


def _z_payload(z: ZOutcome) -> dict[str, Any]:
    """One case against Z: its status and reasons, the limit and the shifts (hertz)."""
    payload: dict[str, Any] = {
        "status": z.status,
        "reasons": list(z.reasons),
        "limit_hz": z.limit_hz,
        "largest_shift_fraction": z.largest_fraction,
    }
    if z.cutoff_shift_hz is not None or z.landmark_hz is not None:
        payload.update({"landmark_hz": z.landmark_hz, "landmark_shift_hz": z.cutoff_shift_hz})
    else:
        payload.update(
            {
                "f_low_shift_hz": z.low_shift_hz,
                "f_high_shift_hz": z.high_shift_hz,
                "bandwidth_error_hz": z.bandwidth_error_hz,
            }
        )
    return payload


def _mask_payload(
    mask: MaskMeasurement | None, outcome: MaskOutcome | None, case: ScreeningCase
) -> dict[str, Any] | None:
    """A preset's sourced band in one case: what was measured and how it was judged.

    The record holds both band-edge gains, the refined lowest gain and where it is, the
    reference peak it is judged against (and the highest peak, when another), the tuning
    settings the case was judged with, and convergence (spec section 13).
    """
    if outcome is None:
        return None
    measurement = case.tuning.measurement if case.tuning is not None else case.measurement
    if mask is None:
        return {"status": outcome.status, "reasons": list(outcome.reasons)}
    payload: dict[str, Any] = {
        "band_hz": list(mask.band_hz),
        "band_edge_gains_db": list(mask.edge_gains_db),
        "minimum_gain_db": mask.minimum_db,
        "minimum_gain_frequency_hz": mask.minimum_hz,
        "interior_minimum_gain_db": mask.interior_minimum_db,
        "interior_minimum_frequency_hz": mask.interior_minimum_hz,
        "minimum_converged": mask.converged,
        "measurement_converged": measurement.measurement_converged,
        "reference_peak_frequency_hz": measurement.reference_peak_frequency_hz,
        "reference_peak_gain_db": measurement.reference_peak_gain_db,
        "passband_limit_db": outcome.limit_db,
        "level_db": outcome.level_db,
        "margin_db": outcome.margin_db,
        "status": outcome.status,
        "reasons": list(outcome.reasons),
        "tuning_settings": (
            None
            if case.tuning is None
            else [trimmer_setting_payload(setting) for setting in case.tuning.settings]
        ),
    }
    if measurement.peak_frequency_hz != measurement.reference_peak_frequency_hz:
        payload["highest_peak_frequency_hz"] = measurement.peak_frequency_hz
        payload["highest_peak_gain_db"] = measurement.peak_transducer_gain_db
    return payload


def _case_limits_payload(limits: CaseLimits, case: ScreeningCase) -> dict[str, Any]:
    """One case against the build limits, classified once (``build_limits``)."""
    return {
        "status": limits.status,
        "failures": list(limits.failures),
        "not_checked": list(limits.not_checked),
        "z": _z_payload(limits.z),
        "mask": _mask_payload(case.mask, limits.mask, case),
    }


def _limits_summary(analysis: BuildAnalysisResult, limits: BuildLimits) -> dict[str, Any]:
    """Every case's classification counted, and the limiting case of Z and of the mask."""
    from .build_limits import CASE_FAILURES, CASE_NOT_CHECKED

    z = limits.z_limiting
    mask = limits.mask_limiting
    return {
        "z_fraction": Z_FRACTION,
        "z_reference": "bandwidth" if analysis.category == "bandpass" else "cutoff",
        "each_case_classified_once": True,
        "failure_cases": {code: limits.count(code) for code in CASE_FAILURES},
        "not_checked_cases": {code: limits.count(code) for code in CASE_NOT_CHECKED},
        "met_cases": sum(case.status == "met" for case in limits.cases),
        "z_limiting_case": None
        if z is None
        else {"case_id": z.case_id, "largest_shift_fraction": z.z.largest_fraction},
        "mask_limiting_case": None
        if mask is None
        else {"case_id": mask.case_id, "margin_db": mask.mask.margin_db},
    }


def _substitution_payload(substitution: ComponentSubstitution) -> dict[str, Any]:
    """Return an auditable calculated-to-physical substitution record."""
    return {
        "logical_name": substitution.logical_name,
        "kind": substitution.kind,
        "calculated_value_si": substitution.calculated_value,
        "nominal_value_si": substitution.nominal_value,
        "physical_parts_si": list(substitution.physical_parts),
        "method": substitution.method,
        "status": substitution.status,
        "inductor_kind": substitution.inductor_kind,
        "part_name": substitution.part_name,
        "core_name": substitution.core_name,
        "turns": substitution.turns,
        "wire_awg": substitution.wire_awg,
        "wire_length_mm": substitution.wire_length_mm,
        "stray_capacitance_f": substitution.stray_capacitance_f,
        "self_capacitance_f": substitution.self_capacitance_f,
        "tolerance_pct": substitution.tolerance_pct,
        "own_tolerance": substitution.own_tolerance,
        "trimmer": _trimmer_payload(substitution.trimmer),
        "warnings": list(substitution.warnings),
    }


def _element_payload(element: CircuitElement) -> dict[str, Any]:
    """Return the exact physical branch consumed by simulation and SPICE."""
    return {
        "name": element.name,
        "logical_name": element.logical_name,
        "kind": element.kind,
        "node_1": element.node1,
        "node_2": element.node2,
        "value_si": element.value,
        "series_resistance_ohm": element.series_resistance_ohm,
        "quality_factor_at_reference": element.quality_factor,
        "loss_reference_frequency_hz": element.loss_reference_frequency_hz,
        "tolerance_fraction": element.tolerance,
        "fixed": element.fixed,
        # Why a chosen part is held at its value (its tolerance is unavailable), else null.
        "fixed_reason": element.fixed_reason,
        "series_inductance_h": element.series_inductance_h,
    }


def _target_payload(result: dict, category: str) -> dict[str, Any]:
    """Describe requested synthesis targets separately from simulated results."""
    if category == "bandpass":
        requested = result.get("requested_parameters", {})
        frequency_specification = requested.get("frequency_specification", "center_and_bandwidth")
        return {
            "category": category,
            "response_type": result["filter_type"],
            "order": result["n_resonators"],
            "frequency_specification": frequency_specification,
            "center_frequency_hz": result["f0"],
            "bandwidth_hz": result["bw"],
            "f_low_hz": requested.get("f_low_hz", result["f_low"]),
            "f_high_hz": requested.get("f_high_hz", result["f_high"]),
            "design_impedance_ohm": result["z0"],
            "equal_termination_synthesis": True,
            "response_validation_status": result.get("response_validation_status"),
        }
    return {
        "category": category,
        "response_type": result["filter_type"],
        "order": result["order"],
        "cutoff_frequency_hz": result["freq_hz"],
        "design_impedance_ohm": result["impedance"],
        "equal_termination_synthesis": True,
    }


def _summary_payload(summary, outside: frozenset[str] = frozenset()) -> dict[str, Any]:
    return {
        "metric": summary.metric,
        "minimum": summary.minimum,
        "p05": summary.p05,
        "p50": summary.p50,
        "p95": summary.p95,
        "maximum": summary.maximum,
        "included_cases": summary.included_cases,
        "omitted_cases": summary.omitted_cases,
        "grid_censored_cases": summary.grid_censored_cases,
        "unresolved_cases": summary.unresolved_cases,
        # An included case rests on a frequency outside the qualified range.
        "outside_qualified_range": summary.metric in outside,
    }


def build_analysis_fields(result: dict, analysis: BuildAnalysisResult) -> dict[str, Any]:
    """Build category-parity JSON fields attached by ``--sim-build``."""
    config = analysis.config
    category = analysis.category
    qualified = analysis.qualified_range_hz
    limits = build_limits(analysis, result)
    fields: dict[str, Any] = {
        "target": _target_payload(result, category),
        "simulated": {
            "realization": "calculated_exact_values",
            "measurement": _measurement_payload(analysis.calculated, category),
        },
        "nominal_build": {
            **realization_summary(analysis.nominal_realization),
            "qualified_range_hz": None if qualified is None else list(qualified),
            "passband_top_hz": analysis.passband_top_hz,
            "peak_range_hz": None
            if analysis.peak_range_hz is None
            else list(analysis.peak_range_hz),
            "measurement": _measurement_payload(
                analysis.nominal_build, category, qualified, chosen_parts=True
            ),
            "substitutions": [
                _substitution_payload(item) for item in analysis.nominal_realization.substitutions
            ],
            "circuit_elements": [
                _element_payload(element)
                for element in analysis.nominal_realization.circuit.elements
            ],
            "warnings": list(analysis.nominal_realization.warnings),
            "limitations": list(analysis.nominal_realization.limitations),
        },
        "tolerance_analysis": {
            "method": "deterministic_corners_plus_seeded_uniform_screening",
            # Each part varies by its own tolerance (circuit_elements[].tolerance_fraction).
            "tolerance_source": "each_part",
            "capacitor_grade": analysis.match_policy.grade,
            "capacitor_tolerance_override_pct": analysis.match_policy.tolerance_override_pct,
            # The entered tolerance, used for every inductor; null when none was entered,
            # and then each chip inductor uses its own (substitutions[].tolerance_pct) and
            # toroid windings and calculated values the fallback.
            "inductor_tolerance_pct": config.inductor_tolerance_pct,
            "inductor_fallback_tolerance_pct": DEFAULT_INDUCTOR_TOLERANCE_PCT,
            "sample_count": config.sample_count,
            "seed": config.seed,
            "grid_points": config.grid_points,
            "unresolved_cases": sum(
                not case.measurement.measurement_converged for case in analysis.cases
            ),
            "disconnected_region_cases": sum(
                len(case.measurement.threshold_regions) > 1 for case in analysis.cases
            ),
            "measurement_policy": {
                "method": "mesh_doubling_with_evaluated_extrema_and_crossings",
                "grid_points_are_initial": True,
                "gain_tolerance_db": GAIN_TOLERANCE_DB,
                "frequency_tolerance_fraction": FREQUENCY_TOLERANCE_FRACTION,
                "frequency_tolerance_reference": "bandwidth"
                if category == "bandpass"
                else "cutoff",
                "max_refinement_passes": MAX_REFINEMENT_PASSES,
                "convergence_is_not_a_mathematical_bound": True,
            },
            "cases": [
                {
                    "case_id": case.case_id,
                    "component_factors": [
                        {"physical_element_name": name, "factor": factor}
                        for name, factor in case.component_factors
                    ],
                    # With trimmers: every trimmer at its nominal setting (untuned).
                    "measurement": _measurement_payload(
                        case.measurement, category, qualified, chosen_parts=True
                    ),
                    "tuning": _case_tuning_payload(case.tuning, category, qualified),
                    # The case against Z and the preset's mask, judged after retuning.
                    "limits": _case_limits_payload(judged, case),
                }
                for case, judged in zip(analysis.cases, limits.cases)
            ],
            "build_limits": _limits_summary(analysis, limits),
            "metric_summaries": [
                _summary_payload(summary, analysis.metrics_outside_qualified_range())
                for summary in analysis.metric_summaries
            ],
            # Each trimmer is retuned in every case; the spread after retuning follows.
            "trimmers_retuned_in_each_case": analysis.has_trimmers,
            "trimmer_out_of_range_cases": analysis.out_of_range_cases(),
            "tuned_metric_summaries": [
                _summary_payload(summary, analysis.metrics_outside_qualified_range(tuned=True))
                for summary in analysis.tuned_metric_summaries
            ],
            "limitations": list(analysis.limitations),
        },
        "evaluation": {
            "source_resistance_ohm": analysis.source_resistance_ohm,
            "load_resistance_ohm": analysis.load_resistance_ohm,
            "gain_metric": analysis.gain_metric,
            "unequal_loads_change_evaluation_not_synthesis": True,
        },
        "build_model": build_model_payload(result, analysis),
    }
    validate_finite_tree(fields)
    return fields
