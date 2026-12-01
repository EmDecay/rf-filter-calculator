"""Catalogued parts for the adjustable realizations: an adjustable capacitor T and an adjustable
tapped end (spec sections 6 and 8, ``--coupler-parts adjustable-tee`` and
``--end-coupling adjustable-tapped``).

**Adjustable T.** Equal catalogued arms (the T's arm bounds, ``coupler_tee``), and a shunt that
is a catalogued fixed part plus a trimmer, or the trimmer alone. The knob sets the coupling, so
the shunt it needs moves with the arms: with ideal arms ``Ca1``, ``Ca2`` the total shunt is
``Ca1 Ca2 / Cs - Ca1 - Ca2`` (``coupling_tuning.tee_shunt_for``), which rises with each arm. Over
every corner of the arms (each at either end of its tolerance) and of the junction stray (0 to
the entered stray), the fixed part and the trimmer together must reach from the low arms' shunt
less the stray to the high arms' shunt: the trimmer's guaranteed range at the tank frequency
(``tank_trimmers.trimmer_range_f``, with its series inductance as an upper bound, so every fit
is conditional) must hold what is left at each end of the fixed part's tolerance. Once aligned,
the T loads each tank beside it by ``Ca1 - Ca1 Cs / Ca2``, which depends on the arms alone: from
``Ca_low - Cs`` to ``Ca_high - Cs`` (``coupling_tuning.aligned_tee_loading``). Tank sizing uses
that correlated loading (spec section 6: the shunts after alignment, corner by corner).

**Adjustable tapped end.** A catalogued C1 (tap to tank) and a C2 (tap to ground) that is a
catalogued fixed part plus a trimmer, or the trimmer alone. The knob sets the port-delivered
loading to the calculated design's; lossless, the shunt it needs is ``sqrt(a^2/(G R) - h^2) - a``
(``coupling_tuning.end_shunt_for``), which rises with ``a``, so C1's two tolerance ends bound
it. Once aligned the end loads its tank by ``a - G R S``, rising with ``a``. C1 is any catalogued
single part from 1 pF to 10 nF whose aligned loading leaves the end tank room.

In both, the knob reaches its target at every corner, so the realization's error is zero; the
chain search (``coupler_chain``) then compares options by total shunt and values. One option is
kept per arm (per C1): its best split, ranked as a tank's. Past ``MAX_ADJUSTABLE_CANDIDATES`` an
even spread by loading is kept. Couplers and ends are lossless in sizing (the design's Q model
applies to the tanks and inductors only).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

from .cancellation import CancellationCheck, raise_if_cancelled
from .capacitor_choice import tolerance_fraction
from .coupler_tee import ARM_CEILING_FACTOR, ARM_CEILING_PF, catalogued_single_parts
from .coupling_tuning import (
    aligned_end_loading,
    aligned_tee_loading,
    end_shunt_for,
    tapped_conductance,
    tee_shunt_for,
)
from .eseries import MatchPolicy
from .tank_susceptance import TWO_PI
from .tank_trimmers import TankSplit, knob_splits

# The most adjustable options one coupler or end keeps for the chain search.
MAX_ADJUSTABLE_CANDIDATES = 48
_PF_PER_F = Fraction(10) ** 12


def _farads(value_pf: Fraction) -> float:
    return float(value_pf / _PF_PER_F)


@dataclass(frozen=True)
class AdjustableTee:
    """One adjustable T: equal arms and a shunt split (``split``: its fixed part, or none, and
    its trimmer). ``need_f`` is what the fixed part and the trimmer must reach together;
    ``loading_f`` what the aligned T adds to each tank beside it (farads); ``shunt_f`` the
    total shunt the knob sets at nominal arms; ``frequency_hz`` the tank frequency."""

    arm_pf: Fraction
    arm_tolerance_pf: Fraction
    split: TankSplit
    need_f: tuple[float, float]
    loading_f: tuple[float, float]
    shunt_f: float
    frequency_hz: float

    @property
    def arm_f(self) -> float:
        return _farads(self.arm_pf)

    @property
    def arm_tolerance_f(self) -> float:
        return _farads(self.arm_tolerance_pf)

    @property
    def arm_tolerance_fraction(self) -> float:
        return tolerance_fraction(self.arm_tolerance_pf, self.arm_pf)

    @property
    def fixed_shunt_f(self) -> float | None:
        """The fixed part beside the trimmer, or ``None`` for the trimmer alone."""
        return self.split.fixed_parts_f[0] if self.split.fixed_parts_f else None


@dataclass(frozen=True)
class AdjustableEnd:
    """One adjustable tapped end: C1 (``series``) and C2's split (its fixed part, or none, and
    its trimmer). ``need_f`` is what C2's fixed part and trimmer must reach together;
    ``loading_f`` what the aligned end adds to its tank; ``shunt_f`` C2's total at nominal C1;
    ``target_s`` the port-delivered loading the knob sets (siemens); ``frequency_hz`` the tank
    frequency."""

    series_pf: Fraction
    series_tolerance_pf: Fraction
    split: TankSplit
    need_f: tuple[float, float]
    loading_f: tuple[float, float]
    shunt_f: float
    target_s: float
    frequency_hz: float

    @property
    def series_f(self) -> float:
        return _farads(self.series_pf)

    @property
    def series_tolerance_f(self) -> float:
        return _farads(self.series_tolerance_pf)

    @property
    def series_tolerance_fraction(self) -> float:
        return tolerance_fraction(self.series_tolerance_pf, self.series_pf)

    @property
    def fixed_shunt_f(self) -> float | None:
        return self.split.fixed_parts_f[0] if self.split.fixed_parts_f else None


def spread_adjustable(options: list, limit: int = MAX_ADJUSTABLE_CANDIDATES) -> list:
    """At most ``limit`` options, ascending by loading: both ends and an even spread between."""
    ordered = sorted(options, key=lambda item: (item.loading_f[1], item.loading_f[0]))
    if len(ordered) <= limit:
        return ordered
    last = len(ordered) - 1
    chosen = sorted({round(Fraction(last * k, limit - 1)) for k in range(limit)})
    return [ordered[index] for index in chosen]


def adjustable_tee_options(
    target_f: float,
    policy: MatchPolicy,
    eseries: str,
    frequency_hz: float,
    should_cancel: CancellationCheck | None = None,
    *,
    room_f: float = 0.0,
    limit: int | None = MAX_ADJUSTABLE_CANDIDATES,
) -> list[AdjustableTee]:
    """The adjustable Ts for a coupler of ``target_f``, one per arm that has a fitting split.

    Past ``limit`` an even spread by loading is kept; ``None`` keeps every one (the chain search
    filters them by the end tanks first, then cuts them with ``spread_adjustable``).

    The arms follow the T's bounds (``coupler_tee.tee_options``: above twice the target, up to
    ``max(10 pF, 4 Cs, 4 R)`` with ``room_f`` the larger room beside the coupler), and the low
    end of an arm must stay above twice the target, so the shunt it needs is positive.
    """
    parts = catalogued_single_parts(policy, eseries)
    target = Fraction(target_f) * _PF_PER_F
    room = Fraction(room_f) * _PF_PER_F if room_f > 0 else Fraction(0)
    ceiling = max(ARM_CEILING_PF, ARM_CEILING_FACTOR * target, ARM_CEILING_FACTOR * room)
    stray = policy.stray_capacitance_f
    found: dict = {}
    options = []
    for value, tolerance in parts:
        raise_if_cancelled(should_cancel)
        if not (value - tolerance > 2 * target and value <= ceiling):
            continue
        low, high = _farads(value - tolerance), _farads(value + tolerance)
        need = (tee_shunt_for(low, low, target_f) - stray, tee_shunt_for(high, high, target_f))
        splits = knob_splits(need, frequency_hz, parts, policy, found, should_cancel)
        if not splits:
            continue
        options.append(
            AdjustableTee(
                arm_pf=value,
                arm_tolerance_pf=tolerance,
                split=splits[0],
                need_f=need,
                loading_f=(
                    aligned_tee_loading(low, low, target_f),
                    aligned_tee_loading(high, high, target_f),
                ),
                shunt_f=tee_shunt_for(_farads(value), _farads(value), target_f),
                frequency_hz=frequency_hz,
            )
        )
    if limit is None:
        return sorted(options, key=lambda item: (item.loading_f[1], item.loading_f[0]))
    return spread_adjustable(options, limit)


def adjustable_end_options(
    target_f: tuple[float, float],
    resistance: float,
    frequency_hz: float,
    policy: MatchPolicy,
    eseries: str,
    should_cancel: CancellationCheck | None = None,
    *,
    room_f: float = math.inf,
    limit: int | None = MAX_ADJUSTABLE_CANDIDATES,
) -> list[AdjustableEnd]:
    """The adjustable tapped ends for an end whose calculated parts are ``target_f``
    (``a``, ``b``), one per C1 that has a fitting split for C2 and leaves the tank room."""
    omega = TWO_PI * frequency_hz
    goal = tapped_conductance(target_f[0], target_f[1], omega, resistance)
    parts = catalogued_single_parts(policy, eseries)
    found: dict = {}
    options = []
    for value, tolerance in parts:
        raise_if_cancelled(should_cancel)
        low, high = _farads(value - tolerance), _farads(value + tolerance)
        shunt_low = end_shunt_for(low, goal, omega, resistance)
        shunt_high = end_shunt_for(high, goal, omega, resistance)
        if shunt_low is None or shunt_high is None:
            continue
        loading = (
            aligned_end_loading(low, goal, omega, resistance),
            aligned_end_loading(high, goal, omega, resistance),
        )
        if loading[1] >= room_f:
            continue
        need = (shunt_low, shunt_high)
        splits = knob_splits(need, frequency_hz, parts, policy, found, should_cancel)
        if not splits:
            continue
        nominal = end_shunt_for(_farads(value), goal, omega, resistance)
        options.append(
            AdjustableEnd(
                series_pf=value,
                series_tolerance_pf=tolerance,
                split=splits[0],
                need_f=need,
                loading_f=loading,
                shunt_f=nominal if nominal is not None else shunt_low,
                target_s=goal,
                frequency_hz=frequency_hz,
            )
        )
    if limit is None:
        return sorted(options, key=lambda item: (item.loading_f[1], item.loading_f[0]))
    return spread_adjustable(options, limit)
