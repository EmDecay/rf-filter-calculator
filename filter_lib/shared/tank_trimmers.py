"""Size each band-pass tank as a fixed standard part plus a sourced trimmer.

At the calibrated tank frequency the calculated design gives every tank node a
susceptance (zero, up to rounding: synthesis makes each tank resonant there). A built tank
must give the same, whatever the other parts at the node turn out to be within their
tolerances. So the fixed part and the trimmer together must cover an interval of
capacitance (the *need*): the target less every other branch at the node, taken at the
extreme corners of its tolerance (``tank_susceptance`` defines a node's admittance).

The branches at a node are its inductor (a chip inductor at both tolerance ends, each at
its minimum SRF and with no drift; a toroid winding or a calculated value at its assumed
tolerance), its coupling capacitors (the chosen parts at both ends of their tolerance plus
the assumed stray across a pair; no chosen part: the calculated value at the larger of its
grade floor and the assumed percentage, or held at that value when its tolerance is
unavailable, which the need names: no fit of it is then demonstrated), and an end
capacitor in series with its port resistance, whose effective shunt
``Ce / (1 + (omega R Ce)^2)`` is largest at ``Ce = 1 / (omega R)``: both ends of its interval
and that stationary point are used. Every term keeps the part Q the build applies. The terms
are independent, so their extremes add, in pF.

A trimmer's guaranteed range is measured at 200 kHz or 1 MHz, or at a frequency the maker
does not state. At the tank frequency its series inductance raises its effective
capacitance ``C / (1 - omega^2 Ls C)``. The inductance is bounded only by Vishay's minimum
SRF at the maximum capacitance (``TrimmerPart.series_inductance_bound_h``); for every
other part it is ``ASSUMED_TRIMMER_SERIES_INDUCTANCE_H``, an assumption. Either value is
treated as an upper bound, so the range relied on is from the raised minimum to the
unraised maximum, and every fit is conditional on that inductance.

A split fits when the trimmer's range contains what the trimmer must supply: the need
less the fixed part at either end of its tolerance and the assumed stray across each extra
part (a trimmer with one fixed part has one; with a pair, two). The fixed part is the
trimmer alone, or the best single part or pair by the worst-case rule for the middle of
the range. Splits rank by the smallest trimmer range, then the best-centred fixed part,
then fewer parts, then part number.
"""

from __future__ import annotations

import math
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache

from .build_loss_models import LossModel, derive_series_resistance, loss_model
from .build_types import DEFAULT_INDUCTOR_TOLERANCE_PCT, BuildConfig
from .cancellation import CancellationCheck, raise_if_cancelled
from .capacitor_choice import (
    best_pair,
    eligible_parts_pf,
    not_sourced_parts_text,
    tolerance_fraction,
    unsourced_tolerance_text,
)
from .capacitor_grades import BELOW_SMALLEST_SOURCED_REASON
from .circuit_display_names import display_component_name
from .circuit_model import CircuitElement, NamedCircuit
from .end_coupling import END_COUPLERS, end_coupler_of, tapped_series_name
from .eseries import (
    BELOW_SMALLEST_SOURCED_STATUS,
    PAIR_RATIO_LIMIT,
    TOLERANCE_NOT_SOURCED,
    ESeriesMatch,
    MatchPolicy,
)
from .resolved_parts import InductorParts
from .tank_susceptance import TWO_PI, node_susceptance
from .trimmer_data import TrimmerPart, trimmer_parts

# The series inductance assumed for a trimmer whose maker states no bound: about the bound
# Vishay's minimum SRF gives its 1.5-5 pF and 3-10 pF parts (10.3 and 10.1 nH).
ASSUMED_TRIMMER_SERIES_INDUCTANCE_H = 10e-9
# JSON lists up to this many splits per tank (one per trimmer row); the table shows the first.
MAX_TANK_SPLITS = 3
_PF_PER_F = Fraction(10) ** 12
_GOLDEN = (math.sqrt(5.0) - 1.0) / 2.0


@dataclass(frozen=True)
class TankNeed:
    """What a tank's fixed part and trimmer must cover together, in farads.

    The capacitance equivalent (susceptance over omega) at the tank frequency.
    ``assumptions`` names each input whose tolerance is not sourced (``(part, text)``);
    the need is conditional on them, and sourced when there are none. ``held_fixed`` names
    each input whose tolerance is unavailable (``(part, reason)``): the need holds it at its
    calculated value, so no fit of this need is demonstrated.
    """

    low_f: float
    high_f: float
    assumptions: tuple[tuple[str, str], ...] = ()
    held_fixed: tuple[tuple[str, str], ...] = ()

    @property
    def conditional(self) -> bool:
        return bool(self.assumptions)

    @property
    def demonstrated(self) -> bool:
        """Whether a fit of this need is demonstrated: no input is held at its value."""
        return not self.held_fixed


@dataclass(frozen=True)
class TankSplit:
    """One fitting split: a fixed part (or none) plus a trimmer.

    ``fixed_parts_f`` and ``fixed_tolerances_f`` are the fixed part's values and ±
    tolerances (empty for the trimmer alone), ``fixed_tolerance_fractions`` the same as
    fractions of each part, exactly rounded; ``stray_f`` is the assumed stray across the
    extra parts. ``series_inductance_h`` is the trimmer's series inductance the fit
    assumes (``series_inductance_assumed``: the labelled default, not a bound from the
    maker's minimum SRF). ``trimmer_range_f`` is the trimmer's range at the tank frequency
    under that inductance, and ``required_f`` what it must supply there.
    """

    trimmer: TrimmerPart
    fixed_parts_f: tuple[float, ...]
    fixed_tolerances_f: tuple[float, ...]
    fixed_tolerance_fractions: tuple[float, ...]
    stray_f: float
    series_inductance_h: float
    series_inductance_assumed: bool
    trimmer_range_f: tuple[float, float]
    required_f: tuple[float, float]
    centring_f: float

    @property
    def fixed_value_f(self) -> float:
        return math.fsum(self.fixed_parts_f)


