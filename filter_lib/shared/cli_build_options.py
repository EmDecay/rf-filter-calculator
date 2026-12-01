"""CLI definitions and conversion for the build simulation (--sim-build) and SPICE."""

from argparse import Action, ArgumentParser, ArgumentTypeError, Namespace
from typing import Any

from .cli_aliases import SPICE_REALIZATION_CHOICES, resolve_spice_realization
from .inductor_suggestion import BUILD_INDUCTOR_CHOICES, BUILD_INDUCTORS_FLAG, BUILD_INDUCTORS_HELP

# The build simulation's flag, as other texts name it.
SIM_BUILD_FLAG = "--sim-build"
INDUCTOR_Q_FLAG = "--inductor-q"


# The word ``--inductor-q`` takes for each built part's stated minimum Q (plan decision PD7).
INDUCTOR_Q_STATED_WORD = "stated"
INDUCTOR_Q_PARSE_MESSAGE = (
    f'--inductor-q must be a number (0.01 to 1e9) or the word "{INDUCTOR_Q_STATED_WORD}"'
)


def parse_inductor_q(text: str) -> float | str:
    """``--inductor-q``: exactly the word ``stated``, or a number (its range is checked by
    ``BuildConfig`` with every other Q, as for the wizard and the web)."""
    if text == INDUCTOR_Q_STATED_WORD:
        return INDUCTOR_Q_STATED_WORD
    try:
        return float(text)
    except ValueError:
        raise ArgumentTypeError(INDUCTOR_Q_PARSE_MESSAGE) from None


class _StoreSpiceRealization(Action):
    """Store the canonical ``--spice-realization`` value so an alias behaves identically."""

    def __call__(
        self,
        parser: ArgumentParser,
        namespace: Namespace,
        values: Any,
        option_string: str | None = None,
    ) -> None:
        del parser, option_string
        setattr(namespace, self.dest, resolve_spice_realization(values))


def add_build_analysis_args(parser: ArgumentParser) -> None:
    """Add build simulation and SPICE realization controls."""
    parser.add_argument(
        SIM_BUILD_FLAG,
        action="store_true",
        help="Build simulation: simulate the filter with the chosen parts (standard "
        "capacitor values, suggested inductors, and each band-pass tank's fixed part plus "
        "trimmer) at nominal values and across tolerance cases (all parts low, all high, "
        "each part alone low and high; band-pass trimmers are retuned in each case). Add "
        "part losses (Q) with the Q options. Table or JSON output only",
    )
    parser.add_argument(
        "--inductor-tolerance",
        "--ind-tolerance",
        dest="build_inductor_tolerance_pct",
        type=float,
        default=None,
        metavar="PCT",
        help="Inductor tolerance in ± percent for every inductor in --sim-build, 0 to under "
        "100 (default: each chip inductor's or air-core coil's own guaranteed tolerance, "
        "and 10 for toroid windings and calculated values)",
    )
    parser.add_argument(
        INDUCTOR_Q_FLAG,
        dest="build_inductor_q",
        type=parse_inductor_q,
        default=None,
        metavar="Q",
        help="Inductor Q for --sim-build and nominal-build SPICE, 0.01 to 1e9, at "
        f"--loss-reference-frequency; or '{INDUCTOR_Q_STATED_WORD}': each suggested chip "
        "inductor or air-core coil the build uses gets its maker's stated minimum Q (a "
        "toroid winding or a calculated value stays lossless, with the reason). Not with "
        "--qu/--ql/--qc. Omit for lossless inductors",
    )
    parser.add_argument(
        "--capacitor-q",
        dest="build_capacitor_q",
        type=float,
        default=None,
        metavar="Q",
        help="Capacitor Q for --sim-build and nominal-build SPICE, 0.01 to 1e9, at "
        "--loss-reference-frequency. Omit for lossless capacitors",
    )
    parser.add_argument(
        "--source-resistance",
        dest="build_source_resistance",
        default=None,
        metavar="OHMS",
        help=_port_help("source"),
    )
    parser.add_argument(
        "--load-resistance",
        dest="build_load_resistance",
        default=None,
        metavar="OHMS",
        help=_port_help("load"),
    )
    parser.add_argument(
        "--loss-reference-frequency",
        dest="build_reference_frequency",
        default=None,
        metavar="FREQ",
        help="Frequency at which the Q values apply; each part's loss is a fixed series "
        "resistance set from its Q there (default: cutoff or center frequency)",
    )
    parser.add_argument(
        "--sample-count",
        "--samples",
        dest="build_sample_count",
        type=int,
        default=None,
        metavar="N",
        help="Number of extra random tolerance cases for --sim-build, 0 to 10000; each part "
        "is drawn uniformly within its tolerance (default: 0)",
    )
    parser.add_argument(
        "--seed",
        dest="build_seed",
        type=int,
        default=None,
        metavar="SEED",
        help="Random seed for --sample-count; the same seed repeats the same cases. The "
        "cases show spread, not a production-yield estimate (default: 0)",
    )
    parser.add_argument(
        "--analysis-points",
        dest="build_grid_points",
        type=int,
        default=None,
        metavar="N",
        help="Frequency points in the --sim-build sweep, 51 to 5001; measurements are "
        "refined between points automatically (default: 601)",
    )
    parser.add_argument(
        BUILD_INDUCTORS_FLAG,
        dest="build_inductors",
        choices=BUILD_INDUCTOR_CHOICES,
        default=None,
        help=BUILD_INDUCTORS_HELP,
    )
    parser.add_argument(
        "--spice-realization",
        choices=SPICE_REALIZATION_CHOICES,
        default=None,
        action=_StoreSpiceRealization,
        help="Values in the --format spice deck: nominal-build (or chosen-parts) uses the "
        "chosen parts (standard capacitor values, suggested inductors and band-pass tank "
        "trimmers at their tuned settings) with any Q "
        "losses; exact (or calculated) uses the calculated values without losses "
        "(default: nominal-build)",
    )


