"""Band-pass-only validation for loss/Q output semantics."""

from argparse import Namespace

from .cli_aliases import DEFAULT_Q_SAFETY
from .cli_output_validation import usage_error

# Names of the band-pass resonator Q inputs (CLI --qu/--ql/--qc) in every label and message.
from .q_labels import QU_LABEL as QU_LABEL
from .q_labels import RESONATOR_CAPACITOR_Q_LABEL, RESONATOR_INDUCTOR_Q_LABEL
from .q_labels import RESONATOR_Q_LABELS as RESONATOR_Q_LABELS

INDUCTOR_Q_LABEL = RESONATOR_INDUCTOR_Q_LABEL
CAPACITOR_Q_LABEL = RESONATOR_CAPACITOR_Q_LABEL

RESONATOR_Q_CONFLICT_MESSAGE = "Give either Qu or the resonator inductor and capacitor Q, not both"
# How separate inductor and capacitor Q combine, in help text on every surface.
RESONATOR_Q_FORMULA = "1/Qu = 1/(inductor Q) + 1/(capacitor Q)"


def loss_q_not_shown_message(names: list[str]) -> str:
    """Message for resonator-loss Q given with an output that cannot show its effect.

    Shared by every surface; each passes the names its users typed (CLI flags, form labels).
    """
    listed = ", ".join(names)
    verb = "has" if len(names) == 1 else "have"
    return (
        f"{listed} {verb} no effect on this output. Resonator Q values are used only in "
        "table and JSON output and in the chosen-parts (nominal-build) SPICE deck; remove "
        f"{listed} or change the output"
    )


def _supplied_q_flags(args: Namespace) -> list[str]:
    return [
        flag
        for name, flag in (("qu", "--qu"), ("ql", "--ql"), ("qc", "--qc"))
        if getattr(args, name, None) is not None
    ]


def validate_bandpass_output_args(args: Namespace) -> None:
    """Reject Q controls in modes that cannot represent their loss model."""
    q_flags = _supplied_q_flags(args)
    output_format = getattr(args, "format", "table")
    exact_spice = output_format == "spice" and (getattr(args, "spice_realization", None) == "exact")
    invisible_mode = (
        bool(getattr(args, "explain", False))
        or bool(getattr(args, "quiet", False))
        or bool(getattr(args, "plot_data", None))
        or output_format == "csv"
        or exact_spice
    )
    if q_flags and invisible_mode:
        usage_error(args, loss_q_not_shown_message(q_flags))

    q_safety = getattr(args, "q_safety", DEFAULT_Q_SAFETY)
    if q_safety != DEFAULT_Q_SAFETY and (
        bool(getattr(args, "explain", False))
        or bool(getattr(args, "quiet", False))
        or bool(getattr(args, "plot_data", None))
        or output_format != "json"
    ):
        usage_error(
            args, "--q-safety only changes q_min in JSON output; add --format json or remove it"
        )
