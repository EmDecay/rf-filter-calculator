"""The Q inputs' names on every surface, and the one message for giving both kinds of Q.

Two kinds of Q can be given: the band-pass resonator Q (CLI ``--qu``/``--ql``/``--qc``; wizard
and web "Qu", "Resonator inductor Q", "Resonator capacitor Q") and the part Q of the build
simulation and the chosen-parts SPICE deck (CLI ``--inductor-q``/``--capacitor-q``; wizard and
web "Inductor Q", "Capacitor Q", and "Inductor Q from"). The CLI, the wizard, the web and
``DesignRequest``/``BuildConfig`` refuse the two together with ``RESONATOR_AND_COMPONENT_Q_MESSAGE``,
which names both the controls and the flags. This module imports nothing, so every layer can
use it.
"""

# Band-pass resonator Q. Inductor and capacitor Q are spelled out because filter texts use
# "QL" for loaded Q.
QU_LABEL = "Qu"
RESONATOR_INDUCTOR_Q_LABEL = "Resonator inductor Q"
RESONATOR_CAPACITOR_Q_LABEL = "Resonator capacitor Q"
RESONATOR_Q_LABELS = (QU_LABEL, RESONATOR_INDUCTOR_Q_LABEL, RESONATOR_CAPACITOR_Q_LABEL)
RESONATOR_Q_FLAGS = ("--qu", "--ql", "--qc")

# Part Q of the build simulation and the chosen-parts deck.
BUILD_INDUCTOR_Q_LABEL = "Inductor Q"
BUILD_CAPACITOR_Q_LABEL = "Capacitor Q"
PART_Q_FLAGS = ("--inductor-q", "--capacitor-q")


def _quoted(labels: tuple[str, ...]) -> str:
    return ", ".join(f'"{label}"' for label in labels)


RESONATOR_AND_COMPONENT_Q_MESSAGE = (
    f"Use either resonator Q ({_quoted(RESONATOR_Q_LABELS)}; {', '.join(RESONATOR_Q_FLAGS)}) or "
    f"part Q ({_quoted((BUILD_INDUCTOR_Q_LABEL, BUILD_CAPACITOR_Q_LABEL))}; "
    f"{', '.join(PART_Q_FLAGS)}), not both"
)
