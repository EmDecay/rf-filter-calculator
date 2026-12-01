"""Bandpass subcommand handler."""

import sys
from argparse import SUPPRESS, ArgumentParser, Namespace

from ..bandpass.input_validation import RESONATOR_COUNT_MESSAGE
from ..design import (
    DesignRequest,
    band_from_edges,
    design,
    export_response_data,
    export_spice,
    render_lines,
)
from ..design.coupler_option_inputs import COUPLER_PARTS_CLI_HELP, COUPLER_PARTS_FLAG
from ..design.design_request import check_q_safety
from ..design.end_coupling_option_inputs import END_COUPLING_CLI_HELP, END_COUPLING_FLAG
from ..design.render_options import shows_design_warnings
from ..shared.band_presets import (
    BAND_EXCLUSIVE_MESSAGE,
    BANDWIDTH_IS_NOT_BAND_NOTE,
    require_band,
)
from ..shared.cli_aliases import (
    DEFAULT_IMPEDANCE,
    DEFAULT_Q_SAFETY,
    DEFAULT_RESONATORS,
    DEFAULT_RIPPLE_DB,
    FILTER_EXPLANATIONS_BANDPASS,
    resolve_coupling,
    resolve_filter_type,
)
from ..shared.cli_argument_parsers import (
    FILTER_TYPE_CHOICES,
    FILTER_TYPE_HELP,
    FILTER_TYPE_METAVAR,
    FREQUENCY_FLAGS,
    IMPEDANCE_HELP,
    RESONATOR_IMPEDANCE_FLAGS,
    RESONATOR_INDUCTANCE_FLAGS,
    TYPE_FLAG_HELP,
    add_band_arg,
    count_help,
    count_type,
    require_count,
)
from ..shared.cli_bandpass_output_validation import (
    RESONATOR_Q_FORMULA,
    validate_bandpass_output_args,
)
from ..shared.cli_helpers import (
    FREQ_SUFFIX_HELP,
    add_build_analysis_args,
    add_eseries_args,
    add_inductor_suggestions_arg,
    add_output_args,
    add_plot_args,
    get_filter_type_arg,
    resolve_alternative_arg,
    resolve_ripple_arg,
    usage_error,
    validate_output_mode_args,
)
from ..shared.coupler_tee import COUPLER_PARTS_CHOICES
from ..shared.end_coupling import DEFAULT_END_COUPLING, END_COUPLING_CHOICES
from ..shared.parsing import parse_frequency, parse_impedance, parse_inductance
from .design_output_args import (
    part_policy_args,
    render_options_from_args,
    spice_realization_from_args,
)

BP_EXAMPLE = "try: filter-calc bp bw top -f 14.2MHz -b 500kHz"
COUPLING_CHOICES = ["top", "t"]


