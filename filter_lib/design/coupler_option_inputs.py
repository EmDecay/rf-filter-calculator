"""The coupler-parts control as the CLI, the wizard and the web describe it.

``--coupler-parts auto|direct|tee|adjustable-tee`` (wizard and web "Coupler parts") says how a band-pass
filter's inter-resonator couplers (Cs12 ...) are built; the end couplers are not affected.
Every surface takes its label, choices and help from here.
"""

from __future__ import annotations

from ..shared.coupler_tee import COUPLER_PARTS_CHOICES, COUPLER_PARTS_FLAG
from ..shared.coupling_tuning import ALIGNMENT_GUIDE

COUPLER_PARTS_LABEL = "Coupler parts"
COUPLER_PARTS_OPTION_CHOICES = (
    ("auto", "Auto"),
    ("direct", "Direct part"),
    ("tee", "Capacitor T"),
    ("adjustable-tee", "Adjustable capacitor T"),
)

COUPLER_PARTS_HELP = (
    "How the couplers between resonators (Cs12 ...) are built; the end couplers are not "
    "affected. Auto builds a coupler below 1 pF as a capacitor T (two equal arms and a part "
    "to ground, each a catalogued part of 1 pF or more) and a larger one as a direct part. "
    "Direct part always uses one capacitor or a parallel pair (below 1 pF only with "
    '"Allow capacitors below 1 pF"). Capacitor T always uses a T. A T that leaves a tank '
    "without a trimmer fit falls back to the direct part, and the output says which tank. "
    "Adjustable capacitor T always uses a T whose part to ground is a fixed part plus a "
    "trimmer, or the trimmer alone: aligning the trimmers sets the coupling (one more trimmer "
    f"per coupler; see {ALIGNMENT_GUIDE})."
)
COUPLER_PARTS_CLI_HELP = (
    "How the couplers between resonators are built: auto (default) uses a capacitor T below "
    "1 pF and a direct part otherwise; direct always uses the direct part; tee always uses a "
    "capacitor T; adjustable-tee always uses a T whose part to ground includes a trimmer that "
    f"alignment sets (one more trimmer per coupler; see {ALIGNMENT_GUIDE}). A T is two equal "
    "catalogued arms and a catalogued part to ground; one that leaves a tank without a "
    "trimmer fit falls back to the direct part. End couplers are not affected"
)
COUPLER_PARTS_BANDPASS_ONLY_MESSAGE = (
    f'"{COUPLER_PARTS_LABEL}" applies only to band-pass filters, which have couplers between '
    "resonators"
)

assert tuple(value for value, _label in COUPLER_PARTS_OPTION_CHOICES) == COUPLER_PARTS_CHOICES

__all__ = [
    "ALIGNMENT_GUIDE",
    "COUPLER_PARTS_BANDPASS_ONLY_MESSAGE",
    "COUPLER_PARTS_CLI_HELP",
    "COUPLER_PARTS_FLAG",
    "COUPLER_PARTS_HELP",
    "COUPLER_PARTS_LABEL",
    "COUPLER_PARTS_OPTION_CHOICES",
]
