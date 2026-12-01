"""Calculated-to-physical capacitor and inductor substitution helpers."""

from dataclasses import replace

from .build_loss_models import _with_loss
from .build_types import (
    DEFAULT_INDUCTOR_TOLERANCE_PCT,
    BuildConfig,
    ComponentSubstitution,
    TrimmerSetting,
    TrimmerUse,
)
from .chip_selection import CATALOG_NOT_ASSESSED_WARNING, CATALOG_STATED_Q_WARNING
from .circuit_display_names import (
    SELF_CAPACITANCE_PREFIX,
    STRAY_PREFIX,
    TRIMMER_PREFIX,
    display_component_name,
)
from .circuit_model import CircuitElement
from .coupling_tuning import ROLE_COUPLING, ROLE_END, KnobPlan, knob_range
from .end_coupling import tapped_series_name, tapped_shunt_name
from .eseries import ESeriesMatch, MatchPolicy
from .inductor_suggestion import SUGGESTED_INDUCTOR_METHOD, InductorSuggestion
from .resolved_parts import CouplerRealization, EndRealization, InductorParts
from .tank_susceptance import TWO_PI
from .tank_trimmers import TankParts
from .tank_tuning import TrimmerPlan, plan_trimmer, trimmer_element

# The JSON ``method`` of a part simulated at its calculated value because no part was chosen.
EXACT_FALLBACK_METHOD = "exact_fallback"
# The JSON ``method`` of a tank built as a fixed part plus a trimmer.
FIXED_PLUS_TRIMMER_METHOD = "fixed_plus_trimmer"
# The JSON ``method`` of a coupler built as a capacitor T (two arms and a shunt).
CAPACITOR_TEE_METHOD = "capacitor_tee"
# The JSON ``method`` of a tapped end's part (its pair chosen together), and of a tapped end
# with no catalogued pair, held at its calculated values.
TAPPED_END_METHOD = "tapped_end_part"
TAPPED_END_HELD_METHOD = "tapped_end_calculated"
# Every ``method`` whose part is simulated at its calculated value: what the build reports as
# a calculated value used (the JSON fallback list, the table rows and their count).
CALCULATED_VALUE_METHODS = frozenset({EXACT_FALLBACK_METHOD, TAPPED_END_HELD_METHOD})
# The JSON ``status`` of a tapped end's part held at its calculated value.
NO_CATALOGUED_PAIR_STATUS = "no_catalogued_pair"
# The JSON ``method`` of a coupler built as an adjustable capacitor T (its shunt a fixed part
# plus a trimmer, or the trimmer alone), and of an adjustable tapped end's part to ground.
ADJUSTABLE_TEE_METHOD = "adjustable_capacitor_tee"
ADJUSTABLE_END_METHOD = "adjustable_tapped_end_part"


def no_tapped_pair_warning(element_name: str) -> str:
    """A tapped end's part when no catalogued pair fits its calculated values."""
    return (
        f"{display_component_name(element_name)}: no catalogued pair of parts fits the tapped "
        "end's calculated values; the simulation uses the calculated value in every case."
    )


# Name suffixes of a T's parts: the arm from the lower tank, the arm to the upper tank, and
# the shunt to ground at the junction.
TEE_ARM_SUFFIXES = ("A", "B")
TEE_SHUNT_SUFFIX = "G"


def inductor_case_tolerance_pct(config: BuildConfig) -> float:
    """The ± percent the tolerance cases give a toroid winding or a calculated value.

    An entered inductor tolerance applies to every inductor; without one, a part with a
    checked SRF (a chip inductor) uses its own guaranteed tolerance instead
    (``inductor_tolerance``).
    """
    entered = config.inductor_tolerance_pct
    return entered if entered is not None else DEFAULT_INDUCTOR_TOLERANCE_PCT


def inductor_tolerance(config: BuildConfig, pick: InductorSuggestion | None) -> tuple[float, bool]:
    """The ± percent one inductor's tolerance cases use, and whether it is the part's own."""
    if config.inductor_tolerance_pct is None and pick is not None and pick.part_model is not None:
        return pick.tolerance_pct, True
    return inductor_case_tolerance_pct(config), False


