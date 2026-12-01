"""Catalogued parts for a band-pass end: a tapped pair's candidates and every end's error.

**The end limit** (X_end, spec section 13, plan decision PD24): the worst-case relative error
of the external Q implied by the loading the port delivers to the end tank. With lossless
parts that loading is the end network's conductance ``G``, and ``Qe`` is proportional to
``1/G``, so the error of a part set is ``|G_target/G - 1|`` at its worst corner, with
``G_target`` the calculated design's. It is computed exactly over the parts' exact values:

- a series end ``C`` with the port ``R``: ``G ∝ C^2 / (1 + (omega R C)^2)``, rising with ``C``;
- a tapped end (``a`` tap to tank, ``b`` tap to ground, ``h = 1/(omega R)``):
  ``G ∝ a^2 / (h^2 + (a + b)^2)``, rising with ``a`` and falling with ``b``.

So the worst case of either is at two opposite corners.

**Tapped candidates** (spec section 7, physical selection). Each part is a catalogued single
part of the selected series from 1 pF to 10 nF (as a capacitor T's). Every pair is a candidate
unless the top of its loading reaches the end tank's room (its need would start at or below
zero, so no trimmer can fit it). Past ``MAX_TAPPED_CANDIDATES`` the same even-spread cut as the
T's keeps the trade-off of loading against error, from the lowest-loading pair to the
lowest-error one (``coupler_tee.spread``), and the list records the cut.

**Loading** of a tapped end (its diagonal term at the end tank, the other tanks shorted): the
range of ``Im Y / omega`` over both parts' tolerance boxes, with the design's capacitor Q. Its
extremes lie on the box's edges (no interior stationary point while ``b > 0``), and each edge
has at most one interior turning point (lossless, the edge of fixed ``a`` has its minimum at
``S = h``): the corners and, on an edge whose slope changes sign, that turning point, found by
bisection on the slope's sign.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from fractions import Fraction

from .cancellation import CancellationCheck, raise_if_cancelled
from .capacitor_choice import tolerance_fraction
from .coupler_tee import catalogued_single_parts, spread
from .tank_susceptance import TWO_PI

# The end limit X_end: the worst-case relative error of the external Q (spec section 13).
END_ERROR_LIMIT = Fraction(1, 5)
# The most tapped candidates one end keeps for the chain search (as the T's cut).
MAX_TAPPED_CANDIDATES = 48
_PF_PER_F = Fraction(10) ** 12


def _farads(value_pf: Fraction) -> float:
    return float(value_pf / _PF_PER_F)


def _exact_pf(value_f: float) -> Fraction:
    return Fraction(value_f) * _PF_PER_F


@dataclass(frozen=True)
class TappedCandidate:
    """One tapped pair: ``series`` (tap to tank) and ``shunt`` (tap to ground), each a
    catalogued part at its own tolerance; ``error`` its exact worst-case external-Q error and
    ``loading_f`` the capacitance-equivalent range it adds to the end tank (farads)."""

    series_pf: Fraction
    series_tolerance_pf: Fraction
    shunt_pf: Fraction
    shunt_tolerance_pf: Fraction
    error: Fraction
    loading_f: tuple[float, float]

    @property
    def series_f(self) -> float:
        return _farads(self.series_pf)

    @property
    def shunt_f(self) -> float:
        return _farads(self.shunt_pf)

    @property
    def series_tolerance_f(self) -> float:
        return _farads(self.series_tolerance_pf)

    @property
    def shunt_tolerance_f(self) -> float:
        return _farads(self.shunt_tolerance_pf)

    @property
    def series_tolerance_fraction(self) -> float:
        return tolerance_fraction(self.series_tolerance_pf, self.series_pf)

    @property
    def shunt_tolerance_fraction(self) -> float:
        return tolerance_fraction(self.shunt_tolerance_pf, self.shunt_pf)

    @property
    def normalized_error(self) -> Fraction:
        """The worst case over the end limit X_end (1 is at the limit)."""
        return self.error / END_ERROR_LIMIT

    @property
    def worst_case_pct(self) -> float:
        return float(self.error * 100)


@dataclass(frozen=True)
class TappedCandidates:
    """The pairs kept for one tapped end, ascending by loading; ``considered`` counts every
    pair generated, ``cut`` says the even-spread cut removed some. ``uncut`` holds every pair
    before the cut, for the search's second look when no kept pair fits the end tank."""

    candidates: tuple[TappedCandidate, ...]
    considered: int
    cut: bool = False
    uncut: tuple[TappedCandidate, ...] = ()

    def with_witnesses(self, witnesses: list[TappedCandidate]) -> TappedCandidates:
        """These pairs, with ``witnesses`` (pairs the cut dropped that fit the end tank) added,
        themselves cut to the limit the same way."""
        kept = list(self.candidates)
        extra = [pair for pair in spread(witnesses, MAX_TAPPED_CANDIDATES, _loading_key)]
        merged = sorted({id(pair): pair for pair in kept + extra}.values(), key=_loading_key)
        return replace(self, candidates=tuple(merged))

    def without_pairs(self) -> TappedCandidates:
        """No pair: none fits the end tank, so the end holds its calculated values."""
        return replace(self, candidates=(), cut=False)


