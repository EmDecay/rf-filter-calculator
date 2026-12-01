"""Parsing and state mapping for the wizard's build-simulation controls.

The fields, their labels, help, and order are the web form's (``build_options.html``);
a blank field takes the CLI default (``BuildConfig()``), which is also what a fresh form
shows. The "Inductor Q from" choice follows the "Inductor Q" field, as on the web: the
CLI's one ``--inductor-q`` option (a number or ``stated``) is those two controls. Which
output and build options apply is decided by the shared rule
(``filter_lib.design.option_applicability``), never here.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

from filter_lib.design.inductor_q_option_inputs import (
    DEFAULT_INDUCTOR_Q_MODE,
    INDUCTOR_Q_ENTERED,
    INDUCTOR_Q_MODE_LABEL,
)
from filter_lib.design.q_reference_frequency import (
    Q_FREQUENCY_HELP,
    Q_FREQUENCY_LABEL,
    parse_q_frequency,
)
from filter_lib.design.render_options import BUILD_INDUCTOR_Q_LABEL
from filter_lib.shared.build_simulation import BuildConfig
from filter_lib.shared.build_types import (
    DEFAULT_INDUCTOR_TOLERANCE_PCT,
    INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE,
    RESONATOR_AND_COMPONENT_Q_MESSAGE,
    require_seed_with_samples,
)
from filter_lib.shared.parsing import parse_impedance
from filter_lib.shared.physical_input_limits import require_port_resistance
from filter_lib.shared.q_labels import BUILD_CAPACITOR_Q_LABEL

from .state import FilterState
from .state_design_inputs import build_inductor_q_mode

BUILD_OPTION_PREFIX = "Build simulation: "
BUILD_OPTION_HELP = (
    "Simulates the filter with the parts you would actually fit: standard capacitor "
    "values, the suggested inductors, band-pass tank trimmers (retuned in each tolerance "
    "case), optional part Q, and component tolerances. "
    "Choose Table or JSON format and E12, E24, or E96 first. Simulated, not measured."
)

_DEFAULTS = BuildConfig()


@dataclass(frozen=True)
class BuildField:
    """One build-simulation input: its widget id, label, and help, as on the web form."""

    input_id: str
    label: str
    help: str


# In the web form's order; Enter moves through them in this order.
BUILD_FIELDS = (
    BuildField(
        "build-inductor-tolerance",
        "Inductor tolerance (±%)",
        "Applies to every inductor. Blank = each chip inductor's or air-core coil's own "
        "tolerance, and "
        f"{DEFAULT_INDUCTOR_TOLERANCE_PCT:g} for toroid windings and calculated values.",
    ),
    BuildField(
        "build-inductor-q",
        BUILD_INDUCTOR_Q_LABEL,
        "Q of each inductor; blank = lossless. For band-pass, enter Q here or in the "
        "resonator Q fields, not both.",
    ),
    BuildField(
        "build-capacitor-q", BUILD_CAPACITOR_Q_LABEL, "Q of each capacitor; blank = lossless."
    ),
    BuildField("build-reference-frequency", Q_FREQUENCY_LABEL, Q_FREQUENCY_HELP),
    BuildField(
        "build-source-resistance",
        "Simulation source resistance (Ω)",
        "Used only to simulate; component values are still designed for the impedance "
        "you entered. Blank = that impedance.",
    ),
    BuildField(
        "build-load-resistance",
        "Simulation load resistance (Ω)",
        "Blank = the impedance you entered.",
    ),
    BuildField(
        "build-sample-count",
        "Extra random tolerance cases",
        "Random part values within tolerance, added to the fixed tolerance cases. "
        f"0 to 10000; blank = {_DEFAULTS.sample_count}.",
    ),
    BuildField(
        "build-seed",
        "Random seed",
        f"The same seed repeats the same random cases. Blank = {_DEFAULTS.seed}.",
    ),
    BuildField(
        "build-grid-points",
        "Frequency points",
        "Points in the simulated frequency sweep, 51 to 5001; refined automatically "
        f"between points. Blank = {_DEFAULTS.grid_points}.",
    ),
)
BUILD_INPUT_FLOW = tuple(field.input_id for field in BUILD_FIELDS)
# The "Inductor Q" field, and the id of the "Inductor Q from" choice shown right after it.
INDUCTOR_Q_INPUT = "build-inductor-q"
INDUCTOR_Q_MODE_INPUT = "build-inductor-q-mode"

_PORT_FIELDS = ("source_resistance_ohm", "load_resistance_ohm")


class BuildOptionError(ValueError):
    """A rejected build-simulation setting and the input that produced it.

    ``field_id`` is the id of the control to focus (an Input, or the "Inductor Q from"
    choice), or ``None`` when no single input is at fault. It is recorded while each
    field is parsed; message text is never searched, because parser messages echo
    whatever the user typed.
    """

    def __init__(self, message: str, field_id: str | None) -> None:
        super().__init__(message)
        self.field_id = field_id


@dataclass(frozen=True)
class BuildOptionValues:
    """Raw values collected from the build-simulation form, in form order."""

    inductor_tolerance: str = ""
    inductor_q: str = ""
    # The "Inductor Q from" choice's value (``INDUCTOR_Q_MODE_VALUES``).
    inductor_q_mode: str = DEFAULT_INDUCTOR_Q_MODE
    capacitor_q: str = ""
    reference_frequency: str = ""
    source_resistance: str = ""
    load_resistance: str = ""
    sample_count: str = str(_DEFAULTS.sample_count)
    seed: str = str(_DEFAULTS.seed)
    grid_points: str = str(_DEFAULTS.grid_points)


def build_field_values(state: FilterState) -> dict[str, str]:
    """The text each build input shows for ``state`` (the CLI defaults on a fresh form).

    Text typed earlier (``state.build_field_text``) is shown as typed, even when the
    build was then unticked or could not be read.
    """

    def number(value: float | None) -> str:
        if value is None:
            return ""
        short = f"{value:g}"
        # Keep every digit the user entered: "5" for 5.0, the full value otherwise.
        return short if float(short) == value else repr(value)

    values = {
        "build-inductor-tolerance": number(state.build_inductor_tolerance_pct),
        "build-inductor-q": number(state.build_inductor_q),
        "build-capacitor-q": number(state.build_capacitor_q),
        "build-reference-frequency": number(state.build_reference_frequency_hz),
        "build-source-resistance": number(state.build_source_resistance_ohm),
        "build-load-resistance": number(state.build_load_resistance_ohm),
        "build-sample-count": str(state.build_sample_count),
        "build-seed": str(state.build_seed),
        "build-grid-points": str(state.build_grid_points),
    }
    typed = {key: text for key, text in state.build_field_text.items() if key in values}
    return {**values, **typed}


def parse_build_config(
    values: BuildOptionValues,
    *,
    design_impedance: float | None = None,
    resonator_q_supplied: bool = False,
) -> BuildConfig:
    """Parse raw form values and validate them through ``BuildConfig``.

    Fields are handled in form order; a blank field takes the CLI default. Each one is
    parsed and then validated by ``BuildConfig`` on its own, so any rejection is raised
    as a ``BuildOptionError`` naming the input that caused it. With
    ``design_impedance``, an explicit source or load resistance is also checked against
    the ratio that analysis would enforce, so the form can focus that input instead of
    failing later on Results. ``resonator_q_supplied`` (band-pass resonator Q entered)
    refuses inductor or capacitor Q, or each part's stated Q, with the shared message, as
    the web does. Stated Q with a number in "Inductor Q" is refused at that field.
    """

    def number(value: str, label: str) -> float | None:
        if not value:
            return None
        try:
            return float(value)
        except ValueError as error:
            raise ValueError(f"{label} must be a number") from error

    def whole_number(value: str, label: str) -> int | None:
        if not value:
            return None
        try:
            return int(value)
        except ValueError as error:
            raise ValueError(f"{label} must be a whole number") from error

    def impedance(value: str, label: str) -> float | None:
        return parse_impedance(value, label=label) if value else None

    def frequency(value: str, _label: str) -> float | None:
        return parse_q_frequency(value) if value else None

    def mode(value: str, _label: str) -> str | None:
        return build_inductor_q_mode(value)

    defaults = BuildConfig()

    # (BuildConfig field, Input id, parser, raw text, label used in messages), in form order.
    fields = (
        (
            "inductor_tolerance_pct",
            "build-inductor-tolerance",
            number,
            values.inductor_tolerance,
            "Inductor tolerance",
        ),
        ("inductor_q", INDUCTOR_Q_INPUT, number, values.inductor_q, BUILD_INDUCTOR_Q_LABEL),
        (
            "inductor_q_mode",
            INDUCTOR_Q_MODE_INPUT,
            mode,
            values.inductor_q_mode,
            INDUCTOR_Q_MODE_LABEL,
        ),
        ("capacitor_q", "build-capacitor-q", number, values.capacitor_q, BUILD_CAPACITOR_Q_LABEL),
        (
            "reference_frequency_hz",
            "build-reference-frequency",
            frequency,
            values.reference_frequency,
            Q_FREQUENCY_LABEL,
        ),
        (
            "source_resistance_ohm",
            "build-source-resistance",
            impedance,
            values.source_resistance,
            "Simulation source resistance",
        ),
        (
            "load_resistance_ohm",
            "build-load-resistance",
            impedance,
            values.load_resistance,
            "Simulation load resistance",
        ),
        (
            "sample_count",
            "build-sample-count",
            whole_number,
            values.sample_count,
            "Extra random tolerance cases",
        ),
        ("seed", "build-seed", whole_number, values.seed, "Random seed"),
        ("grid_points", "build-grid-points", whole_number, values.grid_points, "Frequency points"),
    )
    # Optional values stay None when blank; the others then take the CLI default.
    optional = {
        "inductor_q",
        "inductor_q_mode",
        "capacitor_q",
        "reference_frequency_hz",
        *_PORT_FIELDS,
    }
    parsed: dict[str, object] = {}
    for config_name, field_id, parse, text, label in fields:
        try:
            value = parse(text, label)
            if value is None and config_name not in optional:
                value = getattr(defaults, config_name)
            # Validate this field alone against the shared contract.
            replace(defaults, **{config_name: value})
            if config_name in _PORT_FIELDS and value is not None and design_impedance:
                require_port_resistance(value, design_impedance, label)
        except ValueError as error:
            raise BuildOptionError(str(error), field_id) from error
        parsed[config_name] = value
        if (
            config_name == "inductor_q_mode"
            and value is not None
            and parsed["inductor_q"] is not None
        ):
            # Stated Q is each part's own: the number beside the choice must be blank.
            raise BuildOptionError(INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE, INDUCTOR_Q_INPUT)
        if config_name == "capacitor_q" and resonator_q_supplied:
            # Resonator Q from the design or part Q (entered or stated), not both.
            for name, input_id in (
                ("inductor_q", INDUCTOR_Q_INPUT),
                ("inductor_q_mode", INDUCTOR_Q_MODE_INPUT),
                ("capacitor_q", "build-capacitor-q"),
            ):
                if parsed[name] is not None:
                    raise BuildOptionError(RESONATOR_AND_COMPONENT_Q_MESSAGE, input_id)

    try:
        config = replace(defaults, **parsed)
    except ValueError as error:
        # Every field passed on its own, and no build rule combines fields.
        raise BuildOptionError(str(error), None) from error
    try:
        # After each field is checked, as on the web (the CLI's --seed rule, in labels).
        require_seed_with_samples(config.seed, config.sample_count)
    except ValueError as error:
        raise BuildOptionError(str(error), "build-seed") from error
    return config


def apply_build_config(state: FilterState, enabled: bool, config: BuildConfig) -> None:
    """Persist a validated shared-engine configuration into wizard state."""
    state.build_analysis_enabled = enabled
    state.build_inductor_tolerance_pct = config.inductor_tolerance_pct
    state.build_inductor_q = config.inductor_q
    state.build_inductor_q_mode = config.inductor_q_mode or INDUCTOR_Q_ENTERED
    state.build_capacitor_q = config.capacitor_q
    state.build_reference_frequency_hz = config.reference_frequency_hz
    state.build_source_resistance_ohm = config.source_resistance_ohm
    state.build_load_resistance_ohm = config.load_resistance_ohm
    state.build_sample_count = config.sample_count
    state.build_seed = config.seed
    state.build_grid_points = config.grid_points