def _realize_capacitor(
    element: CircuitElement,
    match: ESeriesMatch,
    policy: MatchPolicy,
    quality_factor: float | None,
    reference_frequency_hz: float,
) -> tuple[list[CircuitElement], ComponentSubstitution, list[str]]:
    """Realize one capacitor as the parts ``design()`` chose for it (``match``)."""
    selected = match.selected_components
    if selected is None:
        name = display_component_name(element.name)
        warnings = list(match.warnings)
        warnings.append(
            f"{name}: No standard part chosen; the simulation uses the calculated value."
        )
        if match.tolerance_unavailable:
            # Its grade floor is at least its value (the match's warning says so): it keeps
            # that value in every tolerance case.
            reason = match.tolerance_unavailable_reason
            fallback = replace(element, tolerance=None, fixed=True, fixed_reason=reason)
        else:
            # The calculated value varies by its grade floor or the assumed percentage.
            fallback = replace(element, tolerance=match.fallback_tolerance_fraction)
        physical = [_with_loss(fallback, quality_factor, reference_frequency_hz)]
        substitution = ComponentSubstitution(
            logical_name=element.name,
            kind="C",
            calculated_value=element.value,
            nominal_value=element.value,
            physical_parts=(element.value,),
            method=EXACT_FALLBACK_METHOD,
            status=match.status,
            warnings=tuple(warnings),
        )
        return physical, substitution, warnings

    suffixes = (
        ("",) if len(selected) == 1 else tuple(chr(ord("A") + i) for i in range(len(selected)))
    )
    physical = [
        _with_loss(
            replace(
                element,
                name=f"{element.name}{suffix}",
                value=value,
                logical_name=element.name,
                series_resistance_ohm=0.0,
                quality_factor=None,
                loss_reference_frequency_hz=None,
                tolerance=fraction,
            ),
            quality_factor,
            reference_frequency_hz,
        )
        for suffix, value, fraction in zip(suffixes, selected, match.part_tolerance_fractions)
    ]
    method = "e_series_parallel" if len(selected) > 1 else "e_series_single"
    stray = policy.stray_capacitance_f if len(selected) > 1 and policy.stray_capacitance_f else None
    if stray is not None:
        physical.append(stray_element(element, stray))
    substitution = ComponentSubstitution(
        logical_name=element.name,
        kind="C",
        calculated_value=element.value,
        nominal_value=sum(selected),
        physical_parts=tuple(selected),
        method=method,
        status=match.status,
        warnings=match.warnings,
        stray_capacitance_f=stray,
    )
    return physical, substitution, list(match.warnings)


def realize_coupler_tee(
    element: CircuitElement,
    coupler: CouplerRealization,
    junction: int,
    quality_factor: float | None,
    reference_frequency_hz: float,
) -> tuple[list[CircuitElement], ComponentSubstitution]:
    """Realize coupler ``element`` as its capacitor T on the new node ``junction``.

    Arm ``CK<i>A`` runs from the coupler's first node to the junction, arm ``CK<i>B`` from
    the junction to its second node, the shunt ``CK<i>G`` from the junction to ground; each
    part varies by its own tolerance. The junction stray ``CSTRAY_CK<i>G`` sits beside the
    shunt at the entered value in every case.
    """
    tee = coupler.tee
    assert tee is not None
    ends = (
        (element.node1, junction, tee.arm_f, tee.arm_tolerance_fraction),
        (junction, element.node2, tee.arm_f, tee.arm_tolerance_fraction),
        (junction, 0, tee.shunt_f, tee.shunt_tolerance_fraction),
    )
    physical = [
        _with_loss(
            replace(
                element,
                name=f"{element.name}{suffix}",
                node1=node1,
                node2=node2,
                value=value,
                logical_name=element.name,
                series_resistance_ohm=0.0,
                quality_factor=None,
                loss_reference_frequency_hz=None,
                tolerance=fraction,
            ),
            quality_factor,
            reference_frequency_hz,
        )
        for suffix, (node1, node2, value, fraction) in zip(
            (*TEE_ARM_SUFFIXES, TEE_SHUNT_SUFFIX), ends
        )
    ]
    stray = coupler.junction_stray_f
    if stray:
        shunt = physical[-1]
        physical.append(stray_element(replace(shunt, logical_name=shunt.name), stray))
    substitution = ComponentSubstitution(
        logical_name=element.name,
        kind="C",
        calculated_value=element.value,
        nominal_value=tee.coupling_f(stray),
        physical_parts=(tee.arm_f, tee.arm_f, tee.shunt_f),
        method=CAPACITOR_TEE_METHOD,
        status="recommended",
        stray_capacitance_f=stray or None,
    )
    return physical, substitution


