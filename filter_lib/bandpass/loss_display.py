"""The band-pass loss block's figures with the parts: the Qu needed and the stated-Q rows.

Spec section 11. Both use the model of ``model_diagnostics``: a uniform resonator Qu as one
series resistance in each tank inductor, set at f0, and the exact circuit's added centre loss.
The table prints them after the Cohn comparison; JSON carries ``qu_needed`` (from the result)
and ``stated_q_loss`` (one record per scenario row).
"""

from __future__ import annotations

import math
from typing import Any

from ..shared.circuit_display_names import display_component_name, format_name_list
from ..shared.display_helpers import wrap_keeping_units
from ..shared.formatting import format_fixed, format_frequency
from .model_diagnostics import (
    EVALUATED,
    NO_PART,
    NO_STATED_Q,
    NOT_MONOTONIC,
    OUTSIDE_BRACKET,
    OUTSIDE_NUMERIC_RANGE,
    QU_BRACKET,
    RESIDUAL_ABOVE_LIMIT,
    SOLVED,
    UNUSABLE_RATING,
    LossFigures,
    LossScenario,
)

# The block's lines wrap at the band-pass table's warning width.
LOSS_WRAP_WIDTH = 96
QU_NEEDED_LABEL = "Resonator Qu needed for added loss at f₀:"
STATED_Q_LABEL = "With each suggested coil at its stated minimum Q (capacitors lossless):"
# The row says so when the maker's test frequency is not the model's (spec section 11).
Q_AT_F0_NOT_STATED = "the part's Q at f₀ is not stated"

_UNAVAILABLE = {
    NOT_MONOTONIC: (
        f"the added loss does not fall steadily as Qu rises from {QU_BRACKET[0]:g} to "
        f"{QU_BRACKET[1]:g}"
    ),
    OUTSIDE_BRACKET: f"not reached with Qu from {QU_BRACKET[0]:g} to {QU_BRACKET[1]:g}",
    RESIDUAL_ABOVE_LIMIT: "the solve did not settle within 0.001 dB",
    OUTSIDE_NUMERIC_RANGE: "outside the numeric range",
}


def qu_text(qu: float) -> str:
    """A Qu needed, rounded up to a whole number (a coil needs at least that Q)."""
    return f"{math.ceil(qu)}"


def qu_needed_lines(result: dict) -> list[str]:
    """``Resonator Qu needed for added loss at f₀: 556 for 1 dB, 277 for 2 dB, 184 for 3 dB``."""
    record = result.get("qu_needed")
    if record is None:
        return []
    pieces = []
    for item in record["added_center_loss"]:
        loss = f"{item['added_loss_db']:g} dB"
        if item["status"] == SOLVED:
            pieces.append(f"{qu_text(item['resonator_qu'])} for {loss}")
        else:
            pieces.append(f"unavailable for {loss} ({_UNAVAILABLE[item['reason']]})")
    reasons = {item.get("reason") for item in record["added_center_loss"]}
    if all(item["status"] != SOLVED for item in record["added_center_loss"]) and len(reasons) == 1:
        [reason] = reasons
        return [f"{QU_NEEDED_LABEL} unavailable ({_UNAVAILABLE[reason]})"]
    return [f"{QU_NEEDED_LABEL} {', '.join(pieces)}"]


def _inductors(row: LossScenario) -> str:
    return format_name_list(display_component_name(name) for name in row.inductors)


def scenario_row_text(row: LossScenario) -> str:
    """One scenario row: the part, its stated Q and where, the model frequency and the loss."""
    names = _inductors(row)
    if row.status == NO_PART:
        return f"{names}: no part chosen, so no stated Q"
    head = f"{row.part_name} ({names})"
    if row.status == NO_STATED_Q:
        return f"{head}: its maker states no Q, so its loss is not checked"
    stated = (
        f"stated minimum Q {row.stated_q:g} at {format_frequency(row.q_test_frequency_hz)}, "
        f"modelled at {format_frequency(row.model_frequency_hz)}"
    )
    if row.status == OUTSIDE_NUMERIC_RANGE:
        return f"{head}: {stated}: the loss is outside the numeric range"
    if row.status == UNUSABLE_RATING:
        return f"{head}: {stated}: outside the Q range the calculator accepts, so not used"
    if row.status != EVALUATED:
        raise ValueError(f"unknown loss scenario status {row.status!r}")
    text = f"{head}: {stated}: {format_fixed(row.added_loss_db, 2)} dB added loss"
    if not row.q_stated_at_model_frequency:
        text += f"; {Q_AT_F0_NOT_STATED}"
    return text


def loss_block_lines(result: dict, loss: LossFigures | None) -> list[str]:
    """The Qu needed, then one labelled row per distinct suggested coil."""
    lines = qu_needed_lines(result)
    if loss is not None and loss.scenarios:
        lines.append(STATED_Q_LABEL)
        for row in loss.scenarios:
            lines.extend(
                wrap_keeping_units(
                    scenario_row_text(row),
                    LOSS_WRAP_WIDTH,
                    initial_indent="  ",
                    subsequent_indent="    ",
                )
            )
    return lines


def stated_q_loss_payload(loss: LossFigures | None) -> list[dict[str, Any]] | None:
    """JSON ``stated_q_loss``: one record per scenario row (``None`` without parts)."""
    if loss is None:
        return None
    return [
        {
            "part_name": row.part_name,
            "kind": row.kind,
            "inductors": [display_component_name(name) for name in row.inductors],
            "status": row.status,
            "stated_q_min": row.stated_q,
            "q_test_frequency_hz": row.q_test_frequency_hz,
            "model_frequency_hz": row.model_frequency_hz,
            "q_stated_at_model_frequency": (
                None if row.stated_q is None else row.q_stated_at_model_frequency
            ),
            "added_center_loss_db": row.added_loss_db,
            "capacitors_lossless": True,
        }
        for row in loss.scenarios
    ]
