"""An independent design and check of band-preset filters, for the acceptance expectations.

Written from the rules of the spec (section 14) and plan decision PD3, not from the product's
preset code, so the expected outcomes can be fixed before that code runs:

- the mask is the band plus 10 % of its width on each side;
- the passband limit A is the ripple for Chebyshev and 0.5 dB for Butterworth and Bessel;
- a ladder's cutoff: Chebyshev puts the ripple edge on the mask edge; Butterworth uses
  x = (10^(A/10) - 1)^(1/(2n)); Bessel the root of its normalized response at -A dB, found here
  by bisection on an independently written Bessel polynomial;
- a band-pass design places the two outermost crossings of -A dB on the targets (the mask
  edges, or the widened targets of remedy 4a) by two nested bracketed root searches, one for
  the tank frequency and one for the prototype bandwidth;
- containment is the lowest gain over the whole mask, from a dense sweep with every local
  minimum refined, at least -A - 0.001 dB;
- remedy 4a widens the target span by 5 % steps up to 40 %; remedy 4b (Chebyshev only) lowers
  the internal ripple by 2.5 % of the requested ripple down to 75 %, from the original span.

The band-pass circuit comes from the raw Top-C synthesis and the nodal solver, which the
maintained netlist tests already check against independent circuits.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path

from filter_lib.bandpass.g_values import get_g_values
from filter_lib.bandpass.top_c_synthesis import _synthesize_top_c_raw
from filter_lib.shared.netlist_builders import build_bandpass_top_c_netlist
from filter_lib.shared.nodal_solver import solve_transducer_power_gain

EVIDENCE_PAGE = (
    Path(__file__).resolve().parents[1] / "docs" / "component-data-sources-band-edges.md"
)
_BAND_ROW = re.compile(
    r"^\| `(?P<name>[^`]+)` \| (?P<rule>[^|]+) \| (?P<low>[0-9.]+)–(?P<high>[0-9.]+) "
    r"(?P<unit>kHz|MHz) \| (?P<mask_low>[0-9.]+)–(?P<mask_high>[0-9.]+) (?P<mask_unit>kHz|MHz) \|",
    re.M,
)
_SCALE = {"kHz": 10**3, "MHz": 10**6}
MARGIN_FRACTION = 0.1
BUTTERWORTH_BESSEL_LIMIT_DB = 0.5
CONTAINMENT_ALLOWANCE_DB = 0.001
WIDENING_STEPS = [0.05 * k for k in range(1, 9)]  # 5 % .. 40 %
RIPPLE_STEPS = [1 - 0.025 * k for k in range(1, 11)]  # 97.5 % .. 75 %
HALF_POWER_DB = 10 * math.log10(2)


def evidence_bands() -> dict[str, dict]:
    """Every preset row of the evidence page's band table: name, rule, band and mask (Hz)."""
    bands = {}
    for row in _BAND_ROW.finditer(EVIDENCE_PAGE.read_text(encoding="utf-8")):
        scale, mask_scale = _SCALE[row["unit"]], _SCALE[row["mask_unit"]]
        bands[row["name"]] = {
            "rule": row["rule"].strip(),
            "band_hz": (Fraction(row["low"]) * scale, Fraction(row["high"]) * scale),
            "mask_hz": (
                Fraction(row["mask_low"]) * mask_scale,
                Fraction(row["mask_high"]) * mask_scale,
            ),
        }
    return bands


def band_edges(name: str) -> tuple[float, float]:
    low, high = evidence_bands()[name]["band_hz"]
    return float(low), float(high)


def mask(low_hz: float, high_hz: float) -> tuple[float, float]:
    width = high_hz - low_hz
    return low_hz - MARGIN_FRACTION * width, high_hz + MARGIN_FRACTION * width


def passband_limit_db(filter_type: str, ripple_db: float | None) -> float:
    return ripple_db if filter_type == "chebyshev" else BUTTERWORTH_BESSEL_LIMIT_DB


