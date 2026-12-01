"""An independent oracle for capacitor-T couplers: every catalogued T, no ceiling, no cut.

It fixes the ``couplers`` outcome of each band-pass matrix cell (plan decision PD11) and checks
the product's T search (``shared/coupler_tee.py``, ``shared/coupler_chain.py``) in tests. It
shares no code with them. What it does differently:

- **Candidates.** Every arm value of the selected series' sourced parts from 1 pF up to 10 nF
  with ``Ca > 2·Cs`` (no arm ceiling, not even PD22's ``max(10 pF, 4·Cs, 4·R)``), with every
  shunt from 1 pF to 10 nF; no candidate is dropped by the end-tank filter or the 48-candidate
  cut. Each part's tolerance is the phase 2 rule, read through ``eligible_parts_pf``.
- **Scores.** The worst case is found by evaluating all 16 corners (both arms, the shunt, and
  the junction stray at 0 and at the entered value) in exact ``Fraction`` arithmetic, not by
  the monotonicity the product relies on. A T's loading of one tank (its diagonal term, the
  other tank shorted) is evaluated at the same 16 corners with each part's admittance.
- **Search.** When the chain of each coupler's own best candidate is feasible it is optimal
  and is taken. Otherwise chains of one or two couplers are enumerated outright, with a
  candidate dropped only when its loading alone leaves a tank beside it no positive need
  (it can never fit). A longer chain is searched as ``_long_chain`` describes: a bound on the
  largest error, then a shortest path with the leximin order turned into a sum.
- **Selection rules** (spec section 9), written out over whole chains: the fewest
  substitutions, then the lower-position rule, then the objective in its two regimes.

The tank physics (the calculated target susceptance, the inductor and end-capacitor branch
ranges, the trimmer ranges at the tank frequency) are read from the existing tank-sizing code,
which the oracle treats as given. A fit is decided by its own exhaustive test: a trimmer range
and a fixed option (none, any single part, any ratio-limited pair) whose interval lies inside
the window the trimmer leaves.
"""

from __future__ import annotations

import contextlib
import math
import sys
from bisect import bisect_left
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import product

from filter_lib.shared import tank_trimmers as tt
from filter_lib.shared.build_loss_models import loss_model
from filter_lib.shared.build_types import BuildConfig
from filter_lib.shared.capacitor_choice import eligible_parts_pf, tolerance_fraction
from filter_lib.shared.circuit_builders import build_named_circuit
from filter_lib.shared.circuit_display_names import display_component_name
from filter_lib.shared.eseries import PAIR_RATIO_LIMIT, MatchPolicy
from filter_lib.shared.tank_susceptance import TWO_PI, node_susceptance

X_CK = Fraction(1, 10)
ONE_PF = Fraction(1)
TOP_PF = Fraction(10_000)
_PF = Fraction(10) ** 12


@dataclass(frozen=True)
class Option:
    """One way to realize a coupler: a T, or the direct part (its plain choice).

    ``error`` is the worst-case relative error (``None``: the direct part's tolerance is
    unavailable); ``loading`` the capacitance-equivalent range it adds to each tank beside it;
    ``values`` the nominal values compared in the last tie-break.
    """

    kind: str
    substituted: bool
    error: Fraction | None
    shunt: Fraction
    values: tuple[Fraction, ...]
    loading: tuple[float, float]
    arm: Fraction | None = None
    arm_tolerance: Fraction | None = None
    shunt_tolerance: Fraction | None = None
    held_fixed: str | None = None


def catalogued_parts(policy: MatchPolicy, eseries: str) -> list[tuple[Fraction, Fraction]]:
    """``(value, tolerance)`` in pF of every sourced part of 1 pF to 10 nF in ``eseries``."""
    return [(v, t) for v, t in eligible_parts_pf(policy, eseries) if ONE_PF <= v <= TOP_PF]