def realize_tapped_part(
    element: CircuitElement,
    end: EndRealization,
    quality_factor: float | None,
    reference_frequency_hz: float,
) -> tuple[list[CircuitElement], ComponentSubstitution, list[str]]:
    """Realize one part of a tapped end (``CIN1`` to the tank, ``CIN2`` to ground).

    With a pair, the part is its catalogued value at its own tolerance; with none, the
    calculated value held in every tolerance case (``fixed``, with the reason), as spec
    section 7 asks: a series part would change the design.
    """
    pair = end.tapped
    if pair is None:
        warning = no_tapped_pair_warning(element.name)
        held = replace(element, tolerance=None, fixed=True, fixed_reason=warning)
        substitution = ComponentSubstitution(
            logical_name=element.name,
            kind="C",
            calculated_value=element.value,
            nominal_value=element.value,
            physical_parts=(element.value,),
            method=TAPPED_END_HELD_METHOD,
            status=NO_CATALOGUED_PAIR_STATUS,
            warnings=(warning,),
        )
        return [_with_loss(held, quality_factor, reference_frequency_hz)], substitution, [warning]
    shunt = element.name == tapped_shunt_name(end.name)
    value = pair.shunt_f if shunt else pair.series_f
    fraction = pair.shunt_tolerance_fraction if shunt else pair.series_tolerance_fraction
    physical = _with_loss(
        replace(
            element,
            value=value,
            series_resistance_ohm=0.0,
            quality_factor=None,
            loss_reference_frequency_hz=None,
            tolerance=fraction,
        ),
        quality_factor,
        reference_frequency_hz,
    )
    substitution = ComponentSubstitution(
        logical_name=element.name,
        kind="C",
        calculated_value=element.value,
        nominal_value=value,
        physical_parts=(value,),
        method=TAPPED_END_METHOD,
        status="recommended",
    )
    return [physical], substitution, []


def _part(
    element: CircuitElement, name: str, node1: int, node2: int, value, fraction, q, reference
):
    """A catalogued part standing for ``element`` (its logical part) at its own tolerance."""
    return _with_loss(
        replace(
            element,
            name=name,
            node1=node1,
            node2=node2,
            value=value,
            logical_name=element.name,
            series_resistance_ohm=0.0,
            quality_factor=None,
            loss_reference_frequency_hz=None,
            tolerance=fraction,
        ),
        q,
        reference,
    )


def _knob_trimmer(
    name: str,
    logical_name: str,
    node: int,
    split,
    q: float | None,
    reference_hz: float,
) -> CircuitElement:
    """A coupling or end trimmer from ``node`` to ground at its lowest setting, with the series
    inductance its fit assumes (``coupling_tuning`` sets it once the circuit is built)."""
    base = CircuitElement(name.removeprefix(TRIMMER_PREFIX), node, 0, "C", 1.0)
    trimmer = trimmer_element(
        base, split.series_inductance_h, split.trimmer.cmin_max_f, q, reference_hz
    )
    return replace(trimmer, logical_name=logical_name)


def _trimmer_use(split, range_f, frequency_hz: float, name: str, role: str) -> TrimmerUse:
    trimmer = split.trimmer
    return TrimmerUse(
        maker=trimmer.maker,
        family=trimmer.family,
        part_numbers=trimmer.part_numbers,
        series_inductance_h=split.series_inductance_h,
        series_inductance_assumed=split.series_inductance_assumed,
        range_f=range_f,
        tuning_frequency_hz=frequency_hz,
        # Replaced by the setting once the circuit is complete.
        setting=TrimmerSetting(name, 0.0, trimmer.cmin_max_f, 0.0, False, role=role),
    )


