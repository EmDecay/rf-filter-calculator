"""Choose a standard capacitor by its worst case within tolerance.

Each candidate (a single part or a parallel pair) covers an interval of possible
capacitance: from its nominal value less its tolerance to its nominal value plus its
tolerance, plus, for a pair, the assumed stray across its second part. Its score is the
larger distance from the target to either end of that interval. The best single part
and the best pair are found by exhaustive search over the E-series values the
sourced table lists; the pair is chosen only when its score, in percent of the target, is at
least the policy's margin (0.5 percentage points) better. Ties go to the single part;
between pairs to the smaller part ratio, then the lower nominal value; between singles
to the lower value. Arithmetic is exact (``Fraction`` in pF), so a tie is a real tie.

A part's tolerance is the sourced tolerance of its grade, or, with an override, the
larger of the override percentage and the sourced tolerance (an override can only
loosen a guarantee). A part whose tolerance is not smaller than its value is not
eligible. When the nominal rule's choice uses a part the sourced table does not list, that
choice is kept with status ``tolerance_not_sourced`` and an assumed tolerance.

Below 1 pF both rules choose from the sourced fine steps, whatever the series
(``eseries.capacitor_candidates``). A value without a sourced part (a part the table does not
list, or a calculated value used without a part) varies by the larger of its grade floor
(``capacitor_grades.grade_floor_pf``) and p% of it, where p is the override or 5%; an
explicit 0 is the floor alone. Its tolerance is unavailable when that floor is at least
the value. No chosen part can be unavailable (every part is at least 0.5 pF and every
floor below 5.1 pF is at most 0.25 pF), so only a calculated value used without a part is.
"""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from dataclasses import replace
from fractions import Fraction
from functools import cache

from .capacitor_grades import (
    ASSUMED_TOLERANCE_PCT,
    floor_row,
    grade_floor_pf,
    is_made,
    sourced_tolerance_pf,
)
from .eseries import (
    TOLERANCE_NOT_SOURCED,
    ESeriesMatch,
    MatchPolicy,
    _error_pct,
    capacitor_candidates,
)

_PF_PER_F = Fraction(10) ** 12


def _exact(value: float) -> Fraction:
    """The decimal value of a float as written (``1.3e-11`` is exactly 13/10**12)."""
    return Fraction(repr(value))


def part_pf(value_f: float) -> Fraction:
    """A standard part value in exact pF (part values are short decimals)."""
    return _exact(value_f) * _PF_PER_F


def _farads(value_pf: Fraction) -> float:
    """An exact pF value as the nearest float in farads."""
    return float(value_pf / _PF_PER_F)


_BELOW_ONE = math.nextafter(1.0, 0.0)


def tolerance_fraction(tolerance_pf: Fraction, value_pf: Fraction) -> float:
    """A tolerance below its value as a fraction of it, rounded but never to 1."""
    return min(float(tolerance_pf / value_pf), _BELOW_ONE)


# The decades (farads) that hold the sourced table, 0.5 pF to 10 nF.
_TABLE_DECADES = range(-13, -7)


@cache
def _series_values_pf(series: str) -> tuple[Fraction, ...]:
    """The capacitor values of ``series`` that the sourced table lists, ascending, in pF.

    The same list the nominal rule chooses from (``capacitor_candidates``: the series from
    1 pF up, the fine steps below it), less the values the table does not list.
    """
    values = (
        Fraction(count, 100) * Fraction(10) ** (decade + 12)
        for _value, (count, decade) in capacitor_candidates(series, _TABLE_DECADES)
    )
    return tuple(value for value in values if is_made(value))


def part_tolerance_pf(value_pf: Fraction, policy: MatchPolicy) -> Fraction | None:
    """The ± tolerance in pF of a sourced part under ``policy``, or None if not made."""
    sourced = sourced_tolerance_pf(value_pf, policy.grade)
    if sourced is None or policy.tolerance_override_pct is None:
        return sourced
    return max(_exact(policy.tolerance_override_pct) * value_pf / 100, sourced)


def policy_not_sourced_pct(policy: MatchPolicy) -> float:
    """The policy's percentage p for values without a sourced part: the override, or 5%.

    For policy displays only: a value's own tolerance also has its grade floor
    (``unsourced_tolerance_pf``).
    """
    override = policy.tolerance_override_pct
    return override if override is not None else ASSUMED_TOLERANCE_PCT


def unsourced_tolerance_pf(value_pf: Fraction, policy: MatchPolicy) -> Fraction:
    """The ± pF of a value without a sourced part: its grade floor or p% of it, the larger."""
    pct = _exact(policy_not_sourced_pct(policy))
    return max(grade_floor_pf(value_pf, policy.grade), value_pf * pct / 100)


