"""An independent check of a calibrated Top-C band-pass response, gate by gate.

Deliberately independent of the product's validation helpers: a dense sweep of the exact
circuit, its own peak, -3 dB runs and interpolation. ``independent_response_check`` turns that
measurement into the response check's status: within the tested range (25% FBW) each
design's own gates decide between ``validated`` and ``not_confirmed`` with the failed checks;
above it the shape is not checked (``outside_tested_range``).

The band-pass matrix of ``tests/test_netlist_simulation.py`` asserts every cell against it,
and the ``response_check`` values of ``tests/fixtures/buildable_matrix_expectations.json``
come from ``expected_response_check``.
"""

from __future__ import annotations

import math

from filter_lib.bandpass.transfer import (
    chebyshev_3db_deviation,
    frequency_from_deviation,
    magnitude_db,
)
from filter_lib.shared.netlist_simulation import solve_s21

STOPBAND_SAMPLE_ERROR_LIMIT_DB = 8.0
EDGE_ERROR_LIMIT_REL = 1e-3
PASSBAND_SHAPE_ERROR_LIMIT_DB = 0.30
CHEBYSHEV_RIPPLE_ALLOWANCE_DB = 0.20
# The tested range: the gates decide up to and including 25% FBW.
TESTED_FBW_MAX = 0.25


def independent_top_c_netlist(result: dict) -> tuple[int, list, int, int]:
    """The Top-C circuit of ``result`` as solver branches, built without the product builder.

    Tanks are nodes 1 to n (capacitor and inductor to ground), couplers join neighbours. Each
    end is a series capacitor from its port node (n + 1 at the input, n + 2 at the output) to
    the end tank, or, when the result carries the end's tap capacitor (``c_tap_in``,
    ``c_tap_out``), a tapped divider: the port node is the tap, the series part runs from it to
    the end tank and the tap part from it to ground.
    """
    n = result["n_resonators"]
    branches: list = []
    for node, capacitance in enumerate(result["c_tank"], start=1):
        branches.append((node, 0, "C", capacitance))
        branches.append((node, 0, "L", result["L_resonant"]))
    for node, capacitance in enumerate(result["c_coupling"], start=1):
        branches.append((node, node + 1, "C", capacitance))
    source, load = n + 1, n + 2
    for port, tank, series_key, tap_key in (
        (source, 1, "c_end_in", "c_tap_in"),
        (load, n, "c_end_out", "c_tap_out"),
    ):
        branches.append((port, tank, "C", result[series_key]))
        if result.get(tap_key) is not None:
            branches.append((port, 0, "C", result[tap_key]))
    return n + 2, branches, source, load


def check_tapped_divider(result: dict) -> bool:
    """Each tapped end of ``result`` against spec section 7's closed form, by hand: its
    conductance gives the external Q and it supplies half the end node (``True`` when it
    holds; a series end passes)."""
    omega = 2.0 * math.pi * result["f_tank_hz"]
    resistance, inductance = result["z0"], result["L_resonant"]
    c_node = 1.0 / (omega * omega * inductance)
    h = 1.0 / (omega * resistance)
    for series_key, tap_key, qe_key in (
        ("c_end_in", "c_tap_in", "qe_in"),
        ("c_end_out", "c_tap_out", "qe_out"),
    ):
        if result.get(tap_key) is None:
            continue
        a, b = result[series_key], result[tap_key]
        s = a + b
        conductance = (a * a / (h * h + s * s)) / resistance
        shunt = a - a * a * s / (h * h + s * s)
        rp = result[qe_key] * omega * inductance
        if not (
            math.isclose(conductance * rp, 1.0, rel_tol=1e-9)
            and math.isclose(shunt, c_node / 2, rel_tol=1e-9)
        ):
            return False
    return True


