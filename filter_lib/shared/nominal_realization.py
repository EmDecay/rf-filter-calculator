"""Nominal physical realization of calculated filter circuits."""

from collections.abc import Iterable
from dataclasses import replace

from .build_loss_models import LossModel, _design_frequency, loss_model
from .build_response import evaluation_ports
from .build_types import (
    BuildConfig,
    CancellationCheck,
    ComponentSubstitution,
    NominalRealization,
    TrimmerSetting,
    resolve_build_config,
)
from .circuit_builders import build_named_circuit
from .circuit_display_names import display_component_name, format_name_list
from .circuit_model import CircuitElement, NamedCircuit
from .component_realization import (
    ADJUSTABLE_TEE_METHOD,
    CAPACITOR_TEE_METHOD,
    _realize_capacitor,
    _realize_inductor,
    realize_adjustable_end_part,
    realize_adjustable_tee,
    realize_coupler_tee,
    realize_tank_split,
    realize_tapped_part,
)
from .coupler_tee import COUPLER_ADJUSTABLE_TEE
from .coupling_tuning import ALIGNMENT_GUIDE, ROLE_TANK
from .end_coupling import end_coupler_of
from .formatting import format_frequency
from .resolved_parts import PARTS_FROM_ANOTHER_DESIGN_MESSAGE, ResolvedParts
from .tank_susceptance import TWO_PI
from .tank_trimmers import tank_nodes, tank_ports, tuning_frequency
from .tank_tuning import TuningPlan, tune

NOMINAL_PARTS_LIMITATION = (
    "Chosen parts are simulated at their nominal values, without lead or package parasitics."
)


def stray_limitation(stray_f: float, trimmers: bool = False, tees: bool = False) -> str:
    """The limitation printed when the build adds the assumed stray across each pair.

    ``trimmers``: a tank's fixed part and trimmer count as extra parts too. ``tees``: each
    capacitor T's junction has the stray to ground.
    """
    across = (
        "Each parallel pair, and each extra part beside a tank's trimmer, has"
        if trimmers
        else "Each parallel pair has"
    )
    junction = " Each capacitor T has the same stray from its junction to ground." if tees else ""
    return (
        f"{across} an assumed {stray_f * 1e12:g} pF stray across it, the same "
        f"in every tolerance case; it is an assumption, not a measured value.{junction}"
    )


# Printed when a catalog part (a chip inductor or air-core coil, a part with a checked SRF)
# is built with its self-capacitance.
SELF_CAPACITANCE_LIMITATION = (
    "Each chip inductor and air-core coil is simulated as its inductance with a fixed "
    "self-capacitance across it: the upper bound at its catalog inductance from its "
    "guaranteed minimum SRF, measured in the maker's fixture. Board mounting changes the "
    "SRF, and the part's Q and loss are not modelled unless an inductor Q is given."
)
# Printed when an inductor Q is applied to a catalog part.
CATALOG_Q_LIMITATION = (
    "The Q of a chip inductor or air-core coil is applied to its inductance alone; with its "
    "self-capacitance across it, its Q at its terminals is lower, more so near its SRF. The "
    "qualified range comes from the lossless part model, so it does not include that Q."
)


def trimmer_limitation(every_tank_tuned: bool) -> str:
    """The limitation printed when a tank is built as a fixed part plus a trimmer.

    ``every_tank_tuned``: every trimmer reached its nominal setting; otherwise the text says
    that a trimmer at the end of its range leaves its tank untuned.
    """
    tuned = (
        "Each tank with a trimmer is tuned at the tank frequency so that its node susceptance "
        "matches the calculated design's."
        if every_tank_tuned
        else "Each tank with a trimmer is set at the tank frequency toward the calculated "
        "design's node susceptance; a trimmer that cannot reach it stays at the end of its "
        "range, and that tank is not tuned."
    )
    return (
        f"{tuned} Each trimmer is simulated as its knob capacitance in series with the "
        "inductance its fit assumes. Its knob stops are the maker's guaranteed range, measured "
        "at the maker's frequency; the range it covers at the tank frequency rests on that "
        "assumed inductance, so it is not guaranteed. Tuning restores a tank's resonance, not "
        "the coupling between tanks or the external Q, so the tuned response is not the "
        "design's response."
    )