def _tap_conductance(a: Fraction, b: Fraction, h: Fraction) -> Fraction:
    """A tapped end's conductance, up to the constant ``1/R``."""
    s = a + b
    return a * a / (h * h + s * s)


def _series_conductance(c: Fraction, k: Fraction) -> Fraction:
    """A series end's conductance, up to the constant ``R omega^2``; ``k = (omega R)^2``."""
    return c * c / (1 + k * c * c)


def _worst(target: Fraction, low: Fraction, high: Fraction) -> Fraction:
    """The larger relative external-Q error of the two extreme conductances."""
    return max(abs(target / low - 1), abs(target / high - 1))


def tapped_error(
    target: tuple[Fraction, Fraction],
    series: tuple[Fraction, Fraction],
    shunt: tuple[Fraction, Fraction],
    h: Fraction,
) -> Fraction:
    """The exact worst-case external-Q error of a tapped pair (each part: value, ±; pF).

    ``target`` is the calculated ``(a, b)``; ``h = 1/(omega R)`` in pF. The conductance rises
    with ``a`` and falls with ``b``, so the low corner is ``a`` low and ``b`` high.
    """
    goal = _tap_conductance(*target, h)
    low = _tap_conductance(series[0] - series[1], shunt[0] + shunt[1], h)
    high = _tap_conductance(series[0] + series[1], shunt[0] - shunt[1], h)
    return _worst(goal, low, high)


def series_end_error(
    target_pf: Fraction, low_pf: Fraction, high_pf: Fraction, k: Fraction
) -> Fraction:
    """The exact worst-case external-Q error of a series end whose parts sum from ``low_pf``
    to ``high_pf`` (a pair's stray included); ``k = (omega R)^2`` in 1/pF²."""
    goal = _series_conductance(target_pf, k)
    return _worst(goal, _series_conductance(low_pf, k), _series_conductance(high_pf, k))


def series_k(omega: float, resistance: float) -> Fraction:
    """``(omega R)^2`` in 1/pF², from the floats as they are."""
    return (Fraction(omega) * Fraction(resistance) / _PF_PER_F) ** 2


def tap_h(omega: float, resistance: float) -> Fraction:
    """``h = 1/(omega R)`` in pF, from the floats as they are."""
    return _PF_PER_F / (Fraction(omega) * Fraction(resistance))


def _admittance(value_f: float, omega: float, q: float | None, reference_hz: float) -> complex:
    if q is None:
        return 1j * omega * value_f
    resistance = 1.0 / (TWO_PI * reference_hz * value_f * q)
    return 1.0 / complex(resistance, -1.0 / (omega * value_f))


def _edge_values(function, low: float, high: float, slope) -> list[float]:
    """``function`` at both ends of ``[low, high]`` and at its turning point, if any.

    An edge of the box has at most one interior turning point, so ``slope`` (the derivative,
    or a function with its sign) changes sign between the ends exactly when there is one;
    bisection on the sign finds it.
    """
    values = [function(low), function(high)]
    if not high > low:
        return values
    first, last = slope(low) > 0, slope(high) > 0
    if first == last:
        return values
    left, right = low, high
    for _ in range(200):
        middle = (left + right) / 2.0
        if middle in (left, right):
            break
        if (slope(middle) > 0) == first:
            left = middle
        else:
            right = middle
    values.append(function((left + right) / 2.0))
    return values


