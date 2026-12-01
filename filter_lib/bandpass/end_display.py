"""How each band-pass end is built, as the table, JSON and CSV show it.

Every surface reads the one record ``design()`` resolved (``ResolvedParts.ends``): a series
end is its plain choice; a tapped end is the catalogued pair the joint search chose (its part
to the end tank and its part to ground) with the worst case of the external Q it gives, or no
pair, when the build holds the calculated values.
"""

from __future__ import annotations

from typing import Any

from ..shared.display_helpers import wrap_keeping_units
from ..shared.end_coupling import (
    END_TAPPED,
    end_coupler_of,
    end_parts,
    has_end_coupling,
    tapped_shunt_name,
)
from ..shared.formatting import format_capacitance, format_fixed
from ..shared.resolved_parts import EndRealization, ResolvedParts
from ..shared.tapped_end_parts import END_ERROR_LIMIT
from .coupler_display import _CONTINUATION, _USE_LABEL, _WIDTH

END_LIMIT_PCT = float(END_ERROR_LIMIT * 100)

# One sentence for the standard-values section when an end is tapped.
TAPPED_SECTION_NOTE = (
    "A tapped end connects its port to a tap between two catalogued parts of 1 pF or more: "
    "one to the end resonator (Ce_in1, Ce_out1) and one to ground (Ce_in2, Ce_out2). Its "
    "worst case is the external Q's with both parts at either end of their tolerance "
    f"(limit {END_LIMIT_PCT:g}%)."
)
# Why a tapped end has no parts (spec section 7: never a series part in its place).
NO_TAPPED_PAIR_TEXT = (
    "none: no catalogued pair of parts fits the calculated tapped values, and a series part "
    "would change the design; the build simulation uses the calculated values"
)


def _table_name(coupler: str) -> str:
    return "Ce_in" if coupler == "CIN" else "Ce_out"


def tapped_pair_text(end: EndRealization) -> str:
    """``3.30 pF to Cp1 and 22.00 pF to ground``-style text of a tapped end's pair."""
    pair = end.tapped
    assert pair is not None
    table = _table_name(end.name)
    return (
        f"{table}1 {format_capacitance(pair.series_f)} and {table}2 "
        f"{format_capacitance(pair.shunt_f)}; external Q worst case ±{pair.worst_case_pct:.1f}%"
    )


def adjustable_shunt_text(end: EndRealization) -> str:
    """``1.80 pF + trimmer KF8`` (or ``trimmer KF8 alone``): an adjustable end's part to
    ground."""
    adjustable = end.adjustable
    assert adjustable is not None
    trimmer = f"trimmer {adjustable.split.trimmer.part_name}"
    fixed = adjustable.split.fixed_parts_f
    return f"{format_capacitance(fixed[0])} + {trimmer}" if fixed else f"{trimmer} alone"


def _adjustable_use_lines(end: EndRealization, circuit_name: str) -> list[str]:
    adjustable = end.adjustable
    assert adjustable is not None
    table = _table_name(end.name)
    if circuit_name == tapped_shunt_name(end.name):
        text = (
            f"{adjustable_shunt_text(end)} (the adjustable tapped end with {table}1; alignment "
            "sets its loading; see Adjustable Coupling)"
        )
    else:
        text = (
            f"{format_capacitance(adjustable.series_f)} (the adjustable tapped end: {table}2 is "
            f"{adjustable_shunt_text(end)})"
        )
    return wrap_keeping_units(
        text, _WIDTH, initial_indent=_USE_LABEL, subsequent_indent=_CONTINUATION
    )


def end_use_lines(parts: ResolvedParts, circuit_name: str) -> list[str] | None:
    """The standard-values lines of a tapped end's part; ``None`` for any other row.

    The part to the tank names the pair and its worst case; the part to ground points to it.
    """
    coupler = end_coupler_of(circuit_name)
    end = parts.tapped_end(coupler) if coupler is not None else None
    if end is None:
        return None
    if end.adjustable is not None:
        return _adjustable_use_lines(end, circuit_name)
    if end.tapped is None:
        if circuit_name == tapped_shunt_name(end.name):
            return [f"{_USE_LABEL}none (see {_table_name(end.name)}1)"]
        return wrap_keeping_units(
            NO_TAPPED_PAIR_TEXT,
            _WIDTH,
            initial_indent=_USE_LABEL,
            subsequent_indent=_CONTINUATION,
        )
    if circuit_name == tapped_shunt_name(end.name):
        return [
            f"{_USE_LABEL}{format_capacitance(end.tapped.shunt_f)} (the tapped pair with "
            f"{_table_name(end.name)}1)"
        ]
    return wrap_keeping_units(
        f"{format_capacitance(end.tapped.series_f)} (the tapped pair: {tapped_pair_text(end)})",
        _WIDTH,
        initial_indent=_USE_LABEL,
        subsequent_indent=_CONTINUATION,
    )