def realize_adjustable_tee(
    element: CircuitElement,
    coupler: CouplerRealization,
    junction: int,
    quality_factor: float | None,
    reference_frequency_hz: float,
    frequency_hz: float,
) -> tuple[list[CircuitElement], ComponentSubstitution, KnobPlan]:
    """Realize coupler ``element`` as its adjustable T on the new node ``junction``.

    The arms ``CK<i>A`` and ``CK<i>B`` and the fixed part ``CK<i>G`` (if any) vary by their own
    tolerances; the junction stray ``CSTRAY_CK<i>G`` and the trimmer ``CTRIM_CK<i>`` (with its
    series inductance) are fixed. The knob plan sets the trimmer so the T's transfer
    susceptance is the calculated coupler's at ``frequency_hz``.
    """
    tee = coupler.adjustable
    assert tee is not None
    q, reference = quality_factor, reference_frequency_hz
    fraction = tee.arm_tolerance_fraction
    physical = [
        _part(
            element, f"{element.name}A", element.node1, junction, tee.arm_f, fraction, q, reference
        ),
        _part(
            element, f"{element.name}B", junction, element.node2, tee.arm_f, fraction, q, reference
        ),
    ]
    split = tee.split
    shunt_names = []
    if split.fixed_parts_f:
        name = f"{element.name}{TEE_SHUNT_SUFFIX}"
        physical.append(
            _part(
                element,
                name,
                junction,
                0,
                split.fixed_parts_f[0],
                split.fixed_tolerance_fractions[0],
                q,
                reference,
            )
        )
        shunt_names.append(name)
    stray = coupler.junction_stray_f
    if stray:
        shunt = CircuitElement(f"{element.name}{TEE_SHUNT_SUFFIX}", junction, 0, "C", 1.0)
        physical.append(stray_element(shunt, stray))
        shunt_names.append(physical[-1].name)
    trimmer_name = f"{TRIMMER_PREFIX}{element.name}"
    physical.append(_knob_trimmer(trimmer_name, element.name, junction, split, q, reference))
    knob, relied = knob_range(split.trimmer, split.series_inductance_h, frequency_hz, q, reference)
    plan = KnobPlan(
        role=ROLE_COUPLING,
        name=element.name,
        trimmer_element=trimmer_name,
        series=(physical[0].name, physical[1].name),
        shunt=tuple(shunt_names),
        series_inductance_h=split.series_inductance_h,
        knob_f=knob,
        range_f=relied,
        frequency_hz=frequency_hz,
        target=TWO_PI * frequency_hz * element.value,
        q=q,
        reference_hz=reference,
    )
    substitution = ComponentSubstitution(
        logical_name=element.name,
        kind="C",
        calculated_value=element.value,
        # Aligned, the T couples as the calculated coupler.
        nominal_value=element.value,
        physical_parts=(tee.arm_f, tee.arm_f, *split.fixed_parts_f),
        method=ADJUSTABLE_TEE_METHOD,
        status="recommended",
        stray_capacitance_f=stray or None,
        trimmer=_trimmer_use(split, relied, frequency_hz, element.name, ROLE_COUPLING),
    )
    return physical, substitution, plan