# --- Ladders -----------------------------------------------------------------------------


def _bessel_poly(n: int) -> list[int]:
    """Reverse Bessel polynomial coefficients a_k of s^k (a_0 first)."""
    return [
        math.factorial(2 * n - k) // (2 ** (n - k) * math.factorial(k) * math.factorial(n - k))
        for k in range(n + 1)
    ]


def _bessel_gain_db(w: float, n: int, w3: float) -> float:
    """Lowpass Bessel |H(j w w3)| in dB, the delay-normalized polynomial scaled by w3."""
    a = _bessel_poly(n)
    s = 1j * w * w3
    value = sum(coef * s**k for k, coef in enumerate(a))
    return 20 * math.log10(a[0] / abs(value))


def _bisect(fn, low, high, iterations=200):
    f_low = fn(low)
    for _ in range(iterations):
        middle = (low + high) / 2
        if middle in (low, high):
            break
        if (fn(middle) > 0) == (f_low > 0):
            low, f_low = middle, fn(middle)
        else:
            high = middle
    return (low + high) / 2


def bessel_3db_scale(n: int) -> float:
    """The frequency where the delay-normalized Bessel polynomial is -3.0103 dB."""
    return _bisect(lambda w: _bessel_gain_db(w, n, 1.0) + HALF_POWER_DB, 1e-6, 50.0)


def level_ratio(filter_type: str, n: int, limit_db: float) -> float:
    """x: where a -3 dB-normalized lowpass of this family is at -limit_db (x < 1)."""
    if filter_type == "butterworth":
        return (10 ** (limit_db / 10) - 1) ** (1 / (2 * n))
    if filter_type == "bessel":
        w3 = bessel_3db_scale(n)
        return _bisect(lambda w: _bessel_gain_db(w, n, w3) + limit_db, 1e-9, 1.0)
    raise ValueError(filter_type)


def ladder_cutoff(category: str, filter_type: str, n: int, mask_hz, limit_db: float) -> float:
    low, high = mask_hz
    if filter_type == "chebyshev":
        return high if category == "lowpass" else low
    x = level_ratio(filter_type, n, limit_db)
    return high / x if category == "lowpass" else low * x


# --- Band-pass -----------------------------------------------------------------------------


@dataclass
class Circuit:
    raw: dict

    def gains_db(self, freqs: list[float]) -> list[float]:
        """Transducer gain in dB (0 dB is full power) of the exact circuit."""
        n_nodes, branches, i, o = build_bandpass_top_c_netlist(self.raw)
        z0 = self.raw["z0"]
        return [
            10 * math.log10(g) if g > 0 else -400.0
            for g in solve_transducer_power_gain(n_nodes, branches, z0, z0, i, o, freqs)
        ]

    def gain_db(self, f: float) -> float:
        return self.gains_db([f])[0]


def _outermost_crossings(circuit: Circuit, center: float, half_span: float, level: float):
    """The lowest and highest crossings of ``level`` (dB) on a dense sweep, bisected."""
    points = 2401
    freqs = [center * math.exp(half_span * (2 * k / (points - 1) - 1)) for k in range(points)]
    gains = circuit.gains_db(freqs)
    inside = [k for k, g in enumerate(gains) if g >= level]
    if not inside or inside[0] == 0 or inside[-1] == points - 1:
        return None

    def refine(a, b):
        ga = circuit.gain_db(a) - level
        for _ in range(120):
            m = math.sqrt(a * b)
            if m in (a, b) or b / a - 1 < 1e-15:
                break
            gm = circuit.gain_db(m) - level
            if (gm >= 0) == (ga >= 0):
                a, ga = m, gm
            else:
                b = m
        return math.sqrt(a * b)

    k_low, k_high = inside[0], inside[-1]
    return refine(freqs[k_low - 1], freqs[k_low]), refine(freqs[k_high], freqs[k_high + 1])