@dataclass(frozen=True)
class TankParts:
    """One tank's need and its fitting splits, ranked (the build uses the first).

    ``name`` is the tank capacitor's circuit name (``CT1``) at ``node``;
    ``target_susceptance_s`` is the calculated design's susceptance there at
    ``tuning_frequency_hz``, which the build's trimmer setting restores. ``ports_ohm`` is
    the source and load resistance the end capacitors were sized through. ``reason_none``
    says why no split is offered when the tank itself gets no part (below the smallest
    sourced value), whatever a trimmer could reach.
    """

    name: str
    node: int
    tuning_frequency_hz: float
    target_susceptance_s: float
    need: TankNeed
    ports_ohm: tuple[float, float]
    splits: tuple[TankSplit, ...] = ()
    reason_none: str | None = None

    @property
    def split(self) -> TankSplit | None:
        """The split the table shows and the build uses, or ``None`` when none fits."""
        return self.splits[0] if self.splits else None


def effective_capacitance(capacitance_f: float, inductance_h: float, frequency_hz: float) -> float:
    """``C / (1 - omega^2 L C)``: a capacitor with series inductance ``L`` at ``f``.

    Raises ``ValueError`` at or above the series resonance, where it is not a capacitor.
    """
    product = (TWO_PI * frequency_hz) ** 2 * inductance_h * capacitance_f
    if product >= 1.0:
        raise ValueError("The trimmer is at or above its series resonance at this frequency")
    return capacitance_f / (1.0 - product)


def series_inductance(trimmer: TrimmerPart) -> tuple[float, bool]:
    """The series inductance a fit assumes for ``trimmer`` and whether it is the default."""
    bound = trimmer.series_inductance_bound_h
    if bound is None:
        return ASSUMED_TRIMMER_SERIES_INDUCTANCE_H, True
    return bound, False


def _series_resistance(kind: str, value: float, q: float | None, reference_hz: float) -> float:
    """The series resistance that gives a part its Q; none for a lossless part."""
    return 0.0 if q is None else derive_series_resistance(kind, value, q, reference_hz)


def _capacitor_admittance(
    value: float, omega: float, q: float | None, reference_hz: float
) -> complex:
    resistance = _series_resistance("C", value, q, reference_hz)
    return 1.0 / complex(resistance, -1.0 / (omega * value))


def _inductor_admittance(
    value: float, omega: float, q: float | None, reference_hz: float
) -> complex:
    resistance = _series_resistance("L", value, q, reference_hz)
    return 1.0 / complex(resistance, omega * value)


def trimmer_admittance(
    setting_f: float,
    inductance_h: float,
    omega: float,
    q: float | None,
    reference_hz: float,
) -> complex:
    """A trimmer at knob value ``setting_f`` with its series inductance and Q."""
    resistance = _series_resistance("C", setting_f, q, reference_hz)
    return 1.0 / complex(resistance, omega * inductance_h - 1.0 / (omega * setting_f))


def _loss_ratio(omega: float, q: float | None, reference_hz: float) -> float:
    """``alpha = R/X_C`` of a capacitor with Q at ``reference_hz``, seen at ``omega``.

    Q sets the series resistance ``R = 1/(omega_ref C Q)`` from the part's own value, so
    the ratio to its reactance ``1/(omega C)`` is the same for every setting.
    """
    return 0.0 if q is None else omega / (TWO_PI * reference_hz * q)


def capacitive_branch_top(
    inductance_h: float, omega: float, q: float | None, reference_hz: float
) -> float:
    """The largest knob setting up to which the trimmer's susceptance rises.

    With ``u = 1/(omega C)``, ``a = omega Ls`` and ``alpha`` (``_loss_ratio``), the branch
    susceptance ``(u - a) / ((alpha u)^2 + (u - a)^2)`` rises with C until
    ``u = a (1 + alpha / sqrt(1 + alpha^2))``: the series resonance when lossless, and a
    loss peak before it otherwise. Infinite without series inductance.
    """
    if inductance_h == 0:
        return math.inf
    alpha = _loss_ratio(omega, q, reference_hz)
    beta = alpha / math.sqrt(1.0 + alpha * alpha)
    return 1.0 / (omega * omega * inductance_h * (1.0 + beta))