def realize_adjustable_end_part(
    element: CircuitElement,
    end: EndRealization,
    quality_factor: float | None,
    reference_frequency_hz: float,
    frequency_hz: float,
    port_ohm: float,
) -> tuple[list[CircuitElement], ComponentSubstitution, KnobPlan | None]:
    """Realize one part of an adjustable tapped end.

    Its part to the tank (``CIN1``) is the catalogued C1 at its own tolerance. Its part to
    ground (``CIN2``) is the fixed part (if any) at its tolerance and the trimmer
    ``CTRIM_CIN`` with its series inductance, whose knob plan sets the loading the port
    (``port_ohm`` in the build) takes from the end tank to the calculated design's.
    """
    adjustable = end.adjustable
    assert adjustable is not None
    q, reference = quality_factor, reference_frequency_hz
    if element.name == tapped_series_name(end.name):
        value = adjustable.series_f
        physical = _part(
            element,
            element.name,
            element.node1,
            element.node2,
            value,
            adjustable.series_tolerance_fraction,
            q,
            reference,
        )
        substitution = ComponentSubstitution(
            logical_name=element.name,
            kind="C",
            calculated_value=element.value,
            nominal_value=value,
            physical_parts=(value,),
            method=TAPPED_END_METHOD,
            status="recommended",
        )
        return [physical], substitution, None
    split = adjustable.split
    tap = element.node1 if element.node2 == 0 else element.node2
    physical = []
    shunt_names = []
    if split.fixed_parts_f:
        physical.append(
            _part(
                element,
                element.name,
                element.node1,
                element.node2,
                split.fixed_parts_f[0],
                split.fixed_tolerance_fractions[0],
                q,
                reference,
            )
        )
        shunt_names.append(element.name)
    trimmer_name = f"{TRIMMER_PREFIX}{end.name}"
    physical.append(_knob_trimmer(trimmer_name, element.name, tap, split, q, reference))
    knob, relied = knob_range(split.trimmer, split.series_inductance_h, frequency_hz, q, reference)
    plan = KnobPlan(
        role=ROLE_END,
        name=end.name,
        trimmer_element=trimmer_name,
        series=(tapped_series_name(end.name),),
        shunt=tuple(shunt_names),
        series_inductance_h=split.series_inductance_h,
        knob_f=knob,
        range_f=relied,
        frequency_hz=frequency_hz,
        target=adjustable.target_s,
        q=q,
        reference_hz=reference,
        port_ohm=port_ohm,
    )
    substitution = ComponentSubstitution(
        logical_name=element.name,
        kind="C",
        calculated_value=element.value,
        nominal_value=split.fixed_value_f,
        physical_parts=split.fixed_parts_f,
        method=ADJUSTABLE_END_METHOD,
        status="recommended",
        trimmer=_trimmer_use(split, relied, frequency_hz, end.name, ROLE_END),
    )
    return physical, substitution, plan


def stray_element(element: CircuitElement, value: float) -> CircuitElement:
    """The assumed stray across a pair: a lossless capacitor across the pair's terminals.

    It keeps its value in every tolerance case (``fixed``) and is named with a ``C``
    prefix so a SPICE reader sees a capacitor (``CSTRAY_C1``, shown as "C1 stray").
    """
    name = f"{STRAY_PREFIX}{element.name}"
    return CircuitElement(
        name=name,
        node1=element.node1,
        node2=element.node2,
        kind="C",
        value=value,
        logical_name=name,
        fixed=True,
    )


def self_capacitance_element(element: CircuitElement, value: float) -> CircuitElement:
    """An inductor's self-capacitance: a lossless capacitor across the inductor.

    It keeps its value in every tolerance case (``fixed``) and is named with a ``C``
    prefix (``CSELF_L1``, shown as "L1 self-capacitance").
    """
    name = f"{SELF_CAPACITANCE_PREFIX}{element.name}"
    return CircuitElement(
        name=name,
        node1=element.node1,
        node2=element.node2,
        kind="C",
        value=value,
        logical_name=name,
        fixed=True,
    )