def tee_error(target: Fraction, arm, arm2, shunt, stray: Fraction) -> Fraction:
    """The largest relative distance of ``Ca1·Ca2/S`` from ``target`` over the 16 corners."""
    worst = Fraction(0)
    for a1, a2, b, s in product(
        (arm[0] - arm[1], arm[0] + arm[1]),
        (arm2[0] - arm2[1], arm2[0] + arm2[1]),
        (shunt[0] - shunt[1], shunt[0] + shunt[1]),
        (Fraction(0), stray),
    ):
        coupling = a1 * a2 / (a1 + a2 + b + s)
        worst = max(worst, abs(coupling - target))
    return worst / target


def _admittance(value_pf: float, omega: float, q: float | None, reference_hz: float) -> complex:
    value = value_pf * 1e-12
    if q is None:
        return 1j * omega * value
    resistance = 1.0 / (TWO_PI * reference_hz * value * q)
    return 1.0 / complex(resistance, -1.0 / (omega * value))


def tee_loading(
    arm, shunt, stray_pf: float, omega: float, q: float | None, reference_hz: float
) -> tuple[float, float]:
    """The range of a T's diagonal term at one tank (the other shorted), over 16 corners."""
    values = []
    for a1, a2, b, s in product(
        (float(arm[0] - arm[1]), float(arm[0] + arm[1])),
        (float(arm[0] - arm[1]), float(arm[0] + arm[1])),
        (float(shunt[0] - shunt[1]), float(shunt[0] + shunt[1])),
        (0.0, stray_pf),
    ):
        y1 = _admittance(a1, omega, q, reference_hz)
        y2 = _admittance(a2, omega, q, reference_hz) + _admittance(b, omega, q, reference_hz)
        y2 += 1j * omega * s * 1e-12
        values.append((1.0 / (1.0 / y1 + 1.0 / y2)).imag / omega)
    return min(values), max(values)


def tee_options(
    target_f: float,
    policy: MatchPolicy,
    eseries: str,
    omega: float,
    q: float | None,
    reference_hz: float,
    *,
    arm_range: tuple[Fraction, Fraction] | None = None,
    stray_pf: Fraction | None = None,
) -> list[Option]:
    """Every catalogued T for ``target_f`` (no ceiling, no cut), unsorted.

    ``arm_range`` and ``stray_pf`` narrow the search to a model (spec section 3's table uses
    arms of 1–4.7 pF and no stray).
    """
    target = Fraction(target_f) * _PF
    stray = Fraction(repr(policy.stray_capacitance_f)) * _PF if stray_pf is None else stray_pf
    parts = catalogued_parts(policy, eseries)
    low, high = arm_range if arm_range is not None else (ONE_PF, TOP_PF)
    arms = [(v, t) for v, t in parts if low <= v <= high and v > 2 * target]
    options = []
    for arm in arms:
        for shunt in parts:
            options.append(
                Option(
                    kind="tee",
                    substituted=False,
                    error=tee_error(target, arm, arm, shunt, stray) / X_CK,
                    shunt=shunt[0],
                    values=(arm[0], shunt[0]),
                    loading=tee_loading(arm, shunt, float(stray), omega, q, reference_hz),
                    arm=arm[0],
                    arm_tolerance=arm[1],
                    shunt_tolerance=shunt[1],
                )
            )
    return options


def best_tee(target_f: float, policy: MatchPolicy, eseries: str, **model) -> Option:
    """The T with the smallest worst case for ``target_f`` (ties: smaller shunt, then values)."""
    options = tee_options(target_f, policy, eseries, 1.0, None, 1.0, **model)
    return min(options, key=lambda option: (option.error, option.shunt, option.values))