def trimmer_range_f(
    trimmer: TrimmerPart,
    inductance_h: float,
    frequency_hz: float,
    q: float | None,
    reference_hz: float,
) -> tuple[float, float] | None:
    """The range relied on at ``frequency_hz``, for any series inductance up to ``inductance_h``.

    Only the rising (capacitive) part of the knob's travel is used
    (``capacitive_branch_top``). For each inductance the knob then reaches every value from
    its minimum stop up to that branch's top, so the range relied on runs from the largest
    of those minimums to the smallest of those tops. At the minimum stop the susceptance
    peaks over the inductance where the remaining reactance equals the loss resistance, so
    that inductance, zero and the bound are the candidates; the top is smallest at zero or
    the bound. ``None`` when the knob's minimum is already past the rising part.
    """
    omega = TWO_PI * frequency_hz
    cmin, cmax = trimmer.cmin_max_f, trimmer.cmax_min_f
    if cmin >= capacitive_branch_top(inductance_h, omega, q, reference_hz):
        return None

    def susceptance(setting: float, inductance: float) -> float:
        return trimmer_admittance(setting, inductance, omega, q, reference_hz).imag

    alpha = _loss_ratio(omega, q, reference_hz)
    reactance = 1.0 / (omega * cmin)
    candidates = [0.0, inductance_h]
    turning = reactance * (1.0 - alpha) / omega
    if 0.0 < turning < inductance_h:
        candidates.append(turning)
    low = max(susceptance(cmin, inductance) for inductance in candidates)

    def top(inductance: float) -> float:
        branch_top = capacitive_branch_top(inductance, omega, q, reference_hz)
        if q is None and cmax >= branch_top:
            return math.inf  # lossless past resonance: the knob reaches any value
        return susceptance(min(cmax, branch_top), inductance)

    high = min(top(0.0), top(inductance_h))
    if not low < high:
        return None
    return low / omega, high / omega


def _golden_maximum(function: Callable[[float], float], low: float, high: float) -> float:
    """The largest value of a unimodal ``function`` on ``[low, high]``."""
    if not high > low:
        return function(low)
    a, b = low, high
    c = b - _GOLDEN * (b - a)
    d = a + _GOLDEN * (b - a)
    fc, fd = function(c), function(d)
    for _ in range(200):
        if b - a <= 1e-15 * max(abs(a), abs(b)):
            break
        if fc >= fd:
            b, d, fd = d, c, fc
            c = b - _GOLDEN * (b - a)
            fc = function(c)
        else:
            a, c, fc = c, d, fd
            d = a + _GOLDEN * (b - a)
            fd = function(d)
    return max(function(low), function(high), fc, fd)


def port_branch_range(
    capacitance_f: tuple[float, float],
    stray_f: float,
    resistance_ohm: float,
    omega: float,
    q: float | None,
    reference_hz: float,
) -> tuple[float, float]:
    """The susceptance range of an end capacitor in series with its port resistance.

    The capacitor's parts sum to ``capacitance_f`` (low, high), with their Q, plus an
    assumed stray from zero to ``stray_f``. Its effective shunt has one maximum, at
    ``1 / (omega R)`` when lossless, so the extremes are at the corners or at the maximum
    along an edge.
    """

    def susceptance(parts_f: float, stray: float) -> float:
        parts = _capacitor_admittance(parts_f, omega, q, reference_hz)
        branch = parts + 1j * omega * stray
        return (branch / (1.0 + resistance_ohm * branch)).imag

    low_c, high_c = capacitance_f
    corners = [susceptance(c, s) for c in (low_c, high_c) for s in (0.0, stray_f)]
    edges = [
        _golden_maximum(lambda c, s=s: susceptance(c, s), low_c, high_c) for s in (0.0, stray_f)
    ]
    if stray_f > 0:
        edges += [
            _golden_maximum(lambda s, c=c: susceptance(c, s), 0.0, stray_f) for c in (low_c, high_c)
        ]
    if q is None:
        # Lossless, the parts and the stray add, and the maximum is exactly at 1/(omega R).
        stationary = 1.0 / (omega * resistance_ohm)
        if low_c <= stationary <= high_c + stray_f:
            corners.append(susceptance(stationary, 0.0))
    values = corners + edges
    return min(values), max(values)


def _tolerance_ends(
    values: tuple[float, ...], tolerances: tuple[float, ...], fractions: tuple[float, ...]
) -> tuple[float, float]:
    """The sum of parts with every one at the low end of its tolerance, then the high end.

    A part whose ± tolerance in farads has rounded to its whole value (a tolerance just
    below 100%) takes its low end from its fractional tolerance, which is below 1, so the
    end stays positive; every other part is ``value - tolerance`` as written.
    """
    return (
        math.fsum(
            v - t if t < v else v * (1.0 - f) for v, t, f in zip(values, tolerances, fractions)
        ),
        math.fsum(v + t for v, t in zip(values, tolerances)),
    )


@dataclass(frozen=True)
class _Values:
    """A capacitor's parts as (values, tolerances), its stray, any assumption, and why it
    is held at its calculated value (``held_fixed``: its tolerance is unavailable)."""

    values: tuple[float, ...]
    tolerances: tuple[float, ...]
    fractions: tuple[float, ...]
    stray_f: float
    assumption: str | None
    held_fixed: str | None = None


def not_sourced_assumption(tolerance: str) -> str:
    """A capacitor whose tolerance the sourced table does not give (``±0.25 pF``)."""
    return f"tolerance not sourced; {tolerance} assumed"


def no_part_assumption(tolerance: str) -> str:
    """A capacitor with no chosen part: its calculated value at an assumed tolerance."""
    return f"no standard part chosen; its calculated value at {tolerance} assumed"


def toroid_assumption(pct: float) -> str:
    """A toroid winding, whose tolerance is an assumption."""
    return f"toroid winding; ±{pct:g}% assumed"


def calculated_inductor_assumption(pct: float) -> str:
    """An inductor built at its calculated value, at an assumed tolerance."""
    return f"no inductor part; the calculated value at ±{pct:g}% assumed"