def _root(fn, x0, x1, tol=1e-14, iterations=200):
    """A bracketed root of fn in log space: expand to a sign change, then Illinois."""
    a, b = x0, x1
    fa, fb = fn(a), fn(b)
    grow = 0
    while (fa > 0) == (fb > 0):
        grow += 1
        if grow > 60:
            raise ValueError("no bracket")
        width = b - a
        if abs(fa) < abs(fb):
            a -= width
            fa = fn(a)
        else:
            b += width
            fb = fn(b)
    side = 0
    for _ in range(iterations):
        c = (a * fb - b * fa) / (fb - fa)
        fc = fn(c)
        if abs(b - a) < tol or fc == 0:
            return c
        if (fc > 0) == (fb > 0):
            b, fb = c, fc
            if side == -1:
                fa /= 2
            side = -1
        else:
            a, fa = c, fc
            if side == 1:
                fb /= 2
            side = 1
    return (a + b) / 2


@dataclass
class BandpassDesign:
    raw: dict
    crossings: tuple[float, float]
    targets: tuple[float, float]
    min_gain_db: float
    min_gain_hz: float


def _design_to_targets(targets, level, n, g_values, z0, fbw_guess, z_res=None, l_res=None):
    t_low, t_high = targets
    center = math.sqrt(t_low * t_high)
    log_span_target = math.log(t_high / t_low)

    def build(log_tank, log_fbw):
        return Circuit(
            _synthesize_top_c_raw(
                math.exp(log_tank), math.exp(log_fbw), z0, n, g_values, z_res, l_res
            )
        )

    def crossings_for(log_tank, log_fbw):
        circuit = build(log_tank, log_fbw)
        found = _outermost_crossings(
            circuit, center, 3 * math.exp(log_fbw) + log_span_target, level
        )
        if found is None:
            raise ValueError("no crossings")
        return circuit, found

    def centered_tank(log_fbw):
        def center_error(log_tank):
            _c, (lo, hi) = crossings_for(log_tank, log_fbw)
            return 0.5 * math.log(lo * hi) - math.log(center)

        return _root(center_error, math.log(center) - 1e-3, math.log(center) + 1e-3)

    def span_error(log_fbw):
        log_tank = centered_tank(log_fbw)
        _c, (lo, hi) = crossings_for(log_tank, log_fbw)
        return math.log(hi / lo) - log_span_target

    log_fbw = _root(span_error, math.log(fbw_guess) - 0.02, math.log(fbw_guess) + 0.02)
    log_tank = centered_tank(log_fbw)
    circuit, found = crossings_for(log_tank, log_fbw)
    return circuit, found


def minimum_over(circuit: Circuit, low: float, high: float) -> tuple[float, float]:
    """The lowest gain over [low, high]: dense sweep, then each local minimum by golden search."""
    points = 4001
    freqs = [low + (high - low) * k / (points - 1) for k in range(points)]
    gains = circuit.gains_db(freqs)
    best = min(zip(gains, freqs))
    ratio = (math.sqrt(5) - 1) / 2
    for k in range(1, points - 1):
        if gains[k] <= gains[k - 1] and gains[k] <= gains[k + 1]:
            a, b = freqs[k - 1], freqs[k + 1]
            for _ in range(80):
                c, d = b - ratio * (b - a), a + ratio * (b - a)
                if circuit.gain_db(c) < circuit.gain_db(d):
                    b = d
                else:
                    a = c
            f = (a + b) / 2
            best = min(best, (circuit.gain_db(f), f))
    return best