def alignment_limitation(every_knob_reached: bool) -> str:
    """The limitation printed when a coupler is an adjustable T or an end an adjustable tapped
    end (spec sections 6 and 8: the simulated alignment is ideal).

    ``every_knob_reached``: every coupling and end trimmer reached its nominal setting.
    """
    reached = (
        ""
        if every_knob_reached
        else " A trimmer that cannot reach its setting stays at the end of its range."
    )
    return (
        "Each adjustable capacitor T's trimmer is set at the tank frequency so the T couples "
        "its tanks as the calculated coupler does, and each adjustable tapped end's trimmer so "
        "its port takes the calculated design's loading from the end tank; then the tanks are "
        f"tuned.{reached} The simulated alignment is ideal: each trimmer is set exactly, once, "
        f"in that order. A builder aligns them iteratively against a sweep (see {ALIGNMENT_GUIDE})."
    )


# Readable text (table and SPICE comments) prints this one only when a toroid winding
# was actually used; JSON keeps every limitation.
TOROID_LIMITATION = (
    "Toroid windings were checked only for frequency range, whole-turn inductance, and wire fit."
)


def tank_nothing_left_warning(name: str) -> str:
    """A tank with no trimmer fit for which the Ts beside it leave no plain part."""
    return (
        f"{display_component_name(name)}: the capacitor T beside it adds more than the tank's "
        "calculated value, so no part without a trimmer is left; the simulation uses the "
        "calculated value's part, so this tank is not tuned."
    )


def uses_toroid(substitutions: Iterable[ComponentSubstitution]) -> bool:
    """Return whether any inductor was realized as a toroid winding."""
    return any(item.inductor_kind == "toroid" for item in substitutions)


def applicable_part_limitations(realization: NominalRealization) -> list[str]:
    """Return the realization's limitations once each, without the unused toroid caveat."""
    skipped = set() if uses_toroid(realization.substitutions) else {TOROID_LIMITATION}
    return [item for item in dict.fromkeys(realization.limitations) if item not in skipped]


def grouped_part_warnings(substitutions: Iterable[ComponentSubstitution]) -> list[str]:
    """Print each warning once, naming every part it applies to (``L1–L3: ...``).

    Names are the component-table names, so a warning reads the same in the table's
    build block and in SPICE comments.
    """
    groups: dict[str, list[str]] = {}
    for substitution in substitutions:
        name = display_component_name(substitution.logical_name)
        for warning in substitution.warnings:
            message = warning.removeprefix(f"{name}: ")
            groups.setdefault(message, []).append(name)
    return [f"{format_name_list(names)}: {message}" for message, names in groups.items()]


def _realize_element(
    element: CircuitElement,
    config: BuildConfig,
    parts: ResolvedParts,
    losses: LossModel,
) -> tuple[list[CircuitElement], ComponentSubstitution, list[str]]:
    if parts.target(element.name) != element.value:
        raise ValueError(PARTS_FROM_ANOTHER_DESIGN_MESSAGE)
    if element.kind == "C":
        return _realize_capacitor(
            element,
            parts.capacitor(element.name),
            parts.match_policy,
            losses.capacitor_q_for(element.name),
            losses.reference_frequency_hz,
        )
    if element.kind == "L":
        return _realize_inductor(
            element,
            parts.inductor(element.name),
            config,
            losses.inductor_q_for(element.name),
            losses.reference_frequency_hz,
            stated_q=losses.inductor_q_mode is not None,
        )
    raise ValueError(f"nominal realization supports only C and L elements, got {element.kind!r}")


