"""How each band-pass coupler between resonators is built, as the table, JSON and CSV show it.

Every surface reads the one record ``design()`` resolved (``ResolvedParts.couplers``): a
capacitor T with its arms, shunt and three values (the coupling before the junction stray, with
it, and the worst case), or the direct part with, where a T was asked, the tank it would leave
without a fit.
"""

from __future__ import annotations

from typing import Any

from ..shared.circuit_display_names import display_component_name, format_name_list
from ..shared.coupler_tee import (
    COUPLER_ADJUSTABLE_TEE,
    COUPLER_ERROR_LIMIT,
    adjustable_tee_parts_text,
    tee_parts_text,
)
from ..shared.display_helpers import PartUse, wrap_keeping_units
from ..shared.formatting import format_capacitance, format_fixed
from ..shared.resolved_parts import CouplerRealization, ResolvedParts
from .trimmer_display import ADJUSTABLE_COUPLING_HEADING

_USE_LABEL = "  Use:            "
_CONTINUATION = " " * len(_USE_LABEL)
_NOTE_INDENT = "    "
_WIDTH = 80
LIMIT_PCT = float(COUPLER_ERROR_LIMIT * 100)

# One sentence for the standard-values section when a coupler or an end is adjustable.
ADJUSTABLE_SECTION_NOTE = (
    "An adjustable capacitor T, or an adjustable tapped end, has a fixed part plus a trimmer "
    "(or the trimmer alone) as its part to ground; aligning the trimmer sets the coupling or "
    "the end's loading, so its parts' tolerances do not spread it (see Adjustable Coupling)."
)
# One sentence for the standard-values section when a coupler is a capacitor T.
TEE_SECTION_NOTE = (
    "A coupler between resonators below 1 pF is built as a capacitor T: two equal arms "
    "through a junction and a part from the junction to ground, each a catalogued part of "
    "1 pF or more. Its worst case takes every part at either end of its tolerance and the "
    "junction stray from 0 to the assumed stray."
)


def _signed_pct(value: float, target: float) -> str:
    return f"{(value - target) / target * 100:+.1f}%"


def tee_values_text(coupler: CouplerRealization) -> str:
    """``capacitor T, 10.00 pF arms, 180.00 pF to ground``: the parts of a T."""
    tee = coupler.tee
    assert tee is not None
    return tee_parts_text(tee.arm_f, tee.shunt_f)


def tee_coupling_text(coupler: CouplerRealization) -> str:
    """The T's coupling before and with the junction stray, and its worst case."""
    tee = coupler.tee
    assert tee is not None
    before = tee.coupling_f()
    stray = coupler.junction_stray_f
    with_stray = tee.coupling_f(stray)
    target = coupler.target_f
    text = f"{format_capacitance(before)} before stray ({_signed_pct(before, target)})"
    if stray:
        text += (
            f", {format_capacitance(with_stray)} with the {stray * 1e12:g} pF junction stray "
            f"({_signed_pct(with_stray, target)})"
        )
    return f"{text}; worst case ±{tee.worst_case_pct:.1f}%"


def _tanks_text(circuit_names: tuple[str, ...]) -> str:
    return format_name_list(display_component_name(name) for name in circuit_names)


def fallback_text(coupler: CouplerRealization) -> str:
    """Why a T that was asked for is not used (the tank it would leave without a fit)."""
    asked = (
        'The capacitor T asked for ("Coupler parts" Capacitor T)'
        if coupler.forced
        else "A capacitor T"
    )
    if coupler.no_tee_possible:
        return (
            f"{asked} is not possible: no catalogued arm is more than twice this coupler "
            "(arms and the part to ground go up to 10 nF), so the direct part is used."
        )
    tanks = _tanks_text(coupler.fallback_tanks)
    return (
        f"{asked} is not used: the T that scores best would leave {tanks} without a trimmer "
        "fit, so the direct part is used."
    )


def no_fit_text(parts: ResolvedParts, coupler: CouplerRealization) -> str | None:
    """Why a T in use still leaves a tank beside it without a fit, if it does."""
    if coupler.chain_feasible or parts.coupler_parts(coupler.name).fits:
        return None
    return (
        "No choice of coupler parts gives every tank a trimmer fit, so each coupler keeps "
        "what was asked; see the tanks without a fit."
    )