def _capacitor_values(element: CircuitElement, match: ESeriesMatch, policy: MatchPolicy) -> _Values:
    selected = match.selected_components
    if selected is None:
        if match.tolerance_unavailable:
            return _Values(
                (element.value,), (0.0,), (0.0,), 0.0, None, match.tolerance_unavailable_reason
            )
        tolerance = no_part_assumption(unsourced_tolerance_text(element.value, policy))
        return _Values(
            (element.value,),
            (match.fallback_tolerance_f,),
            (match.fallback_tolerance_fraction,),
            0.0,
            tolerance,
        )
    stray = policy.stray_capacitance_f if len(selected) > 1 else 0.0
    assumption = None
    if match.status == TOLERANCE_NOT_SOURCED:
        assumption = not_sourced_assumption(not_sourced_parts_text(match))
    return _Values(
        tuple(selected),
        tuple(match.part_tolerances_f or ()),
        tuple(match.part_tolerance_fractions or ()),
        stray,
        assumption,
    )


def _inductor_range(
    element: CircuitElement,
    parts: InductorParts,
    omega: float,
    losses: LossModel,
) -> tuple[float, float, str | None]:
    """The inductor branch's susceptance range and the assumption it rests on, if any.

    The inductor is its first suggestion in the fixed order (``InductorParts.default_pick``,
    whatever the build's inductor choice): a chip inductor at its guaranteed tolerance, a
    toroid winding at the assumed 10%, or, with no suggestion, the calculated value at the
    assumed 10%.
    """
    shown = parts.default_pick
    q, reference = losses.inductor_q, losses.reference_frequency_hz
    if shown is not None and shown.part_model is not None:
        tolerance = shown.tolerance_pct / 100.0
        model = shown.part_model
        values = []
        for catalog in (
            model.catalog_inductance_h * (1 - tolerance),
            model.catalog_inductance_h * (1 + tolerance),
        ):
            # At the minimum SRF (with its self-capacitance) and with no drift.
            l0 = catalog * (1.0 - (model.test_frequency_hz / model.srf_hz) ** 2)
            c_self = 1.0 / ((TWO_PI * model.srf_hz) ** 2 * l0)
            values.append(
                (_inductor_admittance(l0, omega, q, reference) + 1j * omega * c_self).imag
            )
            values.append(_inductor_admittance(catalog, omega, q, reference).imag)
        return min(values), max(values), None
    # Only a toroid winding is shown without a part model; its tolerance is assumed.
    pct = DEFAULT_INDUCTOR_TOLERANCE_PCT
    if shown is None:
        nominal, assumption = element.value, calculated_inductor_assumption(pct)
    else:
        nominal, assumption = shown.achieved_h, toroid_assumption(pct)
    values = [
        _inductor_admittance(nominal * (1 + sign * pct / 100.0), omega, q, reference).imag
        for sign in (-1.0, 1.0)
    ]
    return min(values), max(values), assumption


def _capacitor_range(
    element: CircuitElement,
    values: _Values,
    port_resistance: float | None,
    omega: float,
    losses: LossModel,
) -> tuple[float, float]:
    q = losses.capacitor_q_for(element.name)
    reference = losses.reference_frequency_hz
    parts_low, parts_high = _tolerance_ends(values.values, values.tolerances, values.fractions)
    if port_resistance is not None:
        return port_branch_range(
            (parts_low, parts_high), values.stray_f, port_resistance, omega, q, reference
        )
    low = _capacitor_admittance(parts_low, omega, q, reference).imag
    high = (
        _capacitor_admittance(parts_high, omega, q, reference) + 1j * omega * values.stray_f
    ).imag
    return low, high


def _exact_pf(value_f: float) -> Fraction:
    """A float capacitance in exact pF (its own binary value, not its decimal text)."""
    return Fraction(value_f) * _PF_PER_F


def _farads(value_pf: Fraction) -> float:
    """An exact pF value as the nearest float in farads."""
    return float(value_pf / _PF_PER_F)


# A fixed part as its values, their ± tolerances in farads and those as fractions of each
# part (all empty: no fixed part).
_FixedOption = tuple[tuple[float, ...], tuple[float, ...], tuple[float, ...]]


def _fixed_options(
    target_f: float,
    upper_f: float,
    stray_per_part_f: float,
    scale: float,
    candidates: list[tuple[Fraction, Fraction]],
    pairs: bool = True,
) -> list[_FixedOption]:
    """The best single part and the best pair for ``target_f`` (capacitance equivalent).

    ``scale`` converts a part's value to its capacitance equivalent (its Q lowers it);
    each extra part beside the trimmer adds ``stray_per_part_f`` at the upper end. Only
    parts up to ``upper_f`` (the window's top) can fit, so no larger part is searched.
    Without ``pairs`` only the single part is offered.
    """
    if target_f <= 0:
        return []
    upper = _exact_pf(upper_f / scale)
    candidates = candidates[: bisect_right([value for value, _t in candidates], upper)]
    if not candidates:
        return []
    target = _exact_pf(target_f / scale)
    stray_one = _exact_pf(stray_per_part_f / scale)
    _score, value, tolerance = min(
        (max(abs(v - t - target), abs(v + t + stray_one - target)), v, t) for v, t in candidates
    )
    options: list[_FixedOption] = [
        ((_farads(value),), (_farads(tolerance),), (tolerance_fraction(tolerance, value),))
    ]
    pair = best_pair(candidates, target, PAIR_RATIO_LIMIT, 2 * stray_one) if pairs else None
    if pair is not None:
        _pair_score, _ratio, _total, (low, low_tol), (high, high_tol) = pair
        options.append(
            (
                (_farads(low), _farads(high)),
                (_farads(low_tol), _farads(high_tol)),
                (tolerance_fraction(low_tol, low), tolerance_fraction(high_tol, high)),
            )
        )
    return options


