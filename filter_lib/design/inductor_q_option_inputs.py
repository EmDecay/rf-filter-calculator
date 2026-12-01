"""The build simulation's inductor Q controls as the wizard and the web show them.

The CLI has one option, ``--inductor-q``, that takes a number or the word ``stated`` (plan
decision PD7). The wizard and the web show the number field ("Inductor Q") and, beside it, a
named choice of where the Q comes from: the value entered, or each built part's stated
minimum Q. Both are build fields: they apply to the build simulation and, on the CLI, to the
"SPICE – chosen parts" deck; the web reads them only while the build is ticked.
"""

from __future__ import annotations

from ..shared.build_types import STATED_INDUCTOR_Q
from .render_options import BUILD_INDUCTOR_Q_LABEL

# The choice's value for "the value entered" (the default): the number field, or lossless
# inductors when it is blank. ``STATED_INDUCTOR_Q`` is the other.
INDUCTOR_Q_ENTERED = "entered"
INDUCTOR_Q_MODE_VALUES = (INDUCTOR_Q_ENTERED, STATED_INDUCTOR_Q)
DEFAULT_INDUCTOR_Q_MODE = INDUCTOR_Q_ENTERED
INDUCTOR_Q_MODE_LABEL = "Inductor Q from"
INDUCTOR_Q_MODE_CHOICES = (
    (INDUCTOR_Q_ENTERED, f'The "{BUILD_INDUCTOR_Q_LABEL}" field'),
    (STATED_INDUCTOR_Q, "Each part's stated minimum Q"),
)
INDUCTOR_Q_MODE_HELP = (
    "Stated: each chip inductor or air-core coil the build uses gets its maker's stated "
    "minimum Q, applied at the Q frequency; a toroid winding or a calculated value stays "
    f'lossless, with the reason. Leave "{BUILD_INDUCTOR_Q_LABEL}" blank, and the resonator '
    "Q fields too."
)

assert tuple(value for value, _label in INDUCTOR_Q_MODE_CHOICES) == INDUCTOR_Q_MODE_VALUES

__all__ = [
    "DEFAULT_INDUCTOR_Q_MODE",
    "INDUCTOR_Q_ENTERED",
    "INDUCTOR_Q_MODE_CHOICES",
    "INDUCTOR_Q_MODE_HELP",
    "INDUCTOR_Q_MODE_LABEL",
    "INDUCTOR_Q_MODE_VALUES",
]
