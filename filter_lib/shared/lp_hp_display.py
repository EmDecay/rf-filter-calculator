"""Shared display renderer for lowpass and highpass filters.

Single source of the LP/HP table/JSON/CSV/quiet output used by both the
CLI subcommands and the wizard results screen. Per-filter differences
(topology diagrams, frequency sweep, transfer function) are injected via
LpHpDisplayConfig rather than duplicated per module.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from .band_presets import allocation_lines, band_preset_lines, header_line, mask_check_line
from .buildability_display import verdict_summary_lines, verdict_table_lines
from .cli_aliases import DEFAULT_RIPPLE_DB, resolve_filter_type
from .display_common import (
    cutoff_text,
    format_component_table,
    format_csv_result,
    format_header,
    format_json_result,
    format_quiet_result,
    header_title_lines,
)
from .display_helpers import eseries_section_lines, eseries_use, format_eseries_match
from .formatting import format_capacitance, format_inductance, format_restated_value
from .inductor_display import has_suggestion, suggestion_section_lines
from .inductor_suggestion import NON_DEFAULT_TABLE_DETAILS
from .plotting import find_db_thresholds, format_threshold_table, render_plot_pair
from .resolved_parts import ResolvedParts
from .summary_display import (
    PartRow,
    calculated_value_text,
    inductor_use_text,
    parts_heading,
    parts_list_lines,
)

if TYPE_CHECKING:
    from ..design.buildability import Verdict
    from .build_types import BuildAnalysisResult

# Injection points supplied by each filter module's display config:
#   ComponentFormatter: value in F/H -> display string
#   DiagramFormatter: (n_first, n_second, series_label, shunt_label) -> diagram
#   FrequencyPoints: cutoff_hz -> sweep frequencies in Hz
#   FrequencyResponse: (filter_type, freqs, cutoff_hz, order, ripple_db) -> dB list
#   ResponseDbFactory: (filter_type, cutoff_hz, order, ripple_db) -> f(freq_hz) -> dB
ComponentFormatter = Callable[[float], str]
DiagramFormatter = Callable[[int, int, str, str], str]
FrequencyPoints = Callable[[float], list[float]]
FrequencyResponse = Callable[[str, list[float], float, int, float], list[float]]
ResponseDbFactory = Callable[[str, float, int, float], Callable[[float], float]]


@dataclass(frozen=True)
class DiagramConfig:
    """Topology diagram formatter plus component-count bindings."""

    formatter: DiagramFormatter
    count_keys: tuple[str, str]
    series_label: str = "L"
    shunt_label: str = "C"

    def render(self, result: dict) -> str:
        first, second = self.count_keys
        return self.formatter(
            len(result[first]),
            len(result[second]),
            self.series_label,
            self.shunt_label,
        )


@dataclass(frozen=True)
class MatchConfig:
    """E-series recommendation target for text output."""

    component_key: str
    prefix: str
    display_name: str
    formatter: ComponentFormatter


@dataclass(frozen=True)
class LpHpDisplayConfig:
    """Per-filter display differences for the shared LP/HP renderer."""

    category: str
    plot_filter_type: str
    default_topology: str
    primary_for_topology: dict[str, str]
    diagrams: dict[str, DiagramConfig]
    frequency_points: FrequencyPoints
    frequency_response: FrequencyResponse
    response_db_factory: ResponseDbFactory


@dataclass(frozen=True)
class LpHpRenderOptions:
    """Runtime display options for LP/HP text rendering.

    ``parts`` are the parts ``design()`` resolved: the standard-value section shows
    their capacitor choices (when the design has an E-series and ``raw`` is off), and
    the suggestion section their inductor suggestions at their detail.
    """

    config: LpHpDisplayConfig
    parts: ResolvedParts
    raw: bool = False
    show_plot: bool = False
    match: MatchConfig | None = None
    # The buildability verdict, shown after the header (``design/buildability.py``).
    verdict: Verdict | None = None


CAPACITOR_MATCH = MatchConfig("capacitors", "C", "Capacitor", format_capacitance)

# Header spelling for every LP/HP surface (CLI, wizard, web share this renderer).
TOPOLOGY_LABELS = {"pi": "Pi", "t": "T"}


def chebyshev_cutoff_note_lines(ripple_db: float | None) -> list[str]:
    """Explain that a Chebyshev cutoff is the ripple-band edge, not the -3 dB point.

    At fc the loss equals the ripple setting; the -3 dB point lies past fc toward the
    stopband (higher for LP, lower for HP). The wording stays surface-neutral because
    the wizard and web print the same lines; each surface offers the response plot,
    whose threshold table lists the -3 dB frequency.
    """
    ripple = f"the {ripple_db:g} dB ripple" if ripple_db is not None else "the ripple"
    return [
        f"Note: The Chebyshev cutoff is the ripple-band edge, where loss equals {ripple}.",
        "      The -3 dB point lies beyond it, toward the stopband (listed with the response plot).",
    ]


def primary_component(result: dict, config: LpHpDisplayConfig) -> str:
    """Return the configured primary component for a result topology."""
    topology = str(result.get("topology", config.default_topology)).lower()
    return config.primary_for_topology[topology]


def format_json_for_config(
    result: dict,
    config: LpHpDisplayConfig,
    parts: ResolvedParts,
    build_analysis=None,
    verdict: Verdict | None = None,
) -> str:
    """Format an LP/HP result as JSON."""
    return format_json_result(
        result,
        parts,
        primary_component=primary_component(result, config),
        build_analysis=build_analysis,
        verdict=verdict,
    )


def format_csv_for_config(
    result: dict, config: LpHpDisplayConfig, parts: ResolvedParts, verdict: Verdict | None = None
) -> str:
    """Format an LP/HP result as CSV."""
    return format_csv_result(
        result, parts, primary_component=primary_component(result, config), verdict=verdict
    )


def format_quiet_for_config(result: dict, config: LpHpDisplayConfig, raw: bool = False) -> str:
    """Format an LP/HP result as quiet text."""
    return format_quiet_result(result, raw, primary_component=primary_component(result, config))


def _topology(result: dict, config: LpHpDisplayConfig) -> str:
    return str(result.get("topology", config.default_topology)).lower()


def _topology_label(topology: str) -> str:
    return TOPOLOGY_LABELS.get(topology, topology.upper())


def _is_chebyshev(result: dict) -> bool:
    return resolve_filter_type(str(result.get("filter_type", ""))) == "chebyshev"


def _topology_lines(result: dict, config: LpHpDisplayConfig) -> list[str]:
    """The topology heading and diagram, as both levels print them."""
    return ["\nTopology:", config.diagrams[_topology(result, config)].render(result)]


def render_results_lines(result: dict, options: LpHpRenderOptions) -> list[str]:
    """Render LP/HP table output as lines."""
    config = options.config
    parts = options.parts
    match = options.match or CAPACITOR_MATCH
    topology = _topology(result, config)
    primary = primary_component(result, config)
    lines = [
        format_header(
            result,
            topology=_topology_label(topology),
            filter_category=config.category,
        ),
    ]
    if _is_chebyshev(result):
        lines.extend(chebyshev_cutoff_note_lines(result.get("ripple")))
    lines.extend(verdict_table_lines(options.verdict))
    lines += [
        *_topology_lines(result, config),
        format_component_table(
            result,
            raw=options.raw,
            primary_component=primary,
            mention_suggestions=parts.shows_suggestions
            and has_suggestion([parts.inductor(name) for name in _inductor_names(result)]),
        ),
    ]

    if parts.eseries and not options.raw:
        _extend_match_lines(lines, result, match, parts)

    if parts.shows_suggestions:
        lines.extend(_suggestion_lines(result, parts))

    if options.show_plot:
        lines.extend(_plot_lines(result, config))

    return lines


def render_summary_lines(
    result: dict, options: LpHpRenderOptions, build_analysis: BuildAnalysisResult | None = None
) -> list[str]:
    """Render the LP/HP summary (``--detail summary``) as lines.

    The header, the verdict with its failures in full, the topology and one row per part
    (``build_analysis``: the build simulation, whose inductors the rows name), then the
    inductor suggestions at ``full`` or ``compact`` and the plot when asked for.
    """
    config = options.config
    parts = options.parts
    lines = _summary_header_lines(result, config)
    lines.extend(verdict_summary_lines(options.verdict))
    lines.extend(_topology_lines(result, config))
    lines.extend(_parts_lines(result, options, build_analysis))
    if parts.inductor_detail in NON_DEFAULT_TABLE_DETAILS:
        lines.extend(_suggestion_lines(result, parts))
    if options.show_plot:
        lines.extend(_plot_lines(result, config))
    return lines


def _summary_header_lines(result: dict, config: LpHpDisplayConfig) -> list[str]:
    """The summary's header: the title, the band preset, one design row and the mask check."""
    lines = header_title_lines(result, _topology_label(_topology(result, config)), config.category)
    preset = result.get("band_preset")
    if preset is not None:
        lines.extend([*band_preset_lines(preset), *allocation_lines(preset)])
    cutoff = f"cutoff {cutoff_text(result)}"
    if _is_chebyshev(result):
        cutoff += f" (the {result['ripple']} dB ripple-band edge)"
    impedance = f"{format_restated_value(result['impedance'])} Ω"
    lines.extend(header_line("Design", f"{cutoff}, {impedance}, order {result['order']}"))
    if preset is not None:
        lines.append(mask_check_line(preset))
    lines.append("=" * 50)
    return lines


