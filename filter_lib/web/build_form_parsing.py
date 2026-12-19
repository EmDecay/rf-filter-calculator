"""Build-simulation fields of the web form, mapped like ``make_build_config``.

Field names follow the CLI's ``build_*`` destinations; a fresh form is filled with the
CLI defaults and blanks take them too.
Resistances use the CLI's parsers and labels, so their messages match the CLI. The Q
frequency's message names the form label, which says what the CLI's flag name does not.
The CLI's one ``--inductor-q`` option (a number or ``stated``) is two controls here: the
"Inductor Q" number field and the "Inductor Q from" choice beside it.
"""

from __future__ import annotations

from dataclasses import replace

from ..design.inductor_q_option_inputs import (
    DEFAULT_INDUCTOR_Q_MODE,
    INDUCTOR_Q_MODE_LABEL,
    INDUCTOR_Q_MODE_VALUES,
)
from ..design.q_reference_frequency import Q_FREQUENCY_LABEL, parse_q_frequency
from ..design.render_options import BUILD_INDUCTOR_Q_LABEL
from ..shared.build_types import (
    INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE,
    RESONATOR_AND_COMPONENT_Q_MESSAGE,
    STATED_INDUCTOR_Q,
    BuildConfig,
    require_seed_with_samples,
)
from ..shared.inductor_suggestion import DEFAULT_BUILD_INDUCTORS
from ..shared.parsing import parse_impedance
from ..shared.q_labels import BUILD_CAPACITOR_Q_LABEL
from .form_values import FormData, choice, int_or, optional_float, text

# The Q frequency label is shared with the wizard; the template reads it from here.
__all__ = [
    "BUILD_FIELD_DEFAULTS",
    "Q_FREQUENCY_LABEL",
    "WEB_BUILD_GRID_POINTS_LIMIT",
    "WEB_BUILD_RANDOM_CASE_POINTS_LIMIT",
    "WEB_BUILD_SAMPLE_COUNT_LIMIT",
    "WEB_BUILD_WORK_LIMIT_MESSAGE",
    "parse_build_config",
]

# The CLI's build defaults (``BuildConfig``'s), shown in the fields of a fresh form.
_DEFAULTS = BuildConfig()
# The web is an unauthenticated surface, so its accepted build is deliberately smaller
# than the offline CLI's ``BuildConfig`` range. The product limit prevents individually
# valid case and grid counts from combining into an excessive response-evaluation count.
WEB_BUILD_SAMPLE_COUNT_LIMIT = 1_000
WEB_BUILD_GRID_POINTS_LIMIT = 2_001
WEB_BUILD_RANDOM_CASE_POINTS_LIMIT = 500_000
WEB_BUILD_WORK_LIMIT_MESSAGE = (
    f"Web build simulation allows at most {WEB_BUILD_SAMPLE_COUNT_LIMIT:,} extra random "
    f"tolerance cases, {WEB_BUILD_GRID_POINTS_LIMIT:,} frequency points, and "
    f"{WEB_BUILD_RANDOM_CASE_POINTS_LIMIT:,} random case-points"
)
BUILD_FIELD_DEFAULTS = {
    "build_sample_count": str(_DEFAULTS.sample_count),
    "build_seed": str(_DEFAULTS.seed),
    "build_grid_points": str(_DEFAULTS.grid_points),
    # "Inductor Q from": the "Inductor Q" field (blank = lossless), as without --inductor-q.
    "build_inductor_q_mode": DEFAULT_INDUCTOR_Q_MODE,
    # "Inductors in the build": the CLI's --build-inductors default.
    "build_inductors": DEFAULT_BUILD_INDUCTORS,
}


def parse_build_config(
    form: FormData, *, resonator_q_supplied: bool, deck_only: bool = False
) -> BuildConfig:
    """Return the ``BuildConfig`` for the submitted build controls.

    "Inductor Q from" Stated is ``--inductor-q stated``: each built part's stated minimum
    Q, so the "Inductor Q" field must be blank (the choice's help says so; only a
    hand-made request sends both). Resonator Q refuses it like any part Q.

    ``deck_only``: the fields the "SPICE – chosen parts" deck uses (part Q, the Q
    frequency, the simulation resistances), as the CLI's ``--format spice`` takes them; the
    tolerance-run fields (inductor tolerance, extra random cases, seed, frequency points)
    are the build's alone and keep their defaults.
    """
    inductor_q = optional_float(form, "build_inductor_q", BUILD_INDUCTOR_Q_LABEL)
    stated = (
        choice(
            form,
            "build_inductor_q_mode",
            INDUCTOR_Q_MODE_VALUES,
            DEFAULT_INDUCTOR_Q_MODE,
            INDUCTOR_Q_MODE_LABEL,
        )
        == STATED_INDUCTOR_Q
    )
    # In the form's order, as the wizard reports it: the number beside the choice first.
    if stated and inductor_q is not None:
        raise ValueError(INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE)
    capacitor_q = optional_float(form, "build_capacitor_q", BUILD_CAPACITOR_Q_LABEL)
    if resonator_q_supplied and (inductor_q is not None or stated or capacitor_q is not None):
        raise ValueError(RESONATOR_AND_COMPONENT_Q_MESSAGE)
    source = text(form, "build_source_resistance")
    load = text(form, "build_load_resistance")
    reference = text(form, "build_reference_frequency")
    deck = BuildConfig(
        inductor_q=inductor_q,
        inductor_q_mode=STATED_INDUCTOR_Q if stated else None,
        capacitor_q=capacitor_q,
        source_resistance_ohm=(
            parse_impedance(source, label="Simulation source resistance") if source else None
        ),
        load_resistance_ohm=parse_impedance(load, label="Simulation load resistance")
        if load
        else None,
        reference_frequency_hz=(parse_q_frequency(reference) if reference else None),
    )
    if deck_only:
        return deck
    config = replace(
        deck,
        inductor_tolerance_pct=optional_float(
            form, "build_inductor_tolerance_pct", "Inductor tolerance"
        ),
        sample_count=int_or(
            form, "build_sample_count", "Extra random tolerance cases", _DEFAULTS.sample_count
        ),
        seed=int_or(form, "build_seed", "Random seed", _DEFAULTS.seed),
        grid_points=int_or(form, "build_grid_points", "Frequency points", _DEFAULTS.grid_points),
    )
    # After each field is checked, as in the wizard (the CLI's --seed rule, in labels).
    require_seed_with_samples(config.seed, config.sample_count)
    if (
        config.sample_count > WEB_BUILD_SAMPLE_COUNT_LIMIT
        or config.grid_points > WEB_BUILD_GRID_POINTS_LIMIT
        or config.sample_count * config.grid_points > WEB_BUILD_RANDOM_CASE_POINTS_LIMIT
    ):
        raise ValueError(WEB_BUILD_WORK_LIMIT_MESSAGE)
    return config
