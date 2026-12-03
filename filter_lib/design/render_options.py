"""Presentation choices for ``render_lines``, plus the build-simulation mode rules.

Each surface owns its defaults and maps them here: the CLI from its flags, the wizard
from ``FilterState.to_render_options()``, the web from its form. The standard capacitor
series is a design input (``DesignRequest.eseries``), not a presentation choice, so
every document of one design shows the same parts; so is the inductor suggestion detail
(``DesignRequest.inductor_suggestions``).
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from ..shared import q_labels
from ..shared.eseries import SUB_PF_OPTION_LABEL

# How much the table shows (``shared/report_detail.py``), re-exported for every surface.
from ..shared.report_detail import (  # noqa: F401  (re-exported)
    DEFAULT_DETAIL,
    DETAIL_FLAG,
    DETAILS,
    FULL,
    FULL_REPORT_LABEL,
    SUMMARY,
    SUMMARY_LABEL,
)

OUTPUT_FORMATS = ("table", "json", "csv", "quiet")

# The labels of the output controls the wizard and the web share, for every text that names
# one (the web form spells the same labels; ``tests/test_wizard_web_alignment.py``).
FORMAT_OPTION_LABEL = "Format"
ESERIES_OPTION_LABEL = "Standard capacitor values"
RAW_UNITS_LABEL = "Raw units (F, H)"
BUILD_OPTION_LABEL = "Simulate the built filter"
# The build simulation's inductor Q field (``--inductor-q``).
BUILD_INDUCTOR_Q_LABEL = q_labels.BUILD_INDUCTOR_Q_LABEL


def needs_eseries_message(subject: str) -> str:
    """The one wording for "``subject`` cannot work without standard capacitor values"."""
    return f"{subject} needs an E-series (E12, E24, or E96) to choose standard capacitor values"


# Rules every surface enforces; the wizard and web reuse these texts.
BUILD_NEEDS_ESERIES_MESSAGE = needs_eseries_message("Build simulation")
BUILD_NEEDS_TABLE_OR_JSON_MESSAGE = "Build simulation needs table or JSON output"
BUILD_NOT_WITH_VALUES_ONLY_MESSAGE = "Build simulation cannot be used with values-only output"
SUB_PF_NEEDS_ESERIES_MESSAGE = needs_eseries_message(f'"{SUB_PF_OPTION_LABEL}"')


def shows_design_warnings(output_format: str) -> bool:
    """True when the output is the component table, which lists the design warnings itself.

    Every other output (values only, JSON, CSV, SPICE, response data) leaves them out,
    so a surface shows them once next to that output instead.
    """
    return output_format == "table"


@dataclass(frozen=True)
class RenderOptions:
    """How a ``DesignResult`` becomes text.

    ``build_target_note`` adds the wizard's line that tells the ideal design above
    from the build simulation below (``render.BUILD_TARGET_NOTE``). ``detail`` is how much
    the table shows (``summary`` or ``full``); every other format ignores it.
    """

    output_format: str = "table"
    raw: bool = False
    show_plot: bool = False
    build_target_note: bool = False
    detail: str = DEFAULT_DETAIL

    def __post_init__(self) -> None:
        if self.output_format not in OUTPUT_FORMATS:
            raise ValueError(f"Unknown output format: {self.output_format}")
        if self.detail not in DETAILS:
            raise ValueError(f"Unknown detail: {self.detail}")

    def full_report(self) -> RenderOptions | None:
        """These options at the full report's detail, or ``None`` when the output has one
        level (every format but the table). The wizard and web show both levels of a table."""
        if self.output_format != "table":
            return None
        return replace(self, detail=FULL)

    @property
    def shows_design_warnings(self) -> bool:
        """True when this output lists the design warnings itself (see the function)."""
        return shows_design_warnings(self.output_format)

    def validate_for_build(self) -> None:
        """Reject output choices that cannot carry a build simulation.

        The build's need for standard values is checked by ``DesignRequest``.
        """
        if self.output_format == "quiet":
            raise ValueError(BUILD_NOT_WITH_VALUES_ONLY_MESSAGE)
        if self.output_format not in {"table", "json"}:
            raise ValueError(BUILD_NEEDS_TABLE_OR_JSON_MESSAGE)
