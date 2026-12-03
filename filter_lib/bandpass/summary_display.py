"""The band-pass summary (``--detail summary``): the build summary every surface shows first.

It shares the full report's text decisions (``display.py``): the header's formatted values and
check rows, the verdict's findings, the design warnings, the topology, each part's use text
(``display.capacitor_use``) and the plot; it leaves the method notes, the selection rules and
each part's details to the full report.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..shared.band_presets import allocation_lines, band_preset_lines, header_line
from ..shared.buildability_display import verdict_summary_lines
from ..shared.end_coupling import is_tapped
from ..shared.formatting import format_capacitance, format_inductance, format_restated_value
from ..shared.inductor_suggestion import NON_DEFAULT_TABLE_DETAILS
from ..shared.resolved_parts import ResolvedParts
from ..shared.summary_display import (
    PartRow,
    calculated_value_text,
    inductor_use_text,
    parts_heading,
    parts_list_lines,
    wrapped_lines,
)
from .display import (
    BandpassResult,
    capacitor_use,
    check_rows,
    design_warning_lines,
    end_coupling_text,
    format_suggestion_block_lines,
    frequency_response_lines,
    header_frequencies,
    loss_summary_text,
    rejection_summary_text,
    title_lines,
    topology_lines,
)
from .formatters import RESONATOR_INDUCTOR, capacitor_parts
from .trimmer_display import alignment_summary_text, sized_for_note

if TYPE_CHECKING:
    from ..shared.build_types import BuildAnalysisResult


def format_summary_lines(
    result: BandpassResult,
    parts: ResolvedParts,
    *,
    raw: bool = False,
    show_plot: bool = False,
    coupling_advice=None,
    verdict=None,
    loss=None,
    build_analysis: BuildAnalysisResult | None = None,
) -> list[str]:
    """Render the band-pass summary as lines, for the CLI, the wizard and the web.

    The arguments are ``format_table_lines``'s; ``build_analysis`` is the build simulation,
    whose inductors the parts list names (``None`` without one). ``loss`` (the stated-Q
    figures) stays in the full report.
    """
    lines = summary_header_lines(result)
    lines.extend(verdict_summary_lines(verdict))
    lines.extend(design_warning_lines(result))
    lines.extend(topology_lines(result, parts, raw))
    standard = bool(parts.eseries) and not raw
    lines.extend(_parts_lines(result, parts, standard, raw, build_analysis))
    if parts.shows_suggestions and parts.inductor_detail in NON_DEFAULT_TABLE_DETAILS:
        lines.extend(_without_trailing_blank_lines(format_suggestion_block_lines(result, parts)))
    lines.extend(_figure_lines(result, coupling_advice if standard else None))
    if show_plot:
        lines.extend(frequency_response_lines(result))
    return lines


def summary_header_lines(result: BandpassResult) -> list[str]:
    """The title, the band preset, the passband and design rows, the check rows and the rule."""
    preset = result.get("band_preset")
    center, low, high, bandwidth = header_frequencies(result)
    lines = title_lines(result)
    if preset is not None:
        lines.extend([*band_preset_lines(preset), *allocation_lines(preset)])
    lines.extend(
        header_line(
            "Passband",
            f"f₀ {center}, -3 dB {low} to {high} ({bandwidth}, {result['fbw'] * 100:.2f}%)",
        )
    )
    design = (
        f"{result['n_resonators']} resonators, top-coupled, {format_restated_value(result['z0'])} Ω"
    )
    if result["ripple_db"] is not None:
        design += f", ripple {result['ripple_db']} dB"
    if is_tapped(result):
        ends = end_coupling_text(result)
        design += f"; {ends[0].lower()}{ends[1:]}"
    lines.extend(header_line("Design", design))
    lines.extend(check_rows(result))
    lines.append("=" * 50)
    return lines


def _parts_lines(
    result: BandpassResult,
    parts: ResolvedParts,
    standard: bool,
    raw: bool,
    build_analysis: BuildAnalysisResult | None,
) -> list[str]:
    """One row per capacitor in table order, one for the equal resonator inductors, then the
    notes on what the tanks are sized for and how adjustable parts are aligned."""
    rows = [
        PartRow(
            label,
            calculated_value_text(value, format_capacitance, "F", raw),
            capacitor_use(parts, circuit_name).text if standard else None,
        )
        for label, circuit_name, value in capacitor_parts(result)
    ]
    rows.append(
        PartRow(
            f"L1–L{result['n_resonators']}",
            calculated_value_text(result["L_resonant"], format_inductance, "H", raw),
            inductor_use_text(parts.inductor(RESONATOR_INDUCTOR), build_analysis)
            if parts.shows_suggestions
            else None,
        )
    )
    lines = parts_list_lines(parts_heading(parts, standard), rows)
    if not standard:
        return lines
    sized_for = sized_for_note(parts) if parts.tanks else None
    for note in (sized_for, alignment_summary_text(parts)):
        if note is not None:
            lines.extend(wrapped_lines(note))
    return lines


def _figure_lines(result: BandpassResult, coupling_advice) -> list[str]:
    """The loss at f₀, the rejection at the harmonics and the coupling advice, each when the
    design has it."""
    from ..design.coupling_advice import advice_summary_text

    texts = [
        loss_summary_text(result),
        rejection_summary_text(result),
        None if coupling_advice is None else advice_summary_text(coupling_advice),
    ]
    lines = [line for text in texts if text is not None for line in wrapped_lines(text)]
    return ["", *lines] if lines else []


def _without_trailing_blank_lines(lines: list[str]) -> list[str]:
    lines = list(lines)
    while lines and not lines[-1].strip():
        lines.pop()
    return lines