def capacitor_tolerance_pf(value_pf: Fraction, policy: MatchPolicy) -> Fraction:
    """The ± tolerance in pF of one capacitor of ``value_pf``: the rule for every part.

    A part the sourced table lists has the larger of the override and its sourced
    tolerance; any other value the larger of its grade floor and p% of it.
    """
    sourced = part_tolerance_pf(value_pf, policy)
    return unsourced_tolerance_pf(value_pf, policy) if sourced is None else sourced


def unsourced_tolerance_text(value_f: float, policy: MatchPolicy) -> str:
    """``±0.25 pF`` or ``±5%``: the tolerance assumed for a value without a sourced part.

    The percentage p when it decides, else the grade floor as its row states it.
    """
    value = part_pf(value_f)
    pct = _exact(policy_not_sourced_pct(policy))
    row = floor_row(value, policy.grade)
    if value * pct / 100 >= row.tolerance_at(value):
        return f"±{float(pct):g}%"
    return row.describe()


def not_sourced_parts_text(match: ESeriesMatch) -> str:
    """The tolerance assumed for each part of ``match`` the sourced table does not list.

    ``±0.25 pF`` for a single part; ``31.60 pF ±5%`` for each such member of a pair.
    """
    from .formatting import format_capacitance

    selected = match.selected_components or ()
    if len(selected) == 1:
        return unsourced_tolerance_text(selected[0], match.policy)
    return ", ".join(
        f"{format_capacitance(value)} {unsourced_tolerance_text(value, match.policy)}"
        for value in selected
        if not is_made(part_pf(value))
    )


def tolerance_unavailable_reason(floor_pf: Fraction) -> str:
    """Why a value has no tolerance: its floor is not smaller than it (build and tank texts)."""
    return (
        f"tolerance unavailable: its grade floor (±{float(floor_pf):g} pF) is not smaller than "
        "its value"
    )


def with_fallback_tolerance(nominal: ESeriesMatch, policy: MatchPolicy) -> ESeriesMatch:
    """A capacitor with no part: the tolerance its calculated value varies by, if any.

    When the floor is at least the value, the match carries the reason (the one text the
    build and the tank sizing name) and a warning built from it.
    """
    value = _exact(nominal.target) * _PF_PER_F
    tolerance = unsourced_tolerance_pf(value, policy)
    # Compared exactly first: a subnormal value's ratio would overflow a float.
    fraction = tolerance_fraction(tolerance, value) if tolerance < value else 1.0
    if fraction < 1.0:
        return replace(
            nominal, fallback_tolerance_f=_farads(tolerance), fallback_tolerance_fraction=fraction
        )
    reason = tolerance_unavailable_reason(grade_floor_pf(value, policy.grade))
    warning = (
        f"{reason[0].upper()}{reason[1:]}, so a build keeps it at its calculated value in every "
        "tolerance case and a tank fit that depends on it is not demonstrated."
    )
    return replace(
        nominal, tolerance_unavailable_reason=reason, warnings=(*nominal.warnings, warning)
    )


def _candidates(policy: MatchPolicy, series: str) -> list[tuple[Fraction, Fraction]]:
    """``(value, tolerance)`` in pF of every eligible part, ascending by value."""
    floor = None if policy.allow_sub_pf else _exact(policy.minimum_capacitance_f) * _PF_PER_F
    candidates = []
    for value in _series_values_pf(series):
        if floor is not None and value < floor:
            continue
        tolerance = part_tolerance_pf(value, policy)
        if tolerance is not None and tolerance < value:
            candidates.append((value, tolerance))
    return candidates


def _not_sourced(nominal: ESeriesMatch, policy: MatchPolicy) -> ESeriesMatch:
    """Keep the nominal choice; each part gets its own tolerance.

    A part the table lists keeps its sourced tolerance (with the override floor); only a
    part the table does not list gets the assumed one, its grade floor or p% of it.
    """
    tolerances, fractions = [], []
    for value in nominal.selected_components or ():
        exact = part_pf(value)
        tolerance = capacitor_tolerance_pf(exact, policy)
        tolerances.append(_farads(tolerance))
        fractions.append(tolerance_fraction(tolerance, exact))
    return replace(
        nominal,
        status=TOLERANCE_NOT_SOURCED,
        part_tolerances_f=tuple(tolerances),
        part_tolerance_fractions=tuple(fractions),
        tolerance_sourced=False,
    )


