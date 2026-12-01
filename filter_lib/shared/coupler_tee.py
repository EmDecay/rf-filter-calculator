"""Capacitor-T couplers: an inter-resonator coupler realized as two arms and a shunt.

A Top-C coupler ``CK<i>`` between tanks i and i+1 can be built as a T: arm ``CK<i>A`` from
tank i to a junction, arm ``CK<i>B`` from the junction to tank i+1, and shunt ``CK<i>G`` from
the junction to ground, with an assumed junction stray ``CSTRAY_CK<i>G`` beside the shunt.
With ``S = Ca₁ + Ca₂ + Cb`` (the stray is part of ``Cb``) its Π equivalent is a coupler
``Cy = Ca₁·Ca₂/S`` and a shunt ``Ca₁·Cb/S`` (``Ca₂·Cb/S``) at each tank. It is exact for ideal
parts, so the calculated design does not change; only the chosen parts carry an error. ``Cy``
rises with each arm (sensitivity ``1 − Ca/S``) and falls with the shunt (``−Cb/S``). Arms of
1 pF or more and a shunt of a few tens of pF give a coupler far below 1 pF, with no sub-pF
part.

**Candidates** (plan decisions PD2 and PD22). Arms are equal catalogued single parts of the
selected series (a value the sourced table lists, at its phase 2 tolerance) with ``Ca ≥ 1 pF``,
``Ca > 2·Cs`` and ``Ca ≤ max(10 pF, 4·Cs, 4·R)``, where ``R`` is the larger room of the two
tanks beside the coupler: a T loads a tank by at least half its arm, so a larger arm can never
fit either tank. The shunt is any catalogued single part from 1 pF to 10 nF. **Score:** the largest relative distance of ``Cy`` from the target over every corner
of both arms (independent tolerances), the shunt and the stray range ``[0, entered stray]``,
in exact arithmetic. ``Cy`` is monotone in each, so the corners that bound it are known.
**Loading:** a T loads each tank beside it with its whole diagonal term ``Ca₁(Ca₂ + Cb)/S``
(the other tank shorted), bounded over the same 16 corners with each part's Q.

Candidates are not cut by error alone. Beside an end tank, whose fit depends on this coupler
alone, a candidate that cannot fit it is dropped first (unless none can). No candidate is
dropped for being dominated: one T beating another in error and tank loading can still lose to
it on the objective's later keys (the total shunt, then the values; spec section 9), and a drop
that is sound for the whole objective almost never applies, because a T's loading rises with
each of its parts. If more than ``MAX_TEE_CANDIDATES`` remain, the lowest-loading candidate,
the lowest-error one and an even spread between them along the trade-off of loading against
error are kept (``spread``), and the list records the cut: the chain search is exact over the
kept candidates, not over every T.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from .cancellation import CancellationCheck, raise_if_cancelled
from .capacitor_choice import eligible_parts_pf, tolerance_fraction
from .eseries import MatchPolicy

# The most T candidates one coupler keeps for the chain search (plan decision PD2).
MAX_TEE_CANDIDATES = 48
# Arms run up to the largest of this, four times the target and four times the larger room of
# the tanks beside the coupler (PD2, PD22).
ARM_CEILING_PF = Fraction(10)
ARM_CEILING_FACTOR = 4
# Every part of a T is a catalogued single part of at least 1 pF; the shunt at most 10 nF.
SMALLEST_TEE_PART_PF = Fraction(1)
LARGEST_SHUNT_PF = Fraction(10_000)
# The coupler error limit X_CK (spec section 13): the worst case of a coupler, relative.
COUPLER_ERROR_LIMIT = Fraction(1, 10)

# ``--coupler-parts``: a T below ``AUTO_TEE_BELOW_F`` (``auto``), always the direct part,
# always a T, or always an adjustable T (its shunt a fixed part plus a trimmer, or the trimmer
# alone, that alignment sets; ``adjustable_parts``).
COUPLER_AUTO = "auto"
COUPLER_DIRECT = "direct"
COUPLER_TEE = "tee"
COUPLER_ADJUSTABLE_TEE = "adjustable-tee"
COUPLER_PARTS_CHOICES = (COUPLER_AUTO, COUPLER_DIRECT, COUPLER_TEE, COUPLER_ADJUSTABLE_TEE)
DEFAULT_COUPLER_PARTS = COUPLER_AUTO
AUTO_TEE_BELOW_F = 1e-12
COUPLER_PARTS_MESSAGE = "Coupler parts must be auto, direct, tee, or adjustable-tee"
COUPLER_PARTS_FLAG = "--coupler-parts"

_PF_PER_F = Fraction(10) ** 12


def require_coupler_parts(value: object) -> str:
    """Return ``value`` when it is a ``--coupler-parts`` choice, else raise ``ValueError``."""
    if not isinstance(value, str) or value not in COUPLER_PARTS_CHOICES:
        raise ValueError(COUPLER_PARTS_MESSAGE)
    return value


def asks_for_tee(mode: str, target_f: float) -> bool:
    """Whether ``mode`` asks for a T for a coupler of ``target_f``: ``tee`` and
    ``adjustable-tee`` always, ``auto`` below 1 pF, ``direct`` never."""
    return mode in (COUPLER_TEE, COUPLER_ADJUSTABLE_TEE) or (
        mode == COUPLER_AUTO and target_f < AUTO_TEE_BELOW_F
    )


TWO_PI = 6.283185307179586


def _farads(value_pf: Fraction) -> float:
    return float(value_pf / _PF_PER_F)


def pi_equivalent(arm_1: float, arm_2: float, shunt: float) -> tuple[float, float, float]:
    """The Π equivalent of a capacitor T: ``(coupler, shunt at tank 1, shunt at tank 2)``."""
    total = arm_1 + arm_2 + shunt
    return arm_1 * arm_2 / total, arm_1 * shunt / total, arm_2 * shunt / total


def tee_parts_text(arm_f: float, shunt_f: float) -> str:
    """``capacitor T, 10.00 pF arms, 180.00 pF to ground``: a T's parts as every output names
    them."""
    from .formatting import format_capacitance

    return f"capacitor T, {format_capacitance(arm_f)} arms, {format_capacitance(shunt_f)} to ground"


def adjustable_tee_parts_text(arm_f: float, fixed_f: tuple[float, ...]) -> str:
    """``adjustable capacitor T, 2.20 pF arms, 2.00 pF + trimmer to ground``: an adjustable T's
    parts (the trimmer alone when it has no fixed part)."""
    from .formatting import format_capacitance

    shunt = f"{format_capacitance(fixed_f[0])} + trimmer" if fixed_f else "trimmer alone"
    return f"adjustable capacitor T, {format_capacitance(arm_f)} arms, {shunt} to ground"


def adjustable_end_parts_text(series_f: float, fixed_f: tuple[float, ...]) -> str:
    """``adjustable tapped, 2.20 pF to the tank, 1.80 pF + trimmer to ground``."""
    from .formatting import format_capacitance

    shunt = f"{format_capacitance(fixed_f[0])} + trimmer" if fixed_f else "trimmer alone"
    return f"adjustable tapped, {format_capacitance(series_f)} to the tank, {shunt} to ground"


def tee_coupling_f(arm_f: float, shunt_f: float, stray_f: float = 0.0) -> float:
    """``Cy`` of equal arms ``arm_f`` with ``shunt_f`` and a junction stray, at nominal."""
    return arm_f * arm_f / (2.0 * arm_f + shunt_f + stray_f)


@dataclass(frozen=True)
class TeeCandidate:
    """One T: equal arms and a shunt, each a catalogued part at its own tolerance.

    ``error`` is the exact worst-case relative error of the coupler; ``loading_f`` the
    capacitance-equivalent range (farads) its diagonal term adds to each tank beside it at the
    tank frequency. Values in pF are exact (the part values as written).
    """

    arm_pf: Fraction
    arm_tolerance_pf: Fraction
    shunt_pf: Fraction
    shunt_tolerance_pf: Fraction
    error: Fraction
    loading_f: tuple[float, float]

    @property
    def arm_f(self) -> float:
        return _farads(self.arm_pf)

    @property
    def shunt_f(self) -> float:
        return _farads(self.shunt_pf)

    @property
    def arm_tolerance_f(self) -> float:
        return _farads(self.arm_tolerance_pf)

    @property
    def shunt_tolerance_f(self) -> float:
        return _farads(self.shunt_tolerance_pf)

    @property
    def arm_tolerance_fraction(self) -> float:
        return tolerance_fraction(self.arm_tolerance_pf, self.arm_pf)

    @property
    def shunt_tolerance_fraction(self) -> float:
        return tolerance_fraction(self.shunt_tolerance_pf, self.shunt_pf)

    @property
    def worst_case_pct(self) -> float:
        return float(self.error * 100)

    @property
    def normalized_error(self) -> Fraction:
        """The worst case over the coupler limit X_CK (1 is at the limit)."""
        return self.error / COUPLER_ERROR_LIMIT

    def coupling_f(self, stray_f: float = 0.0) -> float:
        """``Cy`` at nominal, with a junction stray of ``stray_f``."""
        return tee_coupling_f(self.arm_f, self.shunt_f, stray_f)


@dataclass(frozen=True)
class TeeCandidates:
    """The T candidates kept for one coupler, ascending by loading.

    ``considered`` counts every T inside the bounds, ``eligible`` those left after the
    end-tank filter; ``cut`` says the even-spread cut to ``MAX_TEE_CANDIDATES`` removed some.
    """

    candidates: tuple[TeeCandidate, ...]
    considered: int
    eligible: int

    @property
    def cut(self) -> bool:
        return self.eligible > len(self.candidates)


def tee_error(
    target_pf: Fraction,
    arm: tuple[Fraction, Fraction],
    shunt: tuple[Fraction, Fraction],
    stray_pf: Fraction,
) -> Fraction:
    """The worst-case relative error of a T, exactly (``arm`` and ``shunt`` are value, ±).

    ``Cy`` rises with each arm and falls with the shunt and the stray, so its largest value
    is at both arms high, the shunt low and no stray, its smallest at the opposite corner.
    The distances are compared over one common denominator, in integers.
    """
    arm_value, arm_tolerance = arm
    shunt_value, shunt_tolerance = shunt
    scale = (
        arm_value.denominator
        * arm_tolerance.denominator
        * shunt_value.denominator
        * shunt_tolerance.denominator
        * stray_pf.denominator
    )
    high_arm = (arm_value + arm_tolerance) * scale
    low_arm = (arm_value - arm_tolerance) * scale
    high_arm_n, low_arm_n = high_arm.numerator, low_arm.numerator
    shunt_low = ((shunt_value - shunt_tolerance) * scale).numerator
    shunt_high = ((shunt_value + shunt_tolerance + stray_pf) * scale).numerator
    # Cy = arm²/(2·arm + shunt) in units of 1/scale; the target as tn/td.
    tn, td = target_pf.numerator * scale, target_pf.denominator
    worst = Fraction(0)
    for arm_n, shunt_n in ((high_arm_n, shunt_low), (low_arm_n, shunt_high)):
        denominator = 2 * arm_n + shunt_n
        distance = Fraction(abs(arm_n * arm_n * td - tn * denominator), tn * denominator)
        worst = max(worst, distance)
    return worst


def _admittance(value_f: float, omega: float, q: float | None, reference_hz: float) -> complex:
    """A capacitor with its Q as a series resistance set at ``reference_hz``."""
    if q is None:
        return 1j * omega * value_f
    resistance = 1.0 / (TWO_PI * reference_hz * value_f * q)
    return 1.0 / complex(resistance, -1.0 / (omega * value_f))


def tee_loading(
    arm: tuple[float, float],
    shunt: tuple[float, float],
    stray_f: float,
    omega: float,
    q: float | None,
    reference_hz: float,
) -> tuple[float, float]:
    """The capacitance-equivalent range of a T's diagonal term at one tank (farads).

    The other tank is shorted, as tank sizing defines a node's admittance. ``arm`` and
    ``shunt`` are each part's (low, high) ends in farads (the exact ends, so a tolerance just
    below 100 % never rounds a part to zero); the range is taken over the 16 corners of both
    arms, the shunt and the stray (``0`` to ``stray_f``). Lossless, the term rises with every
    part, so the all-low and all-high corners bound it.
    """
    if q is None:

        def term(a1: float, a2: float, b: float) -> float:
            return a1 * (a2 + b) / (a1 + a2 + b)

        return (term(arm[0], arm[0], shunt[0]), term(arm[1], arm[1], shunt[1] + stray_f))
    values = []
    for a1, a2, b, s in product(arm, arm, shunt, (0.0, stray_f)):
        near = _admittance(a1, omega, q, reference_hz)
        far = _admittance(a2, omega, q, reference_hz) + _admittance(b, omega, q, reference_hz)
        far += 1j * omega * s
        values.append((1.0 / (1.0 / near + 1.0 / far)).imag / omega)
    return min(values), max(values)


def catalogued_single_parts(policy: MatchPolicy, eseries: str) -> list[tuple[Fraction, Fraction]]:
    """``(value, ±)`` in pF of every catalogued single part from 1 pF to 10 nF."""
    return [
        (value, tolerance)
        for value, tolerance in eligible_parts_pf(policy, eseries)
        if SMALLEST_TEE_PART_PF <= value <= LARGEST_SHUNT_PF
    ]


def _loading_key(candidate: TeeCandidate) -> tuple:
    low, high = candidate.loading_f
    return (high, low, candidate.error, candidate.shunt_pf, candidate.arm_pf)


def spread(kept: list, limit: int, loading_key: Callable = _loading_key) -> list:
    """At most ``limit`` candidates: the trade-off between loading and error, evenly.

    Each candidate has an ``error``; ``loading_key`` orders them by loading (its upper end
    first) and breaks ties (a capacitor T's by default; a tapped pair passes its own).

    In order of loading (its upper end first), the *staircase* is each candidate with a
    smaller error than every lower-loading one: it runs from the lowest-loading candidate to
    the lowest-error one. When it is longer than ``limit``, its two ends and an even spread
    between them are kept; otherwise all of it, and the free places go to the other
    candidates by error.
    """
    by_loading = sorted(kept, key=loading_key)
    if len(by_loading) <= limit:
        return by_loading
    staircase = []
    for candidate in by_loading:
        if not staircase or candidate.error < staircase[-1].error:
            staircase.append(candidate)
    if len(staircase) > limit:
        last = len(staircase) - 1
        chosen = sorted({round(Fraction(last * k, limit - 1)) for k in range(limit)})
        return [staircase[index] for index in chosen]
    on_staircase = set(map(id, staircase))
    others = sorted(
        (candidate for candidate in by_loading if id(candidate) not in on_staircase),
        key=lambda candidate: (candidate.error, loading_key(candidate)),
    )
    return sorted(staircase + others[: limit - len(staircase)], key=loading_key)


def tee_options(
    target_f: float,
    policy: MatchPolicy,
    eseries: str,
    omega: float,
    q: float | None,
    reference_hz: float,
    should_cancel: CancellationCheck | None = None,
    *,
    room_f: float = 0.0,
) -> list[TeeCandidate]:
    """Every T within the bounds for a coupler of ``target_f``, before any is dropped.

    ``omega``, ``q`` and ``reference_hz`` give each candidate's tank loading at the tank
    frequency with the design's capacitor Q; ``room_f`` is the larger room of the two tanks
    beside it (farads). ``should_cancel`` is polled once per candidate.
    """
    target = Fraction(target_f) * _PF_PER_F
    stray = Fraction(repr(policy.stray_capacitance_f)) * _PF_PER_F
    stray_f = policy.stray_capacitance_f
    parts = catalogued_single_parts(policy, eseries)
    room = Fraction(room_f) * _PF_PER_F if room_f > 0 else Fraction(0)
    ceiling = max(ARM_CEILING_PF, ARM_CEILING_FACTOR * target, ARM_CEILING_FACTOR * room)
    arms = [(v, t) for v, t in parts if v > 2 * target and v <= ceiling]
    candidates = []
    ends = {part: (_farads(part[0] - part[1]), _farads(part[0] + part[1])) for part in parts}
    for arm in arms:
        for shunt in parts:
            raise_if_cancelled(should_cancel)
            candidates.append(
                TeeCandidate(
                    arm_pf=arm[0],
                    arm_tolerance_pf=arm[1],
                    shunt_pf=shunt[0],
                    shunt_tolerance_pf=shunt[1],
                    error=tee_error(target, arm, shunt, stray),
                    loading_f=tee_loading(ends[arm], ends[shunt], stray_f, omega, q, reference_hz),
                )
            )
    return candidates


def tee_possible(target_f: float, policy: MatchPolicy, eseries: str) -> bool:
    """Whether any catalogued arm (1 pF to 10 nF) is more than twice ``target_f``, so a T
    can be made for it at all."""
    target = Fraction(target_f) * _PF_PER_F
    return any(value > 2 * target for value, _tolerance in catalogued_single_parts(policy, eseries))


def keep_candidates(
    candidates: list[TeeCandidate],
    should_cancel: CancellationCheck | None = None,
    *,
    fits_alone: Callable[[TeeCandidate], bool] | None = None,
    limit: int = MAX_TEE_CANDIDATES,
) -> TeeCandidates:
    """The candidates kept for the chain search from ``tee_options``' list.

    ``fits_alone`` says whether a candidate fits a tank beside it whose only variable coupler
    it is (an end tank): those that do not are dropped first, unless none does (the tank then
    fails whatever is chosen). Then, past ``limit``, the cut.
    """
    considered = len(candidates)
    if fits_alone is not None:
        fitting = []
        for candidate in candidates:
            raise_if_cancelled(should_cancel)
            if fits_alone(candidate):
                fitting.append(candidate)
        if fitting:
            candidates = fitting
    raise_if_cancelled(should_cancel)
    return TeeCandidates(tuple(spread(candidates, limit)), considered, len(candidates))


def tee_candidates(
    target_f: float,
    policy: MatchPolicy,
    eseries: str,
    omega: float,
    q: float | None,
    reference_hz: float,
    should_cancel: CancellationCheck | None = None,
    *,
    room_f: float = 0.0,
    fits_alone: Callable[[TeeCandidate], bool] | None = None,
    limit: int = MAX_TEE_CANDIDATES,
) -> TeeCandidates:
    """The T candidates kept for a coupler of ``target_f`` (``tee_options``, then
    ``keep_candidates``; see the module docstring)."""
    candidates = tee_options(
        target_f, policy, eseries, omega, q, reference_hz, should_cancel, room_f=room_f
    )
    return keep_candidates(candidates, should_cancel, fits_alone=fits_alone, limit=limit)
