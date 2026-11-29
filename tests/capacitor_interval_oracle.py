"""Independent statement of the worst-case capacitor rule, for tests.

Written from ``docs/component-data-sources.md`` (Fixed capacitors) and the rule in plain
words, without calling production code: the rows below are typed from the evidence page,
and the search is a plain brute force over every single part and every pair. Production
code (``filter_lib.shared.capacitor_choice``) prunes its search; this does not.

Assumed rows (Murata GRM1885C1H…A01, values in pF):

- made values: 0.5 to 9.9 in 0.1 steps; E24 values from 10 to 10000;
- standard grade: ±0.1 (0.5–0.9), ±0.25 (1–5), ±0.5 (5.1–9.9), ±5% (10–10000);
- tight grade: ±0.05 (0.5–0.9), ±0.1 (1–5), ±0.25 (5.1–9.9), ±2% (10–910),
  ±5% (1000–10000).

The small-capacitor rules (the buildable VHF/UHF spec, section 4), typed from the spec:

- below 1 pF every series uses the fine steps 0.5–0.9 pF (with ``--allow-sub-pf``);
- below 0.5 pF no part is chosen, with or without it;
- a value without a sourced part (an unmade part, or a calculated value used without a
  part) varies by the larger of its grade floor and p% of it (p: the override, else 5%;
  an explicit 0 is the floor alone). Floors, standard and tight: ±0.1 and ±0.05 pF below
  1 pF; ±0.25 and ±0.1 pF (1–5 pF); ±0.5 and ±0.25 pF (5.1–9.9 pF); 5% and 2% (10–910 pF);
  5% (1000 pF up). Between rows the looser neighbour applies;
- its tolerance is unavailable when the floor is at least the value.
"""

from __future__ import annotations

from fractions import Fraction

E24 = (
    10,
    11,
    12,
    13,
    15,
    16,
    18,
    20,
    22,
    24,
    27,
    30,
    33,
    36,
    39,
    43,
    47,
    51,
    56,
    62,
    68,
    75,
    82,
    91,
)
E12 = (10, 12, 15, 18, 22, 27, 33, 39, 47, 56, 68, 82)


def _made(value: Fraction) -> bool:
    if Fraction(1, 2) <= value <= Fraction(99, 10):
        return (value * 10).denominator == 1
    if 10 <= value <= 10000:
        while value >= 100:
            value /= 10
        return value.denominator == 1 and int(value) in E24
    return False


def tolerance(value: Fraction, grade: str) -> Fraction:
    """The ± tolerance in pF of a made part of ``value`` pF."""
    if value <= Fraction(9, 10):
        return Fraction(1, 10) if grade == "standard" else Fraction(1, 20)
    if value <= 5:
        return Fraction(1, 4) if grade == "standard" else Fraction(1, 10)
    if value < 10:
        return Fraction(1, 2) if grade == "standard" else Fraction(1, 4)
    if grade == "tight" and value <= 910:
        return value * 2 / 100
    return value * 5 / 100


def series_values(series: str) -> list[Fraction]:
    """Values of ``series`` (E12 or E24) from 1 pF to 10 nF that the series makes."""
    mantissas = E12 if series == "E12" else E24
    values = [Fraction(m, 10) * 10**decade for decade in range(4) for m in mantissas]
    values.append(Fraction(10000))
    return sorted(value for value in values if _made(value))


# The fine steps every series uses below 1 pF, and the smallest value with a sourced part.
FINE_STEPS = tuple(Fraction(tenths, 10) for tenths in range(5, 10))
SMALLEST_SOURCED = Fraction(1, 2)

# Grade floors as (from pF, to pF or None for no upper end, ± pF, ± %), one of the last two.
_FLOORS = {
    "standard": (
        (Fraction(0), Fraction(9, 10), Fraction(1, 10), None),
        (Fraction(1), Fraction(5), Fraction(1, 4), None),
        (Fraction(51, 10), Fraction(99, 10), Fraction(1, 2), None),
        (Fraction(10), Fraction(910), None, Fraction(5)),
        (Fraction(1000), None, None, Fraction(5)),
    ),
    "tight": (
        (Fraction(0), Fraction(9, 10), Fraction(1, 20), None),
        (Fraction(1), Fraction(5), Fraction(1, 10), None),
        (Fraction(51, 10), Fraction(99, 10), Fraction(1, 4), None),
        (Fraction(10), Fraction(910), None, Fraction(2)),
        (Fraction(1000), None, None, Fraction(5)),
    ),
}


