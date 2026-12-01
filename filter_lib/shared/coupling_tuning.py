"""Set a band-pass filter's adjustable coupling: the T's shunt trimmer and the tapped end's.

**Knobs.** A trimmer's knob is its capacitance setting; the build simulates it in series with
the inductance its fit assumes. Only the rising (capacitive) part of the knob's travel is used,
below the series resonance (``tank_trimmers.capacitive_branch_top``), so the trimmer's
susceptance rises with the setting. ``knob_range`` maps the ends of the range a fit relies on
(``tank_trimmers.trimmer_range_f``) to the knob settings that give them; every setting solved,
clamped or reported lies between them. The tank tuner (``tank_tuning``) uses the same helpers.

**The coupling target** (spec section 6). A capacitor T's arms ``y1``, ``y2`` and everything at
its junction to ground ``yb`` (the fixed part, the junction stray and the trimmer) are one
two-port between the two tank nodes. Eliminating the junction leaves the transfer admittance
``y1 y2 / (y1 + y2 + yb)``; its imaginary part is the transfer susceptance ``B_t``, which for
ideal parts is ``omega Cy`` with ``Cy = Ca1 Ca2 / S``. The knob sets ``B_t`` to
``omega Cs`` at the tank frequency, the calculated coupler. With losses only the imaginary part
is set; the real part left (the residual transfer conductance) is reported. Lossless, the total
shunt that does it is ``Ca1 Ca2 / Cs - Ca1 - Ca2`` (``tee_shunt_for``).

**The end target** (spec section 8). A tapped end is ``ya`` (C1) from the end tank to the tap,
and ``yb`` (C2 and its trimmer) plus the port ``1/R`` from the tap to ground. The power the
port takes, per unit tank voltage squared, is ``G_port = |ya / (ya + yb + 1/R)|^2 / R``: the
port-delivered loading. The knob sets it to the calculated design's loading ``1/R_p`` at the
tank frequency. It is not the end's total conductance ``Re(ya (yb + 1/R) / (ya + yb + 1/R))``,
which also counts the power the end's own parts dissipate: with part losses a total-conductance
target leaves the external Q high with no residual. The dissipated part is reported separately.
Lossless the two agree, and the shunt that sets them is ``sqrt(a^2 / (G R) - h^2) - a`` with
``h = 1/(omega R)`` (``end_shunt_for``).

**Solve.** Lossless, the closed form gives the setting. With losses the trimmer's impedance is
still linear in ``1/(omega C)``, so ``value = target`` is a real quadratic in it, solved exactly
(``_crossings``): the crossing nearest the lossless setting is taken, and with none the knob is
at the stop whose value is nearer its target.

**Reached.** A knob setting counts as reached when ``|value - target| / target`` is within
``REACHED_RELATIVE``, or the difference is within the target's own absolute allowance (in its
own unit, siemens for both). Otherwise the knob is at the stop nearer its target and the case
is flagged.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass

from .build_types import TrimmerSetting
from .circuit_model import CircuitElement, NamedCircuit
from .tank_susceptance import TWO_PI, element_admittance
from .tank_trimmers import capacitive_branch_top, trimmer_admittance, trimmer_range_f
from .trimmer_data import TrimmerPart

# Where the alignment of adjustable parts is explained (spec section 17); every surface and the
# build's limitation point to it.
ALIGNMENT_GUIDE = "the alignment guide in docs/tips-and-best-practices.md"

# A knob setting counts as reached within this normalized residual (spec sections 6 and 8).
REACHED_RELATIVE = 1e-9
# Each target's own absolute allowance, for a target so small that its relative one is below
# rounding: a transfer susceptance and a port-delivered conductance, both in siemens.
TRANSFER_SUSCEPTANCE_ALLOWANCE_S = 1e-18
PORT_CONDUCTANCE_ALLOWANCE_S = 1e-18

ROLE_TANK = "tank"
ROLE_COUPLING = "coupling"
ROLE_END = "end"

_BISECTION_STEPS = 200


def bisect_increasing(
    function: Callable[[float], float], target: float, low: float, high: float
) -> float:
    """The point in ``[low, high]`` where the increasing ``function`` reaches ``target``."""
    for _ in range(_BISECTION_STEPS):
        middle = (low + high) / 2.0
        if middle in (low, high):
            break
        if function(middle) < target:
            low = middle
        else:
            high = middle
    return (low + high) / 2.0


def knob_for(
    target_f: float,
    inductance_h: float,
    omega: float,
    q: float | None,
    reference_hz: float,
    low: float,
    top: float,
) -> float:
    """The knob setting on the rising part ``[low, top]`` that gives ``target_f`` effective.

    Lossless, the inverse is exact, ``C = Ceff / (1 + omega^2 Ls Ceff)``, which is always
    below the series resonance; with Q, the rising part ends at the loss peak, where the
    susceptance is finite, and the setting is found by bisection.
    """
    if q is None:
        return target_f / (1.0 + omega * omega * inductance_h * target_f)

    def susceptance(setting: float) -> float:
        return trimmer_admittance(setting, inductance_h, omega, q, reference_hz).imag

    return bisect_increasing(susceptance, target_f * omega, low, top)


def knob_range(
    trimmer: TrimmerPart,
    inductance_h: float,
    frequency_hz: float,
    q: float | None,
    reference_hz: float,
) -> tuple[tuple[float, float], tuple[float, float] | None]:
    """The knob settings at the ends of the range relied on, and that range (``None``: the
    trimmer has no rising part left under ``q``, so the knob stays at its minimum)."""
    omega = TWO_PI * frequency_hz
    relied = trimmer_range_f(trimmer, inductance_h, frequency_hz, q, reference_hz)
    low = trimmer.cmin_max_f
    if relied is None:
        return (low, low), None
    top = min(trimmer.cmax_min_f, capacitive_branch_top(inductance_h, omega, q, reference_hz))
    knob = tuple(
        knob_for(value, inductance_h, omega, q, reference_hz, low, top) for value in relied
    )
    return (knob[0], knob[1]), relied


# --- Targets ---------------------------------------------------------------------------


def tee_transfer_admittance(arm_1: complex, arm_2: complex, shunt: complex) -> complex:
    """``y1 y2 / (y1 + y2 + yb)``: a T's transfer admittance between its two tanks (``-Y12``)."""
    return arm_1 * arm_2 / (arm_1 + arm_2 + shunt)