def _realize_inductor(
    element: CircuitElement,
    parts: InductorParts,
    config: BuildConfig,
    quality_factor: float | None,
    loss_reference_frequency_hz: float,
    stated_q: bool = False,
) -> tuple[list[CircuitElement], ComponentSubstitution, list[str]]:
    """Realize one inductor as its build pick, or at its calculated value with the reason.

    A pick with a part model (a chip inductor) is its ``L0`` with the self-capacitance
    from its minimum SRF across it, which together give the catalog value at the test
    frequency; the self-capacitance stays fixed in every tolerance case. ``stated_q``: its
    ``quality_factor`` is the part's stated minimum Q, so its warning says the Q is used.
    """
    name = display_component_name(element.name)
    pick = parts.build_pick
    tolerance_pct, own_tolerance = inductor_tolerance(config, pick)
    if pick is not None:
        model = pick.part_model
        if model is None:
            nominal = inductance = pick.achieved_h
            self_capacitance = None
        else:
            nominal = model.catalog_inductance_h
            inductance = model.l0_h
            self_capacitance = model.self_capacitance_f
        realized = replace(
            element,
            value=inductance,
            logical_name=element.name,
            series_resistance_ohm=0.0,
            quality_factor=None,
            loss_reference_frequency_hz=None,
            tolerance=tolerance_pct / 100.0,
        )
        physical = [_with_loss(realized, quality_factor, loss_reference_frequency_hz)]
        if self_capacitance is not None:
            physical.append(self_capacitance_element(element, self_capacitance))
        # A toroid winding also records its core, turns, and wire.
        toroid = pick.build if pick.kind == "toroid" else None
        warnings = pick.warnings
        if stated_q and quality_factor is not None:
            warnings = tuple(
                CATALOG_STATED_Q_WARNING if item == CATALOG_NOT_ASSESSED_WARNING else item
                for item in warnings
            )
        substitution = ComponentSubstitution(
            logical_name=element.name,
            kind="L",
            calculated_value=element.value,
            nominal_value=nominal,
            physical_parts=(nominal,),
            method=SUGGESTED_INDUCTOR_METHOD,
            status=pick.status,
            warnings=warnings,
            inductor_kind=pick.kind,
            part_name=pick.part_name,
            core_name=toroid.core.name if toroid is not None else None,
            turns=toroid.winding.n_turns if toroid is not None else None,
            wire_awg=toroid.mechanical.awg if toroid is not None else None,
            wire_length_mm=toroid.mechanical.wire_length_mm if toroid is not None else None,
            self_capacitance_f=self_capacitance,
            tolerance_pct=tolerance_pct,
            own_tolerance=own_tolerance,
        )
        return physical, substitution, [f"{name}: {warning}" for warning in warnings]

    warning = f"{name}: {parts.build_note} The simulation uses the calculated value."
    realized = _with_loss(
        replace(element, tolerance=tolerance_pct / 100.0),
        quality_factor,
        loss_reference_frequency_hz,
    )
    substitution = ComponentSubstitution(
        logical_name=element.name,
        kind="L",
        calculated_value=element.value,
        nominal_value=element.value,
        physical_parts=(element.value,),
        method=EXACT_FALLBACK_METHOD,
        status=parts.build_status,
        warnings=(warning,),
        tolerance_pct=tolerance_pct,
    )
    return [realized], substitution, [warning]


def realize_tank_split(
    element: CircuitElement,
    tank: TankParts,
    quality_factor: float | None,
    reference_frequency_hz: float,
) -> tuple[list[CircuitElement], ComponentSubstitution, TrimmerPlan]:
    """Realize a tank as its split: the fixed part(s), the assumed stray, and the trimmer.

    The trimmer starts at its lowest setting; ``tank_tuning.tune`` sets it once the whole
    circuit is built.
    """
    split = tank.split
    assert split is not None
    values = split.fixed_parts_f
    suffixes = ("",) if len(values) == 1 else tuple(chr(ord("A") + i) for i in range(len(values)))
    physical = [
        _with_loss(
            replace(
                element,
                name=f"{element.name}{suffix}",
                value=value,
                logical_name=element.name,
                series_resistance_ohm=0.0,
                quality_factor=None,
                loss_reference_frequency_hz=None,
                tolerance=fraction,
            ),
            quality_factor,
            reference_frequency_hz,
        )
        for suffix, value, fraction in zip(suffixes, values, split.fixed_tolerance_fractions)
    ]
    if split.stray_f:
        physical.append(stray_element(element, split.stray_f))
    physical.append(
        trimmer_element(
            element,
            split.series_inductance_h,
            split.trimmer.cmin_max_f,
            quality_factor,
            reference_frequency_hz,
        )
    )
    plan = plan_trimmer(tank, element, quality_factor, reference_frequency_hz)
    trimmer = split.trimmer
    substitution = ComponentSubstitution(
        logical_name=element.name,
        kind="C",
        calculated_value=element.value,
        nominal_value=split.fixed_value_f,
        physical_parts=values,
        method=FIXED_PLUS_TRIMMER_METHOD,
        status="recommended",
        stray_capacitance_f=split.stray_f or None,
        trimmer=TrimmerUse(
            maker=trimmer.maker,
            family=trimmer.family,
            part_numbers=trimmer.part_numbers,
            series_inductance_h=split.series_inductance_h,
            series_inductance_assumed=split.series_inductance_assumed,
            range_f=plan.range_f,
            tuning_frequency_hz=tank.tuning_frequency_hz,
            # Replaced by the tuned setting once the circuit is complete.
            setting=TrimmerSetting(tank.name, 0.0, trimmer.cmin_max_f, 0.0, False),
        ),
    )
    return physical, substitution, plan