def tank_plain_note(net_f: float, calculated_f: float) -> str:
    """Why a tank beside a capacitor T has a smaller plain part than its calculated value."""
    return (
        f"Beside a capacitor T, a part without a trimmer is for {format_capacitance(net_f)}: "
        f"the calculated {format_capacitance(calculated_f)} less what the T adds to the tank "
        "(its part to ground)."
    )


def adjustable_tee_text(parts: ResolvedParts, circuit_name: str) -> str:
    """``adjustable capacitor T, 1.60 pF arms, trimmer alone to ground (trimmer KP4HV)``."""
    tee = parts.adjustable_tee(circuit_name)
    assert tee is not None
    return (
        f"{adjustable_tee_parts_text(tee.arm_f, tee.split.fixed_parts_f)} (trimmer "
        f"{tee.split.trimmer.part_name})"
    )


def coupler_use(parts: ResolvedParts, circuit_name: str) -> PartUse | None:
    """What a coupler between resonators built as a T or an adjustable T is built with;
    ``None`` for the direct part (its plain choice) and for every other capacitor."""
    coupler = parts.coupler(circuit_name)
    if coupler is None or coupler.kind == "direct":
        return None
    if coupler.kind == COUPLER_ADJUSTABLE_TEE and parts.adjustable_tee(circuit_name) is not None:
        text = adjustable_tee_text(parts, circuit_name)
        return PartUse(
            text, f"{text}; alignment sets the coupling (see {ADJUSTABLE_COUPLING_HEADING})"
        )
    if coupler.kind == "tee" and coupler.tee is not None:
        return PartUse(f"{tee_values_text(coupler)}; {tee_coupling_text(coupler)}")
    raise ValueError(f"No use text for coupler {circuit_name} built as {coupler.kind!r}")


def coupler_use_lines(parts: ResolvedParts, circuit_name: str) -> list[str] | None:
    """The standard-values lines of a coupler built as a T or an adjustable T; ``None`` for a
    direct part."""
    use = coupler_use(parts, circuit_name)
    if use is None:
        return None
    lines = wrap_keeping_units(
        use.full_text, _WIDTH, initial_indent=_USE_LABEL, subsequent_indent=_CONTINUATION
    )
    coupler = parts.coupler(circuit_name)
    assert coupler is not None
    if coupler.kind != "tee":
        return lines
    note = no_fit_text(parts, coupler)
    if note is not None:
        lines += wrap_keeping_units(
            f"Note: {note}", _WIDTH, initial_indent="  ", subsequent_indent=_NOTE_INDENT
        )
    return lines


def adjustable_fallback_text(coupler: CouplerRealization) -> str:
    """Why an adjustable T that was asked for is not used."""
    used = "a capacitor T" if coupler.kind == "tee" else "the direct part"
    return (
        f'The adjustable capacitor T asked for ("Coupler parts" Adjustable capacitor T) is not '
        "used: no packaged trimmer covers what its part to ground must reach while every tank "
        f"beside it keeps a fit, so {used} is used."
    )


def coupler_note_lines(parts: ResolvedParts, circuit_name: str) -> list[str]:
    """The note under a coupler that was asked to be a T or an adjustable T (its fallback)."""
    coupler = parts.coupler(circuit_name)
    if coupler is None or not coupler.substituted:
        return []
    if coupler.asked == COUPLER_ADJUSTABLE_TEE:
        return wrap_keeping_units(
            f"Note: {adjustable_fallback_text(coupler)}",
            _WIDTH,
            initial_indent="  ",
            subsequent_indent="    ",
        )
    return wrap_keeping_units(
        f"Note: {fallback_text(coupler)}", _WIDTH, initial_indent="  ", subsequent_indent="    "
    )


def coupler_payload(parts: ResolvedParts, circuit_name: str) -> dict[str, Any] | None:
    """The JSON ``coupler_parts`` object of one coupler between resonators."""
    coupler = parts.coupler(circuit_name)
    if coupler is None:
        return None
    tee = coupler.tee
    tee_object = None
    if tee is not None:
        stray = coupler.junction_stray_f
        tee_object = {
            "arm": {"value_farads": tee.arm_f, "tolerance_farads": tee.arm_tolerance_f},
            "shunt": {"value_farads": tee.shunt_f, "tolerance_farads": tee.shunt_tolerance_f},
            "junction_stray_farads": stray,
            "coupling_before_stray_farads": tee.coupling_f(),
            "coupling_with_stray_farads": tee.coupling_f(stray),
            "tank_loading_farads": list(tee.loading_f),
        }
    return {
        "mode": coupler.mode,
        "asked": coupler.asked,
        "used": coupler.kind,
        "worst_case_pct": coupler.worst_case_pct,
        "limit_pct": LIMIT_PCT,
        "tee": tee_object,
        "fallback_tanks": [display_component_name(name) for name in coupler.fallback_tanks],
        "tee_possible": not coupler.no_tee_possible,
        "tanks_beside_fit": parts.coupler_parts(circuit_name).fits,
        "kept_as_asked_without_fit": not coupler.chain_feasible,
        "tee_candidates_considered": coupler.candidates,
        "tee_candidates_cut": coupler.candidates_cut,
        **_adjustable_fields(parts, circuit_name),
    }


