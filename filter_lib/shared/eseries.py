"""E-series component matching for standard resistor/capacitor/inductor values.

Reference: IEC 60063 (Preferred number series for resistors and capacitors)
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction

from .numeric import is_finite_real, require_positive_finite
from .physical_input_limits import require_stray_capacitance

# E-series normalized values (1.0-10.0 range), geometric progression
# fmt: off
E_SERIES: dict[str, list[float]] = {
    "E12": [1.0, 1.2, 1.5, 1.8, 2.2, 2.7, 3.3, 3.9, 4.7, 5.6, 6.8, 8.2],
    "E24": [
        1.0,
        1.1,
        1.2,
        1.3,
        1.5,
        1.6,
        1.8,
        2.0,
        2.2,
        2.4,
        2.7,
        3.0,
        3.3,
        3.6,
        3.9,
        4.3,
        4.7,
        5.1,
        5.6,
        6.2,
        6.8,
        7.5,
        8.2,
        9.1,
    ],
    "E96": [
        1.00, 1.02, 1.05, 1.07, 1.10, 1.13, 1.15, 1.18,
        1.21, 1.24, 1.27, 1.30, 1.33, 1.37, 1.40, 1.43,
        1.47, 1.50, 1.54, 1.58, 1.62, 1.65, 1.69, 1.74,
        1.78, 1.82, 1.87, 1.91, 1.96, 2.00, 2.05, 2.10,
        2.15, 2.21, 2.26, 2.32, 2.37, 2.43, 2.49, 2.55,
        2.61, 2.67, 2.74, 2.80, 2.87, 2.94, 3.01, 3.09,
        3.16, 3.24, 3.32, 3.40, 3.48, 3.57, 3.65, 3.74,
        3.83, 3.92, 4.02, 4.12, 4.22, 4.32, 4.42, 4.53,
        4.64, 4.75, 4.87, 4.99, 5.11, 5.23, 5.36, 5.49,
        5.62, 5.76, 5.90, 6.04, 6.19, 6.34, 6.49, 6.65,
        6.81, 6.98, 7.15, 7.32, 7.50, 7.68, 7.87, 8.06,
        8.25, 8.45, 8.66, 8.87, 9.09, 9.31, 9.53, 9.76,
    ],
}
# fmt: on

# Every IEC 60063 E12/E24/E96 value has at most three significant digits, so each
# preferred value is an exact integer number of hundredths. Nominal part ratios are
# therefore exact integer ratios, independent of how a decade scales in binary64.
_SERIES_HUNDREDTHS: dict[str, tuple[int, ...]] = {
    name: tuple(round(value * 100) for value in values) for name, values in E_SERIES.items()
}


def _finite_real(value: object) -> bool:
    return is_finite_real(value)


def _validate_series(series: object) -> str:
    if not isinstance(series, str) or series not in E_SERIES:
        raise ValueError(f"Unknown series {series!r}. Use E12, E24, or E96.")
    return series


# The capacitor part-policy inputs every surface offers; labels name them in messages.
CAPACITOR_GRADE_FLAG = "--capacitor-grade"
CAPACITOR_GRADE_LABEL = "Capacitor grade"
CAPACITOR_TOLERANCE_FLAG = "--capacitor-tolerance"
CAPACITOR_TOLERANCE_LABEL = "Capacitor tolerance"
STRAY_CAPACITANCE_FLAG = "--stray-capacitance"
STRAY_CAPACITANCE_LABEL = "Stray capacitance"
# The assumed layout capacitance across the second part of a parallel pair. No source
# gives a pad-to-pad value for the footprint, so it is a labelled assumption.
DEFAULT_STRAY_CAPACITANCE_F = 0.2e-12
CAPACITOR_TOLERANCE_RANGE_MESSAGE = (
    f"{CAPACITOR_TOLERANCE_LABEL} must be at least 0% and less than 100%"
)
CAPACITOR_TOLERANCE_HELP = (
    "Capacitor tolerance in ± percent, 0 to under 100. Each standard capacitor uses the "
    "larger of this and its grade's tolerance, so it can only loosen the grade; a value "
    "without a sourced part uses the larger of this (instead of the assumed 5%) and its "
    "grade's floor (default: the grade's tolerance)"
)
STRAY_CAPACITANCE_HELP = (
    "Assumed layout capacitance across the second part of a parallel pair, and from a "
    "band-pass capacitor T's junction to ground, e.g. 0.2pF; 0 to 10 pF. An assumption, "
    "not a sourced value (default: 0.2pF)"
)


def require_capacitor_tolerance_pct(value: object) -> float | None:
    """Return an optional capacitor tolerance override in percent, else raise ValueError."""
    if value is None:
        return None
    if not _finite_real(value) or not 0 <= value < 100:
        raise ValueError(CAPACITOR_TOLERANCE_RANGE_MESSAGE)
    return value  # type: ignore[return-value]


@dataclass(frozen=True)
class MatchPolicy:
    """Policy for turning raw preferred-value matches into a build choice.

    The thresholds are calculator policy, not tolerances implied by IEC 60063.
    ``minimum_capacitance_f`` applies only to additive capacitor matching. ``grade``
    names the sourced tolerance grade (``capacitor_grades``), ``tolerance_override_pct``
    an optional percentage that can only loosen it, and ``stray_capacitance_f`` the
    assumed capacitance across the second part of a parallel pair.
    """

    min_parallel_improvement_pct_points: float = 0.5
    minimum_capacitance_f: float = 1e-12
    allow_sub_pf: bool = False
    grade: str = "standard"
    tolerance_override_pct: float | None = None
    stray_capacitance_f: float = DEFAULT_STRAY_CAPACITANCE_F

    def __post_init__(self) -> None:
        from .capacitor_grades import require_grade

        require_grade(self.grade)
        require_capacitor_tolerance_pct(self.tolerance_override_pct)
        require_stray_capacitance(self.stray_capacitance_f)
        if (
            not _finite_real(self.min_parallel_improvement_pct_points)
            or self.min_parallel_improvement_pct_points < 0
        ):
            raise ValueError("min_parallel_improvement_pct_points must be finite and non-negative")
        if not _finite_real(self.minimum_capacitance_f) or self.minimum_capacitance_f <= 0:
            raise ValueError("minimum_capacitance_f must be positive and finite")
        if not isinstance(self.allow_sub_pf, bool):
            raise ValueError("allow_sub_pf must be a boolean")

    def as_dict(self) -> dict[str, object]:
        """JSON-safe policy fields for machine-readable exports."""
        from .capacitor_choice import policy_not_sourced_pct
        from .capacitor_grades import SERIES, floor_rule_text, tolerance_rule_text

        return {
            "rule": "worst_case_interval",
            "capacitor_series": SERIES.title,
            "capacitor_grade": self.grade,
            "grade_tolerances": tolerance_rule_text(self.grade),
            "tolerance_override_pct": self.tolerance_override_pct,
            # p: a value without a sourced part varies by the larger of its floor and p%.
            "assumed_tolerance_pct_when_not_sourced": policy_not_sourced_pct(self),
            "grade_floors": floor_rule_text(self.grade),
            "smallest_sourced_capacitance_f": smallest_sourced_capacitance_f(),
            "stray_capacitance_f": self.stray_capacitance_f,
            "stray_capacitance_basis": "assumption",
            "min_parallel_improvement_pct_points": self.min_parallel_improvement_pct_points,
            "minimum_capacitance_f": self.minimum_capacitance_f,
            "allow_sub_pf": self.allow_sub_pf,
        }

    def summary(self) -> str:
        """Compact, deterministic policy description for CSV output."""
        from .capacitor_choice import policy_not_sourced_pct
        from .capacitor_grades import (
            SMALLEST_SOURCED_PF,
            floor_rule_compact,
            tolerance_rule_compact,
        )

        # With sub-pF parts allowed the smallest part is the smallest sourced value.
        floor_pf = (
            float(SMALLEST_SOURCED_PF) if self.allow_sub_pf else self.minimum_capacitance_f * 1e12
        )
        override = (
            "none" if self.tolerance_override_pct is None else f"{self.tolerance_override_pct:g}%"
        )
        # Each sourced part uses the larger of the override and its grade's tolerance; a
        # value without one the larger of its grade floor and the not-sourced percentage.
        return (
            f"worst-case;grade={self.grade};"
            f"grade-tolerance={tolerance_rule_compact(self.grade)};"
            "part-tolerance=larger-of-grade-and-override;"
            f"tolerance-override={override};"
            f"not-sourced-tolerance={policy_not_sourced_pct(self):g}%(assumed);"
            f"not-sourced-floor={floor_rule_compact(self.grade)};"
            f"stray={self.stray_capacitance_f * 1e12:g}pF(assumed);"
            f"parallel-improvement>={self.min_parallel_improvement_pct_points:g}pp;"
            f"minimum-cap={floor_pf:g}pF"
        )


DEFAULT_MATCH_POLICY = MatchPolicy()

# The one switch that sets ``MatchPolicy.allow_sub_pf`` on every surface: the CLI flag
# and the wizard/web option label. The sub-pF warning names both so it reads correctly
# wherever it is shown (table, CSV, JSON, build simulation, SPICE comments).
SUB_PF_CLI_FLAG = "--allow-sub-pf"
SUB_PF_OPTION_LABEL = "Allow capacitors below 1 pF"


def sub_pf_warning(floor_pf: float) -> str:
    """Warning for a capacitor target below the automatic-selection floor."""
    return (
        f"Below {floor_pf:g} pF no part is chosen automatically. Choose one manually, "
        f'or turn on "{SUB_PF_OPTION_LABEL}" ({SUB_PF_CLI_FLAG}).'
    )


# The help for that switch, shared by the CLI, the wizard and the web form.
SUB_PF_OPTION_HELP = (
    "Also choose capacitors below 1 pF, from the sourced fine-step values 0.5–0.9 pF "
    "(whatever the E-series); below 0.5 pF no part is ever chosen. When off, no part is "
    "chosen below 1 pF and you choose one manually"
)


def below_smallest_sourced_warning() -> str:
    """Warning for a capacitor target below the smallest sourced value (no part, ever)."""
    from .capacitor_grades import BELOW_SMALLEST_SOURCED_REASON

    return (
        f"No part is chosen: the calculated value is {BELOW_SMALLEST_SOURCED_REASON}, even "
        f'with "{SUB_PF_OPTION_LABEL}". Choose one manually.'
    )


# Status of a capacitor whose target is below the smallest sourced value: no part.
BELOW_SMALLEST_SOURCED_STATUS = "below_smallest_sourced_value"
# Status of a capacitor below the automatic-selection floor (1 pF) while sub-pF parts are off.
BELOW_FLOOR_STATUS = "expert_override_required"


def smallest_sourced_capacitance_f() -> float:
    """The smallest sourced capacitor value in farads (0.5 pF), correctly rounded."""
    from .capacitor_grades import SMALLEST_SOURCED_PF

    return float(SMALLEST_SOURCED_PF / 10**12)


# The largest value ratio of a parallel pair's two parts.
PAIR_RATIO_LIMIT = 10.0

# Status of a capacitor choice whose part values the sourced table does not list: it is
# chosen by the legacy nominal rule and its tolerance is an assumption.
TOLERANCE_NOT_SOURCED = "tolerance_not_sourced"


@dataclass
class ESeriesMatch:
    """Result of E-series component matching.

    ``single_value`` is the single part the rule compared (for capacitors chosen by the
    worst-case rule, the best single part; otherwise the nearest), and
    ``nearest_value`` the nearest single value, shown for reference. For a capacitor,
    ``part_tolerances_f`` gives each selected part's ± tolerance in farads (and
    ``part_tolerance_fractions`` the same as a fraction of the part, exactly rounded),
    ``tolerance_sourced`` whether those come from the sourced grade table, and
    ``worst_case_error_f`` the chosen option's score (its larger interval endpoint
    error), which only the worst-case rule sets. A capacitor with no part has
    ``fallback_tolerance_f`` (and ``fallback_tolerance_fraction``): the ± tolerance its
    calculated value varies by in a build, or ``tolerance_unavailable_reason`` when its grade
    floor is at least the value, and a build then holds it at that value.
    """

    target: float  # Original target value
    single_value: float  # Single part the rule compared
    single_error_pct: float  # Error percentage for single
    parallel: tuple[float, float] | None  # Parallel combo (V1, V2) if better
    parallel_value: float | None  # Resulting parallel value
    parallel_error_pct: float | None  # Error percentage for parallel
    recommended_kind: str = "single"
    recommendation_reason: str = "single_is_preferred"
    status: str = "recommended"
    warnings: tuple[str, ...] = ()
    policy: MatchPolicy = DEFAULT_MATCH_POLICY
    raw_parallel_improvement_pct_points: float | None = None
    nearest_value: float | None = None
    nearest_error_pct: float | None = None
    part_tolerances_f: tuple[float, ...] | None = None
    part_tolerance_fractions: tuple[float, ...] | None = None
    tolerance_sourced: bool | None = None
    worst_case_error_f: float | None = None
    fallback_tolerance_f: float | None = None
    fallback_tolerance_fraction: float | None = None
    tolerance_unavailable_reason: str | None = None

    def __post_init__(self) -> None:
        if self.nearest_value is None:
            self.nearest_value = self.single_value
            self.nearest_error_pct = self.single_error_pct

    @property
    def tolerance_unavailable(self) -> bool:
        """Whether no tolerance can be given (the floor is at least the value): held fixed."""
        return self.tolerance_unavailable_reason is not None

    @property
    def prefers_parallel(self) -> bool:
        """True only when policy recommends the practical two-part realization."""
        return self.recommended_kind == "parallel"

    @property
    def parallel_improvement_pct_points(self) -> float | None:
        """Absolute-error improvement from the raw pair, in percentage points."""
        return self.raw_parallel_improvement_pct_points

    @property
    def selected_value(self) -> float | None:
        """Realized value selected by policy, or ``None`` when no part is chosen automatically."""
        if self.recommended_kind == "parallel":
            return self.parallel_value
        if self.recommended_kind == "single":
            return self.single_value
        return None

    @property
    def selected_components(self) -> tuple[float, ...] | None:
        """Physical part values selected by policy."""
        if self.recommended_kind == "parallel":
            return self.parallel
        if self.recommended_kind == "single":
            return (self.single_value,)
        return None

    @property
    def best_value(self) -> float:
        """Backward-compatible nominal substitution value.

        When policy declines to recommend a sub-pF part, retain the exact
        target rather than silently substituting a disallowed component.
        New realization code should use :attr:`selected_value` and handle
        ``None`` explicitly.
        """
        return self.selected_value if self.selected_value is not None else self.target


def _normalize(value: float) -> tuple[float, int]:
    """Extract mantissa (1.0-10.0) and decade exponent."""
    require_positive_finite(value, "Value")
    logarithm = math.log10(value)
    decade = math.floor(logarithm)
    scale = 10.0**decade
    mantissa = value / scale if math.isfinite(scale) and scale > 0 else 10.0 ** (logarithm - decade)
    if mantissa >= 10.0:
        mantissa /= 10
        decade += 1
    elif mantissa < 1.0:
        mantissa *= 10
        decade -= 1
    return mantissa, decade


def _denormalize(mantissa: float, decade: int) -> float:
    """Return the preferred value ``mantissa * 10**decade``, correctly rounded.

    Mantissas are short decimals such as 8.2. Scaling in binary64 rounds twice, which
    printed 82 pF as ``8.199999999999999e-11``; converting the exact decimal rounds once
    to the nearest binary64 value, including subnormal results.
    """
    value = float(Decimal(repr(mantissa)).scaleb(decade))
    if not math.isfinite(value) or value <= 0:
        raise ValueError("E-series candidate is outside the finite numeric range")
    return value


def _finite_candidate(mantissa: float, decade: int) -> float | None:
    """Build a finite positive candidate, skipping out-of-range decades."""
    try:
        return _denormalize(mantissa, decade)
    except ValueError:
        return None


def _error_pct(actual: float, target: float) -> float:
    """Calculate percentage error."""
    return (actual - target) / target * 100


def find_closest_single(target: float, series: str = "E24") -> tuple[float, float]:
    """Find closest single E-series value.

    Args:
        target: Target component value (any unit; matching is decade-free)
        series: E-series name (E12, E24, E96)

    Returns:
        Tuple of (matched_value, error_pct); error_pct is signed
        (positive = matched value above target).

    Raises:
        ValueError: If series is unknown or target is not positive.
    """
    series = _validate_series(series)
    best_value, _ = _closest_single_part(target, series)
    return best_value, _error_pct(best_value, target)


# A preferred value and its exact ``(hundredths, decade)`` identity.
_Part = tuple[float, tuple[int, int]]
_PartsFor = Callable[[str, range], list[_Part]]


def _series_parts(series: str, decades: range) -> list[_Part]:
    """Every finite value of ``series`` in ``decades``, ascending."""
    return [
        (candidate, (count, decade))
        for decade in decades
        for value, count in zip(E_SERIES[series], _SERIES_HUNDREDTHS[series])
        if (candidate := _finite_candidate(value, decade)) is not None
    ]


# Capacitor values are in farads, so this decade holds 1 pF to 9.x pF.
_ONE_PF_DECADE = -12


def capacitor_candidates(series: str, decades: range) -> list[_Part]:
    """The capacitor values (farads) capacitor selection may use in ``decades``, ascending.

    The ``series`` values from 1 pF up and, below 1 pF, the sourced fine steps
    (``capacitor_grades.fine_step_values_pf``, 0.5–0.9 pF) whatever the series; nothing
    below them. The nominal rule and the worst-case rule both choose from this list.
    """
    from .capacitor_grades import fine_step_values_pf

    parts: list[_Part] = []
    for decade in decades:
        if decade >= _ONE_PF_DECADE:
            parts += _series_parts(series, range(decade, decade + 1))
        elif decade == _ONE_PF_DECADE - 1:
            for value_pf in fine_step_values_pf():
                # 0.1 pF to under 1 pF: hundredths of 10**-13 F (0.5 pF is 500).
                count = value_pf * 1000
                assert count.denominator == 1 and 100 <= count < 1000
                candidate = _finite_candidate(int(count) / 100, decade)
                assert candidate is not None
                parts.append((candidate, (int(count), decade)))
    return parts


def _closest_single_part(target: float, series: str, parts_for: _PartsFor = _series_parts) -> _Part:
    """Return the closest preferred value and its exact ``(hundredths, decade)`` identity."""
    _, decade = _normalize(target)
    # Every value in the target's decade, then the boundary values of adjacent decades.
    parts = parts_for(series, range(decade, decade + 1))
    parts += parts_for(series, range(decade + 1, decade + 2))[:1]
    parts += parts_for(series, range(decade - 1, decade))[-1:]

    best: _Part | None = None
    best_error = float("inf")
    for candidate, nominal in parts:
        err = abs(_error_pct(candidate, target))
        if err < best_error:
            best_error, best = err, (candidate, nominal)

    if best is None:
        raise ValueError("Target is outside the finite E-series matching range")
    return best


def _nominal_value(nominal: tuple[int, int]) -> Fraction:
    """Exact nominal value of a ``(hundredths, decade)`` part, up to a common scale."""
    hundredths, decade = nominal
    return hundredths * Fraction(10) ** decade


class _PairChoice:
    """Best parallel pair so far, with exact tie-breaking.

    Two pairs with the same exact nominal value have the same true error, although their
    binary64 errors can differ in the last bit. Such a tie goes to the pair with the
    smaller part ratio (33 pF + 110 pF over 13 pF + 130 pF), so the choice cannot depend
    on rounding. Otherwise the smaller computed error wins, and the first pair found is
    kept on an exact float tie.
    """

    def __init__(self) -> None:
        self.error = float("inf")
        self.value: float | None = None
        self.combo: tuple[float, float] | None = None
        self._exact: Fraction | None = None
        self._ratio: Fraction | None = None

    def offer(
        self, v1: float, v2: float, value: float, error: float, exact: Fraction, ratio: Fraction
    ) -> None:
        if exact == self._exact:
            better = ratio < self._ratio
        else:
            better = error < self.error
        if better:
            self.error, self.value = error, value
            self.combo = (min(v1, v2), max(v1, v2))
            self._exact, self._ratio = exact, ratio


def _nominal_ratio_exceeds(
    first: tuple[int, int], second: tuple[int, int], ratio_limit: Fraction
) -> bool:
    """Whether two preferred parts' nominal value ratio exceeds ``ratio_limit``.

    Parts are ``(hundredths, decade)`` pairs compared as exact integers, so a pair
    exactly at the limit (10 pF with 100 pF) is decided identically in every decade.
    Dividing the binary64-scaled values instead can round such a pair above the limit.
    """
    (first_hundredths, first_decade), (second_hundredths, second_decade) = first, second
    shift = first_decade - second_decade
    first_exact = first_hundredths * 10 ** max(shift, 0)
    second_exact = second_hundredths * 10 ** max(-shift, 0)
    high, low = max(first_exact, second_exact), min(first_exact, second_exact)
    return high * ratio_limit.denominator > ratio_limit.numerator * low


def find_parallel_combo(
    target: float,
    series: str = "E24",
    mode: str | None = None,
    ratio_limit: float = PAIR_RATIO_LIMIT,
    minimum_value: float | None = None,
) -> tuple[tuple[float, float], float, float] | None:
    """Find parallel combination closest to target.

    Args:
        target: Target component value
        series: E-series name (E12, E24, E96)
        mode: 'additive' for capacitors (C_par = C1 + C2),
              'harmonic' for resistors/inductors (R_par = R1*R2/(R1+R2)).
              Required — the physics of the combination depends on the
              component kind, which cannot be inferred from the value alone.
        ratio_limit: Maximum ratio between component values. Caps the value
            spread so recommendations stay practical to source and so one
            component does not dominate tolerance-wise.
        minimum_value: Optional lower bound for each physical part. Raw search
            remains unbounded by default; builder-facing matching supplies its
            explicit capacitor floor.

    Returns:
        ((V1, V2), parallel_value, error_pct) with V1 <= V2, or None if no
        combination satisfies the ratio limit. error_pct is signed
        (positive = realized value above target).

    Raises:
        ValueError: If series is unknown or mode is not
            'additive'/'harmonic'.
    """
    series = _validate_series(series)
    if mode not in ("additive", "harmonic"):
        raise ValueError(f"Mode is required: use 'additive' or 'harmonic' (got {mode!r}).")
    return _parallel_pair(target, series, mode, ratio_limit, minimum_value, _series_parts)


def _require_ratio_limit(ratio_limit: object) -> None:
    if not _finite_real(ratio_limit) or ratio_limit < 1:
        raise ValueError("ratio_limit must be finite and >= 1")


def _parallel_pair(
    target: float,
    series: str,
    mode: str,
    ratio_limit: float,
    minimum_value: float | None,
    parts_for: _PartsFor,
) -> tuple[tuple[float, float], float, float] | None:
    """``find_parallel_combo`` over the values ``parts_for`` gives (``capacitor_candidates``)."""
    _require_ratio_limit(ratio_limit)
    if minimum_value is not None and (not _finite_real(minimum_value) or minimum_value <= 0):
        raise ValueError("minimum_value must be positive and finite")

    # Read the limit as the decimal number the caller wrote (10.0 -> 10, 3.3 -> 33/10),
    # so a nominal part ratio equal to it is always inside the limit.
    exact_ratio_limit = Fraction(repr(float(ratio_limit)))
    _, decade = _normalize(target)
    # Span one decade below through two above the target: additive halves can
    # sit a decade down, while harmonic companions sit above the target (up
    # to ratio_limit times it), which can reach two decades up.
    candidates = parts_for(series, range(decade - 1, decade + 3))

    best = _PairChoice()

    if mode == "harmonic":
        # Harmonic parallel: R_par = R1*R2/(R1+R2)
        for v1, nominal_v1 in candidates:
            if minimum_value is not None and v1 < minimum_value:
                continue
            # R_par < min(R1, R2) always, so every value in a harmonic
            # parallel pair must individually exceed the target; a v1 at or
            # below it can never combine up to the target with any v2.
            if v1 <= target:
                continue
            # Solve R_par = target for the exact companion:
            # V2 = V1*target/(V1-target), positive because v1 > target.
            denominator = 1.0 - target / v1
            if denominator <= 0:
                continue
            v2_needed = target / denominator
            if not math.isfinite(v2_needed):
                continue
            v2, nominal_v2 = _closest_single_part(v2_needed, series)
            if minimum_value is not None and v2 < minimum_value:
                continue
            if _nominal_ratio_exceeds(nominal_v1, nominal_v2, exact_ratio_limit):
                continue
            # The exact rational value rounds once, so the combination carries no binary64
            # noise and no reciprocal of a subnormal part can overflow.
            exact_v1, exact_v2 = _nominal_value(nominal_v1), _nominal_value(nominal_v2)
            exact_parallel = exact_v1 * exact_v2 / (exact_v1 + exact_v2)
            parallel_val = float(exact_parallel / 100)
            best.offer(
                v1,
                v2,
                parallel_val,
                abs(_error_pct(parallel_val, target)),
                exact_parallel,
                max(exact_v1, exact_v2) / min(exact_v1, exact_v2),
            )
    else:
        # Additive parallel: C_par = C1 + C2. Exact nominal values in hundredths of
        # 10**(decade - 1) strictly ascend with the candidate list, so v2 >= v1 and, once
        # v2/v1 exceeds the limit, every later v2 exceeds it too.
        exact_values = [count * 10 ** (d - (decade - 1)) for _, (count, d) in candidates]
        for i, (v1, _) in enumerate(candidates):
            if minimum_value is not None and v1 < minimum_value:
                continue
            exact_v1 = exact_values[i]
            ceiling = exact_ratio_limit.numerator * exact_v1
            for (v2, _), exact_v2 in zip(candidates[i:], exact_values[i:]):
                if exact_v2 * exact_ratio_limit.denominator > ceiling:
                    break
                # Exact values are hundredths scaled by 10**(decade - 1), so the sum rounds
                # once from its exact decimal: 47 pF + 270 pF prints as 3.17e-10.
                combined = float(Decimal(exact_v1 + exact_v2).scaleb(decade - 3))
                if not math.isfinite(combined):
                    continue
                best.offer(
                    v1,
                    v2,
                    combined,
                    abs(_error_pct(combined, target)),
                    Fraction(exact_v1 + exact_v2),
                    Fraction(exact_v2, exact_v1),
                )

    if best.combo is not None and best.value is not None:
        return (best.combo, best.value, _error_pct(best.value, target))
    return None


# The nominal rule's single-part preference: a single part within 1% of the target is
# kept without looking at pairs. It applies to harmonic (inductor) matching and to
# capacitor values the sourced table does not list; the worst-case rule has none.
LEGACY_SINGLE_WITHIN_PCT = 1.0


def match_component(
    target: float,
    series: str = "E24",
    parallel_mode: str | None = None,
    ratio_limit: float = PAIR_RATIO_LIMIT,
    *,
    policy: MatchPolicy | None = None,
) -> ESeriesMatch:
    """Find best E-series match with optional parallel combination.

    Capacitors (``additive``) are chosen by the worst-case interval rule over the parts
    the sourced table lists (``capacitor_choice``); a choice with a part it does not
    list keeps the nominal rule with status ``tolerance_not_sourced``. Inductors
    (``harmonic``) keep the nominal rule.

    Args:
        target: Target component value
        series: E-series name (E12, E24, E96)
        parallel_mode: 'additive' for capacitors, 'harmonic' for resistors/inductors.
                       Required — see find_parallel_combo.
        ratio_limit: Maximum ratio between parallel component values
        policy: Explicit builder-facing recommendation policy. Defaults to
            :data:`DEFAULT_MATCH_POLICY`.

    Returns:
        ESeriesMatch with single and optional parallel matches
    """
    if policy is not None and not isinstance(policy, MatchPolicy):
        raise ValueError("policy must be a MatchPolicy or None")
    active_policy = DEFAULT_MATCH_POLICY if policy is None else policy
    nominal = _nominal_match(target, series, parallel_mode, ratio_limit, active_policy)
    if parallel_mode != "additive":
        return nominal
    from .capacitor_choice import choose_capacitor, with_fallback_tolerance

    if nominal.selected_components is None:
        return with_fallback_tolerance(nominal, active_policy)
    return choose_capacitor(nominal, series, ratio_limit, active_policy)


def _nominal_match(
    target: float,
    series: str,
    parallel_mode: str | None,
    ratio_limit: float,
    active_policy: MatchPolicy,
) -> ESeriesMatch:
    """The nominal rule: nearest single, or a pair that is materially closer.

    Capacitors (``additive``) choose from ``capacitor_candidates``: the series from 1 pF up and
    the sourced fine steps below it. Below the smallest sourced value no part is chosen;
    below the policy's floor (1 pF) none unless sub-pF parts are allowed.
    """
    series = _validate_series(series)
    require_positive_finite(target, "Value")
    if parallel_mode == "additive" and target < smallest_sourced_capacitance_f():
        _require_ratio_limit(ratio_limit)
        # Every part is larger, so the smallest is the nearest (shown for reference only).
        single_val, _nominal = _closest_single_part(
            smallest_sourced_capacitance_f(), series, capacitor_candidates
        )
        single_err: float | None = _error_pct(single_val, target)
        if not math.isfinite(single_err):
            # A subnormal target: its error against 0.5 pF is too large for a float, so it
            # is not stated (JSON stays strictly finite).
            single_err = None
        parallel_result = None
    elif parallel_mode == "additive":
        single_val, _nominal = _closest_single_part(target, series, capacitor_candidates)
        single_err = _error_pct(single_val, target)
        minimum_value = None if active_policy.allow_sub_pf else active_policy.minimum_capacitance_f
        parallel_result = _parallel_pair(
            target, series, parallel_mode, ratio_limit, minimum_value, capacitor_candidates
        )
    else:
        single_val, single_err = find_closest_single(target, series)
        parallel_result = find_parallel_combo(target, series, parallel_mode, ratio_limit)

    if parallel_result:
        combo, par_val, par_err = parallel_result
    else:
        combo, par_val, par_err = None, None, None

    warnings: list[str] = []
    if parallel_mode == "additive" and target < smallest_sourced_capacitance_f():
        recommended_kind = "none"
        status = BELOW_SMALLEST_SOURCED_STATUS
        reason = "target_below_smallest_sourced_value"
        warnings.append(below_smallest_sourced_warning())
    elif (
        parallel_mode == "additive"
        and not active_policy.allow_sub_pf
        and target < active_policy.minimum_capacitance_f
    ):
        floor_pf = active_policy.minimum_capacitance_f * 1e12
        recommended_kind = "none"
        status = BELOW_FLOOR_STATUS
        reason = "target_below_automatic_capacitance_floor"
        warnings.append(sub_pf_warning(floor_pf))
    elif abs(single_err) <= LEGACY_SINGLE_WITHIN_PCT:
        recommended_kind = "single"
        status = "recommended"
        reason = "single_within_preferred_error"
    elif par_err is not None and (
        abs(single_err) - abs(par_err) >= active_policy.min_parallel_improvement_pct_points
    ):
        recommended_kind = "parallel"
        status = "recommended"
        reason = "parallel_materially_improves_error"
    else:
        recommended_kind = "single"
        status = "recommended"
        reason = "parallel_improvement_below_policy_threshold"

    raw_improvement = abs(single_err) - abs(par_err) if par_err is not None else None
    if recommended_kind != "parallel":
        combo, par_val, par_err = None, None, None

    return ESeriesMatch(
        target=target,
        single_value=single_val,
        single_error_pct=single_err,
        parallel=combo,
        parallel_value=par_val,
        parallel_error_pct=par_err,
        recommended_kind=recommended_kind,
        recommendation_reason=reason,
        status=status,
        warnings=tuple(warnings),
        policy=active_policy,
        raw_parallel_improvement_pct_points=raw_improvement,
    )