def _best_split_for(
    trimmer: TrimmerPart,
    need: TankNeed,
    frequency_hz: float,
    q: float | None,
    reference_hz: float,
    policy: MatchPolicy,
    candidates: list[tuple[Fraction, Fraction]],
    found: dict[tuple[float, float, float, float], list[_FixedOption]] | None = None,
    *,
    stray_per_part_f: float | None = None,
    pairs: bool = True,
) -> TankSplit | None:
    """The best-centred fitting split with ``trimmer``, or ``None`` when none fits.

    ``found`` keeps the fixed-part options already searched for these ``candidates``, by
    window centre, window top, stray and scale: trimmers with the same range ask for the
    same ones, and the exact search is the costly step. Each extra part beside the trimmer
    adds the policy's stray, or ``stray_per_part_f`` when given; without ``pairs`` the fixed
    part is a single part.
    """
    inductance, assumed = series_inductance(trimmer)
    trimmer_range = trimmer_range_f(trimmer, inductance, frequency_hz, q, reference_hz)
    if trimmer_range is None:
        return None
    range_low, range_high = trimmer_range
    window_low, window_high = need.high_f - range_high, need.low_f - range_low
    if window_low > window_high:
        return None
    middle = (window_low + window_high) / 2.0
    omega = TWO_PI * frequency_hz
    # A part's capacitance equivalent with its Q (exactly linear in its value).
    scale = _capacitor_admittance(1e-12, omega, q, reference_hz).imag / (omega * 1e-12)
    stray = policy.stray_capacitance_f if stray_per_part_f is None else stray_per_part_f
    options: list[_FixedOption] = [((), (), ())]
    key = (middle, window_high, stray, scale)
    fixed = None if found is None else found.get(key)
    if fixed is None:
        fixed = _fixed_options(middle, window_high, stray, scale, candidates, pairs)
        if found is not None:
            found[key] = fixed
    options.extend(fixed)
    fits = []
    for values, tolerances, fractions in options:
        extra_stray = stray * len(values)
        parts_low, parts_high = _tolerance_ends(values, tolerances, fractions)
        low = scale * parts_low
        high = scale * parts_high + extra_stray
        if low < window_low or high > window_high:
            continue
        fits.append(
            TankSplit(
                trimmer=trimmer,
                fixed_parts_f=values,
                fixed_tolerances_f=tolerances,
                fixed_tolerance_fractions=fractions,
                stray_f=extra_stray,
                series_inductance_h=inductance,
                series_inductance_assumed=assumed,
                trimmer_range_f=trimmer_range,
                required_f=(need.low_f - high, need.high_f - low),
                centring_f=max(abs(low - middle), abs(high - middle)),
            )
        )
    # The best-centred fit; on a tie, the one with fewer parts, then the first listed.
    return min(fits, key=lambda split: (split.centring_f, len(split.fixed_parts_f)), default=None)


def knob_splits(
    need_f: tuple[float, float],
    frequency_hz: float,
    candidates: list[tuple[Fraction, Fraction]],
    policy: MatchPolicy,
    found: dict | None = None,
    should_cancel: CancellationCheck | None = None,
) -> tuple[TankSplit, ...]:
    """The fitting splits of a coupling or end knob, ranked as a tank's (``_split_rank``).

    ``need_f`` is what the fixed part and the trimmer must reach together at
    ``frequency_hz`` over every corner of the other parts (lossless: the design's couplers
    and ends have no Q in sizing). The fixed part is one catalogued single part of
    ``candidates`` (a T's shunt or a tapped end's part to ground) or none; no stray is added
    per part (the T's junction stray is already in the need, and a tap has none). A trimmer
    whose range is narrower than the need is skipped unseen.
    """
    width = need_f[1] - need_f[0]
    splits = []
    for trimmer, _inductance, _assumed, trimmer_range in _knob_trimmers(frequency_hz):
        raise_if_cancelled(should_cancel)
        if trimmer_range[1] - trimmer_range[0] < width:
            continue
        split = _best_split_for(
            trimmer,
            TankNeed(*need_f),
            frequency_hz,
            None,
            frequency_hz,
            policy,
            candidates,
            found,
            stray_per_part_f=0.0,
            pairs=False,
        )
        if split is not None:
            splits.append(split)
    return tuple(sorted(splits, key=_split_rank))


@lru_cache(maxsize=64)
def _knob_trimmers(frequency_hz: float) -> tuple[tuple[TrimmerPart, float, bool, tuple], ...]:
    """Every packaged trimmer with a lossless range at ``frequency_hz``: (part, series
    inductance, whether it is assumed, range)."""
    found = []
    for trimmer in trimmer_parts():
        inductance, assumed = series_inductance(trimmer)
        trimmer_range = trimmer_range_f(trimmer, inductance, frequency_hz, None, frequency_hz)
        if trimmer_range is not None:
            found.append((trimmer, inductance, assumed, trimmer_range))
    return tuple(found)


def tank_nodes(result: Mapping) -> tuple[int, ...]:
    """The resonator nodes of a band-pass named circuit (1 to n)."""
    return tuple(range(1, int(result["n_resonators"]) + 1))


