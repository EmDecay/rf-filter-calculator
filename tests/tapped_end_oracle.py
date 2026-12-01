"""An independent oracle for band-pass ends chosen with the couplers between resonators.

It fixes the ``end_coupling`` and ``couplers`` outcomes of each band-pass matrix cell from
phase 8 on (plan decision PD11) and checks the product's end search
(``shared/tapped_end_parts.py``, ``shared/coupler_chain.py`` with ends) in tests. It shares no
selection code with them. What it does differently:

- **The divider.** A tapped end's calculated values are recomputed by hand from the design's
  tank frequency, inductance, external Q and port resistance (spec section 7's closed form,
  written out again here) and compared with the product's synthesis.
- **Tapped candidates.** Every pair of catalogued single parts of the selected series from
  1 pF to 10 nF (each part's tolerance by the phase 2 rule, read through
  ``eligible_parts_pf``), not two per series part and no cut. A pair is dropped only when the
  low end of its loading already reaches the end tank's room (it can never fit).
- **Scores.** The external-Q error of a pair is evaluated at all four corners of its two parts
  in exact ``Fraction`` arithmetic (the product uses the two its monotonicity picks); a series
  end's at its parts' lowest and highest sums (with a pair's stray). Errors are normalized by
  X_end (20 %, plan decision PD24); the couplers' by X_CK (10 %), as the T oracle does.
- **Loading.** A pair's loading of the end tank is evaluated at its four corners, at the
  stationary point ``S = h`` on each edge of fixed series part, and on 64 points along each
  edge of fixed shunt part refined by golden section around each local extreme.
- **Search.** The chain is end (in), every coupler, end (out); each tank lies between two
  positions. The selection rules of spec section 9 are written out as bound searches and a
  shortest path: the substitution pattern first (fewest, then lower positions), then the
  pass regime (the smallest worst end error, then the smallest worst coupler error, then the
  total shunt and the values) or, when no chain passes every limit, leximin (the largest
  error by a bound search, then errors weighted so that a higher level outweighs every lower
  one together, then shunt and values).

The tank physics (targets, inductor and series-end branch ranges, trimmer ranges, the fit
test) come from ``tests/coupler_tee_oracle.py``, which reads them from the tank-sizing code.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction
from itertools import product

from filter_lib.shared.capacitor_choice import capacitor_tolerance_pf, part_pf, stray_pf
from filter_lib.shared.circuit_display_names import display_component_name
from tests import coupler_tee_oracle as tee_oracle

X_END = Fraction(1, 5)
X_CK = tee_oracle.X_CK
TAP_FRACTION = 0.5
_PF = Fraction(10) ** 12
_GOLDEN = (math.sqrt(5.0) - 1.0) / 2.0


@dataclass(frozen=True)
class EndOption:
    """One way to build an end: a series end's plain choice, a tapped pair, or a tapped end
    held at its calculated values (no pair). ``error`` is normalized by X_end (``None``: held,
    no error to compare)."""

    kind: str
    error: Fraction | None
    loading: tuple[float, float]
    values: tuple[Fraction, ...]
    series: tuple[Fraction, Fraction] | None = None
    shunt: tuple[Fraction, Fraction] | None = None
    held_fixed: bool = False
    substituted: bool = False
    end: bool = True

    @property
    def shunt_total(self) -> Fraction:
        return Fraction(0)


# ------------------------------------------------------------------------------ the divider


def hand_divider(result: dict, end: str) -> tuple[float, float, float]:
    """``(a, b, loading)`` of a tapped end from spec section 7's closed form, by hand."""
    omega = 2.0 * math.pi * result["f_tank_hz"]
    resistance = result["z0"]
    inductance = result["L_resonant"]
    c_node = 1.0 / (omega * omega * inductance)
    qe = result["qe_in"] if end == "input" else result["qe_out"]
    h = 1.0 / (omega * resistance)
    rho = resistance / (qe * omega * inductance)
    t = TAP_FRACTION * c_node
    assert 0.0 < rho < 1.0 and t > h * math.sqrt(rho * (1.0 - rho))
    b = math.sqrt(t * t / rho - (1.0 - rho) * h * h)
    a = (rho * b + t) / (1.0 - rho)
    return a, b, t