class Fitter:
    """Whether a tank's need has a trimmer fit: an exhaustive existence test."""

    def __init__(self, frequency_hz: float, q, reference_hz: float, policy, eseries: str):
        omega = TWO_PI * frequency_hz
        ranges = set()
        for trimmer in tt.trimmer_parts():
            inductance, _assumed = tt.series_inductance(trimmer)
            found = tt.trimmer_range_f(trimmer, inductance, frequency_hz, q, reference_hz)
            if found is not None:
                ranges.add(found)
        self.ranges = sorted(ranges)
        scale = tt._capacitor_admittance(1e-12, omega, q, reference_hz).imag / (omega * 1e-12)
        stray = policy.stray_capacitance_f
        parts = eligible_parts_pf(policy, eseries)
        ratio = Fraction(repr(float(PAIR_RATIO_LIMIT)))
        intervals = []
        for v, t in parts:
            vf, tf = float(v / _PF), float(t / _PF)
            low = vf - tf if tf < vf else vf * (1.0 - tolerance_fraction(t, v))
            intervals.append((scale * low, scale * (vf + tf) + stray))
        for i, (v1, t1) in enumerate(parts):
            for v2, t2 in parts[i:]:
                if v2 > v1 * ratio:
                    break
                values = (float(v1 / _PF), float(v2 / _PF))
                tolerances = (float(t1 / _PF), float(t2 / _PF))
                low = math.fsum(v - t for v, t in zip(values, tolerances))
                high = math.fsum(v + t for v, t in zip(values, tolerances))
                intervals.append((scale * low, scale * high + 2 * stray))
        intervals.sort()
        self.lows = [low for low, _high in intervals]
        self.suffix_high = [0.0] * len(intervals)
        best = math.inf
        for index in range(len(intervals) - 1, -1, -1):
            best = min(best, intervals[index][1])
            self.suffix_high[index] = best

    def fits(self, need_low: float, need_high: float) -> bool:
        for range_low, range_high in self.ranges:
            window_low, window_high = need_high - range_high, need_low - range_low
            if window_low > window_high:
                continue
            if window_low <= 0.0 <= window_high:
                return True
            index = bisect_left(self.lows, window_low)
            if index < len(self.lows) and self.suffix_high[index] <= window_high:
                return True
        return False


@dataclass
class Cell:
    """A band-pass design's tanks and couplers, as the oracle searches them."""

    result: dict
    parts: object  # the product's ResolvedParts (inductors and plain capacitor choices)
    policy: MatchPolicy
    eseries: str
    n: int
    omega: float
    q: float | None
    reference_hz: float
    targets: list[float] = field(default_factory=list)
    rest: list[tuple[float, float]] = field(default_factory=list)
    rest_held: list[list[str]] = field(default_factory=list)
    hopeless_tank: list[bool] = field(default_factory=list)
    fitter: Fitter | None = None


def prepare(result: dict, parts, policy: MatchPolicy, eseries: str) -> Cell:
    """The tank targets and the branches beside each tank that are not couplers."""
    circuit = build_named_circuit(result, "bandpass")
    losses = loss_model(result, "bandpass", BuildConfig())
    z0 = float(result["z0"])
    ports = tt.tank_ports(circuit, z0, z0)
    frequency = tt.tuning_frequency(result)
    omega = TWO_PI * frequency
    n = int(result["n_resonators"])
    nodes = tuple(range(1, n + 1))
    cell = Cell(
        result,
        parts,
        policy,
        eseries,
        n,
        omega,
        losses.capacitor_q_for("CK1"),
        losses.reference_frequency_hz,
    )
    for node in nodes:
        cell.targets.append(node_susceptance(circuit, node, frequency, nodes, ports))
        low = high = 0.0
        held = []
        for element in circuit.elements:
            if element.name == f"CT{node}" or node not in (element.node1, element.node2):
                continue
            if element.name.startswith("CK"):
                continue
            if element.name in ("CIN1", "COUT1"):
                # A tapped end's part to the tank: the pair and the port are one branch, which
                # the end oracle adds as its loading (``tests/tapped_end_oracle.py``).
                continue
            if element.kind == "L":
                lo, hi, _ = tt._inductor_range(element, parts.inductor(element.name), omega, losses)
            else:
                other = element.node2 if element.node1 == node else element.node1
                values = tt._capacitor_values(element, parts.capacitor(element.name), policy)
                lo, hi = tt._capacitor_range(element, values, ports.get(other), omega, losses)
                if values.held_fixed is not None:
                    held.append(display_component_name(element.name))
            low += lo
            high += hi
        cell.rest.append((low, high))
        cell.rest_held.append(held)
        cell.hopeless_tank.append(parts.capacitor(f"CT{node}").status == "below_smallest_sourced")
    cell.fitter = Fitter(
        frequency, losses.capacitor_q_for("CT1"), cell.reference_hz, policy, eseries
    )
    return cell