def tank_ports(circuit: NamedCircuit, source_ohm: float, load_ohm: float) -> dict[int, float]:
    """Each port node and its resistance."""
    return {circuit.in_node: source_ohm, circuit.out_node: load_ohm}


def tuning_frequency(result: Mapping) -> float:
    """The calibrated tank frequency, where the calculated tanks are resonant."""
    return float(result.get("f_tank_hz") or result["f0"])


def _split_rank(split: TankSplit) -> tuple[float, float, int, str]:
    """Smallest trimmer range, then best-centred fixed part, then fewer parts, then part number."""
    low, high = split.trimmer_range_f
    return (high - low, split.centring_f, len(split.fixed_parts_f), split.trimmer.part_name)


def _sizing_conditions(result: Mapping) -> tuple[LossModel, float, float]:
    """The design's own losses, the tank frequency and its angular frequency."""
    losses = loss_model(result, "bandpass", BuildConfig())
    frequency = tuning_frequency(result)
    return losses, frequency, TWO_PI * frequency


def tank_sizing_conditions(result: Mapping) -> tuple[float, float | None, float]:
    """``(omega, capacitor Q, Q reference frequency)`` that tank sizing uses for couplers."""
    losses, _frequency, omega = _sizing_conditions(result)
    return omega, losses.capacitor_q_for("CK1"), losses.reference_frequency_hz


@dataclass(frozen=True)
class EndLoading:
    """A tapped end's loading of its end tank (farads), and why it is held at its calculated
    values when no catalogued pair was found (``held_fixed``; no fit of the tank is then
    demonstrated)."""

    loading_f: tuple[float, float]
    held_fixed: str | None = None


def tapped_end_couplers(circuit: NamedCircuit) -> tuple[str, ...]:
    """The end couplers (``CIN``, ``COUT``) that are tapped in ``circuit``."""
    names = {element.name for element in circuit.elements}
    return tuple(
        coupler for coupler in END_COUPLERS.values() if tapped_series_name(coupler) in names
    )


@dataclass(frozen=True)
class _TankBase:
    """A tank's calculated target and the branches beside it other than its couplers."""

    name: str
    node: int
    target_s: float
    rest_low_s: float
    rest_high_s: float
    assumptions: tuple[tuple[str, str], ...]
    held_fixed: tuple[tuple[str, str], ...]
    reason_none: str | None


def _tank_base(
    node: int,
    circuit: NamedCircuit,
    capacitors: Mapping[str, ESeriesMatch],
    inductors: Mapping[str, InductorParts],
    policy: MatchPolicy,
    losses: LossModel,
    frequency: float,
    nodes: tuple[int, ...],
    ports: Mapping[int, float],
    tees: Mapping[str, tuple[float, float]],
    ends: Mapping[str, EndLoading] | None = None,
) -> _TankBase:
    """Tank ``node``'s target and the range of every branch beside it but its couplers.

    The couplers between resonators are left out of the sums (``coupler_loadings`` gives
    theirs), so ``size_tanks`` and ``TankFitModel`` add them the same way. Assumptions and
    held parts are listed in circuit order, a direct coupler's among them; a coupler in
    ``tees`` is a capacitor T of catalogued parts, with neither. A tapped end in ``ends``
    (``CIN``, ``COUT``) is left out the same way (its parts and the port form one branch,
    added as its loading); a series end stays in the sums, its part in series with its port.
    """
    ends = ends or {}
    omega = TWO_PI * frequency
    name = f"CT{node}"
    target = node_susceptance(circuit, node, frequency, nodes, ports)
    rest_low = rest_high = 0.0
    assumptions: list[tuple[str, str]] = []
    held_fixed: list[tuple[str, str]] = []
    for element in circuit.elements:
        if element.name == name or node not in (element.node1, element.node2):
            continue
        coupler = element.name.startswith("CK")
        if coupler and element.name in tees:
            continue
        end = end_coupler_of(element.name)
        if end is not None and end in ends:
            held = ends[end].held_fixed
            if held is not None and element.name == tapped_series_name(end):
                held_fixed.append((display_component_name(end), held))
            continue
        if element.kind == "L":
            low, high, assumption = _inductor_range(element, inductors[element.name], omega, losses)
        else:
            other = element.node2 if element.node1 == node else element.node1
            values = _capacitor_values(element, capacitors[element.name], policy)
            low, high = _capacitor_range(element, values, ports.get(other), omega, losses)
            assumption = values.assumption
            if values.held_fixed is not None:
                held_fixed.append((display_component_name(element.name), values.held_fixed))
        if not coupler:
            rest_low += low
            rest_high += high
        if assumption is not None:
            assumptions.append((display_component_name(element.name), assumption))
    # A tank below the smallest sourced value gets no part at all, a trimmer included.
    reason_none = (
        BELOW_SMALLEST_SOURCED_REASON
        if capacitors[name].status == BELOW_SMALLEST_SOURCED_STATUS
        else None
    )
    return _TankBase(
        name, node, target, rest_low, rest_high, tuple(assumptions), tuple(held_fixed), reason_none
    )


def _need(base: _TankBase, omega: float, low_f: float, high_f: float) -> tuple[float, float]:
    """A tank's need with its couplers loading it by ``low_f`` to ``high_f`` (farads).

    The one formula ``size_tanks`` and ``TankFitModel`` share, so both see the same need.
    """
    return (
        (base.target_s - base.rest_high_s - omega * high_f) / omega,
        (base.target_s - base.rest_low_s - omega * low_f) / omega,
    )