def independent_top_c_validation(
    result: dict, f0: float, bw: float, *, points: int = 2001, level_db: float | None = None
) -> dict:
    """Dense verifier deliberately independent of production validation helpers.

    ``level_db`` is a band preset's passband level (absolute dB): the verifier then also
    measures the lowest and highest crossings of it, the preset's edge gate.
    """
    deltas = [-4.0 + 8.0 * index / (points - 1) for index in range(points)]
    freqs = [frequency_from_deviation(delta, f0, bw) for delta in deltas]
    n_nodes, branches, in_node, out_node = independent_top_c_netlist(result)
    mags = solve_s21(n_nodes, branches, result["z0"], result["z0"], in_node, out_node, freqs)

    local_maxima = [
        index
        for index, value in enumerate(mags)
        if (index == 0 or value >= mags[index - 1])
        and (index == len(mags) - 1 or value >= mags[index + 1])
    ]
    center_index = min(
        local_maxima,
        key=lambda index: (abs(freqs[index] - f0), -mags[index]),
    )
    peak = mags[center_index]
    threshold = peak / math.sqrt(2.0)

    runs: list[tuple[int, int]] = []
    index = 0
    while index < len(mags):
        if mags[index] < threshold:
            index += 1
            continue
        start = index
        while index + 1 < len(mags) and mags[index + 1] >= threshold:
            index += 1
        runs.append((start, index))
        index += 1
    selected_start, selected_end = next(run for run in runs if run[0] <= center_index <= run[1])

    def interpolate(outside: int, inside: int) -> float:
        fraction = (threshold - mags[outside]) / (mags[inside] - mags[outside])
        return freqs[outside] + fraction * (freqs[inside] - freqs[outside])

    measured_low = interpolate(selected_start - 1, selected_start)
    measured_high = interpolate(selected_end + 1, selected_end)
    first_start, last_end = runs[0][0], runs[-1][1]
    outer_low = freqs[0] if first_start == 0 else interpolate(first_start - 1, first_start)
    outer_high = freqs[-1] if last_end == len(freqs) - 1 else interpolate(last_end + 1, last_end)

    normalized_db = [20.0 * math.log10(mag / peak) for mag in mags]
    ripple_limit = 1.0
    ripple_db = result.get("ripple_db") or 0.5
    if result["filter_type"] == "chebyshev":
        ripple_limit = 1.0 / chebyshev_3db_deviation(result["n_resonators"], ripple_db)
    passband_errors = [
        abs(
            actual_db
            - magnitude_db(
                freq,
                f0,
                bw,
                result["n_resonators"],
                result["filter_type"],
                ripple_db,
            )
        )
        for freq, delta, actual_db in zip(freqs, deltas, normalized_db)
        if abs(delta) <= 1.0 + 1e-12
    ]
    ripple_samples = [
        actual_db
        for delta, actual_db in zip(deltas, normalized_db)
        if abs(delta) <= ripple_limit + 1e-12
    ]
    if result["filter_type"] == "chebyshev":
        ripple_samples = _ripple_band_extremes(result, f0, bw, ripple_db, freqs, deltas, peak)
    stopband_samples = {}
    for delta in (-2.0, -1.5, 1.5, 2.0):
        sample_index = round((delta + 4.0) * (points - 1) / 8.0)
        actual_db = normalized_db[sample_index]
        ideal_db = magnitude_db(
            freqs[sample_index],
            f0,
            bw,
            result["n_resonators"],
            result["filter_type"],
            ripple_db,
        )
        stopband_samples[f"{delta:+g}"] = (actual_db, ideal_db)

    level_crossings = None
    if level_db is not None:
        absolute_db = [20.0 * math.log10(mag) for mag in mags]
        above = [index for index, value in enumerate(absolute_db) if value >= level_db]

        def crossing(outside: int, inside: int) -> float:
            fraction = (level_db - absolute_db[outside]) / (
                absolute_db[inside] - absolute_db[outside]
            )
            return freqs[outside] + fraction * (freqs[inside] - freqs[outside])

        level_crossings = (crossing(above[0] - 1, above[0]), crossing(above[-1] + 1, above[-1]))

    return {
        "f_low": measured_low,
        "f_high": measured_high,
        "outer_f_low": outer_low,
        "outer_f_high": outer_high,
        "connected_region_count": len(runs),
        "max_passband_shape_error_db": max(passband_errors),
        "measured_ripple_db": max(ripple_samples) - min(ripple_samples),
        "stopband_samples": stopband_samples,
        "level_crossings": level_crossings,
    }


def _golden_extreme(fn, low: float, high: float, sign: float) -> float:
    """The largest (``sign`` 1) or smallest (``sign`` -1) value of ``fn`` on [low, high]."""
    ratio = (math.sqrt(5.0) - 1.0) / 2.0
    left, right = high - ratio * (high - low), low + ratio * (high - low)
    at_left, at_right = sign * fn(left), sign * fn(right)
    for _ in range(60):
        if at_left > at_right:
            high, right, at_right = right, left, at_left
            left = high - ratio * (high - low)
            at_left = sign * fn(left)
        else:
            low, left, at_left = left, right, at_right
            right = low + ratio * (high - low)
            at_right = sign * fn(right)
    return sign * max(at_left, at_right)