def half_power_edges(circuit: Circuit, center: float, half_span: float) -> tuple[float, float]:
    """The outermost -3.0103 dB crossings relative to the local peak nearest the centre."""
    points = 2401
    freqs = [center * math.exp(half_span * (2 * k / (points - 1) - 1)) for k in range(points)]
    gains = circuit.gains_db(freqs)
    peaks = [
        k for k in range(1, points - 1) if gains[k] >= gains[k - 1] and gains[k] >= gains[k + 1]
    ]
    k = min(peaks, key=lambda i: (abs(math.log(freqs[i] / center)), -gains[i]))
    a, b = freqs[k - 1], freqs[k + 1]
    ratio = (math.sqrt(5) - 1) / 2
    for _ in range(80):
        c, d = b - ratio * (b - a), a + ratio * (b - a)
        if circuit.gain_db(c) > circuit.gain_db(d):
            b = d
        else:
            a = c
    peak = circuit.gain_db((a + b) / 2)
    found = _outermost_crossings(circuit, center, half_span, peak - HALF_POWER_DB)
    return found


def prototype_fbw_estimate(filter_type, n, ripple_db, mask_hz, limit_db):
    """The half-power FBW the prototype scaling gives (spec section 14, step 1)."""
    low, high = mask_hz
    ripple_fbw = (high - low) / math.sqrt(low * high)
    if filter_type == "chebyshev":
        eps = math.sqrt(10 ** (ripple_db / 10) - 1)
        return ripple_fbw * math.cosh(math.acosh(1 / eps) / n)
    return ripple_fbw / level_ratio(filter_type, n, limit_db)


@dataclass
class BandpassOutcome:
    containment: str
    remedy: str
    step: int
    internal_ripple_db: float | None
    design: BandpassDesign | None
    half_power_hz: tuple[float, float] | None
    calibrations: int
    trials: list


def design_bandpass(filter_type, n, ripple_db, mask_hz, z0=50.0) -> BandpassOutcome:
    limit = passband_limit_db(filter_type, ripple_db)
    level = -limit
    low, high = mask_hz
    center = math.sqrt(low * high)
    trials = []

    def attempt(targets, internal_ripple):
        g = get_g_values(filter_type, n, internal_ripple if filter_type == "chebyshev" else 0.1)
        span_fbw = (targets[1] - targets[0]) / math.sqrt(targets[0] * targets[1])
        guess = (
            span_fbw
            if filter_type == "chebyshev"
            else span_fbw / level_ratio(filter_type, n, limit)
        )
        circuit, found = _design_to_targets(targets, level, n, g, z0, guess)
        gmin, fmin = minimum_over(circuit, low, high)
        design = BandpassDesign(circuit.raw, found, targets, gmin, fmin)
        trials.append((targets, internal_ripple, gmin, fmin))
        return design, gmin >= level - CONTAINMENT_ALLOWANCE_DB

    def finish(design, containment, remedy, step, internal):
        fbw = design.raw["fbw_synth"]
        edges = half_power_edges(Circuit(design.raw), center, 4 * fbw + math.log(high / low))
        return BandpassOutcome(
            containment, remedy, step, internal, design, edges, len(trials), trials
        )

    original = (low, high)
    design, met = attempt(original, ripple_db)
    if met:
        return finish(design, "mask_met", "none", 0, None)
    # When every trial misses, the trial with the highest lowest gain is the design.
    best = (design, "none", 0, None)
    for step, widening in enumerate(WIDENING_STEPS, 1):
        span = (high - low) * (1 + widening)
        # Geometric centre kept: t_low * t_high = low * high, t_high - t_low = span.
        t_high = span / 2 + math.sqrt(span**2 / 4 + low * high)
        targets = (low * high / t_high, t_high)
        design, met = attempt(targets, ripple_db)
        if met:
            return finish(design, "mask_met", "edge_headroom", step, None)
        if design.min_gain_db > best[0].min_gain_db:
            best = (design, "edge_headroom", step, None)
    if filter_type == "chebyshev":
        for step, fraction in enumerate(RIPPLE_STEPS, 1):
            internal = ripple_db * fraction
            design, met = attempt(original, internal)
            if met:
                return finish(design, "mask_met", "internal_ripple", step, internal)
            if design.min_gain_db > best[0].min_gain_db:
                best = (design, "internal_ripple", step, internal)
    return finish(best[0], "mask_missed", *best[1:])