def tee_shunt_for(arm_1_f: float, arm_2_f: float, target_f: float) -> float:
    """The total shunt (farads) that makes ideal arms couple by ``target_f``: the knob's goal."""
    return arm_1_f * arm_2_f / target_f - arm_1_f - arm_2_f


def aligned_tee_loading(arm_near_f: float, arm_far_f: float, target_f: float) -> float:
    """What an aligned ideal T adds to the tank beside ``arm_near_f`` (farads).

    Its diagonal term ``Ca1 (Ca2 + Cb) / S`` with ``S = Ca1 Ca2 / Cs`` once the knob has set the
    coupling: ``Ca1 - Ca1 Cs / Ca2``. It rises with both arms, so the arms' low ends bound it
    from below and their high ends from above.
    """
    return arm_near_f - arm_near_f * target_f / arm_far_f


def port_delivered_conductance(series: complex, shunt: complex, port_ohm: float) -> float:
    """``|ya / (ya + yb + 1/R)|^2 / R``: the loading a tapped end's port takes from its tank."""
    port = 1.0 / port_ohm
    return abs(series / (series + shunt + port)) ** 2 * port


def end_admittance(series: complex, shunt: complex, port_ohm: float) -> complex:
    """A tapped end's whole admittance at its tank: its parts and the port."""
    tap = shunt + 1.0 / port_ohm
    return series * tap / (series + tap)


def tapped_conductance(series_f: float, shunt_f: float, omega: float, port_ohm: float) -> float:
    """A lossless tapped end's conductance (siemens): the calculated design's loading."""
    h = 1.0 / (omega * port_ohm)
    total = series_f + shunt_f
    return series_f * series_f / (port_ohm * (h * h + total * total))


def end_shunt_for(series_f: float, target_s: float, omega: float, port_ohm: float) -> float | None:
    """The shunt (farads) that gives lossless ``series_f`` the port loading ``target_s``.

    ``None`` when no positive shunt gives it (the series part alone already loads the tank by
    less). The shunt rises with the series part.
    """
    h = 1.0 / (omega * port_ohm)
    squared = series_f * series_f / (target_s * port_ohm) - h * h
    if squared <= 0.0:
        return None
    shunt = math.sqrt(squared) - series_f
    return shunt if shunt > 0.0 else None


def aligned_end_loading(series_f: float, target_s: float, omega: float, port_ohm: float) -> float:
    """What an aligned lossless tapped end adds to its tank (farads, ``Im Y / omega``).

    With the port loading at its target ``G`` and ``S`` the total that gives it,
    ``Im Y / omega = a - G R S``; it rises with ``a``.
    """
    shunt = end_shunt_for(series_f, target_s, omega, port_ohm)
    if shunt is None:
        raise ValueError("No positive shunt gives this end its loading")
    return series_f - target_s * port_ohm * (series_f + shunt)


# --- Knob solves -------------------------------------------------------------------------