def _tap_exists_at(series: dict, end: str) -> bool:
    """Spec section 7's existence test by hand, at the series design's own point (its tank
    frequency, inductance, external Q and couplers)."""
    omega = 2.0 * math.pi * series["f_tank_hz"]
    resistance, inductance = series["z0"], series["L_resonant"]
    c_node = 1.0 / (omega * omega * inductance)
    qe = series["qe_in"] if end == "input" else series["qe_out"]
    h = 1.0 / (omega * resistance)
    rho = resistance / (qe * omega * inductance)
    t = TAP_FRACTION * c_node
    if not 0.0 < rho < 1.0 or not t * t / rho - (1.0 - rho) * h * h > 0.0:
        return False
    n = series["n_resonators"]
    tank = 0 if end == "input" else n - 1
    couplers = [series["c_coupling"][i] for i in (tank - 1, tank) if 0 <= i < n - 1]
    return c_node - t - sum(couplers) > 0.0


def check_divider(result: dict) -> None:
    """Every tapped end of ``result`` against the hand calculation, and its end tank."""
    n = result["n_resonators"]
    for end, series_key, tap_key, tank in (
        ("input", "c_end_in", "c_tap_in", 0),
        ("output", "c_end_out", "c_tap_out", n - 1),
    ):
        if result.get(tap_key) is None:
            continue
        a, b, t = hand_divider(result, end)
        assert math.isclose(result[series_key], a, rel_tol=1e-12), (end, result[series_key], a)
        assert math.isclose(result[tap_key], b, rel_tol=1e-12), (end, result[tap_key], b)
        couplers = [result["c_coupling"][index] for index in (tank - 1, tank) if 0 <= index < n - 1]
        left = result["C_resonant"] - t - sum(couplers)
        assert math.isclose(result["c_tank"][tank], left, rel_tol=1e-9, abs_tol=1e-21), end


# ------------------------------------------------------------------------------ the options


def _conductance_tap(a: Fraction, b: Fraction, h: Fraction) -> Fraction:
    s = a + b
    return a * a / (h * h + s * s)


def _conductance_series(c: Fraction, k: Fraction) -> Fraction:
    return c * c / (1 + k * c * c)


def tapped_error(target: tuple[Fraction, Fraction], series, shunt, h: Fraction) -> Fraction:
    """The largest relative external-Q error over all four corners of a pair (pF)."""
    goal = _conductance_tap(target[0], target[1], h)
    return max(
        abs(goal / _conductance_tap(a, b, h) - 1)
        for a in (series[0] - series[1], series[0] + series[1])
        for b in (shunt[0] - shunt[1], shunt[0] + shunt[1])
    )


def _admittance(value_f: float, omega: float, q, reference_hz: float) -> complex:
    if q is None:
        return 1j * omega * value_f
    resistance = 1.0 / (2.0 * math.pi * reference_hz * value_f * q)
    return 1.0 / complex(resistance, -1.0 / (omega * value_f))


def _golden_extreme(function, low: float, high: float, sign: float) -> float:
    a, b = low, high
    c, d = b - _GOLDEN * (b - a), a + _GOLDEN * (b - a)
    fc, fd = sign * function(c), sign * function(d)
    for _ in range(120):
        if fc >= fd:
            b, d, fd = d, c, fc
            c = b - _GOLDEN * (b - a)
            fc = sign * function(c)
        else:
            a, c, fc = c, d, fd
            d = a + _GOLDEN * (b - a)
            fd = sign * function(d)
    return sign * max(fc, fd)


def _edge_extremes(function, low: float, high: float) -> list[float]:
    """Values of ``function`` on ``[low, high]``: 64 samples and each local extreme refined."""
    if not high > low:
        return [function(low)]
    xs = [low + (high - low) * i / 63 for i in range(64)]
    ys = [function(x) for x in xs]
    found = list(ys)
    for i in range(1, 63):
        for sign in (1.0, -1.0):
            if sign * ys[i] >= sign * ys[i - 1] and sign * ys[i] >= sign * ys[i + 1]:
                found.append(_golden_extreme(function, xs[i - 1], xs[i + 1], sign))
    return found