def grade_floor(value: Fraction, grade: str) -> Fraction:
    """The ± floor in pF of ``value`` pF under ``grade``; between rows, the looser neighbour."""

    def amount(row) -> Fraction:
        return row[2] if row[2] is not None else value * row[3] / 100

    rows = _FLOORS[grade]
    for row in rows:
        if row[0] <= value and (row[1] is None or value <= row[1]):
            return amount(row)
    below = [row for row in rows if row[1] is not None and row[1] < value][-1]
    above = [row for row in rows if row[0] > value][0]
    return max(amount(below), amount(above))


def unsourced_tolerance(
    value: Fraction, grade: str = "standard", override_pct: Fraction | None = None
) -> Fraction:
    """The ± pF of a value without a sourced part: the floor or p% of it, the larger."""
    pct = Fraction(5) if override_pct is None else override_pct
    return max(grade_floor(value, grade), value * pct / 100)


def outcome(
    target_pf: Fraction,
    series: str = "E24",
    grade: str = "standard",
    stray_pf: Fraction = Fraction(1, 5),
    override_pct: Fraction | None = None,
    allow_sub_pf: bool = False,
) -> dict:
    """The rule's outcome for one capacitor whose choice uses made parts only.

    ``{"parts": (...), "tolerances": (...)}`` for a chosen part, else ``{"parts": None,
    "reason": "below_smallest_sourced" | "below_1pf", "fallback_tolerance": t or None}``
    (``None``: the tolerance is unavailable).
    """
    if target_pf < SMALLEST_SOURCED or (target_pf < 1 and not allow_sub_pf):
        fallback = unsourced_tolerance(target_pf, grade, override_pct)
        return {
            "parts": None,
            "reason": "below_smallest_sourced" if target_pf < SMALLEST_SOURCED else "below_1pf",
            "fallback_tolerance": fallback if fallback < target_pf else None,
        }
    parts, _score = best_choice(
        target_pf, series, grade, stray_pf, override_pct, allow_sub_pf=allow_sub_pf
    )
    return {
        "parts": parts,
        "tolerances": tuple(_sourced_tolerance(part, grade, override_pct) for part in parts),
    }


def _sourced_tolerance(value: Fraction, grade: str, override_pct: Fraction | None) -> Fraction:
    sourced = tolerance(value, grade)
    return sourced if override_pct is None else max(override_pct * value / 100, sourced)


def best_choice(
    target_pf: Fraction,
    series: str = "E24",
    grade: str = "standard",
    stray_pf: Fraction = Fraction(1, 5),
    override_pct: Fraction | None = None,
    margin_pp: Fraction = Fraction(1, 2),
    allow_sub_pf: bool = False,
) -> tuple[tuple[Fraction, ...], Fraction]:
    """``(parts, score)`` of the rule's choice for ``target_pf``, by brute force.

    With ``allow_sub_pf`` the fine steps below 1 pF are candidates too, whatever the series.
    """

    def tol(value: Fraction) -> Fraction:
        return _sourced_tolerance(value, grade, override_pct)

    candidates = series_values(series) + (list(FINE_STEPS) if allow_sub_pf else [])
    values = sorted(value for value in candidates if tol(value) < value)
    singles = []
    for value in values:
        low, high = value - tol(value), value + tol(value)
        singles.append((max(abs(low - target_pf), abs(high - target_pf)), value))
    single_score, single = min(singles)
    pairs = []
    for first in values:
        for second in values:
            if second < first or second > 10 * first:
                continue
            total = first + second
            spread = tol(first) + tol(second)
            low, high = total - spread, total + stray_pf + spread
            score = max(abs(low - target_pf), abs(high - target_pf))
            pairs.append((score, second / first, total, first, second))
    pair = min(pairs)
    gain = single_score - pair[0]
    if gain > 0 and gain * 100 >= margin_pp * target_pf:
        return (pair[3], pair[4]), pair[0]
    return (single,), single_score