def setup_parser(parser: ArgumentParser) -> None:
    """Add arguments to the bandpass subparser."""
    parser.add_argument(
        "filter_type",
        nargs="?",
        choices=FILTER_TYPE_CHOICES,
        metavar=FILTER_TYPE_METAVAR,
        help=FILTER_TYPE_HELP,
    )
    parser.add_argument(
        "coupling_pos",
        nargs="?",
        choices=COUPLING_CHOICES,
        metavar="COUPLING",
        help="Coupling between resonators: top or t (top-coupled through series capacitors; "
        "the only supported type)",
    )

    parser.add_argument(
        "--type",
        dest="type_flag",
        choices=FILTER_TYPE_CHOICES,
        help=TYPE_FLAG_HELP,
    )
    parser.add_argument(
        "-c",
        "--coupling",
        dest="coupling_flag",
        choices=COUPLING_CHOICES,
        help="Coupling, as a flag instead of the positional argument",
    )

    # Frequency method 1: center + bandwidth
    parser.add_argument(
        *FREQUENCY_FLAGS,
        dest="frequency",
        metavar="FREQ",
        help=f"Center frequency; {FREQ_SUFFIX_HELP}",
    )
    parser.add_argument(
        "-b",
        "--bandwidth",
        help="Bandwidth between the -3 dB edges, for every response type including "
        f"Chebyshev; same suffixes as -f ({BANDWIDTH_IS_NOT_BAND_NOTE})",
    )

    # Frequency method 2: low/high cutoff
    parser.add_argument(
        "--fl",
        dest="f_low",
        metavar="FREQ",
        help=f"Lower -3 dB edge; use with --fh instead of -f and -b; {FREQ_SUFFIX_HELP}",
    )
    parser.add_argument(
        "--fh",
        dest="f_high",
        metavar="FREQ",
        help=f"Upper -3 dB edge; use with --fl instead of -f and -b; {FREQ_SUFFIX_HELP}",
    )

    # Frequency method 3: a band preset
    add_band_arg(parser, "bandpass")

    parser.add_argument("-z", "--impedance", default=DEFAULT_IMPEDANCE, help=IMPEDANCE_HELP)
    parser.add_argument(
        "-n",
        "--resonators",
        type=count_type,
        default=DEFAULT_RESONATORS,
        metavar="N",
        help=count_help("resonators", DEFAULT_RESONATORS),
    )
    # default=None is a sentinel: "ripple was explicitly supplied" drives the
    # only-used-by-Chebyshev warning; DEFAULT_RIPPLE_DB is applied afterwards.
    parser.add_argument(
        "-r",
        "--ripple",
        type=float,
        default=None,
        help=f"Chebyshev ripple in dB, 0 < r <= 3.0 (default: {DEFAULT_RIPPLE_DB})",
    )
    parser.add_argument(
        "--q-safety",
        type=float,
        default=DEFAULT_Q_SAFETY,
        help=SUPPRESS,
    )
    parser.add_argument(
        "--qu",
        type=float,
        default=None,
        help="Unloaded Q of each resonator (inductor and capacitor losses together), "
        "0.01 to 1e9. Adds an insertion-loss estimate for this Q (Q 100 and 250 are always "
        "shown) and sets the resonator losses for --sim-build and nominal-build SPICE",
    )
    parser.add_argument(
        "--ql",
        type=float,
        default=None,
        metavar="Q",
        help="Resonator inductor Q at the center frequency, 0.01 to 1e9; an alternative to "
        f"--qu. Combined with --qc as {RESONATOR_Q_FORMULA}",
    )
    parser.add_argument(
        "--qc",
        type=float,
        default=None,
        metavar="Q",
        help="Resonator capacitor Q at the center frequency, 0.01 to 1e9; an alternative to "
        f"--qu. Combined with --ql as {RESONATOR_Q_FORMULA}. In --sim-build and SPICE it "
        "applies to the resonator capacitors only",
    )
    parser.add_argument(
        *RESONATOR_IMPEDANCE_FLAGS,
        dest="resonator_impedance",
        default=None,
        metavar="OHMS",
        help="Resonator (L-C tank) impedance sqrt(L/C) in ohms; it can differ from the -z "
        "source and load impedance (default: same as -z)",
    )
    parser.add_argument(
        *RESONATOR_INDUCTANCE_FLAGS,
        dest="resonator_inductance",
        default=None,
        metavar="HENRIES",
        help="Inductance of every resonator, e.g. 1.2uH (a bare number is henries). "
        "Cannot be combined with --resonator-impedance",
    )
    # default=None is a sentinel: "given" is what --explain refuses; auto is applied in run().
    parser.add_argument(
        END_COUPLING_FLAG,
        dest="end_coupling",
        choices=END_COUPLING_CHOICES,
        default=None,
        help=END_COUPLING_CLI_HELP,
    )

    add_output_args(parser)
    add_eseries_args(parser)
    add_build_analysis_args(parser)
    add_plot_args(parser)
    add_inductor_suggestions_arg(parser)
    parser.add_argument(
        COUPLER_PARTS_FLAG,
        dest="coupler_parts",
        choices=COUPLER_PARTS_CHOICES,
        default=None,
        help=COUPLER_PARTS_CLI_HELP,
    )
    parser.epilog = "Note: the bandwidth must be less than the center frequency (bw < f0)."
    # Make the subparser reachable from run() so missing-argument problems
    # exit with a usage line (argparse error) instead of a raw traceback.
    parser.set_defaults(_parser=parser)