def direct_option(cell: Cell, index: int, substituted: bool) -> Option:
    """Coupler ``CK<index>`` as its plain choice (the direct part)."""
    from filter_lib.shared.circuit_model import CircuitElement

    name = f"CK{index}"
    match = cell.parts.capacitor(name)
    element = CircuitElement(name, index, index + 1, "C", match.target, logical_name=name)
    values = tt._capacitor_values(element, match, cell.policy)
    losses = loss_model(cell.result, "bandpass", BuildConfig())
    low, high = tt._capacitor_range(element, values, None, cell.omega, losses)
    target = Fraction(match.target) * _PF
    selected = match.selected_components
    if values.held_fixed is not None:
        error = None
    else:
        parts = [Fraction(repr(v)) * _PF for v in values.values]
        tolerances = [Fraction(t) * _PF for t in values.tolerances]
        stray = Fraction(values.stray_f) * _PF
        lowest = sum(p - t for p, t in zip(parts, tolerances))
        highest = sum(p + t for p, t in zip(parts, tolerances)) + stray
        if selected is None:
            # The calculated value at its fallback tolerance (exact binary, as the product).
            lowest = target - Fraction(values.tolerances[0]) * _PF
            highest = target + Fraction(values.tolerances[0]) * _PF
        error = max(abs(lowest - target), abs(highest - target)) / target / X_CK
    return Option(
        kind="direct",
        substituted=substituted,
        error=error,
        shunt=Fraction(0),
        values=tuple(Fraction(repr(v)) * _PF for v in (selected or ())),
        loading=(low / cell.omega, high / cell.omega),
        held_fixed=values.held_fixed,
    )


def _fits(cell: Cell, tank: int, chain: tuple[Option, ...]) -> bool:
    """Whether tank ``tank`` (0-based) has a fit with ``chain``'s couplers beside it."""
    if cell.hopeless_tank[tank]:
        return False
    low, high = cell.rest[tank]
    for position in (tank - 1, tank):
        if 0 <= position < len(chain):
            low += chain[position].loading[0] * cell.omega
            high += chain[position].loading[1] * cell.omega
    target = cell.targets[tank]
    if cell.rest_held[tank] or any(
        0 <= position < len(chain) and chain[position].held_fixed for position in (tank - 1, tank)
    ):
        return False
    return cell.fitter.fits((target - high) / cell.omega, (target - low) / cell.omega)


def _objective(chain: tuple[Option, ...], regime: str):
    errors = [option.error for option in chain]
    shunt = sum(option.shunt for option in chain)
    values = tuple(value for option in chain for value in option.values)
    if regime == "pass":
        return (max(errors, default=Fraction(0)), shunt, values)
    return (tuple(sorted(errors, reverse=True)), shunt, values)


def _pattern(chain: tuple[Option, ...]) -> tuple[int, tuple[int, ...]]:
    """Fewest substitutions first, then the lower-position rule (flags in chain order)."""
    flags = tuple(int(option.substituted) for option in chain)
    return (sum(flags), flags)