def _port_help(port: str) -> str:
    return (
        f"Simulation {port} resistance in ohms for --sim-build and SPICE; component values "
        "are still designed for equal -z source and load impedance. Allowed: 1e-6 to 1e6 "
        "times -z (default: same as -z)"
    )


def make_build_config(args: Namespace):
    """Translate parsed CLI controls into a validated ``BuildConfig``."""
    from .build_simulation import BuildConfig
    from .build_types import STATED_INDUCTOR_Q
    from .parsing import parse_frequency, parse_impedance

    source_arg = getattr(args, "build_source_resistance", None)
    load_arg = getattr(args, "build_load_resistance", None)
    reference_arg = getattr(args, "build_reference_frequency", None)
    inductor_q = getattr(args, "build_inductor_q", None)
    stated = inductor_q == INDUCTOR_Q_STATED_WORD
    return BuildConfig(
        inductor_tolerance_pct=getattr(args, "build_inductor_tolerance_pct", None),
        inductor_q=None if stated else inductor_q,
        inductor_q_mode=STATED_INDUCTOR_Q if stated else None,
        capacitor_q=getattr(args, "build_capacitor_q", None),
        source_resistance_ohm=(
            parse_impedance(str(source_arg), label="Simulation source resistance")
            if source_arg is not None
            else None
        ),
        load_resistance_ohm=(
            parse_impedance(str(load_arg), label="Simulation load resistance")
            if load_arg is not None
            else None
        ),
        reference_frequency_hz=(
            parse_frequency(str(reference_arg), label="Loss reference frequency")
            if reference_arg is not None
            else None
        ),
        sample_count=(
            getattr(args, "build_sample_count", None)
            if getattr(args, "build_sample_count", None) is not None
            else 0
        ),
        seed=(
            getattr(args, "build_seed", None)
            if getattr(args, "build_seed", None) is not None
            else 0
        ),
        grid_points=(
            getattr(args, "build_grid_points", None)
            if getattr(args, "build_grid_points", None) is not None
            else 601
        ),
    )
