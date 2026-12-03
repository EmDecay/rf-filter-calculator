"""Cross-option validation for CLI output and analysis modes."""

from argparse import Namespace

from .capacitor_grades import DEFAULT_GRADE
from .cli_aliases import (
    DEFAULT_COMPONENTS,
    DEFAULT_IMPEDANCE,
    DEFAULT_Q_SAFETY,
    DEFAULT_RESONATORS,
)
from .cli_validation_error import usage_error
from .coupler_tee import COUPLER_PARTS_FLAG, DEFAULT_COUPLER_PARTS
from .end_coupling import DEFAULT_END_COUPLING, END_COUPLING_FLAG
from .eseries import (
    CAPACITOR_GRADE_FLAG,
    CAPACITOR_TOLERANCE_FLAG,
    STRAY_CAPACITANCE_FLAG,
    SUB_PF_CLI_FLAG,
)
from .inductor_suggestion import (
    BUILD_INDUCTORS_FLAG,
    CALCULATED,
    DEFAULT_BUILD_INDUCTORS,
    DEFAULT_INDUCTOR_DETAIL,
    INDUCTOR_SUGGESTIONS_FLAG,
    NON_DEFAULT_TABLE_DETAILS,
    require_build_with_suggestions,
)
from .q_labels import RESONATOR_AND_COMPONENT_Q_MESSAGE
from .report_detail import DEFAULT_DETAIL, DETAIL_FLAG


def join_flags(flags: list[str], singular: str, plural: str) -> str:
    """``"--a has"`` or ``"--a, --b have"``: a flag list with a verb that agrees with it."""
    return f"{', '.join(flags)} {singular if len(flags) == 1 else plural}"


def table_detail_flag(args: Namespace) -> str | None:
    """``--inductor-suggestions full`` or ``compact`` when given: they change only the table."""
    detail = getattr(args, "inductor_suggestions", None)
    if detail not in NON_DEFAULT_TABLE_DETAILS:
        return None
    return f"{INDUCTOR_SUGGESTIONS_FLAG} {detail}"


def report_detail_flag(args: Namespace) -> str | None:
    """``--detail`` with its choice when given: it changes only the table. Given as its
    default, it is cleared first (``treat_defaults_as_left_out``)."""
    detail = getattr(args, "detail", None)
    return None if detail is None else f"{DETAIL_FLAG} {detail}"


def tolerance_analysis_options(args: Namespace) -> list[str]:
    """Supplied build options that only the --sim-build tolerance analysis uses."""
    return [
        flag
        for value, flag in (
            (getattr(args, "build_inductor_tolerance_pct", None), "--inductor-tolerance"),
            (getattr(args, "build_sample_count", None), "--sample-count"),
            (getattr(args, "build_seed", None), "--seed"),
            (getattr(args, "build_grid_points", None), "--analysis-points"),
        )
        if value is not None
    ]


def _circuit_build_options(args: Namespace) -> list[str]:
    """Supplied build options that --sim-build and a SPICE deck both use."""
    return [
        flag
        for value, flag in (
            (getattr(args, "build_inductor_q", None), "--inductor-q"),
            (getattr(args, "build_capacitor_q", None), "--capacitor-q"),
            (getattr(args, "build_source_resistance", None), "--source-resistance"),
            (getattr(args, "build_load_resistance", None), "--load-resistance"),
            (getattr(args, "build_reference_frequency", None), "--loss-reference-frequency"),
            (getattr(args, "build_inductors", None), BUILD_INDUCTORS_FLAG),
        )
        if value is not None
    ]


def matching_options(args: Namespace) -> list[str]:
    """Supplied options that only change which standard capacitor values are chosen (the
    coupler parts option chooses how couplers between resonators are built from them)."""
    return [
        flag
        for enabled, flag in (
            (bool(getattr(args, "_eseries_explicit", False)), "--eseries"),
            (bool(getattr(args, "allow_sub_pf", False)), SUB_PF_CLI_FLAG),
            (getattr(args, "capacitor_grade", None) is not None, CAPACITOR_GRADE_FLAG),
            (getattr(args, "capacitor_tolerance_pct", None) is not None, CAPACITOR_TOLERANCE_FLAG),
            (getattr(args, "stray_capacitance", None) is not None, STRAY_CAPACITANCE_FLAG),
            (getattr(args, "coupler_parts", None) is not None, COUPLER_PARTS_FLAG),
        )
        if enabled
    ]