def coupler_loadings(
    node: int,
    circuit: NamedCircuit,
    capacitors: Mapping[str, ESeriesMatch],
    policy: MatchPolicy,
    losses: LossModel,
    omega: float,
    tees: Mapping[str, tuple[float, float]],
) -> list[tuple[float, float]]:
    """The loading (farads) of tank ``node``'s couplers between resonators, left then right.

    A T's is its diagonal term's range (``tees``); a direct part's its range through
    ``_capacitor_range``, as ``direct_coupler_loading`` gives it to the chain search.
    """
    loadings = []
    for index in (node - 1, node):
        name = f"CK{index}"
        if name in tees:
            loadings.append(tees[name])
            continue
        element = next((item for item in circuit.elements if item.name == name), None)
        if element is None:
            continue
        values = _capacitor_values(element, capacitors[name], policy)
        low, high = _capacitor_range(element, values, None, omega, losses)
        loadings.append((low / omega, high / omega))
    return loadings


class _FitIndex:
    """Whether any split fits a need: the existence test behind ``_best_split_for``.

    ``_best_split_for`` tries, for each trimmer, the trimmer alone and the fixed single part
    and pair best centred in the window the trimmer leaves. A part fits a window exactly when
    its largest distance from the window's middle is at most half the window, which is the
    score that choice minimizes, so the best-centred part fits whenever any part does. So a
    need has a fit exactly when, for some trimmer, the trimmer alone or some single part or
    ratio-limited pair lies inside its window. Only trimmer ranges that no other range
    contains matter (a wider range leaves a wider window), and the parts' intervals are held
    sorted, so each test is one search per trimmer range. The intervals are computed as
    ``_best_split_for`` computes them.
    """

    def __init__(
        self,
        frequency: float,
        q: float | None,
        reference_hz: float,
        policy: MatchPolicy,
        candidates: list[tuple[Fraction, Fraction]],
    ) -> None:
        omega = TWO_PI * frequency
        ranges = set()
        for trimmer in trimmer_parts():
            inductance, _assumed = series_inductance(trimmer)
            found = trimmer_range_f(trimmer, inductance, frequency, q, reference_hz)
            if found is not None:
                ranges.add(found)
        self.ranges = [
            (low, high)
            for low, high in ranges
            if not any(
                other != (low, high) and other[0] <= low and high <= other[1] for other in ranges
            )
        ]
        scale = _capacitor_admittance(1e-12, omega, q, reference_hz).imag / (omega * 1e-12)
        stray = policy.stray_capacitance_f
        parts = [
            (_farads(value), _farads(tolerance), tolerance_fraction(tolerance, value), value)
            for value, tolerance in candidates
        ]
        intervals = []
        for value, tolerance, fraction, _exact in parts:
            low, high = _tolerance_ends((value,), (tolerance,), (fraction,))
            intervals.append((scale * low, scale * high + stray))
        ratio = _exact_ratio(PAIR_RATIO_LIMIT)
        for index, (v1, t1, f1, exact_low) in enumerate(parts):
            for v2, t2, f2, exact_high in parts[index:]:
                if exact_high > exact_low * ratio:
                    break
                low, high = _tolerance_ends((v1, v2), (t1, t2), (f1, f2))
                intervals.append((scale * low, scale * high + 2 * stray))
        intervals.sort()
        self._lows = [low for low, _high in intervals]
        self._smallest_high = [0.0] * len(intervals)
        smallest = math.inf
        for index in range(len(intervals) - 1, -1, -1):
            smallest = min(smallest, intervals[index][1])
            self._smallest_high[index] = smallest

    def fits(self, need_low: float, need_high: float) -> bool:
        for range_low, range_high in self.ranges:
            window_low, window_high = need_high - range_high, need_low - range_low
            if window_low > window_high:
                continue
            if window_low <= 0.0 <= window_high:
                return True
            index = bisect_left(self._lows, window_low)
            if index < len(self._lows) and self._smallest_high[index] <= window_high:
                return True
        return False


def _exact_ratio(limit: float) -> Fraction:
    return Fraction(repr(float(limit)))


def direct_coupler_loading(
    result: dict, element: CircuitElement, match: ESeriesMatch, policy: MatchPolicy
) -> tuple[float, float, str | None]:
    """A direct coupler's loading of each tank beside it (farads) and why it is held, if so.

    As ``size_tanks`` counts it: its parts at both ends of their tolerance and the stray
    across a pair, or its calculated value at the assumed tolerance.
    """
    losses, _frequency, omega = _sizing_conditions(result)
    values = _capacitor_values(element, match, policy)
    low, high = _capacitor_range(element, values, None, omega, losses)
    return low / omega, high / omega, values.held_fixed


