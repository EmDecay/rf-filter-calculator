"""A catalog part's own lines, JSON build record, and CSV columns.

``inductor_display`` prints every inductor suggestion; this module supplies what only a
catalog part (a chip inductor or a catalog air-core coil) has: manufacturer, family,
package, catalog value, the maker's tolerance code, minimum SRF and Q, the inductance and
self-capacitance the model gives, the frequencies it stays within its allowances, and the
caveats. Pure formatters, no I/O.
"""

import math
import textwrap
from collections.abc import Sequence

from .chip_inductor_data import NANOHENRY, PERCENT
from .chip_selection import CATALOG_NOT_ASSESSED_WARNING, CatalogSuggestion
from .formatting import format_capacitance, format_fixed, format_frequency, format_inductance
from .srf_screen import DESIGN_ALLOWANCE_PCT, DRIFT_ALLOWANCE_PCT, describe_range

# Each rating with the frequency it is stated at: the catalog L at its test frequency,
# the minimum Q at its own, and the model's L and self-capacitance at the top of the check
# window (at the minimum SRF), then the frequencies where the part is within its allowances.
# A chip inductor fills the ``Chip`` columns and a catalog air-core coil the ``AirCoil``
# ones; the tolerance column is in percent of the catalog value for either unit of code.
_CSV_FIELDS = [
    "Manufacturer",
    "TolerancePct",
    "LTest_MHz",
    "SRFMin_MHz",
    "QMin",
    "QTest_MHz",
    "AchievedL_nH",
    "AchievedLAt_MHz",
    "SelfCapacitance_fF",
    "AllowanceLow_MHz",
    "AllowanceHigh_MHz",
    "SourceURL",
    "DriftAllowancePct",
    "DesignAllowancePct",
    "ModelBasis",
    "Warnings",
]
CSV_CHIP_HEADER: list[str] = [f"Chip{field}" for field in _CSV_FIELDS]
CSV_AIR_COIL_HEADER: list[str] = [f"AirCoil{field}" for field in _CSV_FIELDS]
# What the catalog figures rest on (the table's preamble says the same).
CATALOG_MODEL_BASIS = (
    "Inductance, self-capacitance and allowance range come from the parallel-LC part model with "
    "the maker's minimum SRF and catalog values measured in its fixture; board mounting "
    "changes the SRF."
)
# JSON spelling of a tolerance code's unit.
_JSON_UNITS = {PERCENT: "%", NANOHENRY: "nH"}

# Preamble lines wrap at the width of the section rule plus the indent.
_WRAP_WIDTH = 88
# The catalog caveats printed once above the suggestions, headed by the kinds shown.
CHIP_HEADING = "Chip inductors (wirewound; the maker's guaranteed tolerance and minimum SRF):"
AIR_COIL_HEADING = (
    "Air-core coils (catalog parts; the maker's guaranteed tolerance and minimum SRF):"
)
AIR_COIL_AND_CHIP_HEADING = (
    "Air-core coils (catalog parts) and chip inductors (wirewound); the maker's guaranteed "
    "tolerance and minimum SRF:"
)
CATALOG_MODEL_LINE = (
    "L at {top}: the part's inductance there at its minimum SRF. Self-capacitance: the "
    "upper bound from that SRF at the catalog inductance."
)


def checked_line(window_text: str) -> str:
    """What the catalog screen checks, over the design's check window."""
    return (
        f"Checked from {window_text}: SRF drift within ±{DRIFT_ALLOWANCE_PCT:g}% of the "
        f"catalog value, and tolerance plus drift within ±{DESIGN_ALLOWANCE_PCT:g}% of the "
        "target."
    )


def catalog_title(item: CatalogSuggestion) -> str:
    """The part's title after its rank and kind: part number, maker, family, package."""
    part = item.part
    family = part.family
    title = f"{part.part_number}  {family.manufacturer} {family.name}"
    return title if family.package is None else f"{title}, {family.package} package"


def _rating_line(item: CatalogSuggestion) -> str:
    part = item.part
    return (
        f"     {format_inductance(part.inductance_h)} {part.tolerance_text} at "
        f"{format_frequency(part.test_frequency_hz)}   SRF min "
        f"{format_frequency(part.srf_min_hz)}   Q min {part.q_min:g} at "
        f"{format_frequency(part.q_test_frequency_hz)}"
    )


def _model_line(item: CatalogSuggestion) -> str:
    screen = item.screen
    assert screen.achieved_h is not None
    return (
        f"     L at {format_frequency(item.window.high_hz)}: "
        f"{format_inductance(screen.achieved_h)}   Self-capacitance: "
        f"{format_capacitance(item.model.self_capacitance_f)}"
    )


def _allowance_line(item: CatalogSuggestion) -> str:
    allowance = item.screen.allowance_range_hz
    assert allowance is not None
    return f"     Within its allowances from {describe_range(allowance)}"


def _source_line(item: CatalogSuggestion) -> str:
    part = item.part
    source = part.family.source
    return f"     Source: {source.publisher} {source.title}, {source.revision}, {part.page}"


def catalog_detail_lines(item: CatalogSuggestion) -> list[str]:
    """The part's detail lines under its title: rating, model, allowance range, source."""
    return [_rating_line(item), _model_line(item), _allowance_line(item), _source_line(item)]