def tapped_loading(
    series: tuple[float, float],
    shunt: tuple[float, float],
    resistance: float,
    omega: float,
    q: float | None,
    reference_hz: float,
) -> tuple[float, float]:
    """The capacitance-equivalent range a tapped end adds to its tank (farads).

    ``series`` and ``shunt`` are each part's (low, high) ends in farads (see the module
    docstring for where the extremes lie). Lossless, each edge's slope is exact; with the
    parts' Q it is a central difference at a step far below the edge.
    """
    port = 1.0 / resistance
    h = 1.0 / (omega * resistance)

    def term(a: float, b: float) -> float:
        near = _admittance(a, omega, q, reference_hz)
        tap = _admittance(b, omega, q, reference_hz) + port
        return (near * tap / (near + tap)).imag / omega

    def lossless_slopes(a: float, b: float) -> tuple[float, float]:
        # t = a - a^2 S / D with S = a + b and D = h^2 + S^2.
        s = a + b
        d = h * h + s * s
        by_b = -a * a * (h * h - s * s) / (d * d)
        by_a = 1.0 - (2.0 * a * s + a * a) / d + 2.0 * a * a * s * s / (d * d)
        return by_a, by_b

    def numeric(function, low: float, high: float):
        step = (high - low) * 1e-9

        def slope(x: float) -> float:
            return function(min(x + step, high)) - function(max(x - step, low))

        return slope

    values = []
    for a in series:
        along_b = (
            (lambda b, a=a: lossless_slopes(a, b)[1])
            if q is None
            else numeric(lambda b, a=a: term(a, b), *shunt)
        )
        values += _edge_values(lambda b, a=a: term(a, b), *shunt, along_b)
    for b in shunt:
        along_a = (
            (lambda a, b=b: lossless_slopes(a, b)[0])
            if q is None
            else numeric(lambda a, b=b: term(a, b), *series)
        )
        values += _edge_values(lambda a, b=b: term(a, b), *series, along_a)
    return min(values), max(values)


def _ends(value: Fraction, tolerance: Fraction) -> tuple[float, float]:
    return _farads(value - tolerance), _farads(value + tolerance)


def tapped_options(
    target_f: tuple[float, float],
    resistance: float,
    omega: float,
    q: float | None,
    reference_hz: float,
    policy,
    eseries: str,
    should_cancel: CancellationCheck | None = None,
    *,
    room_f: float = math.inf,
) -> list[TappedCandidate]:
    """Every tapped pair within the bounds for an end whose calculated parts are
    ``target_f`` (``a``, ``b``), before the cut (see the module docstring).

    ``room_f`` is the end tank's room (farads): a pair whose loading can reach it can never
    fit. ``should_cancel`` is polled once per pair.
    """
    parts = catalogued_single_parts(policy, eseries)
    h = tap_h(omega, resistance)
    target = (_exact_pf(target_f[0]), _exact_pf(target_f[1]))
    ends = {part: _ends(*part) for part in parts}
    candidates: list[TappedCandidate] = []
    for series in parts:
        for shunt in parts:
            raise_if_cancelled(should_cancel)
            loading = tapped_loading(ends[series], ends[shunt], resistance, omega, q, reference_hz)
            if loading[1] >= room_f:
                continue
            candidates.append(
                TappedCandidate(
                    series_pf=series[0],
                    series_tolerance_pf=series[1],
                    shunt_pf=shunt[0],
                    shunt_tolerance_pf=shunt[1],
                    error=tapped_error(target, series, shunt, h),
                    loading_f=loading,
                )
            )
    return candidates


def tapped_candidates(
    target_f: tuple[float, float],
    resistance: float,
    omega: float,
    q: float | None,
    reference_hz: float,
    policy,
    eseries: str,
    should_cancel: CancellationCheck | None = None,
    *,
    room_f: float = math.inf,
    limit: int = MAX_TAPPED_CANDIDATES,
) -> TappedCandidates:
    """The tapped pairs kept for the chain search (``tapped_options``, then the cut)."""
    options = tapped_options(
        target_f,
        resistance,
        omega,
        q,
        reference_hz,
        policy,
        eseries,
        should_cancel,
        room_f=room_f,
    )
    raise_if_cancelled(should_cancel)
    kept = spread(options, limit, _loading_key)
    return TappedCandidates(tuple(kept), len(options), len(kept) < len(options), tuple(options))


def _loading_key(candidate: TappedCandidate) -> tuple:
    low, high = candidate.loading_f
    return (high, low, candidate.error, candidate.series_pf, candidate.shunt_pf)