def realize_nominal_build(
    result: dict,
    category: str,
    config: BuildConfig | None = None,
    *,
    parts: ResolvedParts,
    should_cancel: CancellationCheck | None = None,
) -> NominalRealization:
    """Realize the chosen parts while preserving topology and traceability.

    Every capacitor and inductor is the part ``design()`` resolved in ``parts`` (which
    must have standard capacitor values); nothing is selected here. ``should_cancel`` is
    polled before each trimmer's nominal setting is solved.
    """
    active_config = resolve_build_config(config)
    if parts.eseries is None:
        raise ValueError("The chosen parts need standard capacitor values (an E-series)")
    exact = build_named_circuit(result, category)
    # The cutoff or center frequency must be physical even when no part depends on it.
    _design_frequency(result, category)
    losses = loss_model(result, category, active_config, parts)
    has_inductor_q, capacitor_q = losses.has_inductor_q, losses.capacitor_q
    if (
        active_config.reference_frequency_hz is not None
        and losses.inductor_q is None
        and active_config.inductor_q_mode is None
        and capacitor_q is None
    ):
        raise ValueError(
            "The frequency at which the Q values apply was given without any Q: give an "
            "inductor, capacitor, or resonator Q"
        )
    loss_reference_frequency = losses.reference_frequency_hz

    physical: list[CircuitElement] = []
    substitutions: list[ComponentSubstitution] = []
    warnings: list[str] = []
    plans = []
    coupling_plans = []
    end_plans = []
    frequency = tuning_frequency(result) if category == "bandpass" else 0.0
    source, load = evaluation_ports(result, category, active_config)
    # Each capacitor T adds a junction node, numbered after the calculated circuit's nodes.
    n_nodes = exact.n_nodes
    for element in exact.elements:
        tank = parts.tank(element.name) if element.kind == "C" else None
        coupler = parts.coupler(element.name) if element.kind == "C" else None
        end_name = end_coupler_of(element.name) if element.kind == "C" else None
        tapped = parts.tapped_end(end_name) if end_name is not None else None
        if tapped is not None and tapped.adjustable is not None:
            if parts.target(element.name) != element.value:
                raise ValueError(PARTS_FROM_ANOTHER_DESIGN_MESSAGE)
            realized, substitution, plan = realize_adjustable_end_part(
                element,
                tapped,
                losses.capacitor_q_for(element.name),
                losses.reference_frequency_hz,
                frequency,
                source if tapped.name == "CIN" else load,
            )
            if plan is not None:
                end_plans.append(plan)
            part_warnings = []
        elif tapped is not None:
            if parts.target(element.name) != element.value:
                raise ValueError(PARTS_FROM_ANOTHER_DESIGN_MESSAGE)
            realized, substitution, part_warnings = realize_tapped_part(
                element,
                tapped,
                losses.capacitor_q_for(element.name),
                losses.reference_frequency_hz,
            )
        elif (
            coupler is not None
            and coupler.kind == COUPLER_ADJUSTABLE_TEE
            and coupler.adjustable is not None
        ):
            if parts.target(element.name) != element.value:
                raise ValueError(PARTS_FROM_ANOTHER_DESIGN_MESSAGE)
            n_nodes += 1
            realized, substitution, plan = realize_adjustable_tee(
                element,
                coupler,
                n_nodes,
                losses.capacitor_q_for(element.name),
                losses.reference_frequency_hz,
                frequency,
            )
            coupling_plans.append(plan)
            part_warnings = []
        elif coupler is not None and coupler.tee is not None and coupler.kind == "tee":
            if parts.target(element.name) != element.value:
                raise ValueError(PARTS_FROM_ANOTHER_DESIGN_MESSAGE)
            n_nodes += 1
            realized, substitution = realize_coupler_tee(
                element,
                coupler,
                n_nodes,
                losses.capacitor_q_for(element.name),
                losses.reference_frequency_hz,
            )
            part_warnings = []
        elif tank is not None and tank.split is not None:
            if parts.target(element.name) != element.value:
                raise ValueError(PARTS_FROM_ANOTHER_DESIGN_MESSAGE)
            realized, substitution, plan = realize_tank_split(
                element,
                tank,
                losses.capacitor_q_for(element.name),
                losses.reference_frequency_hz,
            )
            plans.append(plan)
            part_warnings: list[str] = []
        elif tank is not None and parts.tank_plain_choice(element.name) is not None:
            # A tank with no trimmer fit beside a capacitor T: its plain part for the value net
            # of what the T adds (the calculated value when nothing is left).
            if parts.target(element.name) != element.value:
                raise ValueError(PARTS_FROM_ANOTHER_DESIGN_MESSAGE)
            plain = parts.tank_plain_choice(element.name)
            if plain.match is None:
                realized, substitution, part_warnings = _realize_element(
                    element, active_config, parts, losses
                )
                warning = tank_nothing_left_warning(element.name)
                substitution = replace(substitution, warnings=(*substitution.warnings, warning))
                part_warnings = [*part_warnings, warning]
            else:
                realized, substitution, part_warnings = _realize_capacitor(
                    replace(element, value=plain.net_f),
                    plain.match,
                    parts.match_policy,
                    losses.capacitor_q_for(element.name),
                    losses.reference_frequency_hz,
                )
        else:
            realized, substitution, part_warnings = _realize_element(
                element, active_config, parts, losses
            )
        physical.extend(realized)
        substitutions.append(substitution)
        warnings.extend(part_warnings)

    limitations = list(losses.limitations)
    if has_inductor_q or capacitor_q is not None:
        reference = format_frequency(loss_reference_frequency)
        limitations.append(
            f"Each Q is modeled as a fixed series resistance that gives that Q at {reference}; "
            f"away from {reference} the modeled Q changes."
        )
    limitations.append(NOMINAL_PARTS_LIMITATION)
    strays = [item.stray_capacitance_f for item in substitutions if item.stray_capacitance_f]
    if strays:
        tees = any(
            item.method in (CAPACITOR_TEE_METHOD, ADJUSTABLE_TEE_METHOD) for item in substitutions
        )
        limitations.append(
            stray_limitation(parts.match_policy.stray_capacitance_f, bool(plans), tees)
        )
    if any(item.self_capacitance_f for item in substitutions):
        limitations.append(SELF_CAPACITANCE_LIMITATION)
        if has_inductor_q:
            limitations.append(CATALOG_Q_LIMITATION)
    limitations.append(TOROID_LIMITATION)
    circuit = NamedCircuit(
        exact.category,
        n_nodes,
        tuple(physical),
        exact.in_node,
        exact.out_node,
    )
    tuning = None
    settings: tuple = ()
    if plans or coupling_plans or end_plans:
        tuning = TuningPlan(
            trimmers=tuple(plans),
            tank_nodes=tank_nodes(result),
            ports=tank_ports(circuit, source, load),
            couplers=tuple(coupling_plans),
            ends=tuple(end_plans),
        )
        circuit, settings = tune(circuit, tuning, should_cancel)
        knobs = [setting for setting in settings if setting.role != ROLE_TANK]
        tanks = [setting for setting in settings if setting.role == ROLE_TANK]
        if knobs:
            limitations.append(alignment_limitation(all(setting.in_range for setting in knobs)))
        if tanks:
            limitations.append(trimmer_limitation(all(setting.in_range for setting in tanks)))
        # A trimmer's setting is keyed by its tank, coupler or end (``CIN2``'s is ``CIN``'s).
        by_name = {setting.tank: setting for setting in settings}
        substitutions = [
            item
            if item.trimmer is None
            else _with_setting(
                item, by_name[end_coupler_of(item.logical_name) or item.logical_name]
            )
            for item in substitutions
        ]
    return NominalRealization(
        circuit=circuit,
        substitutions=tuple(substitutions),
        warnings=tuple(warnings),
        limitations=tuple(limitations),
        tuning=tuning,
        trimmer_settings=settings,
        inductor_qs=losses.inductor_qs,
    )


def _with_setting(item: ComponentSubstitution, setting: TrimmerSetting) -> ComponentSubstitution:
    """The substitution with its trimmer's nominal setting.

    An adjustable T aligned to its target couples as the calculated coupler (its nominal
    value); one whose trimmer stops at the end of its range couples as far as the trimmer
    reaches, so its nominal value is the coupling achieved (transfer susceptance over omega).
    """
    updated = replace(item, trimmer=replace(item.trimmer, setting=setting))
    if (
        item.method == ADJUSTABLE_TEE_METHOD
        and not setting.in_range
        and setting.achieved_s is not None
    ):
        omega = TWO_PI * item.trimmer.tuning_frequency_hz
        updated = replace(updated, nominal_value=setting.achieved_s / omega)
    return updated
