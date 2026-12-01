"""Set each band-pass tank's trimmer so its node susceptance matches the calculated design.

A built tank with a trimmer (``tank_trimmers``) is its fixed part, the assumed stray, and
the trimmer: a capacitor ``CTRIM_<tank>`` at its knob setting with the series inductance its
fit assumes (written to SPICE as ``LTRIM_<tank>`` in series). The trimmer is ``fixed``: the
tolerance cases never vary it; tuning sets the knob instead.

Tuning solves, at the calibrated tank frequency, the knob setting whose trimmer admittance
makes the node's susceptance (``tank_susceptance.node_susceptance``, with every built
branch, its Q and the ports) equal the calculated design's. The setting stays within the
range the fit relied on: from the guaranteed maximum of the minimum capacitance to the
setting that reaches the top of the range the fit relied on, on the rising (capacitive) part
of the knob's travel, so a solve never crosses the trimmer's series resonance. A tank whose
required value is outside that range is flagged; its setting is the nearer reachable end.

Retuning restores each tank's resonance, not the coupling between tanks or the external
Q, so a tuned response is not the design's response; with an adjustable capacitor T or an
adjustable tapped end (``coupling_tuning``) their knobs set the coupling and the loading first.

**The tuning plan** has three ordered stages (spec section 6): every coupling knob, then every
end knob, then every tank. Each coupling and end knob depends on its own parts alone, so it is
solved alone and applied; the tanks are then tuned with the actual (clamped) settings in place.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from .build_loss_models import derive_series_resistance
from .build_types import CancellationCheck, TrimmerSetting, raise_if_cancelled
from .circuit_display_names import TRIMMER_PREFIX
from .circuit_model import CircuitElement, NamedCircuit
from .coupling_tuning import KnobPlan, knob_for, knob_range, solve_knob
from .tank_susceptance import TWO_PI, node_susceptance
from .tank_trimmers import TankParts, trimmer_admittance

# A required setting this close (relative) to a range end counts as inside it.
_RANGE_TOLERANCE = 1e-12


@dataclass(frozen=True)
class TrimmerPlan:
    """What tuning one tank's trimmer needs.

    ``knob_f`` is the knob settings at the two ends of ``range_f``, the capacitance
    equivalent relied on at ``frequency_hz`` under the build's Q (``None``: none, so every
    required value is out of range).
    """

    tank: str
    node: int
    trimmer_element: str
    series_inductance_h: float
    knob_f: tuple[float, float]
    range_f: tuple[float, float] | None
    frequency_hz: float
    target_susceptance_s: float
    q: float | None
    reference_hz: float

    def susceptance(self, setting_f: float) -> float:
        """The trimmer branch's susceptance at the tank frequency for a knob setting."""
        omega = TWO_PI * self.frequency_hz
        return trimmer_admittance(
            setting_f, self.series_inductance_h, omega, self.q, self.reference_hz
        ).imag

    @property
    def excluded(self) -> tuple[str, ...]:
        return (self.trimmer_element,)


@dataclass(frozen=True)
class TuningPlan:
    """Every trimmer of a build, the resonator nodes and the ports tuning uses.

    ``couplers`` and ``ends`` are the coupling and end knobs (``coupling_tuning.KnobPlan``),
    set in that order before the tanks (``trimmers``).
    """

    trimmers: tuple[TrimmerPlan, ...]
    tank_nodes: tuple[int, ...]
    ports: Mapping[int, float]
    couplers: tuple[KnobPlan, ...] = ()
    ends: tuple[KnobPlan, ...] = ()


def _trimmer_resistance(setting_f: float, q: float | None, reference_hz: float) -> float:
    """The series resistance that gives a trimmer at ``setting_f`` its Q; none when lossless."""
    return 0.0 if q is None else derive_series_resistance("C", setting_f, q, reference_hz)


def trimmer_element(
    element: CircuitElement,
    series_inductance_h: float,
    setting_f: float,
    q: float | None,
    reference_hz: float,
) -> CircuitElement:
    """The trimmer of tank ``element``: its capacitance with its series inductance."""
    return CircuitElement(
        name=f"{TRIMMER_PREFIX}{element.name}",
        node1=element.node1,
        node2=element.node2,
        kind="C",
        value=setting_f,
        logical_name=element.name,
        quality_factor=q,
        loss_reference_frequency_hz=reference_hz if q is not None else None,
        series_resistance_ohm=_trimmer_resistance(setting_f, q, reference_hz),
        fixed=True,
        series_inductance_h=series_inductance_h,
    )