def _parts_lines(
    result: dict, options: LpHpRenderOptions, build_analysis: BuildAnalysisResult | None
) -> list[str]:
    """The summary's parts list: the primary kind first, as the component table lists them."""
    parts = options.parts
    match = options.match or CAPACITOR_MATCH
    standard = bool(parts.eseries) and not options.raw
    rows_by_kind = {
        "capacitors": [
            PartRow(
                name,
                calculated_value_text(value, match.formatter, "F", options.raw),
                eseries_use(parts.capacitor(name), match.formatter).text if standard else None,
            )
            for name, value in _named(match.prefix, result[match.component_key])
        ],
        "inductors": [
            PartRow(
                name,
                calculated_value_text(value, format_inductance, "H", options.raw),
                inductor_use_text(parts.inductor(name), build_analysis)
                if parts.shows_suggestions
                else None,
            )
            for name, value in _named("L", result["inductors"])
        ],
    }
    primary = primary_component(result, options.config)
    secondary = "inductors" if primary == "capacitors" else "capacitors"
    rows = [*rows_by_kind[primary], *rows_by_kind[secondary]]
    return parts_list_lines(parts_heading(parts, standard), rows)


def _named(prefix: str, values) -> list[tuple[str, float]]:
    return [(f"{prefix}{index + 1}", value) for index, value in enumerate(values)]