class TankFitModel:
    """Whether each tank keeps a fit when its couplers add a given loading.

    The joint coupler search (``coupler_chain``) asks it for every pair of options beside a
    tank. Every coupler between resonators is the search's to choose: each tank's need leaves
    them out, and ``fits`` adds their loading by the formula ``size_tanks`` uses
    (``_need``), so a fit here is a split there.
    """

    def __init__(
        self,
        result: dict,
        circuit: NamedCircuit,
        capacitors: Mapping[str, ESeriesMatch],
        inductors: Mapping[str, InductorParts],
        policy: MatchPolicy,
        eseries: str,
        variable_ends: tuple[str, ...] | None = None,
    ) -> None:
        """``variable_ends`` names the end couplers the search chooses (their loading is added
        by ``fits``, not held in the tank's base); by default the tapped ends. A series end
        named here is left out of its tank's base too, as the adjustable end offer asks."""
        losses, frequency, omega = _sizing_conditions(result)
        z0 = float(result["z0"])
        if variable_ends is None:
            variable_ends = tapped_end_couplers(circuit)
        ports = tank_ports(circuit, z0, z0)
        nodes = tank_nodes(result)
        self.omega = omega
        self.bases = [
            _tank_base(
                node,
                circuit,
                capacitors,
                inductors,
                policy,
                losses,
                frequency,
                nodes,
                ports,
                # Every coupler between resonators is the search's to choose: none is in the
                # base (its loading, held part or assumption); ``fits`` adds their loading.
                {
                    element.name: (0.0, 0.0)
                    for element in circuit.elements
                    if element.name.startswith("CK")
                },
                # So is a tapped end's pair; a series end stays in its tank's base.
                {end: EndLoading((0.0, 0.0)) for end in variable_ends},
            )
            for node in nodes
        ]
        self._index = _FitIndex(
            frequency,
            losses.capacitor_q_for("CT1"),
            losses.reference_frequency_hz,
            policy,
            eligible_parts_pf(policy, eseries),
        )

    def room_f(self, tank: int) -> float:
        """The most loading tank ``tank`` (0-based) can take and still need a positive part:
        the low end of its need with no variable coupler beside it (farads)."""
        base = self.bases[tank]
        return (base.target_s - base.rest_high_s) / self.omega

    def fits(self, tank: int, loading_low_f: float, loading_high_f: float) -> bool:
        """Whether tank ``tank`` (0-based) fits with ``(low, high)`` farads more beside it."""
        base = self.bases[tank]
        if base.reason_none is not None or base.held_fixed:
            return False
        return self._index.fits(*_need(base, self.omega, loading_low_f, loading_high_f))


def size_tanks(
    result: dict,
    circuit: NamedCircuit,
    capacitors: Mapping[str, ESeriesMatch],
    inductors: Mapping[str, InductorParts],
    policy: MatchPolicy,
    eseries: str,
    should_cancel: CancellationCheck | None = None,
    *,
    tees: Mapping[str, tuple[float, float]] | None = None,
    ends: Mapping[str, EndLoading] | None = None,
) -> dict[str, TankParts]:
    """Size every tank of a band-pass design (see the module docstring).

    The sizing rests on the design alone, so every output of a design shows the same
    split: its equal terminations, the losses of its resonator Q (``loss_model`` with no
    build settings), each inductor's first suggestion and the parts' own or assumed
    tolerances. A build's own ports, Q and inductor choice change only the settings it
    simulates. ``tees`` maps each coupler built as a capacitor T to its diagonal term's
    range (farads); every other coupler is its direct part. ``ends`` maps each tapped end
    (``CIN``, ``COUT``) to the loading of its chosen pair, or of its calculated values when no
    catalogued pair was found (held: no fit is then demonstrated). ``should_cancel`` is polled
    before each tank and each trimmer tried for it.
    """
    losses, frequency, _omega = _sizing_conditions(result)
    z0 = float(result["z0"])
    ports = tank_ports(circuit, z0, z0)
    reference = losses.reference_frequency_hz
    nodes = tank_nodes(result)
    ports_ohm = (ports[circuit.in_node], ports[circuit.out_node])
    # Every part the worst-case rule may choose, ascending, for the fixed part's search.
    candidates = eligible_parts_pf(policy, eseries)
    found: dict[tuple[float, float, float, float], list[_FixedOption]] = {}
    tanks: dict[str, TankParts] = {}
    for node in nodes:
        raise_if_cancelled(should_cancel)
        base = _tank_base(
            node,
            circuit,
            capacitors,
            inductors,
            policy,
            losses,
            frequency,
            nodes,
            ports,
            tees or {},
            ends,
        )
        omega = TWO_PI * frequency
        # The couplers' loadings, summed left then right, as the chain search sums them; a
        # tapped end's comes first at tank 1 and last at tank n, as in the chain.
        loadings = coupler_loadings(node, circuit, capacitors, policy, losses, omega, tees or {})
        for end, end_node in (("CIN", nodes[0]), ("COUT", nodes[-1])):
            if ends and end in ends and node == end_node:
                position = 0 if end == "CIN" else len(loadings)
                loadings.insert(position, ends[end].loading_f)
        need_low, need_high = _need(
            base,
            omega,
            sum(low for low, _high in loadings),
            sum(high for _low, high in loadings),
        )
        need = TankNeed(
            low_f=need_low,
            high_f=need_high,
            assumptions=base.assumptions,
            held_fixed=base.held_fixed,
        )
        q = losses.capacitor_q_for(base.name)
        fits = []
        for trimmer in () if base.reason_none else trimmer_parts():
            raise_if_cancelled(should_cancel)
            fits.append(
                _best_split_for(trimmer, need, frequency, q, reference, policy, candidates, found)
            )
        splits = sorted((split for split in fits if split is not None), key=_split_rank)
        tanks[base.name] = TankParts(
            name=base.name,
            node=node,
            tuning_frequency_hz=frequency,
            target_susceptance_s=base.target_s,
            need=need,
            ports_ohm=ports_ohm,
            splits=tuple(splits[:MAX_TANK_SPLITS]),
            reason_none=base.reason_none,
        )
    return tanks