# --- Expected outcomes of the acceptance-matrix cells ---------------------------------------
#
# The design fields come from this oracle. A preset cell's parts come from the part
# selectors of phases 2 and 3 (which tests/test_capacitor_interval_choice.py and
# tests/test_inductor_family_coverage.py hold equal to the capacitor brute force and the
# inductor evidence screen), applied to the oracle's calculated values through
# ``resolve_parts_for``: the preset changes only the values the parts are chosen for.

FAMILIES = {"ch": "chebyshev", "bw": "butterworth", "bs": "bessel"}
CATEGORIES = {"lp": "lowpass", "hp": "highpass", "bp": "bandpass"}
CAPACITOR_REASONS = ("below the smallest sourced value (0.5 pF)", "below 1 pF")


def parse_cell(argv: list[str]) -> tuple[str, str, str, str, int, float | None]:
    """``(category, family, topology, band, order, ripple)`` of a preset cell's command."""
    category = CATEGORIES[argv[0]]
    family = FAMILIES[argv[1]]
    band = argv[argv.index("--band") + 1]
    order = int(argv[argv.index("-n") + 1])
    ripple = float(argv[argv.index("-r") + 1]) if "-r" in argv else None
    return category, family, argv[2], band, order, ripple


def _inductor_value(component: dict, limit_text: dict[str, str]) -> dict:
    record = component["inductor_suggestions"]
    kinds = {kind["kind"]: kind for kind in record["kinds"]}
    value = {"target_nh": round(component["value_henries"] * 1e9, 6)}
    best = record["best"]
    shown = kinds[best["kind"]]["suggestions"] if best else []
    value["default"] = (
        None
        if best is None
        else {"kind": best["kind"], "part": shown[best["rank"] - 1]["part_name"]}
    )
    for kind in ("toroid", "air-coil", "chip"):
        group = kinds[kind]
        if group["suggestions"]:
            value[kind] = {"part": group["suggestions"][0]["part_name"]}
            continue
        failed = [limit for limit, text in limit_text.items() if text in group["reason_none"]]
        value[kind] = {"none": True, **({"failed_limits": failed} if failed else {})}
    return value


def _capacitor_value(component: dict, held_fixed: list[str] | None = None) -> dict:
    match = component["standard_match"]
    value: dict = {"target_pf": round(component["value_farads"] * 1e12, 6)}
    if match["selected"] is None:
        warnings = " ".join(match["warnings"])
        value["part"] = None
        value["reason"] = next(text for text in CAPACITOR_REASONS if text in warnings)
        fallback = match["fallback_tolerance_farads"]
        value["fallback_tolerance_pf"] = None if fallback is None else round(fallback * 1e12, 9)
    else:
        parts = match["selected"]["components"]
        value["parts_pf"] = [round(part["value_farads"] * 1e12, 9) for part in parts]
        value["tolerances_pf"] = [round(part["tolerance_farads"] * 1e12, 9) for part in parts]
        value["basis"] = match["tolerance_basis"]
    if held_fixed is not None:
        value["tank_need_held_fixed"] = held_fixed
    return value