@dataclass(frozen=True)
class KnobPlan:
    """What setting one coupling or end trimmer needs in a build.

    ``role`` is ``coupling`` (the trimmer in a capacitor T's shunt; ``name`` the coupler, such
    as ``CK1``) or ``end`` (the trimmer in a tapped end's shunt; ``CIN`` or ``COUT``).
    ``series`` names the elements between the tanks or between the tank and the tap (a T's two
    arms; a tapped end's part to the tank), ``shunt`` the fixed elements at the junction or tap
    (the fixed part and any stray). ``target`` is in siemens: ``omega Cs`` for a coupler, the
    port-delivered loading for an end, at ``frequency_hz``. ``port_ohm`` is the end's port
    resistance in the build. ``knob_f`` and ``range_f`` are as ``knob_range`` gives them.
    """

    role: str
    name: str
    trimmer_element: str
    series: tuple[str, ...]
    shunt: tuple[str, ...]
    series_inductance_h: float
    knob_f: tuple[float, float]
    range_f: tuple[float, float] | None
    frequency_hz: float
    target: float
    q: float | None
    reference_hz: float
    port_ohm: float | None = None

    @property
    def allowance(self) -> float:
        """The target's own absolute allowance (siemens)."""
        return (
            TRANSFER_SUSCEPTANCE_ALLOWANCE_S
            if self.role == ROLE_COUPLING
            else PORT_CONDUCTANCE_ALLOWANCE_S
        )


def reached(value: float, target: float, allowance: float) -> bool:
    """Whether a knob's ``value`` counts as its ``target``: within ``REACHED_RELATIVE``
    relative, or within the target's own absolute ``allowance``."""
    difference = abs(value - target)
    return difference <= REACHED_RELATIVE * abs(target) or difference <= allowance


def _capacitance(element: CircuitElement, omega: float) -> float:
    """An element's capacitance equivalent at ``omega`` (its susceptance over ``omega``)."""
    return element_admittance(element, omega).imag / omega


class _Network:
    """The trimmer's network in one circuit: its fixed parts' admittances at the frequency."""

    def __init__(self, circuit: NamedCircuit, plan: KnobPlan) -> None:
        by_name: Mapping[str, CircuitElement] = {item.name: item for item in circuit.elements}
        self.plan = plan
        self.omega = TWO_PI * plan.frequency_hz
        self.series = [by_name[name] for name in plan.series]
        self.shunt = [by_name[name] for name in plan.shunt]
        self.series_y = [element_admittance(item, self.omega) for item in self.series]
        self.shunt_y = sum((element_admittance(item, self.omega) for item in self.shunt), 0j)
        self.lossless = plan.q is None and all(
            not item.series_resistance_ohm for item in (*self.series, *self.shunt)
        )
        # A coupler has no port; an end's is its port resistance in the build.
        self.port_ohm = math.inf if plan.port_ohm is None else plan.port_ohm

    def trimmer(self, setting: float) -> complex:
        plan = self.plan
        return trimmer_admittance(
            setting, plan.series_inductance_h, self.omega, plan.q, plan.reference_hz
        )

    def value(self, setting: float) -> float:
        """What the knob sets, in siemens, with the trimmer at ``setting``."""
        shunt = self.shunt_y + self.trimmer(setting)
        if self.plan.role == ROLE_COUPLING:
            return tee_transfer_admittance(self.series_y[0], self.series_y[1], shunt).imag
        return port_delivered_conductance(self.series_y[0], shunt, self.port_ohm)

    def leftover(self, setting: float) -> float:
        """The coupling's residual transfer conductance, or the end's dissipated conductance."""
        shunt = self.shunt_y + self.trimmer(setting)
        if self.plan.role == ROLE_COUPLING:
            return tee_transfer_admittance(self.series_y[0], self.series_y[1], shunt).real
        port = self.port_ohm
        total = end_admittance(self.series_y[0], shunt, port).real
        return total - port_delivered_conductance(self.series_y[0], shunt, port)

    def required_f(self) -> float:
        """The trimmer's capacitance equivalent the lossless closed form asks for."""
        omega = self.omega
        fixed = sum(_capacitance(item, omega) for item in self.shunt)
        series = [_capacitance(item, omega) for item in self.series]
        if self.plan.role == ROLE_COUPLING:
            total = tee_shunt_for(series[0], series[1], self.plan.target / omega)
        else:
            shunt = end_shunt_for(series[0], self.plan.target, omega, self.port_ohm)
            # No positive shunt reaches the target: the knob is asked for nothing at all.
            total = 0.0 if shunt is None else shunt
        return total - fixed


def closed_form_setting(network: _Network) -> float:
    """The knob setting the lossless closed form gives, clamped to the knob's range."""
    plan = network.plan
    low, top = plan.knob_f
    required = network.required_f()
    if required <= 0.0:
        return low
    setting = knob_for(
        required, plan.series_inductance_h, network.omega, None, plan.reference_hz, low, top
    )
    return min(max(setting, low), top)