def tapped_loading(series, shunt, resistance, omega, q, reference_hz) -> tuple[float, float]:
    """The range of a pair's diagonal term at its end tank (farads); see the module docstring."""
    a_ends = (float((series[0] - series[1]) / _PF), float((series[0] + series[1]) / _PF))
    b_ends = (float((shunt[0] - shunt[1]) / _PF), float((shunt[0] + shunt[1]) / _PF))
    port = 1.0 / resistance

    def term(a: float, b: float) -> float:
        near = _admittance(a, omega, q, reference_hz)
        far = _admittance(b, omega, q, reference_hz) + port
        return (1.0 / (1.0 / near + 1.0 / far)).imag / omega

    values = [term(a, b) for a in a_ends for b in b_ends]
    h = 1.0 / (omega * resistance)
    for a in a_ends:
        if b_ends[0] <= h - a <= b_ends[1]:
            values.append(term(a, h - a))
        if q is not None:
            values += _edge_extremes(lambda b, a=a: term(a, b), *b_ends)
    for b in b_ends:
        values += _edge_extremes(lambda a, b=b: term(a, b), *a_ends)
    return min(values), max(values)


def tapped_options(cell, end: str, room: float) -> list[EndOption]:
    """Every catalogued pair for a tapped end that could fit its tank (see the docstring)."""
    result = cell.result
    a, b, _loading = hand_divider(result, end)
    target = (Fraction(a) * _PF, Fraction(b) * _PF)
    resistance = float(result["z0"])
    h = _PF / (Fraction(cell.omega) * Fraction(resistance))
    parts = tee_oracle.catalogued_parts(cell.policy, cell.eseries)
    options = []
    for series, shunt in product(parts, parts):
        loading = tapped_loading(series, shunt, resistance, cell.omega, cell.q, cell.reference_hz)
        if loading[1] >= room:
            # Its tank's need would start at or below zero: no trimmer can fit it.
            continue
        options.append(
            EndOption(
                kind="tapped",
                error=tapped_error(target, series, shunt, h) / X_END,
                loading=loading,
                values=(series[0], shunt[0]),
                series=series,
                shunt=shunt,
            )
        )
    if not options:
        exact = tapped_loading(
            (target[0], Fraction(0)),
            (target[1], Fraction(0)),
            resistance,
            cell.omega,
            cell.q,
            cell.reference_hz,
        )
        return [EndOption("tapped", None, exact, (), held_fixed=True)]
    return options


def series_option(cell, name: str) -> EndOption:
    """A series end as its plain choice, scored at its parts' lowest and highest sums. With no
    part it has its own cause and nothing to score (it never decides the regime); a held part
    is the tank's own branch (``rest_held``)."""
    match = cell.parts.capacitor(name)
    target = Fraction(match.target) * _PF
    k = (Fraction(cell.omega) * Fraction(float(cell.result["z0"])) / _PF) ** 2
    selected = match.selected_components
    if selected is None:
        return EndOption("series", Fraction(0), (0.0, 0.0), ())
    else:
        values = tuple(part_pf(value) for value in selected)
        tolerances = [capacitor_tolerance_pf(value, cell.policy) for value in values]
        stray = stray_pf(cell.policy) if len(values) > 1 else Fraction(0)
        low = Fraction(sum(v - t for v, t in zip(values, tolerances)))
        high = Fraction(sum(v + t for v, t in zip(values, tolerances))) + stray
    goal = _conductance_series(target, k)
    error = max(abs(goal / _conductance_series(c, k) - 1) for c in (low, high))
    return EndOption("series", error / X_END, (0.0, 0.0), values)


# ------------------------------------------------------------------------------ the search


@dataclass(frozen=True)
class Choice:
    chain: tuple
    regime: str
    feasible: bool
    tanks_without_fit: tuple[int, ...]


class _Chain:
    """The chain end, couplers, end: each tank ``t`` between positions ``t`` and ``t + 1``."""

    def __init__(self, cell, positions: list[list], required: set[int] | None = None) -> None:
        self.cell = cell
        self.positions = positions
        self.required = set(range(len(positions) - 1)) if required is None else required
        self.cache: dict[tuple[int, int, int], bool] = {}

    def fits(self, tank: int, left, right) -> bool:
        """Whether ``tank`` fits beside ``left`` and ``right`` (always, when not required)."""
        return tank not in self.required or self.tank_fits(tank, left, right)

    def tank_fits(self, tank: int, left, right) -> bool:
        key = (tank, id(left), id(right))
        found = self.cache.get(key)
        if found is None:
            cell = self.cell
            if (
                cell.hopeless_tank[tank]
                or cell.rest_held[tank]
                or left.held_fixed
                or right.held_fixed
            ):
                found = False
            else:
                low, high = cell.rest[tank]
                low += (left.loading[0] + right.loading[0]) * cell.omega
                high += (left.loading[1] + right.loading[1]) * cell.omega
                target = cell.targets[tank]
                found = cell.fitter.fits((target - high) / cell.omega, (target - low) / cell.omega)
            self.cache[key] = found
        return found

    def feasible(self, allowed: list[list]) -> bool:
        reach = allowed[0]
        for position in range(1, len(allowed)):
            reach = [
                o for o in allowed[position] if any(self.fits(position - 1, i, o) for i in reach)
            ]
            if not reach:
                return False
        return True

    def shortest(self, allowed: list[list], cost) -> tuple:
        layer = {id(o): (cost(o), (o,)) for o in allowed[0]}
        for position in range(1, len(allowed)):
            following = {}
            for option in allowed[position]:
                best = None
                for total, chain in layer.values():
                    if not self.fits(position - 1, chain[-1], option):
                        continue
                    candidate = (
                        tuple(x + y for x, y in zip(total, cost(option))),
                        (*chain, option),
                    )
                    if best is None or candidate[0] < best[0]:
                        best = candidate
                if best is not None:
                    following[id(option)] = best
            layer = following
        return min(layer.values(), key=lambda item: item[0])[1]