def expected_fields(argv: list[str]) -> dict:
    """The phase 4 ``design``, ``inductors`` and ``capacitors`` values of one preset cell."""
    from filter_lib import highpass, lowpass
    from filter_lib.bandpass.trimmer_display import tank_trimmers_payload
    from filter_lib.design.part_resolution import resolve_parts_for
    from filter_lib.shared.display_common import json_component
    from filter_lib.shared.srf_screen import DESIGN_ALLOWANCE_PCT, DRIFT_ALLOWANCE_PCT

    limit_text = {
        "allowance": f"±{DESIGN_ALLOWANCE_PCT:g}%",
        "drift": f"±{DRIFT_ALLOWANCE_PCT:g}%",
    }
    category, family, topology, band, order, ripple = parse_cell(argv)
    band_mask = mask(*band_edges(band))
    limit = passband_limit_db(family, ripple)
    if category != "bandpass":
        cutoff = ladder_cutoff(category, family, order, band_mask, limit)
        module = lowpass if category == "lowpass" else highpass
        calculate = getattr(module, f"calculate_{family}")
        args = (cutoff, 50.0, ripple, order) if family == "chebyshev" else (cutoff, 50.0, order)
        values = calculate(*args, topology=topology)
        capacitors, inductors = (values[0], values[1]) if category == "lowpass" else values[1::-1]
        result = {
            "filter_type": family,
            "freq_hz": cutoff,
            "impedance": 50.0,
            "capacitors": capacitors,
            "inductors": inductors,
            "order": order,
            "ripple": ripple,
            "topology": topology,
        }
        parts = resolve_parts_for(result, category, eseries="E24")
        return {
            "design": {
                "mask_hz": list(band_mask),
                "passband_limit_db": limit,
                "cutoff_hz": cutoff,
                "containment": "mask_met",
            },
            "inductors": {
                f"L{i + 1}": _inductor_value(json_component(f"L{i + 1}", v, parts), limit_text)
                for i, v in enumerate(inductors)
            },
            "capacitors": {
                "every_capacitor": {
                    f"C{i + 1}": _capacitor_value(json_component(f"C{i + 1}", v, parts))
                    for i, v in enumerate(capacitors)
                }
            },
        }
    outcome = design_bandpass(family, order, ripple if family == "chebyshev" else None, band_mask)
    f_low, f_high = outcome.half_power_hz
    f0 = math.sqrt(f_low * f_high)
    result = {
        **outcome.design.raw,
        "f0": f0,
        "f_low": f_low,
        "f_high": f_high,
        "bw": f_high - f_low,
        "fbw": (f_high - f_low) / f0,
        "filter_type": family,
    }
    parts = resolve_parts_for(result, "bandpass", eseries="E24")
    held = {
        tank["name"]: [item["part"] for item in tank["held_fixed"]]
        for tank in tank_trimmers_payload(parts)["tanks"]
    }
    capacitors = {
        f"Cp{i + 1}": _capacitor_value(
            json_component(f"Cp{i + 1}", v, parts, f"CT{i + 1}"), held[f"Cp{i + 1}"]
        )
        for i, v in enumerate(result["c_tank"])
    }
    capacitors |= {
        f"Cs{i + 1}{i + 2}": _capacitor_value(
            json_component(f"Cs{i + 1}{i + 2}", v, parts, f"CK{i + 1}")
        )
        for i, v in enumerate(result["c_coupling"])
    }
    capacitors["Ce_in"] = _capacitor_value(
        json_component("Ce_in", result["c_end_in"], parts, "CIN")
    )
    capacitors["Ce_out"] = _capacitor_value(
        json_component("Ce_out", result["c_end_out"], parts, "COUT")
    )
    inductors = {
        f"L{i + 1}": _inductor_value(
            json_component(f"L{i + 1}", result["L_resonant"], parts, f"LT{i + 1}"), limit_text
        )
        for i in range(order)
    }
    return {
        "design": {
            "mask_hz": list(band_mask),
            "passband_limit_db": limit,
            "containment": outcome.containment,
            "remedy": outcome.remedy,
            "remedy_step": outcome.step,
            "internal_ripple_db": outcome.internal_ripple_db,
            "half_power_hz": [round(f_low, 3), round(f_high, 3)],
            "min_gain_db": round(outcome.design.min_gain_db, 6),
            "calibrations": outcome.calibrations,
        },
        "inductors": inductors,
        "capacitors": {"every_capacitor": capacitors},
    }
