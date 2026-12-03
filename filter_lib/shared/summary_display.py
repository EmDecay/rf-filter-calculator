"""The pieces of the summary (the table at ``--detail summary``) both filter categories share.

The summary is a second renderer beside the full report: it reuses the full report's text
decisions (each part's use text, the verdict's findings, the header rows, the topology) and
leaves the method notes, rules and part details to the full report.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .capacitor_grades import require_grade
from .component_realization import CALCULATED_VALUE_METHODS
from .display_helpers import wrap_keeping_units
from .inductor_display import suggestion_summary_text
from .inductor_suggestion import NO_SUGGESTION_PHRASE
from .resolved_parts import InductorParts, ResolvedParts

if TYPE_CHECKING:
    from .build_types import BuildAnalysisResult

# The parts list and the lines after it wrap to an 80-column terminal.
SUMMARY_WRAP_WIDTH = 80
PARTS_LABEL = "Parts"
CALCULATED_PARTS_HEADING = f"{PARTS_LABEL} (calculated values)"
# An inductor's use text when no suggestion qualifies, and when the build simulation used
# the calculated inductance.
NO_SUGGESTION_TEXT = NO_SUGGESTION_PHRASE[0].lower() + NO_SUGGESTION_PHRASE[1:]
BUILT_AS_CALCULATED_TEXT = "calculated value (used in the build simulation)"
_ROW_INDENT = "  "
_COLUMN_GAP = "  "


def parts_heading(parts: ResolvedParts, shows_standard_values: bool) -> str:
    """``Parts (E24 capacitors, standard grade)`` when capacitors get standard parts, else
    ``Parts (calculated values)``."""
    if not shows_standard_values:
        return CALCULATED_PARTS_HEADING
    grade = require_grade(parts.match_policy.grade).label.lower()
    return f"{PARTS_LABEL} ({parts.eseries} capacitors, {grade} grade)"


@dataclass(frozen=True)
class PartRow:
    """One row of the parts list: the part's name, its calculated value and what to use
    (``None`` when the summary names no part for it)."""

    name: str
    value: str
    use: str | None = None


def calculated_value_text(
    value: float, formatter: Callable[[float], str], unit: str, raw: bool
) -> str:
    """A calculated value as the component table prints it (``:.6e`` with its unit when raw)."""
    return f"{value:.6e} {unit}" if raw else formatter(value)


def parts_list_lines(heading: str, rows: Sequence[PartRow]) -> list[str]:
    """The parts list: a blank line, its heading, then one row per part.

    Names and values line up in columns; a long use text wraps under its own column.
    """
    name_width = max(len(row.name) for row in rows)
    value_width = max(len(row.value) for row in rows)
    lines = ["", heading]
    for row in rows:
        lead = f"{_ROW_INDENT}{row.name:<{name_width}}{_COLUMN_GAP}{row.value:>{value_width}}"
        if row.use is None:
            lines.append(lead.rstrip())
            continue
        lead += _COLUMN_GAP
        lines.extend(
            wrap_keeping_units(
                row.use,
                SUMMARY_WRAP_WIDTH,
                initial_indent=lead,
                subsequent_indent=" " * len(lead),
            )
        )
    return lines


# A figure stays on one line: a number and its decibels (``2.42 dB``), a Qu and its value
# (``Qu 100``); ``wrap_keeping_units`` turns the no-break space back into a space.
_KEPT_TOGETHER = re.compile(r"(\d) (?=dB\b)|(\bQu) (?=\d)")


def wrapped_lines(text: str) -> list[str]:
    """A paragraph of the summary, wrapped at its width, its further lines indented."""
    joined = _KEPT_TOGETHER.sub(lambda match: f"{match.group(1) or match.group(2)}\u00a0", text)
    return wrap_keeping_units(joined, SUMMARY_WRAP_WIDTH, subsequent_indent="  ")


def inductor_use_text(
    inductor: InductorParts, build_analysis: BuildAnalysisResult | None = None
) -> str:
    """What the parts list names for an inductor (shown only with inductor suggestions).

    Without a build simulation: the suggestion "best" shows. With one: what the build used for
    it, its pick or the calculated value, never a suggestion the build did not use.
    """
    if build_analysis is None:
        best = inductor.best
        return NO_SUGGESTION_TEXT if best is None else suggestion_summary_text(best)
    substitution = next(
        (
            item
            for item in build_analysis.nominal_realization.substitutions
            if item.logical_name == inductor.name
        ),
        None,
    )
    if substitution is None:
        raise ValueError(f"The build simulation has no part for {inductor.name}")
    if substitution.method in CALCULATED_VALUE_METHODS:
        return BUILT_AS_CALCULATED_TEXT
    pick = inductor.build_pick
    if pick is None or pick.part_name != substitution.part_name:
        raise ValueError(f"The build simulation used another part for {inductor.name}")
    return suggestion_summary_text(pick)
