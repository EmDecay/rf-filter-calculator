"""Single text renderer for design results: table, quiet, JSON, and CSV.

The category formatters below stay the source of truth for each format; this module
only selects them and places the realized-build analysis, so the CLI, wizard, and web
emit the same bytes for the same options.
"""

from __future__ import annotations

from types import ModuleType

from .buildability import Verdict, buildability_verdict
from .design_result import DesignResult
from .render_options import RenderOptions

BUILD_TARGET_NOTE = (
    "Above: the ideal design. Below: a simulation of building it with the chosen parts."
)


def _formatters(category: str) -> ModuleType:
    """Return the module providing ``format_json``/``format_csv``/``format_quiet``."""
    if category == "lowpass":
        from ..lowpass import display
    elif category == "highpass":
        from ..highpass import display
    elif category == "bandpass":
        from ..bandpass import formatters as display
    else:
        raise ValueError("Unknown filter category")
    return display


def _table_lines(outcome: DesignResult, options: RenderOptions, verdict: Verdict) -> list[str]:
    if outcome.category == "bandpass":
        from ..bandpass.display import format_table_lines

        return format_table_lines(
            outcome.result,
            outcome.parts,
            raw=options.raw,
            show_plot=options.show_plot,
            coupling_advice=outcome.coupling_advice,
            verdict=verdict,
            loss=outcome.loss,
        )

    from ..shared.lp_hp_display import CAPACITOR_MATCH, LpHpRenderOptions, render_results_lines

    display = _formatters(outcome.category)
    config = (
        display.LOWPASS_DISPLAY_CONFIG
        if outcome.category == "lowpass"
        else display.HIGHPASS_DISPLAY_CONFIG
    )
    return render_results_lines(
        outcome.result,
        LpHpRenderOptions(
            config=config,
            parts=outcome.parts,
            raw=options.raw,
            show_plot=options.show_plot,
            match=CAPACITOR_MATCH,
            verdict=verdict,
        ),
    )


def render_lines(outcome: DesignResult, options: RenderOptions) -> list[str]:
    """Render ``outcome`` as output lines; join with ``\\n`` to get the document.

    Machine formats return one element without a trailing newline. Table output
    appends the realized-build block when the outcome carries one. Every format reads
    the outcome's resolved parts; how much of the inductor suggestions the table shows
    is the request's ``inductor_suggestions``. The table (after its header), JSON and CSV
    carry the buildability verdict this document gets (``buildability_verdict``); values
    only carries none.
    """
    build_analysis = outcome.build_analysis
    if build_analysis is not None:
        options.validate_for_build()
    display = _formatters(outcome.category)
    result = outcome.result
    if options.output_format == "quiet":
        return [display.format_quiet(result, options.raw)]
    verdict = buildability_verdict(outcome, options)

    if options.output_format == "json":
        if outcome.category == "bandpass":
            return [
                display.format_json(
                    result,
                    outcome.parts,
                    build_analysis=build_analysis,
                    coupling_advice=outcome.coupling_advice,
                    verdict=verdict,
                    loss=outcome.loss,
                )
            ]
        return [
            display.format_json(
                result, outcome.parts, build_analysis=build_analysis, verdict=verdict
            )
        ]
    if options.output_format == "csv":
        return [display.format_csv(result, outcome.parts, verdict=verdict)]

    lines = _without_trailing_blank_lines(_table_lines(outcome, options, verdict))
    if build_analysis is not None:
        from ..shared.build_output import format_build_analysis_block

        if options.build_target_note:
            lines.extend(("", BUILD_TARGET_NOTE))
        # The block opens with a blank line: one blank line between sections.
        lines.extend(format_build_analysis_block(build_analysis))
    return _without_trailing_blank_lines(lines)


def _without_trailing_blank_lines(lines: list[str]) -> list[str]:
    """``lines`` without the blank lines (and line feeds) at their end.

    A document never ends with a blank line, on any surface: the CLI's ``print`` adds its
    one line feed, as for every other format, and the web and wizard show it as it is.
    """
    lines = list(lines)
    while lines and not lines[-1].strip():
        lines.pop()
    if lines:
        lines[-1] = lines[-1].rstrip("\n")
    return lines
