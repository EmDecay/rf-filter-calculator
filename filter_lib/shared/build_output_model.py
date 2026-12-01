"""Truthful realization and loss-model summaries for build-analysis output."""

from dataclasses import replace
from typing import Any

from .build_loss_models import (
    NO_Q_GIVEN,
    Q_DESIGN_MODEL,
    Q_ENTERED,
    Q_LOSSLESS,
    Q_RESONATOR,
    loss_model,
)
from .build_types import STATED_INDUCTOR_Q, BuildAnalysisResult, NominalRealization
from .circuit_display_names import display_component_name
from .component_realization import CALCULATED_VALUE_METHODS
from .inductor_suggestion import SUGGESTED_INDUCTOR_METHOD

# ``effective_loss_model.source`` with ``--inductor-q stated``.
STATED_SOURCE = "stated_minimum_q"


def realization_summary(realization: NominalRealization) -> dict[str, Any]:
    """Describe whether nominal selection required calculated-value fallbacks."""
    fallback_elements = [
        item.logical_name
        for item in realization.substitutions
        if item.method in CALCULATED_VALUE_METHODS
    ]
    realization_name = (
        "selected_nominal_parts_and_calculated_exact_fallbacks"
        if fallback_elements
        else "selected_nominal_physical_parts"
    )
    return {
        "realization": realization_name,
        "has_calculated_exact_fallbacks": bool(fallback_elements),
        "calculated_exact_fallback_elements": fallback_elements,
    }


def _effective_loss_model(result: dict, analysis: BuildAnalysisResult) -> dict[str, Any]:
    config = analysis.config
    physical_losses = [
        {
            "physical_element_name": element.name,
            "logical_name": element.logical_name,
            "kind": element.kind,
            "quality_factor_at_reference": element.quality_factor,
            "series_resistance_ohm": element.series_resistance_ohm,
            "reference_frequency_hz": element.loss_reference_frequency_hz,
        }
        for element in analysis.nominal_realization.circuit.elements
        if element.series_resistance_ohm > 0
    ]
    has_config_q = any(
        value is not None for value in (config.inductor_q, config.capacitor_q, config.resonator_q)
    )
    synthesis_q_model = result.get("q_model") if analysis.category == "bandpass" else None
    has_synthesis_q = isinstance(synthesis_q_model, dict) and any(
        synthesis_q_model.get(name) is not None
        for name in ("inductor_ql", "capacitor_qc", "resonator_qu")
    )
    source = (
        STATED_SOURCE
        if config.inductor_q_mode == STATED_INDUCTOR_Q
        else "explicit_build_config_q"
        if has_config_q
        else "bandpass_synthesis_q_model"
        if has_synthesis_q
        else "none"
    )
    return {
        "is_lossless": not physical_losses,
        "source": source,
        "synthesis_q_model": synthesis_q_model,
        "synthesis_q_model_applied": source == "bandpass_synthesis_q_model",
        "physical_elements_with_series_loss": physical_losses,
    }


def _inductor_q_mode(analysis: BuildAnalysisResult) -> str | None:
    """``stated``, ``entered`` (a number was given) or ``None`` (no inductor Q option)."""
    config = analysis.config
    if config.inductor_q_mode is not None:
        return config.inductor_q_mode
    return Q_ENTERED if config.inductor_q is not None else None


def _inductor_qs(result: dict, analysis: BuildAnalysisResult) -> list[dict[str, Any]]:
    """Each inductor's effective Q in the build and its source, or why it is lossless."""
    config = analysis.config
    substitutions = [
        item for item in analysis.nominal_realization.substitutions if item.kind == "L"
    ]
    records = []
    # Stated Q is resolved at realization (it needs the parts); every other Q from the config.
    by_name = {item.name: item for item in analysis.nominal_realization.inductor_qs}
    losses = loss_model(result, analysis.category, replace(config, inductor_q_mode=None))
    for substitution in substitutions:
        name = substitution.logical_name
        stated = by_name.get(name)
        if stated is not None:
            quality, source = stated.quality_factor, stated.source
            reason, frequency = stated.reason, stated.test_frequency_hz
        else:
            quality = losses.inductor_q_for(name)
            frequency = None
            if quality is None:
                source, reason = Q_LOSSLESS, NO_Q_GIVEN
            elif config.inductor_q is not None:
                source, reason = Q_ENTERED, None
            elif config.resonator_q is not None:
                source, reason = Q_RESONATOR, None
            else:
                source, reason = Q_DESIGN_MODEL, None
        records.append(
            {
                "name": display_component_name(name),
                "logical_name": name,
                "part_name": substitution.part_name,
                "quality_factor": quality,
                "source": source,
                "stated_q_test_frequency_hz": frequency,
                "lossless_reason": reason,
            }
        )
    return records


def build_model_payload(result: dict, analysis: BuildAnalysisResult) -> dict[str, Any]:
    """Report configured controls separately from what realization actually used."""
    config = analysis.config
    suggested_elements = [
        item.logical_name
        for item in analysis.nominal_realization.substitutions
        if item.method == SUGGESTED_INDUCTOR_METHOD
    ]
    return {
        "eseries": analysis.eseries,
        "inductor_q": config.inductor_q,
        # How the inductor Q was given: "stated" (each part's stated minimum), "entered" (a
        # number) or null (none); each inductor's effective Q and its source follow.
        "inductor_q_mode": _inductor_q_mode(analysis),
        "inductor_q_by_part": _inductor_qs(result, analysis),
        "capacitor_q": config.capacitor_q,
        "resonator_q": config.resonator_q,
        "q_fields_semantics": "explicit_build_config_overrides",
        "effective_loss_model": _effective_loss_model(result, analysis),
        "reference_frequency_hz": config.reference_frequency_hz,
        "build_inductor_choice": analysis.build_inductors,
        "suggested_inductors_used": bool(suggested_elements),
        "suggested_inductor_elements": suggested_elements,
        "match_policy": analysis.match_policy.as_dict(),
    }