# A part held at its calculated value has no error to compare: it ranks last.
HELD = Fraction(10) ** 9


def _err(option) -> Fraction:
    return HELD if option.error is None else option.error


def _cost_values(option) -> tuple:
    """The total shunt's share (a T's shunt, a tapped end's part to ground) and the values."""
    if isinstance(option, EndOption):
        shunt = option.shunt[0] if option.shunt is not None else Fraction(0)
    else:
        shunt = option.shunt
    return (shunt, option.values)


def _smallest(levels: list[Fraction], test) -> Fraction | None:
    """The smallest level passing ``test`` (monotone), by doubling then a binary search."""
    if not levels:
        return None
    high, step = 0, 1
    while not test(levels[high]):
        if high == len(levels) - 1:
            return None
        high = min(high + step, len(levels) - 1)
        step *= 2
    low = 0
    while low < high:
        middle = (low + high) // 2
        if test(levels[middle]):
            high = middle
        else:
            low = middle + 1
    return levels[low]


def choose(cell, positions: list[list]) -> Choice:
    """The chain spec section 9 selects (see the module docstring).

    When no chain fits every tank, a tank that no pair of its neighbours' options fits is
    left out of the test; when still none fits, every position keeps what was asked and the
    rules choose as if no tank constrained them.
    """
    m = len(positions)
    every_tank = set(range(m - 1))
    found = _choose(cell, positions, every_tank)
    if found is not None:
        return found
    probe = _Chain(cell, positions)
    hopeless = {
        tank
        for tank in every_tank
        if not any(
            probe.tank_fits(tank, left, right)
            for left in positions[tank]
            for right in positions[tank + 1]
        )
    }
    found = _choose(cell, positions, every_tank - hopeless)
    if found is not None:
        return Choice(found.chain, found.regime, True, ())
    asked = [[o for o in options if not o.substituted] or options for options in positions]
    found = _choose(cell, asked, set())
    assert found is not None
    return Choice(found.chain, found.regime, False, ())


def _choose(cell, positions: list[list], required: set[int]) -> Choice | None:
    chain = _Chain(cell, positions, required)
    m = len(positions)
    scorable = positions

    def within(pattern, end_bound, bound):
        return [
            [
                o
                for o in options
                if o.substituted == bool(flag)
                and _err(o) <= (end_bound if getattr(o, "end", False) else bound)
            ]
            for options, flag in zip(scorable, pattern)
        ]

    flexible = [p for p in range(m) if {o.substituted for o in positions[p]} == {False, True}]
    patterns = []
    for flags in product((0, 1), repeat=len(flexible)):
        pattern = [0] * m
        for p, flag in zip(flexible, flags):
            pattern[p] = flag
        for p in range(m):
            if p not in flexible and all(o.substituted for o in positions[p]):
                pattern[p] = 1
        patterns.append(tuple(pattern))
    patterns.sort(key=lambda pattern: (sum(pattern), pattern))
    every = sorted({_err(o) for options in scorable for o in options})
    chosen_pattern = None
    for pattern in patterns:
        if _smallest(every, lambda b, pattern=pattern: chain.feasible(within(pattern, b, b))):
            chosen_pattern = pattern
            break
    if chosen_pattern is None:
        return None
    pattern = chosen_pattern
    one = Fraction(1)
    if chain.feasible(within(pattern, one, one)):
        ends = sorted(
            {o.error for o in positions[0] + positions[-1] if o.error is not None and o.error <= 1}
        )
        end_bound = _smallest(ends, lambda b: chain.feasible(within(pattern, b, one)))
        middle = sorted(
            {
                o.error
                for options in positions[1:-1]
                for o in options
                if o.error is not None and o.error <= 1
            }
        )
        bound = _smallest(middle, lambda b: chain.feasible(within(pattern, end_bound, b)))
        found = chain.shortest(within(pattern, end_bound, bound), _cost_values)
        return Choice(found, "pass", True, ())
    largest = _smallest(every, lambda b: chain.feasible(within(pattern, b, b)))
    kept = within(pattern, largest, largest)
    levels = sorted({_err(o) for options in kept for o in options})
    rank = {error: index for index, error in enumerate(levels)}

    def cost(option) -> tuple:
        return ((m + 1) ** rank[_err(option)], *_cost_values(option))

    found = chain.shortest(kept, cost)
    return Choice(found, "leximin", True, ())