def choose_capacitor(
    nominal: ESeriesMatch, series: str, ratio_limit: float, policy: MatchPolicy
) -> ESeriesMatch:
    """The worst-case choice for ``nominal.target``, or ``nominal`` if not sourced.

    ``nominal`` is the nominal rule's choice, which has selected parts; it supplies the
    nearest single value for reference and decides whether the target is in the sourced
    series' range.
    """
    selected = nominal.selected_components or ()
    if not all(is_made(part_pf(value)) for value in selected):
        return _not_sourced(nominal, policy)
    candidates = _candidates(policy, series)
    if not candidates:
        return _not_sourced(nominal, policy)

    target = Fraction(nominal.target) * _PF_PER_F
    single_score, single_value, single_tolerance = min(
        (abs(value - target) + tolerance, value, tolerance) for value, tolerance in candidates
    )
    pair = best_pair(candidates, target, ratio_limit, stray_pf(policy))

    common = {
        "target": nominal.target,
        "nearest_value": nominal.nearest_value,
        "nearest_error_pct": nominal.nearest_error_pct,
        "status": "recommended",
        "warnings": (),
        "policy": policy,
        "tolerance_sourced": True,
    }
    single_f = _farads(single_value)
    improvement = None
    if pair is not None:
        pair_score = pair[0]
        improvement = float((single_score - pair_score) * 100 / target)
        margin = _exact(policy.min_parallel_improvement_pct_points)
        if pair_wins(single_score, pair_score, target, margin):
            _score, _ratio, total, (low, low_tol), (high, high_tol) = pair
            total_f = _farads(total)
            return ESeriesMatch(
                single_value=single_f,
                single_error_pct=_error_pct(single_f, nominal.target),
                parallel=(_farads(low), _farads(high)),
                parallel_value=total_f,
                parallel_error_pct=_error_pct(total_f, nominal.target),
                recommended_kind="parallel",
                recommendation_reason="parallel_worst_case_materially_better",
                raw_parallel_improvement_pct_points=improvement,
                part_tolerances_f=(_farads(low_tol), _farads(high_tol)),
                part_tolerance_fractions=(
                    tolerance_fraction(low_tol, low),
                    tolerance_fraction(high_tol, high),
                ),
                worst_case_error_f=_farads(pair_score),
                **common,
            )
    return ESeriesMatch(
        single_value=single_f,
        single_error_pct=_error_pct(single_f, nominal.target),
        parallel=None,
        parallel_value=None,
        parallel_error_pct=None,
        recommended_kind="single",
        recommendation_reason=(
            "single_worst_case_is_best"
            if pair is None or pair[0] >= single_score
            else "parallel_worst_case_improvement_below_policy_threshold"
        ),
        raw_parallel_improvement_pct_points=improvement,
        part_tolerances_f=(_farads(single_tolerance),),
        part_tolerance_fractions=(tolerance_fraction(single_tolerance, single_value),),
        worst_case_error_f=_farads(single_score),
        **common,
    )


def pair_wins(
    single_score: Fraction, pair_score: Fraction, target: Fraction, margin: Fraction
) -> bool:
    """Whether the pair's score beats the single's by ``margin`` percent of the target.

    The margin is inclusive: an improvement of exactly ``margin`` points chooses the pair.
    An equal score never does, even with a zero margin: ties go to the single part.
    """
    gain = single_score - pair_score
    return gain > 0 and gain * 100 >= margin * target


def stray_pf(policy: MatchPolicy) -> Fraction:
    """The policy's assumed stray across a pair's second part, in exact pF."""
    return _exact(policy.stray_capacitance_f) * _PF_PER_F


def eligible_parts_pf(policy: MatchPolicy, series: str) -> list[tuple[Fraction, Fraction]]:
    """``(value, tolerance)`` in pF of every part the worst-case rule may choose."""
    return _candidates(policy, series)


def best_pair(
    candidates: list[tuple[Fraction, Fraction]],
    target: Fraction,
    ratio_limit: float,
    stray: Fraction,
):
    """The best pair as ``(score, ratio, total, low part, high part)``, or None.

    ``stray`` (pF) is the assumed extra capacitance at the pair's upper end. A pair's
    interval contains its nominal total, so a pair whose total is further from the
    target than the best score found so far cannot beat it; only totals within that bound
    are scored, and the bound tightens as better pairs are found.
    """
    values = [value for value, _tolerance in candidates]
    ratio = _exact(float(ratio_limit))
    best = None
    for index, (low, low_tolerance) in enumerate(candidates):
        start, stop = index, bisect_right(values, low * ratio)
        if best is not None:
            start = bisect_left(values, max(low, target - best[0] - low), lo=index)
            stop = bisect_right(values, min(low * ratio, target + best[0] - low))
        for high, high_tolerance in candidates[start:stop]:
            total = low + high
            tolerance = low_tolerance + high_tolerance
            score = max(abs(total - tolerance - target), abs(total + stray + tolerance - target))
            key = (score, high / low, total, (low, low_tolerance), (high, high_tolerance))
            if best is None or key[:3] < best[:3]:
                best = key
    return best
