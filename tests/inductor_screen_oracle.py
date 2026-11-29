"""An independent exact SRF screen for the inductor-family evidence tests.

Written from ``docs/component-data-sources.md`` (Coverage of the acceptance designs) and the
rule as the docs state it, not from ``filter_lib/shared/srf_screen.py``, so the evidence
records can be checked against something other than the code that will consume them:

- the part is ``L0`` in parallel with its self-capacitance, so its inductance is
  ``L_m (1 + d(f))`` with ``d(f) = (r(f) - r_m) / (1 - r(f))`` and ``r = (f / SRF_min)^2``;
- the drift at both window ends stays within ±5 %;
- with both tolerance ends, both window ends and both SRF limits (the minimum, and no drift),
  the inductance stays within ±10 % of the target, combined in henries;
- a window that reaches the minimum SRF fails; a part exactly at a limit is within it.

Every quantity is read from its decimal text. An absolute tolerance code (``nH``) is an
exact deviation in henries.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal
from fractions import Fraction

DRIFT_LIMIT = Fraction(5, 100)
DESIGN_LIMIT = Fraction(10, 100)


@dataclass(frozen=True)
class Variant:
    """One orderable part: its catalog value, test frequency, minimum SRF and tolerance."""

    part: str
    kind: str
    inductance_h: Fraction
    test_frequency_hz: Fraction
    srf_hz: Fraction
    tolerance_h: Fraction


@dataclass(frozen=True)
class Outcome:
    """``code`` is P (passes), A (allowance only), D (drift only), B (both) or S (window
    reaches the minimum SRF); the percentages are ``None`` for S."""

    code: str
    worst_pct: tuple[float, float] | None
    drift_pct: tuple[float, float] | None


def decimal(text) -> Fraction:
    return Fraction(str(text))


def variant(part: str, kind: str, l_nh, f_mhz, srf_mhz, value, unit: str) -> Variant:
    inductance = decimal(l_nh) / 10**9
    tolerance = decimal(value) / 10**9 if unit == "nH" else inductance * decimal(value) / 100
    return Variant(
        part,
        kind,
        inductance,
        decimal(f_mhz) * 10**6,
        decimal(srf_mhz) * 10**6,
        tolerance,
    )


def screen(part: Variant, target_h: Fraction, low_hz: Fraction, high_hz: Fraction) -> Outcome:
    if high_hz >= part.srf_hz:
        return Outcome("S", None, None)
    test_ratio = (part.test_frequency_hz / part.srf_hz) ** 2

    def drift(frequency: Fraction) -> Fraction:
        ratio = (frequency / part.srf_hz) ** 2
        return (ratio - test_ratio) / (1 - ratio)

    low_end, high_end = drift(low_hz), drift(high_hz)
    drift_fails = max(abs(low_end), abs(high_end)) > DRIFT_LIMIT
    upper = (part.inductance_h + part.tolerance_h) * (1 + max(Fraction(0), high_end))
    lower = (part.inductance_h - part.tolerance_h) * (1 + min(Fraction(0), low_end))
    allowance_fails = upper > target_h * (1 + DESIGN_LIMIT) or lower < target_h * (1 - DESIGN_LIMIT)
    code = {(False, False): "P", (True, False): "A", (False, True): "D", (True, True): "B"}[
        (allowance_fails, drift_fails)
    ]
    worst = (
        float((lower - target_h) / target_h * 100),
        float((upper - target_h) / target_h * 100),
    )
    return Outcome(code, worst, (float(low_end * 100), float(high_end * 100)))


def _inward(value: float, rounding: str) -> float:
    exact = Decimal(repr(value))
    return float(exact.quantize(Decimal(1).scaleb(exact.adjusted() - 3), rounding=rounding))


def qualified_range(part: Variant, target_h: Fraction) -> tuple[float, float] | None:
    """Every frequency at which the part keeps both limits, rounded inward to four digits."""
    high = min(
        DRIFT_LIMIT, (1 + DESIGN_LIMIT) * target_h / (part.inductance_h + part.tolerance_h) - 1
    )
    low = max(
        -DRIFT_LIMIT, (1 - DESIGN_LIMIT) * target_h / (part.inductance_h - part.tolerance_h) - 1
    )
    if high < 0 or low > 0:
        return None
    test_ratio = (part.test_frequency_hz / part.srf_hz) ** 2

    def frequency(drift: Fraction) -> float:
        ratio = (test_ratio + drift) / (1 + drift)
        return float(part.srf_hz) * math.sqrt(ratio) if ratio > 0 else 0.0

    bottom = frequency(low)
    return (
        _inward(bottom, ROUND_CEILING) if bottom else 0.0,
        _inward(frequency(high), ROUND_FLOOR),
    )
