"""Bounded, evaluated response landmarks shared by build and plot reporting.

Mesh doubling detects missed structure; local optimization and bisection avoid
making measurements depend on how closely a grid happens to hit an extremum.
Convergence is numerical evidence on the finite window, not an interval proof.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

from .numeric import is_finite_real, require_positive_finite
from .plot_threshold_analysis import find_threshold_regions

GAIN_TOLERANCE_DB = 0.001
# A local maximum is a peak only if it stands this far above the lowest point between it
# and higher ground on either side (its prominence). A smaller bump is numerical noise: a
# rounding-step pair on a slope, or the solver's wobble at the bottom of a dip, which the
# peak nearest the center would otherwise be taken from.
PEAK_PROMINENCE_DB = GAIN_TOLERANCE_DB
FREQUENCY_TOLERANCE_FRACTION = 1e-5
MAX_REFINEMENT_PASSES = 4


@dataclass(frozen=True)
class RefinedResponse:
    """Evaluated landmarks and their convergence evidence."""

    frequencies: tuple[float, ...]
    response_db: tuple[float, ...]
    peak_db: float
    worst_db: float
    reference_frequency: float
    reference_db: float
    regions: tuple[tuple[float | None, float | None], ...]
    selected_region: int | None
    converged: bool
    evaluations: int
    # Where ``peak_db`` is (the highest gain inside the peak range, if one was given).
    peak_frequency: float | None = None
    # Whether the last two passes both found separate ranges, each at its own threshold, so a
    # split stands even when the result has not converged (true for a converged split).
    split_held: bool = False


def refine_crossing(
    response_fn: Callable[[float], float],
    low: float,
    high: float,
    threshold: float,
    tolerance_hz: float,
) -> float:
    """Bisect a bracket using evaluated dB, with a finite iteration budget."""
    if (
        not all(is_finite_real(f) and f > 0 for f in (low, high, tolerance_hz))
        or high <= low
        or not is_finite_real(threshold)
    ):
        raise ValueError("crossing bracket, threshold and tolerance must be finite and ordered")
    low_db = response_fn(low)
    high_db = response_fn(high)
    if not all(is_finite_real(value) for value in (low_db, high_db)):
        raise ValueError("crossing response must be finite")
    if low_db == threshold:
        return low
    if high_db == threshold:
        return high
    if (low_db >= threshold) == (high_db >= threshold):
        raise ValueError("evaluated response does not bracket the requested threshold")
    for _ in range(64):
        middle = low + (high - low) / 2
        if high - low <= tolerance_hz or middle in (low, high):
            return middle
        value = response_fn(middle)
        if not is_finite_real(value):
            raise ValueError("crossing response must be finite")
        if (value >= threshold) == (low_db >= threshold):
            low, low_db = middle, value
        else:
            high = middle
    return low + (high - low) / 2


def refine_extremum(
    fn: Callable[[float], float], low: float, high: float, sign: int, tol: float
) -> float:
    """Golden-section search within one sampled local-extremum bracket: the frequency of the
    maximum (``sign`` 1) or minimum (``sign`` -1) of ``fn`` between ``low`` and ``high``."""
    ratio = (math.sqrt(5) - 1) / 2
    left, right = high - ratio * (high - low), low + ratio * (high - low)
    yl, yr = sign * fn(left), sign * fn(right)
    for _ in range(48):
        if high - low <= tol:
            break
        if yl < yr:
            low, left, yl = left, right, yr
            right = low + ratio * (high - low)
            yr = sign * fn(right)
        else:
            high, right, yr = right, left, yl
            left = high - ratio * (high - low)
            yl = sign * fn(left)
    return left if yl >= yr else right


def _landmarks(fn, grid, passband, reference, scale, drop_db, peak_range=None):
    values = [fn(f) for f in grid]
    extra = []
    for i in range(1, len(grid) - 1):
        value, left, right = values[i], values[i - 1], values[i + 1]
        for sign in (1, -1):
            # Ignore numerical ripple on an essentially flat response.
            if sign * value >= max(sign * left, sign * right) and (
                sign * value - min(sign * left, sign * right) > 1e-7
            ):
                extra.append(refine_extremum(fn, grid[i - 1], grid[i + 1], sign, scale * 1e-7))
    grid = sorted(set(grid + extra))
    values = [fn(f) for f in grid]
    # The peak (and so the half-power threshold) is taken only inside ``peak_range``.
    candidates = [
        i for i, f in enumerate(grid) if peak_range is None or peak_range[0] <= f <= peak_range[1]
    ]

    # A peak is at least as high as its neighbours inside the range (without a range, on
    # the grid) and stands out from the noise.
    peaks = [
        candidates[position]
        for position in range(len(candidates))
        if (position == 0 or values[candidates[position]] >= values[candidates[position - 1]])
        and (
            position == len(candidates) - 1
            or values[candidates[position]] >= values[candidates[position + 1]]
        )
        and _prominence(values, candidates, position) >= PEAK_PROMINENCE_DB
    ]
    highest = max(candidates, key=values.__getitem__)
    peaks = peaks or [highest]
    peak_index = (
        min(peaks, key=lambda i: (abs(grid[i] - reference), -values[i]))
        if reference is not None
        else highest
    )
    threshold = values[peak_index] - drop_db
    sampled_regions = find_threshold_regions(grid, values, threshold)
    regions = []
    selected = None
    for index, region in enumerate(sampled_regions):
        start, end = region.start_index, region.end_index
        low = (
            None
            if start == 0
            else refine_crossing(fn, grid[start - 1], grid[start], threshold, scale * 1e-7)
        )
        high = (
            None
            if end == len(grid) - 1
            else refine_crossing(fn, grid[end], grid[end + 1], threshold, scale * 1e-7)
        )
        regions.append((low, high))
        if start <= peak_index <= end:
            selected = index
    return RefinedResponse(
        tuple(grid),
        tuple(values),
        values[highest],
        min(value for f, value in zip(grid, values) if passband[0] <= f <= passband[1]),
        grid[peak_index],
        values[peak_index],
        tuple(regions),
        selected,
        False,
        0,
        grid[highest],
    )


def _agrees(previous: RefinedResponse, current: RefinedResponse, scale: float) -> bool:
    if previous.selected_region != current.selected_region or len(previous.regions) != len(
        current.regions
    ):
        return False
    for a, b in zip(
        (previous.peak_db, previous.worst_db, previous.reference_db),
        (current.peak_db, current.worst_db, current.reference_db),
    ):
        if abs(a - b) > GAIN_TOLERANCE_DB:
            return False
    for previous_pair, current_pair in zip(previous.regions, current.regions):
        for a, b in zip(previous_pair, current_pair):
            if a is None or b is None:
                if a != b:
                    return False
            elif abs(a - b) > scale * FREQUENCY_TOLERANCE_FRACTION:
                return False
    return True


def refine_response(
    response_fn: Callable[[float], float],
    freqs: list[float],
    passband: tuple[float, float],
    *,
    reference_frequency: float | None = None,
    frequency_scale: float,
    drop_db: float = 10 * math.log10(2),
    max_passes: int = MAX_REFINEMENT_PASSES,
    peak_range: tuple[float, float] | None = None,
) -> RefinedResponse:
    """Refine landmarks until consecutive meshes agree or the budget expires.

    Frequencies and passband must be finite, positive, and ordered. The scale
    is requested bandwidth for BP, cutoff for LP/HP. Each pass bisects every
    initial-grid interval (at most four passes); extrema/crossings are further
    evaluated locally. Exact passband boundaries are always included. ``peak_range``
    limits where the peak (and so the half-power threshold) may be; the crossings are
    still found on the whole grid.
    """
    if (
        not isinstance(max_passes, int)
        or isinstance(max_passes, bool)
        or not 1 <= max_passes <= MAX_REFINEMENT_PASSES
    ):
        raise ValueError(f"max_passes must be an integer in [1, {MAX_REFINEMENT_PASSES}]")
    require_positive_finite(frequency_scale, "frequency_scale")
    require_positive_finite(drop_db, "drop_db")
    if (
        not isinstance(freqs, (list, tuple))
        or len(freqs) < 2
        or any(not is_finite_real(f) or f <= 0 for f in freqs)
        or any(b <= a for a, b in zip(freqs, freqs[1:]))
    ):
        raise ValueError("frequencies must be positive, finite and strictly increasing")
    if (
        not isinstance(passband, (list, tuple))
        or len(passband) != 2
        or not all(is_finite_real(f) and f > 0 for f in passband)
        or passband[1] <= passband[0]
    ):
        raise ValueError("passband must have positive finite ordered boundaries")
    if reference_frequency is not None and (
        not is_finite_real(reference_frequency) or reference_frequency <= 0
    ):
        raise ValueError("reference_frequency must be positive and finite")
    if peak_range is not None and (
        not isinstance(peak_range, (list, tuple))
        or len(peak_range) != 2
        or not all(is_finite_real(f) and f >= 0 for f in peak_range)
        or peak_range[1] <= peak_range[0]
    ):
        raise ValueError("peak_range must have finite ordered boundaries")

    cache: dict[float, float] = {}

    def evaluate(frequency: float) -> float:
        if frequency not in cache:
            value = response_fn(frequency)
            if not is_finite_real(value):
                raise ValueError("response refinement requires finite dB values")
            cache[frequency] = value
        return cache[frequency]

    if peak_range is not None:
        # Checked against, and cut to, the supplied frequencies before any anchor widens
        # them, so the peak is never taken outside the sweep.
        if peak_range[1] < freqs[0] or peak_range[0] > freqs[-1]:
            raise ValueError("peak_range must overlap the frequencies")
        peak_range = (max(peak_range[0], freqs[0]), min(peak_range[1], freqs[-1]))
    anchors = [*passband, *([reference_frequency] if reference_frequency else [])]
    anchors += list(peak_range or ())
    grid = sorted(set(freqs) | set(anchors))
    previous = last = None
    for _ in range(max_passes):
        current = _landmarks(
            evaluate, grid, passband, reference_frequency, frequency_scale, drop_db, peak_range
        )
        # An evaluation inside a reported range above -3 dB that is below the threshold
        # shows a dip the grid missed: it joins the grid, and the result has not converged.
        dips = _hidden_dips(current, cache, drop_db)
        if previous is not None and not dips and _agrees(previous, current, frequency_scale):
            return replace(
                current, converged=True, evaluations=len(cache), split_held=len(current.regions) > 1
            )
        last = previous
        previous = current
        grid = sorted(
            set(grid)
            | set(dips)
            | {a + (b - a) / 2 for a, b in zip(grid, grid[1:]) if a < a + (b - a) / 2 < b}
        )
    held = last is not None and len(last.regions) > 1 and len(current.regions) > 1
    return replace(current, evaluations=len(cache), split_held=held)


def _prominence(values: list[float], candidates: list[int], position: int) -> float:
    """How far the candidate at ``position`` stands above the lowest point between it and
    higher ground; the highest point of all stands above everything (infinite)."""
    value = values[candidates[position]]
    cols = []
    for step in (-1, 1):
        lowest = value
        other = position + step
        while 0 <= other < len(candidates) and values[candidates[other]] <= value:
            lowest = min(lowest, values[candidates[other]])
            other += step
        if 0 <= other < len(candidates):
            cols.append(lowest)
    return value - max(cols) if cols else math.inf


def _hidden_dips(current: RefinedResponse, cache: dict[float, float], drop_db: float) -> list:
    """Evaluated frequencies below the threshold that lie inside a reported region."""
    threshold = current.reference_db - drop_db
    return [
        f
        for f, value in cache.items()
        if value < threshold
        and any(
            (low is None or low < f) and (high is None or f < high) for low, high in current.regions
        )
    ]


# The slope check looks this many crossing tolerances to each side of a refined crossing.
SLOPE_CHECK_TOLERANCES = 100


def slope_falls_outward(
    response_fn: Callable[[float], float], crossing: float, level: float, side: str, step: float
) -> bool:
    """Whether the response falls through ``level`` going outward at ``crossing``.

    ``side`` is ``"low"`` (outward is down in frequency) or ``"high"``. The response must be
    below ``level`` a ``step`` (Hz) outside the crossing and at or above it a step inside.
    """
    if side not in ("low", "high"):
        raise ValueError("side must be 'low' or 'high'")
    outward = -step if side == "low" else step
    return response_fn(crossing + outward) < level <= response_fn(crossing - outward)


def outward_crossings(
    response_fn: Callable[[float], float],
    freqs: list[float],
    level: float,
    *,
    values: list[float] | None = None,
    tolerance_fraction: float = 1e-12,
) -> tuple[float, float]:
    """The lowest and highest crossings of ``level`` (dB), each bracketed on its skirt.

    The sweep's lowest and highest samples at or above ``level`` bracket the two crossings
    with their outer neighbours, so a dip below the level inside the band (a Chebyshev
    ripple trough, which a search outward from the centre would cross first, rising outward)
    is never taken for an edge. ``refine_crossing`` bisects each bracket to
    ``tolerance_fraction`` of its frequency, and the response must fall outward across the
    result (``slope_falls_outward``). ``values`` are the sweep's responses when the caller has
    them. A sweep that never reaches the level, or whose end samples are at or above it, has
    no skirt bracket; that, or a failed slope check, raises ``ValueError``.
    """
    if values is None:
        values = [response_fn(frequency) for frequency in freqs]
    if len(values) != len(freqs) or len(freqs) < 3:
        raise ValueError("the sweep needs at least three frequencies, each with its response")
    inside = [index for index, value in enumerate(values) if value >= level]
    if not inside or inside[0] == 0 or inside[-1] == len(freqs) - 1:
        raise ValueError("the response does not cross the level on both skirts of the sweep")
    first, last = inside[0], inside[-1]
    crossings = []
    for side, low, high in (
        ("low", freqs[first - 1], freqs[first]),
        ("high", freqs[last], freqs[last + 1]),
    ):
        tolerance = low * tolerance_fraction
        crossing = refine_crossing(response_fn, low, high, level, tolerance)
        step = SLOPE_CHECK_TOLERANCES * tolerance
        if not slope_falls_outward(response_fn, crossing, level, side, step):
            raise ValueError("the response does not fall outward through the level")
        crossings.append(crossing)
    return crossings[0], crossings[1]


def refine_minimum(
    response_fn: Callable[[float], float],
    low: float,
    high: float,
    *,
    points: int = 201,
) -> tuple[float, float]:
    """The lowest response over ``[low, high]`` and where it is, every local minimum refined.

    The band and its two ends are swept with ``points`` samples and refined by
    ``refine_response`` (mesh doubling plus a golden-section search of each local extremum),
    independently of any crossing search.
    """
    if not (is_finite_real(low) and is_finite_real(high) and 0 < low < high):
        raise ValueError("the band must have positive finite ordered edges")
    if isinstance(points, bool) or not isinstance(points, int) or points < 3:
        raise ValueError("points must be a whole number of at least 3")
    freqs = [low + (high - low) * index / (points - 1) for index in range(points)]
    freqs[-1] = high
    refined = refine_response(response_fn, freqs, (low, high), frequency_scale=high - low)
    return min(
        (value, frequency)
        for frequency, value in zip(refined.frequencies, refined.response_db)
        if low <= frequency <= high
    )