def _enabled_explain_design_options(args: Namespace) -> list[str]:
    """Return discoverably supplied design controls ignored by ``--explain``."""
    return [
        flag
        for enabled, flag in (
            (
                bool(getattr(args, "topology_pos", None) or getattr(args, "topology_flag", None)),
                "--topology",
            ),
            (
                bool(getattr(args, "coupling_pos", None) or getattr(args, "coupling_flag", None)),
                "--coupling",
            ),
            (
                bool(getattr(args, "frequency", None) or getattr(args, "freq_flag", None)),
                "--frequency",
            ),
            (bool(getattr(args, "bandwidth", None)), "--bandwidth"),
            (getattr(args, "band", None) is not None, "--band"),
            (bool(getattr(args, "f_low", None)), "--fl"),
            (bool(getattr(args, "f_high", None)), "--fh"),
            (getattr(args, "impedance", DEFAULT_IMPEDANCE) != DEFAULT_IMPEDANCE, "--impedance"),
            (getattr(args, "components", DEFAULT_COMPONENTS) != DEFAULT_COMPONENTS, "--components"),
            (getattr(args, "resonators", DEFAULT_RESONATORS) != DEFAULT_RESONATORS, "--resonators"),
            (getattr(args, "ripple", None) is not None, "--ripple"),
            (getattr(args, "q_safety", DEFAULT_Q_SAFETY) != DEFAULT_Q_SAFETY, "--q-safety"),
            (getattr(args, "qu", None) is not None, "--qu"),
            (getattr(args, "ql", None) is not None, "--ql"),
            (getattr(args, "qc", None) is not None, "--qc"),
            (getattr(args, "resonator_impedance", None) is not None, "--resonator-impedance"),
            (getattr(args, "resonator_inductance", None) is not None, "--resonator-inductance"),
            (getattr(args, "end_coupling", None) is not None, END_COUPLING_FLAG),
        )
        if enabled
    ]


def _validate_primary_output_mode(args: Namespace) -> None:
    output_format = getattr(args, "format", "table")
    quiet = bool(getattr(args, "quiet", False))
    raw = bool(getattr(args, "raw", False))
    plot = bool(getattr(args, "plot", False))
    sim_build = bool(getattr(args, "sim_build", False))
    explain = bool(getattr(args, "explain", False))
    detail = getattr(args, "inductor_suggestions", None)
    table_detail = table_detail_flag(args)
    report_detail = report_detail_flag(args)
    matching = matching_options(args)
    no_match = bool(getattr(args, "no_match", False))
    if matching and no_match:
        usage_error(args, f"{', '.join(matching)} cannot be combined with --no-match")
    try:
        require_build_with_suggestions(
            detail or DEFAULT_INDUCTOR_DETAIL,
            getattr(args, "build_inductors", None) or DEFAULT_BUILD_INDUCTORS,
        )
    except ValueError as error:
        usage_error(args, str(error))
    if explain:
        incompatible = (
            _enabled_explain_design_options(args)
            + [
                flag
                for enabled, flag in (
                    (output_format != "table", f"--format {output_format}"),
                    (quiet, "--quiet"),
                    (raw, "--raw"),
                    (plot, "--plot"),
                    (bool(getattr(args, "plot_data", None)), "--plot-data"),
                    (sim_build, "--sim-build"),
                    (no_match, "--no-match"),
                    (detail is not None, f"{INDUCTOR_SUGGESTIONS_FLAG} {detail}"),
                    (report_detail is not None, report_detail),
                )
                if enabled
            ]
            + matching
        )
        if incompatible:
            usage_error(
                args,
                "--explain prints only a description of the response type; "
                f"remove {', '.join(incompatible)}",
            )
    if output_format != "table":
        incompatible = [
            flag
            for enabled, flag in (
                (quiet, "--quiet"),
                (raw, "--raw"),
                (plot, "--plot"),
                (table_detail is not None, table_detail),
                (report_detail is not None, report_detail),
            )
            if enabled
        ]
        if incompatible:
            usage_error(
                args, f"{', '.join(incompatible)} cannot be used with --format {output_format}"
            )
    if quiet and plot:
        usage_error(args, "--quiet and --plot cannot be used together")
    if quiet and sim_build:
        usage_error(args, "--quiet and --sim-build cannot be used together")
    if quiet and table_detail is not None:
        usage_error(args, f"{table_detail} cannot be used with --quiet")
    if quiet and report_detail is not None:
        usage_error(args, f"{report_detail} cannot be used with --quiet")
    if quiet and matching:
        usage_error(
            args,
            f"{join_flags(matching, 'has', 'have')} no effect with --quiet, which prints only "
            f"calculated values; remove {', '.join(matching)}",
        )
    if raw and matching and not sim_build:
        usage_error(
            args,
            f"{join_flags(matching, 'has', 'have')} no effect with --raw, which skips "
            f"standard-value matching; remove {', '.join(matching)}",
        )