def _adjustable_fields(parts: ResolvedParts, circuit_name: str) -> dict[str, Any]:
    """An adjustable T's JSON object (``adjustable``); nothing for any other coupler, so their
    records are unchanged."""
    from .trimmer_display import adjustable_payload

    tee = parts.adjustable_tee(circuit_name)
    if tee is None:
        return {}
    return {
        "adjustable": {
            "arm": {"value_farads": tee.arm_f, "tolerance_farads": tee.arm_tolerance_f},
            "shunt": adjustable_payload(tee.split, tee.need_f, tee.frequency_hz),
            "tank_loading_farads": list(tee.loading_f),
        }
    }


CSV_COUPLER_HEADER = [
    "CouplerParts",
    "CouplerArmPF",
    "CouplerShuntPF",
    "CouplerBeforeStrayPF",
    "CouplerWithStrayPF",
    "CouplerWorstCasePct",
    "CouplerFallbackTanks",
]
# A T row's standard-value recommendation columns describe the T, not the direct part.
TEE_RECOMMENDATION_KIND = "tee"


ADJUSTABLE_TEE_RECOMMENDATION_KIND = COUPLER_ADJUSTABLE_TEE


def tee_recommendation(parts: ResolvedParts, circuit_name: str) -> dict[str, str] | None:
    """The recommendation columns of a coupler built as a T or an adjustable T (``None`` for
    any other row)."""
    if parts.adjustable_tee(circuit_name) is not None:
        return {
            "RecommendedStdKind": ADJUSTABLE_TEE_RECOMMENDATION_KIND,
            "RecommendedStdValues": adjustable_tee_text(parts, circuit_name),
            "RecommendedStdErrorPct": format_fixed(0.0, 1),
            "RecommendationStatus": "recommended",
            "RecommendationReason": "adjustable_capacitor_tee",
            "RecommendationWarnings": "",
        }
    tee = parts.tee(circuit_name)
    if tee is None:
        return None
    coupler = parts.coupler(circuit_name)
    assert coupler is not None
    error = (tee.coupling_f() - coupler.target_f) / coupler.target_f * 100
    return {
        "RecommendedStdKind": TEE_RECOMMENDATION_KIND,
        "RecommendedStdValues": f"{tee_values_text(coupler)}",
        "RecommendedStdErrorPct": format_fixed(error, 1),
        "RecommendationStatus": "recommended",
        "RecommendationReason": "capacitor_tee",
        "RecommendationWarnings": "",
    }


def coupler_csv_columns(parts: ResolvedParts, circuit_name: str) -> list[str]:
    """One coupler row's columns; blank for every other row."""
    coupler = parts.coupler(circuit_name)
    if coupler is None:
        return [""] * len(CSV_COUPLER_HEADER)
    worst = coupler.worst_case_pct
    adjustable = parts.adjustable_tee(circuit_name)
    if adjustable is not None:
        fixed = adjustable.split.fixed_parts_f
        return [
            coupler.kind,
            format_fixed(adjustable.arm_f * 1e12, 2),
            format_fixed(fixed[0] * 1e12, 2) if fixed else "",
            "",
            "",
            format_fixed(worst, 2),
            "",
        ]
    tee = coupler.tee if coupler.kind == "tee" else None
    return [
        coupler.kind,
        "" if tee is None else format_fixed(tee.arm_f * 1e12, 2),
        "" if tee is None else format_fixed(tee.shunt_f * 1e12, 2),
        "" if tee is None else format_fixed(tee.coupling_f() * 1e12, 4),
        "" if tee is None else format_fixed(tee.coupling_f(coupler.junction_stray_f) * 1e12, 4),
        "" if worst is None else format_fixed(worst, 2),
        " ".join(display_component_name(name) for name in coupler.fallback_tanks),
    ]