def _crossings(network: _Network) -> list[float]:
    """Every knob setting in the knob's range where the value is exactly the target.

    The trimmer's impedance is linear in ``u = 1/(omega C)``: ``z = p u + q`` with
    ``p = alpha - j`` (``alpha`` its loss ratio, ``_loss_ratio``: Q sets its series resistance
    ``alpha u``) and ``q = j omega Ls``. So a T's transfer admittance
    ``y1 y2 z / (Y z + 1)`` (``Y`` the arms and the fixed shunt) is a Mobius function of ``u``,
    and an end's port loading ``g |ya|^2 |z|^2 / |E z + 1|^2`` (``E = ya + g + fixed shunt``) a
    ratio of real quadratics. Either way ``value = target`` is a real quadratic in ``u``, solved
    in closed form; no crossing can fall between samples, however lossy the parts.
    """
    plan = network.plan
    omega = network.omega
    alpha = 0.0 if plan.q is None else omega / (TWO_PI * plan.reference_hz * plan.q)
    p = complex(alpha, -1.0)
    q = 1j * omega * plan.series_inductance_h
    target = plan.target
    if plan.role == ROLE_COUPLING:
        y1, y2 = network.series_y
        rest = y1 + y2 + network.shunt_y
        a, b = y1 * y2 * p, y1 * y2 * q
        c, d = rest * p, rest * q + 1.0
        # Im((a u + b) conj(c u + d)) = target |c u + d|^2.
        quadratic = (
            (a * c.conjugate()).imag - target * abs(c) ** 2,
            (a * d.conjugate() + b * c.conjugate()).imag - 2.0 * target * (c * d.conjugate()).real,
            (b * d.conjugate()).imag - target * abs(d) ** 2,
        )
    else:
        port = 1.0 / network.port_ohm
        scale = port * abs(network.series_y[0]) ** 2
        e = network.series_y[0] + port + network.shunt_y
        m, n = e * p, e * q + 1.0
        # scale |p u + q|^2 = target |m u + n|^2.
        quadratic = (
            scale * abs(p) ** 2 - target * abs(m) ** 2,
            2.0 * scale * (p * q.conjugate()).real - 2.0 * target * (m * n.conjugate()).real,
            scale * abs(q) ** 2 - target * abs(n) ** 2,
        )
    roots = _real_roots(*quadratic)
    low, top = plan.knob_f
    settings = []
    for u in roots:
        if u <= 0.0:
            continue
        setting = 1.0 / (omega * u)
        if low * (1.0 - 1e-12) <= setting <= top * (1.0 + 1e-12):
            settings.append(min(max(setting, low), top))
    return settings


def _real_roots(a: float, b: float, c: float) -> list[float]:
    """The real roots of ``a x^2 + b x + c`` (the numerically stable form)."""
    if a == 0.0:
        return [] if b == 0.0 else [-c / b]
    discriminant = b * b - 4.0 * a * c
    if discriminant < 0.0:
        return []
    root = math.sqrt(discriminant)
    half = -0.5 * (b + math.copysign(root, b))
    roots = [half / a]
    if half != 0.0:
        roots.append(c / half)
    return roots


def numeric_setting(network: _Network) -> float:
    """The knob setting with every loss and inductance: the exact crossing of the target in the
    knob's range (``_crossings``) nearest the lossless closed form's setting; with none, the
    stop whose value is nearer the target (the knob cannot reach it)."""
    low, top = network.plan.knob_f
    crossings = _crossings(network)
    if crossings:
        start = closed_form_setting(network)
        return min(crossings, key=lambda setting: abs(setting - start))
    target = network.plan.target
    return low if abs(network.value(low) - target) <= abs(network.value(top) - target) else top


def solve_knob(circuit: NamedCircuit, plan: KnobPlan) -> TrimmerSetting:
    """Set one coupling or end knob in ``circuit``: closed form, then numerically.

    The knob depends only on its own network (its arms or its end parts, the fixed parts at the
    junction or tap, the trimmer and, for an end, the port), so each is solved alone.
    """
    network = _Network(circuit, plan)
    if plan.range_f is None:
        setting = plan.knob_f[0]
    elif network.lossless:
        setting = closed_form_setting(network)
    else:
        setting = numeric_setting(network)
    value = network.value(setting)
    residual = abs(value - plan.target) / abs(plan.target)
    return TrimmerSetting(
        tank=plan.name,
        required_f=network.required_f(),
        setting_f=setting,
        effective_f=network.trimmer(setting).imag / network.omega,
        in_range=plan.range_f is not None and reached(value, plan.target, plan.allowance),
        role=plan.role,
        residual=residual,
        target_s=plan.target,
        achieved_s=value,
        leftover_conductance_s=network.leftover(setting),
    )
