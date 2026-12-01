"""The end-coupling control as the CLI, the wizard and the web describe it.

``--end-coupling auto|series|tapped|adjustable-tapped`` (wizard and web "End coupling") says how a band-pass
filter's ends couple to the source and load. It changes the calculated design itself, so it
is a design input. Every surface takes its label, choices and help from here.
"""

from __future__ import annotations

from ..shared.coupling_tuning import ALIGNMENT_GUIDE
from ..shared.end_coupling import END_COUPLING_CHOICES, END_COUPLING_FLAG

END_COUPLING_LABEL = "End coupling"
END_COUPLING_OPTION_CHOICES = (
    ("auto", "Auto"),
    ("series", "Series capacitor"),
    ("tapped", "Tapped capacitors"),
    ("adjustable-tapped", "Adjustable tapped capacitors"),
)
END_COUPLING_HELP = (
    "How the source and load connect to the end resonators. Series capacitor uses one "
    "capacitor at each end (Ce_in, Ce_out). Tapped capacitors connect each port to a tap "
    "between two capacitors, one to the end resonator (Ce_in1) and one to ground (Ce_in2), "
    "which changes the calculated design: the tap takes half of the end resonator's "
    "capacitance. Auto taps an end whose series capacitor would be below 1 pF. Adjustable "
    "tapped capacitors uses the tapped design and builds each part to ground as a fixed part "
    "plus a trimmer, or the trimmer alone: aligning the trimmers sets the input and output "
    f"loading (two more trimmers; see {ALIGNMENT_GUIDE})."
)
END_COUPLING_CLI_HELP = (
    "How the source and load connect to the end resonators: auto (default) taps an end whose "
    "series capacitor would be below 1 pF; series always uses one series capacitor per end; "
    "tapped always uses a tapped capacitor divider (a part to the end resonator and a part "
    "to ground), which changes the calculated design; adjustable-tapped uses the tapped design "
    "with each part to ground including a trimmer that alignment sets (two more trimmers; see "
    f"{ALIGNMENT_GUIDE})"
)
END_COUPLING_BANDPASS_ONLY_MESSAGE = (
    f'"{END_COUPLING_LABEL}" applies only to band-pass filters, which have end couplers'
)

assert tuple(value for value, _label in END_COUPLING_OPTION_CHOICES) == END_COUPLING_CHOICES

__all__ = [
    "END_COUPLING_BANDPASS_ONLY_MESSAGE",
    "END_COUPLING_CLI_HELP",
    "END_COUPLING_FLAG",
    "END_COUPLING_HELP",
    "END_COUPLING_LABEL",
    "END_COUPLING_OPTION_CHOICES",
]