# ------------------------------------------------------------------------------ the cells


def _plain_end_value(match) -> dict:
    if match.selected_components is None:
        reason = " ".join(match.warnings)
        known = (
            "below the smallest sourced value (0.5 pF)",
            "Below 1 pF no part is chosen automatically",
        )
        text = next((item for item in known if item in reason), reason)
        return {"part": None, "reason": text}
    return {"parts_pf": [round(v * 1e12, 6) for v in match.selected_components]}


def expected_outcomes(argv: list[str]) -> dict:
    """The ``end_coupling`` and ``couplers`` values of a band-pass cell, and the tank facts
    the verdict needs (its tanks without a fit, each tank's held neighbours). The coupler
    mode is the command's ``--coupler-parts`` (``auto`` without it)."""
    mode = argv[argv.index("--coupler-parts") + 1] if "--coupler-parts" in argv else "auto"
    _request, outcome = tee_oracle._design_for(argv)
    result, parts = outcome.result, outcome.parts
    # Each end's kind, decided here: the forced kind, or (auto) tapped where the series
    # design's end capacitor is below 1 pF (plan decision PD8).
    forced = argv[argv.index("--end-coupling") + 1] if "--end-coupling" in argv else "auto"
    if forced == "auto":
        series_argv = [*argv, "--end-coupling", "series"]
        series = tee_oracle._design_for(series_argv)[1].result
        expected_kinds = {
            end: "tapped" if series[key] < 1e-12 else "series"
            for end, key in (("input", "c_end_in"), ("output", "c_end_out"))
        }
        if "tapped" in expected_kinds.values() and not all(
            _tap_exists_at(series, end) for end, kind in expected_kinds.items() if kind == "tapped"
        ):
            # The tapped design starts from the series design's point: with no exact divider
            # there, auto keeps the series design (both ends).
            expected_kinds = {"input": "series", "output": "series"}
        elif (
            "tapped" in expected_kinds.values()
            and result.get("c_tap_in") is None
            and (result.get("c_tap_out") is None)
        ):
            raise NotImplementedError("a tapped calibration failed; the oracle does not judge it")
    else:
        expected_kinds = {"input": forced, "output": forced}
    got_kinds = {
        "input": "tapped" if result.get("c_tap_in") is not None else "series",
        "output": "tapped" if result.get("c_tap_out") is not None else "series",
    }
    assert got_kinds == expected_kinds, (got_kinds, expected_kinds)
    check_divider(result)
    cell = tee_oracle.prepare(result, parts, parts.match_policy, parts.eseries)
    n = cell.n
    room = [(cell.targets[t] - cell.rest[t][1]) / cell.omega for t in range(n)]
    kinds = expected_kinds
    end_options = {}
    for end, name, tank in (("input", "CIN", 0), ("output", "COUT", n - 1)):
        if kinds[end] == "tapped":
            end_options[end] = tapped_options(cell, end, room[tank])
        else:
            end_options[end] = [series_option(cell, name)]
    targets = [parts.capacitor(f"CK{i}").target for i in range(1, n)]
    asked = [
        "tee" if mode == "tee" or (mode == "auto" and t < 1e-12) else "direct" for t in targets
    ]
    couplers = []
    for index, kind in enumerate(asked, start=1):
        direct = tee_oracle.direct_option(cell, index, substituted=kind == "tee")
        if kind == "direct":
            couplers.append([direct])
            continue
        # A T whose loading leaves either tank beside it no positive need can never fit.
        limit = min(room[index - 1], room[index])
        tees = [
            o
            for o in tee_oracle.tee_options(
                targets[index - 1], cell.policy, cell.eseries, cell.omega, cell.q, cell.reference_hz
            )
            if o.loading[1] < limit
        ]
        couplers.append(tees + ([direct] if direct.error is not None else []))
    positions = [end_options["input"], *couplers, end_options["output"]]
    choice = choose(cell, positions)
    chain = choice.chain
    stray = parts.match_policy.stray_capacitance_f * 1e12
    coupler_values = {}
    for index, (option, kind) in enumerate(zip(chain[1:-1], asked), start=1):
        name = display_component_name(f"CK{index}")
        target_pf = targets[index - 1] * 1e12
        if option.kind == "tee":
            arm, shunt = float(option.arm), float(option.shunt)
            coupler_values[name] = {
                "realization": "tee",
                "asked": kind,
                "target_pf": round(target_pf, 6),
                "arms_pf": arm,
                "shunt_pf": shunt,
                "before_stray_pf": round(arm * arm / (2 * arm + shunt), 6),
                "with_stray_pf": round(arm * arm / (2 * arm + shunt + stray), 6),
                "worst_case_pct": round(float(option.error * X_CK * 100), 4),
            }
        else:
            match = parts.capacitor(f"CK{index}")
            entry = {"realization": "direct", "asked": kind, "target_pf": round(target_pf, 6)}
            if match.selected_components is None:
                entry["part"] = None
            else:
                entry["parts_pf"] = [round(v * 1e12, 6) for v in match.selected_components]
                entry["worst_case_pct"] = round(float(option.error * X_CK * 100), 4)
            coupler_values[name] = entry
    ends = {}
    worst = {}
    for end, option, name in (("input", chain[0], "CIN"), ("output", chain[-1], "COUT")):
        table = display_component_name(name)
        has_parts = option.error is not None and bool(option.values)
        worst[end] = round(float(option.error * X_END * 100), 4) if has_parts else None
        if option.kind == "series":
            ends[table] = {"target_pf": round(parts.capacitor(name).target * 1e12, 6)}
            ends[table].update(_plain_end_value(parts.capacitor(name)))
            continue
        a, b, _loading = hand_divider(result, end)
        if option.held_fixed:
            ends[f"{table}1"] = {"target_pf": round(a * 1e12, 6), "part": None}
            ends[f"{table}2"] = {"target_pf": round(b * 1e12, 6), "part": None}
            worst[end] = None
            continue
        ends[f"{table}1"] = {
            "target_pf": round(a * 1e12, 6),
            "part_pf": float(option.series[0]),
            "tolerance_pf": float(option.series[1]),
        }
        ends[f"{table}2"] = {
            "target_pf": round(b * 1e12, 6),
            "part_pf": float(option.shunt[0]),
            "tolerance_pf": float(option.shunt[1]),
        }
    realization = kinds["input"] if kinds["input"] == kinds["output"] else "mixed"
    without = tuple(t for t in range(n) if not _chain_fits(cell, chain, t))
    held = {}
    for tank in range(n):
        names = list(cell.rest_held[tank])
        for position in (tank, tank + 1):
            option = chain[position]
            if option.held_fixed:
                if position in (0, len(chain) - 1):
                    names.append(display_component_name("CIN" if position == 0 else "COUT"))
                else:
                    names.append(display_component_name(f"CK{position}"))
        held[display_component_name(f"CT{tank + 1}")] = names
    return {
        "end_coupling": {"realization": realization, "parts": ends, "worst_case_pct": worst},
        "couplers": coupler_values,
        "tank_need_held_fixed": held,
        "regime": choice.regime,
        "tanks_without_fit": [display_component_name(f"CT{t + 1}") for t in without],
    }


def _chain_fits(cell, chain, tank: int) -> bool:
    """Whether a split exists for ``tank`` beside the chosen options, a held part at its
    calculated value (the verdict's "without a fit" means no split at all; a held part makes
    a fit "not demonstrated" instead)."""
    if cell.hopeless_tank[tank]:
        return False
    left, right = chain[tank], chain[tank + 1]
    low, high = cell.rest[tank]
    low += (left.loading[0] + right.loading[0]) * cell.omega
    high += (left.loading[1] + right.loading[1]) * cell.omega
    target = cell.targets[tank]
    return cell.fitter.fits((target - high) / cell.omega, (target - low) / cell.omega)