def _ripple_band_extremes(
    result: dict, f0: float, bw: float, ripple_db: float, freqs, deltas, peak: float
) -> list[float]:
    """The ripple band's normalized responses: its two edges, the sweep strictly between them, and
    every local peak and trough refined by golden section.

    The edges come from the closed form (equal-ripple edge 1/cosh(acosh(1/eps)/n) of the
    -3 dB deviation) and the positive root of f^2 - delta*bw*f - f0^2 = 0; the response is
    lowest there and highest at its peaks, which seldom fall on the sweep.
    """
    n_nodes, branches, in_node, out_node = independent_top_c_netlist(result)

    def gain_db(frequency: float) -> float:
        (mag,) = solve_s21(
            n_nodes, branches, result["z0"], result["z0"], in_node, out_node, [frequency]
        )
        return 20.0 * math.log10(mag / peak)

    # expm1 keeps eps exact for a tiny ripple (10**(r/10) - 1 rounds to zero below ~1e-16 dB).
    epsilon = math.sqrt(math.expm1(ripple_db * math.log(10.0) / 10.0))
    edge = 1.0 / math.cosh(math.acosh(1.0 / epsilon) / result["n_resonators"])
    edge_freqs = []
    for side in (-1.0, 1.0):
        half = side * edge * bw / 2.0
        edge_freqs.append(half + math.sqrt(half * half + f0 * f0))
    inside = [freq for freq, delta in zip(freqs, deltas) if abs(delta) < edge]
    band = [edge_freqs[0], *inside, edge_freqs[1]]
    mags = solve_s21(n_nodes, branches, result["z0"], result["z0"], in_node, out_node, band)
    values = [20.0 * math.log10(mag / peak) for mag in mags]
    samples = list(values)
    for index in range(1, len(band) - 1):
        for sign in (1.0, -1.0):
            here = sign * values[index]
            if here >= sign * values[index - 1] and here >= sign * values[index + 1]:
                samples.append(_golden_extreme(gain_db, band[index - 1], band[index + 1], sign))
    return samples


def independent_response_check(
    result: dict, f0: float, bw: float, independent: dict
) -> tuple[str, list[str]]:
    """The status and failed checks the independent measurement gives.

    Within the tested range each failed gate is listed (one passband or matching outer edges,
    then the passband shape, the Chebyshev ripple and the near-stopband samples) and any
    failure makes the design ``not_confirmed``. Above it the shape is not checked: only the
    one-passband gate, a direct observation of the circuit, can still fail.
    """
    failed = []
    if independent["connected_region_count"] != 1:
        failed.append("single_passband")
    elif (
        max(
            abs(independent["outer_f_low"] / result["f_low"] - 1.0),
            abs(independent["outer_f_high"] / result["f_high"] - 1.0),
        )
        > EDGE_ERROR_LIMIT_REL
    ):
        failed.append("outer_edges")
    if bw / f0 > TESTED_FBW_MAX:
        return "outside_tested_range", failed
    if independent["max_passband_shape_error_db"] > PASSBAND_SHAPE_ERROR_LIMIT_DB:
        failed.append("passband_shape")
    if (
        result["filter_type"] == "chebyshev"
        and independent["measured_ripple_db"] > result["ripple_db"] + CHEBYSHEV_RIPPLE_ALLOWANCE_DB
    ):
        failed.append("ripple")
    stopband_error = max(
        abs(actual_db - ideal_db)
        for actual_db, ideal_db in independent["stopband_samples"].values()
    )
    if stopband_error > STOPBAND_SAMPLE_ERROR_LIMIT_DB:
        failed.append("near_stopband")
    return ("not_confirmed" if failed else "validated"), failed


# Two independent measurements of a figure agree to about 1e-12 dB, so a verdict is only
# meaningful when the figure is farther than this from its limit.
LIMIT_MARGIN_DB = 1e-6


def closest_limit_margin_db(result: dict, independent: dict) -> float:
    """How far (dB) the measured figure nearest its limit is from it: shape, ripple or the
    near-stopband samples. A verdict closer than ``LIMIT_MARGIN_DB`` is decided by rounding."""
    stopband_error = max(
        abs(actual_db - ideal_db)
        for actual_db, ideal_db in independent["stopband_samples"].values()
    )
    margins = [
        abs(independent["max_passband_shape_error_db"] - PASSBAND_SHAPE_ERROR_LIMIT_DB),
        abs(stopband_error - STOPBAND_SAMPLE_ERROR_LIMIT_DB),
    ]
    if result["filter_type"] == "chebyshev":
        limit = result["ripple_db"] + CHEBYSHEV_RIPPLE_ALLOWANCE_DB
        margins.append(abs(independent["measured_ripple_db"] - limit))
    return min(margins)


def expected_response_check(result: dict) -> dict:
    """The response check a calculated band-pass design should report, from this oracle.

    A band preset is judged about its calculated half-power landmarks, and its edge gate is
    the crossings of its passband level on their calibration targets; a hand-entered design
    about its requested centre and -3 dB bandwidth. Both edge gates are asserted here,
    because the product rejects a design that misses them.
    """
    preset = result.get("band_preset")
    level_db = None if preset is None else -preset["passband_limit_db"]
    f0, bw = result["f0"], result["bw"]
    independent = independent_top_c_validation(result, f0, bw, level_db=level_db)
    if preset is None:
        crossings = (independent["f_low"], independent["f_high"])
        targets = (result["f_low"], result["f_high"])
    else:
        crossings, targets = independent["level_crossings"], preset["remedy"]["targets_hz"]
    for measured, target in zip(crossings, targets):
        assert abs(measured / target - 1.0) <= EDGE_ERROR_LIMIT_REL, (measured, target)
    status, failed_checks = independent_response_check(result, f0, bw, independent)
    return {"status": status, "failed_checks": failed_checks}