def run(args: Namespace) -> None:
    """Execute bandpass command.

    Args:
        args: Parsed Namespace from setup_parser()

    Raises:
        ValueError: For invalid numeric input or unrealizable designs;
            cli.main() converts this to a clean stderr message. Usage-level
            problems (missing response type, coupling, or frequencies) exit via
            argparse's usage error instead.
    """
    filter_type = get_filter_type_arg(args)
    coupling = resolve_alternative_arg(args, "coupling_pos", "coupling_flag", "coupling")

    if args.explain:
        if not filter_type:
            usage_error(
                args, "response type required for --explain (try: filter-calc bp bw --explain)"
            )
        validate_output_mode_args(args)
        validate_bandpass_output_args(args)
        resolved = resolve_filter_type(filter_type)
        print(FILTER_EXPLANATIONS_BANDPASS[resolved])
        return

    if not filter_type:
        usage_error(args, f"response type required: butterworth/chebyshev/bessel ({BP_EXAMPLE})")
    if not coupling:
        usage_error(args, f"coupling required: top is the only supported type ({BP_EXAMPLE})")

    validate_output_mode_args(args)

    filter_type = resolve_filter_type(filter_type)
    coupling = resolve_coupling(coupling)
    ripple_db = resolve_ripple_arg(args, filter_type)

    f0, bw, requested_f_low, requested_f_high = _validate_frequencies(args)
    band = getattr(args, "band", None)
    if band is not None:
        require_band(band)
    z0 = parse_impedance(args.impedance)
    n_resonators = require_count(args.resonators, RESONATOR_COUNT_MESSAGE)

    check_q_safety(args.q_safety)
    if args.q_safety != DEFAULT_Q_SAFETY:
        print(
            "Warning: --q-safety is deprecated; it only changes q_min in JSON output",
            file=sys.stderr,
        )
    ql = getattr(args, "ql", None)
    qc = getattr(args, "qc", None)
    resonator_impedance_arg = getattr(args, "resonator_impedance", None)
    resonator_inductance_arg = getattr(args, "resonator_inductance", None)
    resonator_impedance = (
        parse_impedance(resonator_impedance_arg, label="Resonator impedance")
        if resonator_impedance_arg is not None
        else None
    )
    resonator_inductance = (
        parse_inductance(resonator_inductance_arg, label="Resonator inductance")
        if resonator_inductance_arg is not None
        else None
    )
    request = DesignRequest(
        category="bandpass",
        filter_type=filter_type,
        topology=coupling,
        frequency_hz=f0,
        impedance=z0,
        order=n_resonators,
        ripple_db=ripple_db,
        bandwidth_hz=bw,
        requested_f_low_hz=requested_f_low,
        requested_f_high_hz=requested_f_high,
        q_safety=args.q_safety,
        qu=args.qu,
        ql=ql,
        qc=qc,
        resonator_impedance=resonator_impedance,
        resonator_inductance=resonator_inductance,
        band=band,
        end_coupling=getattr(args, "end_coupling", None) or DEFAULT_END_COUPLING,
        **part_policy_args(args),
    )
    if request.run_build_analysis:
        # The build can run for seconds, so its usage problems come first.
        validate_bandpass_output_args(args)
    outcome = design(request)
    validate_bandpass_output_args(args)

    # The table prints the design warnings in its own Warnings section; every other
    # output (values only, JSON, CSV, SPICE, response data) gets them once on stderr.
    if not _table_shows_design_warnings(args):
        for w in outcome.warnings:
            print(f"Warning: {w}", file=sys.stderr)

    if args.format == "spice":
        print(export_spice(outcome, spice_realization_from_args(args)), end="")
        return

    if args.plot_data:
        print(export_response_data(outcome, args.plot_data))
        return

    print("\n".join(render_lines(outcome, render_options_from_args(args))))


def _table_shows_design_warnings(args: Namespace) -> bool:
    """True when stdout is the component table, which lists the design warnings itself."""
    output_format = "quiet" if args.quiet else args.format
    return shows_design_warnings(output_format) and not args.plot_data


def _validate_frequencies(
    args: Namespace,
) -> tuple[float | None, float | None, float | None, float | None]:
    """Validate inputs and return derived f0/BW plus parsed requested edges.

    Returns f0 (geometric center) and bw (passband width), or all ``None`` for a band
    preset, which derives its own frequencies. f0 = sqrt(fl*fh)
    rather than the arithmetic mean because the bandpass transfer function is
    geometrically symmetric about f0. Recomputed realized edges agree with the
    user's ``--fl``/``--fh`` values to floating-point precision; the parsed
    values are also returned so requested-parameter metadata remains exact.
    """
    center_bw = (args.frequency, args.bandwidth)
    low_high = (args.f_low, args.f_high)
    any_center_bw = any(value is not None for value in center_bw)
    any_low_high = any(value is not None for value in low_high)
    has_center_bw = all(value is not None for value in center_bw)
    has_low_high = all(value is not None for value in low_high)

    if getattr(args, "band", None) is not None:
        # A band preset is a complete frequency method of its own.
        if any_center_bw or any_low_high:
            usage_error(args, BAND_EXCLUSIVE_MESSAGE)
        return None, None, None, None
    if any_center_bw and any_low_high:
        usage_error(args, "give either -f and -b, or --fl and --fh, not both")
    if not any_center_bw and not any_low_high:
        usage_error(
            args,
            f"frequency required: (-f + -b), (--fl + --fh) or --band ({BP_EXAMPLE})",
        )
    if any_center_bw and not has_center_bw:
        usage_error(args, "-f/--frequency and -b/--bandwidth must be supplied together")
    if any_low_high and not has_low_high:
        usage_error(args, "--fl and --fh must be supplied together")

    if has_center_bw:
        f0 = parse_frequency(args.frequency, label="Center frequency")
        bw = parse_frequency(args.bandwidth, label="Bandwidth")
        f_low = None
        f_high = None
    else:
        f_low = parse_frequency(args.f_low, label="Lower cutoff frequency")
        f_high = parse_frequency(args.f_high, label="Upper cutoff frequency")
        f0, bw = band_from_edges(f_low, f_high)

    return f0, bw, f_low, f_high