def _inductor_names(result: dict) -> list[str]:
    return [f"L{i + 1}" for i in range(len(result["inductors"]))]


def _extend_match_lines(
    lines: list[str], result: dict, match: MatchConfig, parts: ResolvedParts
) -> None:
    """Append the E-series standard-value section from the resolved choices, in place."""
    lines.extend(eseries_section_lines(parts.eseries, match.display_name, parts.match_policy))
    for i, value in enumerate(result[match.component_key]):
        name = f"{match.prefix}{i + 1}"
        lines.append(f"{name} calculated {match.formatter(value)}")
        lines.extend(format_eseries_match(parts.capacitor(name), match.formatter))


def _suggestion_lines(result: dict, parts: ResolvedParts) -> list[str]:
    """Build the inductor suggestion section (one block per inductor)."""
    targets = [(name, parts.inductor(name)) for name in _inductor_names(result)]
    return suggestion_section_lines(targets, result["freq_hz"], parts.inductor_detail)


def _plot_lines(result: dict, config: LpHpDisplayConfig) -> list[str]:
    """Build the ASCII plot pair + threshold table section."""
    freqs = config.frequency_points(result["freq_hz"])
    # Non-Chebyshev results carry no ripple; the transfer functions still
    # take a ripple argument, so pass DEFAULT_RIPPLE_DB (0.5) — it is
    # ignored for Butterworth/Bessel responses.
    ripple = result.get("ripple") or DEFAULT_RIPPLE_DB
    response = config.frequency_response(
        result["filter_type"], freqs, result["freq_hz"], result["order"], ripple
    )
    response_fn = config.response_db_factory(
        result["filter_type"], result["freq_hz"], result["order"], ripple
    )
    # The grid only brackets each crossing; bisecting the analytic response keeps the
    # printed labels exact where log interpolation across a steep skirt is not.
    thresholds = find_db_thresholds(
        freqs, response, filter_type=config.plot_filter_type, response_fn=response_fn
    )
    return [
        "",
        render_plot_pair(
            freqs,
            response,
            result["freq_hz"],
            filter_type=config.plot_filter_type,
            ripple_db=ripple,
            response_fn=response_fn,
        ),
        format_threshold_table(thresholds, filter_type=config.plot_filter_type),
    ]