class _Best:
    """The selection of spec section 9 over a stream of feasible chains."""

    def __init__(self) -> None:
        self.by_pattern: dict = {}

    def add(self, chain: tuple[Option, ...]) -> None:
        entry = self.by_pattern.setdefault(_pattern(chain), {"pass": None, "leximin": None})
        if all(option.error <= 1 for option in chain):
            key = _objective(chain, "pass")
            if entry["pass"] is None or key < entry["pass"][0]:
                entry["pass"] = (key, chain)
        key = _objective(chain, "leximin")
        if entry["leximin"] is None or key < entry["leximin"][0]:
            entry["leximin"] = (key, chain)

    def result(self) -> tuple[tuple[Option, ...], str] | None:
        if not self.by_pattern:
            return None
        entry = self.by_pattern[min(self.by_pattern)]
        if entry["pass"] is not None:
            return entry["pass"][1], "pass"
        return entry["leximin"][1], "leximin"


def _select(chains) -> tuple[tuple[Option, ...], str]:
    best = _Best()
    for chain in chains:
        best.add(chain)
    found = best.result()
    assert found is not None
    return found


@dataclass(frozen=True)
class Choice:
    chain: tuple[Option, ...]
    regime: str
    feasible: bool
    tanks_without_fit: tuple[int, ...]


def _unconstrained(positions: list[list[Option]]) -> tuple[tuple[Option, ...], str]:
    """The chain the rules choose when every tank fits: each coupler as asked, the objective's
    optimum taken coupler by coupler (exact: the positions are independent)."""
    asked = [[o for o in options if not o.substituted] for options in positions]
    mins = [min(o.error for o in options) for options in asked]
    worst = max(mins)
    if worst <= 1:
        chain = tuple(
            min((o for o in options if o.error <= worst), key=lambda o: (o.shunt, o.values))
            for options in asked
        )
        return chain, "pass"
    chain = tuple(
        min((o for o in options if o.error == best), key=lambda o: (o.shunt, o.values))
        for options, best in zip(asked, mins)
    )
    return chain, "leximin"


def choose(cell: Cell, asked: list[str]) -> Choice:
    """The chain spec section 9 selects for couplers asked as ``asked`` (``tee``/``direct``).

    A T whose largest loading leaves a tank beside it no positive need can never fit that
    tank, whatever else is chosen (a fit needs the trimmer's minimum and any fixed part to
    fit under the need), so it is left out wherever that tank must fit; that drops no
    feasible chain.
    """
    losses = loss_model(cell.result, "bandpass", BuildConfig())
    n = cell.n
    room = [(cell.targets[t] - cell.rest[t][1]) / cell.omega for t in range(n)]
    every: list[list[Option]] = []
    for index, kind in enumerate(asked, start=1):
        if kind == "direct":
            every.append([direct_option(cell, index, substituted=False)])
            continue
        match = cell.parts.capacitor(f"CK{index}")
        tees = tee_options(
            match.target,
            cell.policy,
            cell.eseries,
            cell.omega,
            losses.capacitor_q_for(f"CK{index}"),
            cell.reference_hz,
        )
        fallback = direct_option(cell, index, substituted=True)
        every.append(tees + ([fallback] if fallback.error is not None else []))
    m = len(every)

    def options(position: int, tanks: set[int]) -> list[Option]:
        """The options at ``position`` that could fit every tank of ``tanks`` beside it."""
        limit = min((room[t] for t in (position, position + 1) if t in tanks), default=math.inf)
        return [o for o in every[position] if o.kind == "direct" or o.loading[1] < limit]

    def fits(tank: int, chain) -> bool:
        return _fits(cell, tank, chain)

    def without(chain) -> tuple[int, ...]:
        return tuple(t for t in range(n) if not fits(t, chain))

    chain, regime = _unconstrained(every)
    if not without(chain):
        return Choice(chain, regime, True, ())
    if m > 2:
        return _long_chain(cell, [[o for o in options if not o.substituted] for options in every])

    def stream(required: set[int]):
        lists = [options(p, required) for p in range(m)]
        if m == 1:
            for option in lists[0]:
                if all(fits(t, (option,)) for t in required):
                    yield (option,)
            return
        first = [o for o in lists[0] if 0 not in required or fits(0, (o, None))]
        last = [o for o in lists[1] if 2 not in required or fits(2, (None, o))]
        for a in first:
            for b in last:
                if 1 not in required or fits(1, (a, b)):
                    yield (a, b)

    best = _Best()
    for found in stream(set(range(n))):
        best.add(found)
    if best.result() is None:
        # A tank no combination of its own couplers can fit is left out of the test.
        hopeless = set()
        for tank in range(n):
            incident = [p for p in (tank - 1, tank) if 0 <= p < m]
            combos = product(*(options(p, {tank}) for p in incident))
            if not any(fits(tank, _place(m, dict(zip(incident, c)))) for c in combos):
                hopeless.add(tank)
        for found in stream(set(range(n)) - hopeless):
            best.add(found)
    result = best.result()
    if result is None:
        chain, regime = _unconstrained(every)
        return Choice(chain, regime, False, without(chain))
    chain, regime = result
    return Choice(chain, regime, True, without(chain))