def plan_trimmer(
    tank: TankParts,
    element: CircuitElement,
    q: float | None,
    reference_hz: float,
) -> TrimmerPlan:
    """The tuning plan of a tank with a fitting split (``tank.split``).

    The split was sized from the design alone; the build has its own capacitor Q (``q``
    at ``reference_hz``), so the range relied on is worked out again under it
    (``trimmer_range_f``), and is ``None`` when the trimmer has no rising part left. Both
    ends of that range map to knob settings on the rising (capacitive) part, which bound
    every setting the build solves, clamps or reports.
    """
    split = tank.split
    assert split is not None
    inductance = split.series_inductance_h
    frequency = tank.tuning_frequency_hz
    knob, relied = knob_range(split.trimmer, inductance, frequency, q, reference_hz)
    return TrimmerPlan(
        tank=tank.name,
        node=tank.node,
        trimmer_element=f"{TRIMMER_PREFIX}{element.name}",
        series_inductance_h=inductance,
        knob_f=knob,
        range_f=relied,
        frequency_hz=frequency,
        target_susceptance_s=tank.target_susceptance_s,
        q=q,
        reference_hz=reference_hz,
    )


def _setting(circuit: NamedCircuit, plan: TrimmerPlan, tuning: TuningPlan) -> TrimmerSetting:
    rest = node_susceptance(
        circuit, plan.node, plan.frequency_hz, tuning.tank_nodes, tuning.ports, plan.excluded
    )
    needed = plan.target_susceptance_s - rest
    omega = TWO_PI * plan.frequency_hz
    required = needed / omega
    if plan.range_f is None:
        # No rising part under the build's Q: nothing is in range.
        setting, in_range = plan.knob_f[0], False
    else:
        range_low, range_high = plan.range_f
        margin = _RANGE_TOLERANCE * max(abs(range_low), abs(range_high))
        in_range = range_low - margin <= required <= range_high + margin
        if required <= range_low:
            setting = plan.knob_f[0]
        elif required >= range_high:
            setting = plan.knob_f[1]
        else:
            low, top = plan.knob_f
            setting = knob_for(
                required,
                plan.series_inductance_h,
                omega,
                plan.q,
                plan.reference_hz,
                low,
                top,
            )
    effective = plan.susceptance(setting) / omega
    # A setting in range must give what it was solved for.
    if in_range and not abs(effective - required) <= 1e-9 * abs(required) + 1e-24:
        in_range = False
    return TrimmerSetting(
        tank=plan.tank,
        required_f=required,
        setting_f=setting,
        effective_f=effective,
        in_range=in_range,
    )


def _apply(
    circuit: NamedCircuit,
    settings: list[tuple[str, TrimmerSetting, float | None, float]],
) -> NamedCircuit:
    """``circuit`` with each named trimmer at its setting (and the resistance its Q gives)."""
    by_element = {name: (setting, q, reference) for name, setting, q, reference in settings}
    elements = []
    for element in circuit.elements:
        if element.name in by_element:
            setting, q, reference = by_element[element.name]
            resistance = _trimmer_resistance(setting.setting_f, q, reference)
            element = replace(element, value=setting.setting_f, series_resistance_ohm=resistance)
        elements.append(element)
    return replace(circuit, elements=tuple(elements))


def tune(
    circuit: NamedCircuit,
    tuning: TuningPlan,
    should_cancel: CancellationCheck | None = None,
) -> tuple[NamedCircuit, tuple[TrimmerSetting, ...]]:
    """Set every trimmer of ``circuit``; return the tuned circuit and the settings.

    The coupling knobs are set first, then the end knobs, each alone (it depends only on its
    own parts) and applied; then the tanks. Each tank's setting depends only on the branches
    at its node, and a trimmer is a branch to ground, so the tanks are tuned independently.
    The settings are returned in that order. ``should_cancel`` is polled before each knob.
    """
    settings: list[TrimmerSetting] = []
    for stage in (tuning.couplers, tuning.ends):
        solved = []
        for plan in stage:
            raise_if_cancelled(should_cancel)
            setting = solve_knob(circuit, plan)
            solved.append((plan.trimmer_element, setting, plan.q, plan.reference_hz))
            settings.append(setting)
        circuit = _apply(circuit, solved)
    tanks = []
    for plan in tuning.trimmers:
        raise_if_cancelled(should_cancel)
        setting = _setting(circuit, plan, tuning)
        tanks.append((plan.trimmer_element, setting, plan.q, plan.reference_hz))
        settings.append(setting)
    return _apply(circuit, tanks), tuple(settings)
