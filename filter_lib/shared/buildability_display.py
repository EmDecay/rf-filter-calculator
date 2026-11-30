"""The buildability verdict as a table block, a JSON object and three CSV columns.

Every surface renders the one ``Verdict`` that ``design.buildability.buildability_verdict``
chose for its document, so the table, JSON and CSV share one record and the wizard and web
show the CLI's bytes.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

from .display_helpers import wrap_keeping_units

if TYPE_CHECKING:
    from ..design.buildability import Verdict

# The block's label in the table; its lines wrap to fit an 80-column terminal.
VERDICT_LABEL = "Verdict"
VERDICT_WRAP_WIDTH = 80
# Appended after every other CSV column (PD9): the headline and the lines about the whole
# design repeat on every row; each row carries the lines about its own part.
VERDICT_CSV_HEADER = ["Buildability", "BuildabilityDesignLines", "BuildabilityPartLines"]
CSV_LINE_SEPARATOR = " | "
# A number and its decibels stay on one line too (``0.30 dB``); ``wrap_keeping_units`` turns
# the no-break space back into a space.
_DECIBELS = re.compile(r"(\d) (?=dB\b)")


def verdict_table_lines(verdict: Verdict | None) -> list[str]:
    """The table's verdict block: a blank line, the headline, then each line indented."""
    if verdict is None:
        return []
    lines = ["", f"{VERDICT_LABEL}: {verdict.headline_text}"]
    for line in verdict.lines:
        lines.extend(
            wrap_keeping_units(
                _DECIBELS.sub("\\1\u00a0", line.text),
                VERDICT_WRAP_WIDTH,
                initial_indent="  ",
                subsequent_indent="    ",
            )
        )
    return lines


def verdict_payload(verdict: Verdict) -> dict[str, Any]:
    """The JSON ``buildability`` object: the headline and every line, in order."""
    return {
        "headline": verdict.headline,
        "headline_text": verdict.headline_text,
        "lines": [
            {"kind": line.kind, "code": line.code, "parts": list(line.parts), "text": line.text}
            for line in verdict.lines
        ],
    }


def verdict_csv_columns(verdict: Verdict | None, part: str) -> list[str]:
    """One row's verdict columns: the headline, the design's lines and ``part``'s own lines."""
    if verdict is None:
        return []
    design = [line.text for line in verdict.lines if not line.parts]
    own = [line.text for line in verdict.lines if part in line.parts]
    return [
        verdict.headline_text,
        CSV_LINE_SEPARATOR.join(design),
        CSV_LINE_SEPARATOR.join(own),
    ]