def catalog_compact_text(item: CatalogSuggestion) -> str:
    """One part on one line, after its rank and kind."""
    part = item.part
    screen = item.screen
    assert screen.achieved_h is not None
    return (
        f"{part.part_number} ({part.family.manufacturer})   "
        f"{format_inductance(screen.achieved_h)} at "
        f"{format_frequency(item.window.high_hz)}   {part.tolerance_text}   "
        f"SRF min {format_frequency(part.srf_min_hz)}"
    )


def catalog_summary_text(item: CatalogSuggestion) -> str:
    """``1812SMS-56NGLC (Coilcraft), 55.98 nH at 147 MHz, ±2%``: the part in the summary's
    parts list (its inductance at the top of the checked range, as the compact line gives)."""
    part = item.part
    screen = item.screen
    assert screen.achieved_h is not None
    return (
        f"{part.part_number} ({part.family.manufacturer}), "
        f"{format_inductance(screen.achieved_h)} at {format_frequency(item.window.high_hz)}, "
        f"{part.tolerance_text}"
    )


def _heading(shown: Sequence[CatalogSuggestion]) -> str:
    kinds = {item.part.kind for item in shown}
    if kinds == {"chip"}:
        return CHIP_HEADING
    if kinds == {"air-coil"}:
        return AIR_COIL_HEADING
    return AIR_COIL_AND_CHIP_HEADING


def catalog_preamble_lines(shown: Sequence[CatalogSuggestion]) -> list[str]:
    """The catalog caveats, printed once above the suggestions that show ``shown``."""
    window = shown[0].window
    lines = [_heading(shown)]
    for text in (
        checked_line(window.describe()),
        CATALOG_NOT_ASSESSED_WARNING,
        CATALOG_MODEL_LINE.format(top=format_frequency(window.high_hz)),
        CATALOG_MODEL_BASIS,
    ):
        lines.extend(textwrap.wrap(text, width=_WRAP_WIDTH, break_on_hyphens=False))
    return lines


def catalog_build_payload(item: CatalogSuggestion) -> dict:
    """The part's JSON build record (``tolerance_pct`` is percent of the catalog value;
    ``tolerance_code``, ``tolerance_value`` and ``tolerance_unit`` are the maker's code)."""
    part = item.part
    family = part.family
    source = family.source
    screen = item.screen
    allowance = screen.allowance_range_hz
    return {
        "manufacturer": family.manufacturer,
        "family": family.name,
        "package": family.package,
        "part_number": part.part_number,
        "catalog_inductance_henries": part.inductance_h,
        "test_frequency_hz": part.test_frequency_hz,
        "tolerance_pct": part.tolerance_pct,
        "tolerance_code": part.tolerance_code,
        "tolerance_value": part.tolerance_value,
        "tolerance_unit": _JSON_UNITS[part.tolerance_unit],
        "srf_min_hz": part.srf_min_hz,
        "q_min": part.q_min,
        "q_test_frequency_hz": part.q_test_frequency_hz,
        "measurement": family.measurement,
        "source": {
            "publisher": source.publisher,
            "title": source.title,
            "revision": source.revision,
            "url": source.url,
            "sha256": source.sha256,
            "page": part.page,
        },
        "model": {
            "l0_henries": item.model.l0_h,
            "self_capacitance_farads": item.model.self_capacitance_f,
            "inductance_at_check_top_henries": screen.achieved_h,
        },
        "check_window_hz": [item.window.low_hz, item.window.high_hz],
        "model_basis": CATALOG_MODEL_BASIS,
        "drift_allowance_pct": DRIFT_ALLOWANCE_PCT,
        "design_allowance_pct": DESIGN_ALLOWANCE_PCT,
        # The drift at the minimum SRF at the window's ends, and the range a real part's
        # drift lies in (between that and no drift, so it includes zero).
        "drift_at_minimum_srf_pct": None
        if screen.drift_at_ends is None
        else [value * 100.0 for value in screen.drift_at_ends],
        "drift_range_pct": None
        if screen.drift_range is None
        else [value * 100.0 for value in screen.drift_range],
        "worst_case_pct": None if screen.worst_case_pct is None else list(screen.worst_case_pct),
        "allowance_range_hz": None if allowance is None else list(allowance),
    }


def catalog_csv_columns(item: CatalogSuggestion | None) -> list[str]:
    """One kind's catalog CSV columns for one part, or blanks for another kind or none."""
    if item is None:
        return [""] * len(_CSV_FIELDS)
    part = item.part
    screen = item.screen
    assert screen.achieved_h is not None and screen.allowance_range_hz is not None
    low, high = screen.allowance_range_hz
    return [
        part.family.manufacturer,
        f"{part.tolerance_pct:g}",
        f"{part.test_frequency_hz / 1e6:g}",
        f"{part.srf_min_hz / 1e6:g}",
        f"{part.q_min:g}",
        f"{part.q_test_frequency_hz / 1e6:g}",
        format_fixed(screen.achieved_h * 1e9, 3),
        f"{item.window.high_hz / 1e6:.6g}",
        format_fixed(item.model.self_capacitance_f * 1e15, 2),
        # Rounded inward, like the table, so the printed range never claims too much.
        f"{math.ceil(low / 1e5) / 10:g}",
        f"{math.floor(high / 1e5) / 10:g}",
        part.family.source.url,
        f"{DRIFT_ALLOWANCE_PCT:g}",
        f"{DESIGN_ALLOWANCE_PCT:g}",
        CATALOG_MODEL_BASIS,
        CATALOG_NOT_ASSESSED_WARNING,
    ]
