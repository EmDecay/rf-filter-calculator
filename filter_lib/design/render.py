"""Single text renderer for design results: table, quiet, JSON, and CSV.

The category formatters below stay the source of truth for each format; this module
only selects them and places the realized-build analysis, so the CLI, wizard, and web
emit the same bytes for the same options.
"""

from __future__ import annotations

from types import ModuleType

from .buildability import Verdict, buildability_verdict
from .buildability_text import control_hint
from .design_result import DesignResult
from .render_options import DETAIL_FLAG, FULL, FULL_REPORT_LABEL, SUMMARY, RenderOptions

BUILD_TARGET_NOTE = (
    "Above: the ideal design. Below: a simulation of building it with the chosen parts."
)
# The summary's last line: where the rest of the report is, on every surface.
MORE_DETAIL_LINE = f"More detail: {control_hint(FULL_REPORT_LABEL, f'{DETAIL_FLAG} {FULL}')}"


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
    """The table before any build simulation: the full report or the summary."""
    summary = options.detail == SUMMARY
    if outcome.category == "bandpass":
        from ..bandpass.display import format_table_lines
        from ..bandpass.summary_display import format_summary_lines

        render = format_summary_lines if summary else format_table_lines
        extra = {"build_analysis": outcome.build_analysis} if summary else {}
        return render(
            outcome.result,
            outcome.parts,
            raw=options.raw,
            show_plot=options.show_plot,
            coupling_advice=outcome.coupling_advice,
            verdict=verdict,
            loss=outcome.loss,
            **extra,
        )

    from ..shared.lp_hp_display import (
        CAPACITOR_MATCH,
        LpHpRenderOptions,
        render_results_lines,
        render_summary_lines,
    )

    display = _formatters(outcome.category)
    config = (
        display.LOWPASS_DISPLAY_CONFIG
        if outcome.category == "lowpass"
        else display.HIGHPASS_DISPLAY_CONFIG
    )
    ladder_options = LpHpRenderOptions(
        config=config,
        parts=outcome.parts,
        raw=options.raw,
        show_plot=options.show_plot,
        match=CAPACITOR_MATCH,
        verdict=verdict,
    )
    if summary:
        return render_summary_lines(outcome.result, ladder_options, outcome.build_analysis)
    return render_results_lines(outcome.result, ladder_options)


def render_lines(outcome: DesignResult, options: RenderOptions) -> list[str]:
    """Render ``outcome`` as output lines; join with ``\\n`` to get the document.

    Machine formats return one element without a trailing newline. Table output is the
    full report or the summary (``options.detail``) and appends the build simulation block
    at that level when the outcome carries one; the summary ends with a pointer to the
    full report. Every format reads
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
    summary = options.detail == SUMMARY
    if build_analysis is not None:
        from ..shared.build_output import format_build_analysis_block, format_build_summary_block

        if options.build_target_note:
            lines.extend(("", BUILD_TARGET_NOTE))
        # The block opens with a blank line: one blank line between sections.
        block = format_build_summary_block if summary else format_build_analysis_block
        lines.extend(block(build_analysis))
    if summary:
        lines = [*_without_trailing_blank_lines(lines), "", MORE_DETAIL_LINE]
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