def _validate_plot_data_mode(args: Namespace) -> None:
    if not getattr(args, "plot_data", None):
        return
    output_format = getattr(args, "format", "table")
    table_detail = table_detail_flag(args)
    report_detail = report_detail_flag(args)
    incompatible = [
        flag
        for enabled, flag in (
            (output_format != "table", f"--format {output_format}"),
            (bool(getattr(args, "quiet", False)), "--quiet"),
            (bool(getattr(args, "raw", False)), "--raw"),
            (bool(getattr(args, "plot", False)), "--plot"),
            (bool(getattr(args, "sim_build", False)), "--sim-build"),
            (table_detail is not None, table_detail),
            (report_detail is not None, report_detail),
        )
        if enabled
    ] + matching_options(args)
    if incompatible:
        usage_error(
            args,
            f"--plot-data prints only frequency-response data; remove {', '.join(incompatible)}",
        )


def _validate_build_mode(args: Namespace) -> None:
    output_format = getattr(args, "format", "table")
    sim_build = bool(getattr(args, "sim_build", False))
    no_match = bool(getattr(args, "no_match", False))
    spice_realization = getattr(args, "spice_realization", None)

    if sim_build and output_format not in {"table", "json"}:
        usage_error(args, "--sim-build is supported only with table or JSON output")
    if sim_build and no_match:
        usage_error(args, "--sim-build uses standard E-series capacitor values; remove --no-match")
    if not sim_build and output_format != "spice":
        requirements = [
            f"{join_flags(flags, 'requires', 'require')} {needed}"
            for flags, needed in (
                (tolerance_analysis_options(args), "--sim-build"),
                (_circuit_build_options(args), "--sim-build or --format spice"),
            )
            if flags
        ]
        if requirements:
            usage_error(args, "; ".join(requirements))
    if spice_realization is not None and output_format != "spice":
        usage_error(args, "--spice-realization requires --format spice")
    if output_format == "spice":
        from .cli_spice_validation import validate_spice_mode

        validate_spice_mode(args)

    sample_count = getattr(args, "build_sample_count", None)
    if getattr(args, "build_seed", None) is not None and not sample_count:
        usage_error(args, "--seed requires a positive --sample-count")
    component_q = any(
        getattr(args, name, None) is not None for name in ("build_inductor_q", "build_capacitor_q")
    )
    resonator_q = any(getattr(args, name, None) is not None for name in ("qu", "ql", "qc"))
    if component_q and resonator_q:
        usage_error(args, RESONATOR_AND_COMPONENT_Q_MESSAGE)
    has_loss_q = component_q or resonator_q
    if getattr(args, "build_reference_frequency", None) is not None and not has_loss_q:
        q_options = (
            "--inductor-q, --capacitor-q, --qu, --ql, or --qc"
            if hasattr(args, "qu")
            else "--inductor-q or --capacitor-q"
        )
        usage_error(args, f"--loss-reference-frequency needs a Q option: {q_options}")


# Each option's default choice: given explicitly, it is what leaving the option out means. As
# the wizard and web do, the CLI counts it as left out, so it is never refused where the option
# cannot apply.
DEFAULT_CHOICES = {
    "coupler_parts": DEFAULT_COUPLER_PARTS,
    "end_coupling": DEFAULT_END_COUPLING,
    "build_inductors": DEFAULT_BUILD_INDUCTORS,
    "capacitor_grade": DEFAULT_GRADE,
    "inductor_suggestions": DEFAULT_INDUCTOR_DETAIL,
    "detail": DEFAULT_DETAIL,
}


def _builds_parts(args: Namespace) -> bool:
    """Whether the build simulation or a chosen-parts SPICE deck runs (where the inductors
    in the build apply)."""
    if getattr(args, "sim_build", False):
        return True
    realization = getattr(args, "spice_realization", None) or "nominal-build"
    return getattr(args, "format", "table") == "spice" and realization == "nominal-build"


def treat_defaults_as_left_out(args: Namespace) -> None:
    """Clear each option given as its default (``DEFAULT_CHOICES``; ``None`` is left out).

    ``--build-inductors calculated`` is cleared too where no build or chosen-parts deck runs:
    there the calculated values are what leaving it out gives, as in the wizard and web,
    while a build keeps it.
    """
    for name, default in DEFAULT_CHOICES.items():
        if getattr(args, name, None) == default:
            setattr(args, name, None)
    if getattr(args, "build_inductors", None) == CALCULATED and not _builds_parts(args):
        args.build_inductors = None


def validate_output_mode_args(args: Namespace) -> None:
    """Reject supplied output options that the selected mode cannot honor.

    An option given as its default is first counted as left out
    (``treat_defaults_as_left_out``).
    """
    treat_defaults_as_left_out(args)
    _validate_primary_output_mode(args)
    _validate_plot_data_mode(args)
    _validate_build_mode(args)