def end_payload(parts: ResolvedParts, circuit_name: str) -> dict[str, Any] | None:
    """The JSON ``end_parts`` object of an end capacitor's row (``None`` for any other row)."""
    coupler = end_coupler_of(circuit_name)
    end = parts.end(coupler) if coupler is not None else None
    if end is None:
        return None
    payload: dict[str, Any] = {
        "end": "input" if end.name == "CIN" else "output",
        "kind": end.kind,
        "worst_case_pct": end.worst_case_pct,
        "limit_pct": END_LIMIT_PCT,
    }
    if end.kind != END_TAPPED:
        return payload
    pair = end.tapped
    payload.update(
        {
            "part": "to_ground" if circuit_name == tapped_shunt_name(end.name) else "to_tank",
            "pair": None
            if pair is None
            else {
                "to_tank": {
                    "value_farads": pair.series_f,
                    "tolerance_farads": pair.series_tolerance_f,
                },
                "to_ground": {
                    "value_farads": pair.shunt_f,
                    "tolerance_farads": pair.shunt_tolerance_f,
                },
                "tank_loading_farads": list(pair.loading_f),
            },
            "no_catalogued_pair": end.no_pair,
            "tank_beside_fits": parts.coupler_parts(end.name).fits,
            "kept_without_fit": not end.chain_feasible,
            "pair_candidates_considered": end.candidates,
            "pair_candidates_cut": end.candidates_cut,
        }
    )
    if end.adjustable is not None:
        # Only an adjustable end has these, so a tapped end's record is unchanged.
        from .trimmer_display import adjustable_payload

        adjustable = end.adjustable
        payload["adjustable"] = {
            "to_tank": {
                "value_farads": adjustable.series_f,
                "tolerance_farads": adjustable.series_tolerance_f,
            },
            "to_ground": adjustable_payload(
                adjustable.split, adjustable.need_f, adjustable.frequency_hz
            ),
            "port_loading_target_s": adjustable.target_s,
            "tank_loading_farads": list(adjustable.loading_f),
        }
    elif end.substituted:
        payload["adjustable_asked_but_not_used"] = True
    return payload


# A tapped end's rows recommend their part of the pair, not their plain choice.
TAPPED_RECOMMENDATION_KIND = "tapped"
ADJUSTABLE_RECOMMENDATION_KIND = "adjustable-tapped"


def tapped_recommendation(parts: ResolvedParts, circuit_name: str) -> dict[str, str] | None:
    """The recommendation columns of a tapped end's row (``None`` for any other row)."""
    coupler = end_coupler_of(circuit_name)
    end = parts.tapped_end(coupler) if coupler is not None else None
    if end is None:
        return None
    if end.adjustable is not None:
        shunt = circuit_name == tapped_shunt_name(end.name)
        return {
            "RecommendedStdKind": ADJUSTABLE_RECOMMENDATION_KIND,
            "RecommendedStdValues": adjustable_shunt_text(end)
            if shunt
            else format_capacitance(end.adjustable.series_f),
            "RecommendedStdErrorPct": "",
            "RecommendationStatus": "recommended",
            "RecommendationReason": "adjustable_tapped_end",
            "RecommendationWarnings": "",
        }
    pair = end.tapped
    if pair is None:
        return {
            "RecommendedStdKind": "",
            "RecommendedStdValues": "",
            "RecommendedStdErrorPct": "",
            "RecommendationStatus": "no_catalogued_pair",
            "RecommendationReason": "tapped_end",
            "RecommendationWarnings": "",
        }
    shunt = circuit_name == tapped_shunt_name(end.name)
    value, target = (pair.shunt_f, end.shunt_target_f) if shunt else (pair.series_f, end.target_f)
    return {
        "RecommendedStdKind": TAPPED_RECOMMENDATION_KIND,
        "RecommendedStdValues": format_capacitance(value),
        "RecommendedStdErrorPct": format_fixed((value - target) / target * 100, 1),
        "RecommendationStatus": "recommended",
        "RecommendationReason": "tapped_end",
        "RecommendationWarnings": "",
    }


def end_csv_columns(parts: ResolvedParts, circuit_name: str) -> list[str] | None:
    """An end row's coupler columns (its kind and worst case); ``None`` for any other row."""
    coupler = end_coupler_of(circuit_name)
    end = parts.end(coupler) if coupler is not None else None
    if end is None:
        return None
    worst = end.worst_case_pct
    return [end.kind, "", "", "", "", "" if worst is None else format_fixed(worst, 2), ""]


def external_q_source(result: dict, end: str) -> str:
    """What sets one port's external Q in the table (`` (set by Ce_in)``)."""
    if not has_end_coupling(result):
        return ""
    names = [table for table, _circuit, _value in end_parts(result, end)]
    return f" (set by {' and '.join(names)})"