def _long_chain(cell: Cell, lists: list[list[Option]]) -> Choice:
    """A chain of more than two couplers, every one a T as asked, chosen exactly.

    Leximin's first key is the largest error, and the smallest largest error of a feasible
    chain is the smallest bound under which some chain of candidates within it is feasible
    (found by a binary search, each test a forward sweep of the options each tank can reach).
    No optimal chain uses a candidate above that bound, so only those within it are kept, and
    the rest of the objective is a shortest path over positions: in the pass regime the total
    shunt and the values; in the leximin regime the errors weighted so that one error at a
    higher level outweighs every lower one together (``(m + 1)`` to the power of its rank),
    which turns the largest-first comparison into a sum. Refuses when no chain of Ts fits.
    """
    m = len(lists)

    def fits(tank: int, left: Option | None, right: Option | None) -> bool:
        chosen = {}
        if left is not None:
            chosen[tank - 1] = left
        if right is not None:
            chosen[tank] = right
        return _fits(cell, tank, _place(m, chosen))

    def feasible(bound: Fraction) -> bool:
        reach = [o for o in lists[0] if o.error <= bound and fits(0, None, o)]
        for position in range(1, m):
            reach = [
                o
                for o in lists[position]
                if o.error <= bound and any(fits(position, i, o) for i in reach)
            ]
            if not reach:
                return False
        return any(fits(m, o, None) for o in reach)

    bounds = sorted({o.error for options in lists for o in options})
    # Doubling from the tightest bound keeps each test small; then a binary search.
    step, high = 1, 0
    while not feasible(bounds[high]):
        if high == len(bounds) - 1:
            raise NotImplementedError("no chain of Ts fits; the oracle does not judge fallbacks")
        low = high + 1
        high = min(high + step, len(bounds) - 1)
        step *= 2
    low = 0 if high == 0 else low
    while low < high:
        middle = (low + high) // 2
        if feasible(bounds[middle]):
            high = middle
        else:
            low = middle + 1
    bound = bounds[low]
    kept = [[o for o in options if o.error <= bound] for options in lists]
    regime = "pass" if bound <= 1 else "leximin"
    levels = sorted({o.error for options in kept for o in options})
    rank = {error: index for index, error in enumerate(levels)}

    def cost(option: Option) -> tuple:
        weight = 0 if regime == "pass" else (m + 1) ** rank[option.error]
        return (weight, option.shunt, option.values)

    def add(total: tuple, option: Option) -> tuple:
        weight, shunt, values = cost(option)
        return (total[0] + weight, total[1] + shunt, total[2] + values)

    layer = {id(o): (cost(o), (o,)) for o in kept[0] if fits(0, None, o)}
    for position in range(1, m):
        following = {}
        for option in kept[position]:
            best = None
            for _key, (total, chain) in layer.items():
                if not fits(position, chain[-1], option):
                    continue
                candidate = (add(total, option), (*chain, option))
                if best is None or candidate[0] < best[0]:
                    best = candidate
            if best is not None:
                following[id(option)] = best
        layer = following
    finals = [item for item in layer.values() if fits(m, item[1][-1], None)]
    _total, chain = min(finals, key=lambda item: item[0])
    return Choice(chain, regime, True, ())


def _place(m: int, chosen: dict[int, Option]) -> tuple:
    """A partial chain with ``None`` at the positions not given (only incident ones are read)."""
    return tuple(chosen.get(position) for position in range(m))


# ----------------------------------------------------------------------------- the matrix cells


def _design_for(argv: list[str]):
    """The product's design for a CLI command (``design()`` as the band-pass command calls it)."""
    from filter_lib.cli import bandpass_cmd, main

    captured = {}
    original = bandpass_cmd.design

    class _Stop(Exception):
        pass

    def capture(request):
        captured["outcome"] = original(request)
        captured["request"] = request
        raise _Stop

    bandpass_cmd.design = capture
    saved = sys.argv
    sys.argv = ["filter-calc", *[a for a in argv if a != "--sim-build"]]
    try:
        with contextlib.suppress(_Stop):
            main()
    finally:
        bandpass_cmd.design = original
        sys.argv = saved
    return captured["request"], captured["outcome"]


def _pf(value: Fraction | float) -> float:
    return round(float(value), 6)


def expected_couplers(argv: list[str], mode: str = "auto") -> dict:
    """The ``couplers`` value of a band-pass cell (and the tank facts the verdict needs)."""
    request, outcome = _design_for(argv)
    parts = outcome.parts
    cell = prepare(outcome.result, parts, parts.match_policy, parts.eseries)
    targets = [parts.capacitor(f"CK{i}").target for i in range(1, cell.n)]
    asked = [
        "tee" if mode == "tee" or (mode == "auto" and t < 1e-12) else "direct" for t in targets
    ]
    choice = choose(cell, asked)
    stray = parts.match_policy.stray_capacitance_f * 1e12
    couplers = {}
    for index, (option, kind) in enumerate(zip(choice.chain, asked), start=1):
        name = display_component_name(f"CK{index}")
        target_pf = targets[index - 1] * 1e12
        if option.kind == "tee":
            arm, shunt = float(option.arm), float(option.shunt)
            before = arm * arm / (2 * arm + shunt)
            couplers[name] = {
                "realization": "tee",
                "asked": kind,
                "target_pf": _pf(target_pf),
                "arms_pf": arm,
                "shunt_pf": shunt,
                "before_stray_pf": _pf(before),
                "with_stray_pf": _pf(arm * arm / (2 * arm + shunt + stray)),
                "worst_case_pct": round(float(option.error * X_CK * 100), 4),
            }
        else:
            match = parts.capacitor(f"CK{index}")
            entry = {"realization": "direct", "asked": kind, "target_pf": _pf(target_pf)}
            if match.selected_components is None:
                entry["part"] = None
            else:
                entry["parts_pf"] = [_pf(v * 1e12) for v in match.selected_components]
                entry["worst_case_pct"] = round(float(option.error * X_CK * 100), 4)
            couplers[name] = entry
    tanks_without_fit = [display_component_name(f"CT{t + 1}") for t in choice.tanks_without_fit]
    # What each tank's need holds at its calculated value: its own non-coupler branches, and
    # a direct coupler beside it whose tolerance is unavailable (never a T).
    held = {}
    for tank in range(cell.n):
        names = list(cell.rest_held[tank])
        for position in (tank - 1, tank):
            if 0 <= position < len(choice.chain) and choice.chain[position].held_fixed:
                names.append(display_component_name(f"CK{position + 1}"))
        held[display_component_name(f"CT{tank + 1}")] = names
    return {
        "couplers": couplers,
        "tank_need_held_fixed": held,
        "chain_feasible": choice.feasible,
        "regime": choice.regime,
        "tanks_without_fit": tanks_without_fit,
    }
