"""Choose every inter-resonator coupler of a band-pass design together (spec section 9).

The couplers form a chain: tank 1, coupler 1, tank 2, ..., coupler n−1, tank n. Each coupler
position offers options (the T candidates of ``coupler_tee`` and, where a T was asked, the
direct part as its substitute); each tank must keep a trimmer fit with the loading of the
options beside it, so a tank is a constraint between its two neighbours. With ``ends`` the
chain also has the two end couplers as its first and last positions (end (in), CK₁₂, …,
CK_{n−1,n}, end (out)): a tapped end offers its catalogued pairs (``tapped_end_parts``), a
series end its one part, and every tank lies between two positions.

A chain is **feasible** when every tank fits and no option holds a part at its calculated
value (a direct part whose tolerance is unavailable). Which feasible chains enter the
objective is decided first, by a global order:

1. the fewest positions realized differently from what was asked;
2. among those, the lower-position rule: the substitution pattern is compared position by
   position, so two Ts that each fit alone but not together keep the one at the lower
   position.

Then the objective, with each coupler's error normalized by its limit (X_CK between
resonators, X_end at an end):

- when some entering chain has every normalized error at most 1 (*pass*): the smallest worst
  end error (the divider rule), then the smallest worst error between resonators, then the
  smallest total shunt, then the lowest values in chain order;
- otherwise (*leximin*): every error sorted largest first, compared in turn, then the total
  shunt, then the values.

When no chain is feasible, a tank that no combination of its own couplers' options can fit is
left out of the test (it fails whatever is chosen); if still none is feasible, every coupler
keeps what was asked and the objective picks among those.

**Exactness.** Each pass is a dynamic program over positions with one kept state per option.
Every key it minimizes is a sum (counts, shunts), a sequence compared in chain order (the
pattern, the values) or a multiset compared largest first (leximin). Each of these is preserved
when the same suffix is added to two partial chains: a larger sum stays larger; two equal-
length prefixes compare as their first difference; and adding the same errors to two multisets
leaves the largest value where their counts differ unchanged. So a partial chain that loses to
another ending in the same option can never win, and keeping the best per option is exact. The
pass regime's ``max`` is not preserved that way (a later larger error hides an earlier
difference), so it is found by searching the smallest end-error bound under which a feasible
chain exists, then the smallest bound on the other errors under it, then minimizing shunt and
values under both. At most one state per option is
kept in each pass, so a chain of ``m`` positions with ``k`` options each keeps ``m·k`` states.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from .cancellation import CancellationCheck, raise_if_cancelled

TEE = "tee"
DIRECT = "direct"
PASS = "pass"
LEXIMIN = "leximin"


@dataclass(frozen=True)
class ChainOption:
    """One way to realize a coupler position.

    ``error`` is the worst-case error over the coupler limit (1 is at the limit);
    ``loading_f`` the capacitance-equivalent range it adds to each tank beside it;
    ``values`` the nominal part values compared last; ``held_fixed`` says a part is held at
    its calculated value (its tolerance is unavailable, or a tapped end has no catalogued
    pair), so no tank beside it can be fitted. ``end`` marks an end coupler's option.
    """

    kind: str
    substituted: bool
    error: Fraction
    shunt_pf: Fraction
    values: tuple[Fraction, ...]
    loading_f: tuple[float, float]
    held_fixed: bool = False
    end: bool = False


@dataclass(frozen=True)
class ChainChoice:
    """The chosen option index at each position and how the choice was made.

    ``feasible``: every tank in ``required`` fits; ``hopeless`` lists tanks (0-based) no
    combination of their own options fits, left out of the test; ``as_asked``: no chain was
    feasible, so every position keeps what was asked. ``states`` counts the states kept.
    """

    chosen: tuple[int, ...]
    regime: str
    feasible: bool
    hopeless: frozenset[int]
    as_asked: bool
    states: int


# Whether tank ``index`` (0-based) fits with ``(low, high)`` farads added by its couplers.
TankFit = Callable[[int, float, float], bool]


@dataclass(frozen=True)
class _Layout:
    """Which positions lie beside each tank.

    Without ends, ``m`` positions sit between ``m + 1`` tanks: tank ``t`` has position
    ``t - 1`` on its left and ``t`` on its right (none beyond the chain). With ends, the first
    and last positions are the end couplers and ``m - 1`` tanks lie between positions ``t``
    and ``t + 1``.
    """

    m: int
    ends: bool

    @property
    def tanks(self) -> int:
        return self.m - 1 if self.ends else self.m + 1

    def beside(self, tank: int) -> tuple[int | None, int | None]:
        if self.ends:
            return tank, tank + 1
        return (tank - 1 if tank > 0 else None), (tank if tank < self.m else None)

    def between(self, position: int) -> int:
        """The tank between positions ``position - 1`` and ``position``."""
        return position - 1 if self.ends else position

    @property
    def outer(self) -> tuple[int | None, int | None]:
        """The tank left of the first position and right of the last (none with ends)."""
        return (None, None) if self.ends else (0, self.m)


class _Fits:
    """Tank fits for the options beside each tank, each computed once."""

    def __init__(
        self,
        positions: Sequence[Sequence[ChainOption]],
        fit: TankFit,
        should_cancel: CancellationCheck | None,
        layout: _Layout,
    ) -> None:
        self.positions = positions
        self.fit = fit
        self.should_cancel = should_cancel
        self.layout = layout
        self.cache: dict[tuple[int, int | None, int | None], bool] = {}

    def tank(self, tank: int, left: int | None, right: int | None) -> bool:
        """Whether ``tank`` fits with option ``left`` of the position before it and option
        ``right`` of the position after it (``None`` where the tank has no such position)."""
        key = (tank, left, right)
        found = self.cache.get(key)
        if found is None:
            raise_if_cancelled(self.should_cancel)
            before, after = self.layout.beside(tank)
            options = []
            if left is not None:
                options.append(self.positions[before][left])
            if right is not None:
                options.append(self.positions[after][right])
            if any(option.held_fixed for option in options):
                found = False
            else:
                low = sum(option.loading_f[0] for option in options)
                high = sum(option.loading_f[1] for option in options)
                found = self.fit(tank, low, high)
            self.cache[key] = found
        return found


def _run(
    positions: Sequence[Sequence[ChainOption]],
    allowed: Sequence[Sequence[bool]],
    fits: _Fits,
    required: frozenset[int],
    start: Callable[[ChainOption], Any],
    extend: Callable[[Any, ChainOption], Any],
) -> tuple[tuple[int, ...], Any, int] | None:
    """One exact pass: the chain with the smallest key, its key and the states kept.

    ``start`` gives a one-position chain's key and ``extend`` adds a position; keys compare
    with ``<``. A tank not in ``required`` constrains nothing.
    """
    m = len(positions)
    first_tank, last_tank = fits.layout.outer
    states: list[dict[int, tuple[Any, tuple[int, ...]]]] = []
    first = {}
    for index, option in enumerate(positions[0]):
        raise_if_cancelled(fits.should_cancel)
        if not allowed[0][index]:
            continue
        if first_tank in required and not fits.tank(first_tank, None, index):
            continue
        if m == 1 and last_tank in required and not fits.tank(last_tank, index, None):
            continue
        first[index] = (start(option), (index,))
    states.append(first)
    for position in range(1, m):
        layer: dict[int, tuple[Any, tuple[int, ...]]] = {}
        last = position == m - 1
        tank = fits.layout.between(position)
        for index, option in enumerate(positions[position]):
            # Polled per option and step, not only when a fit is computed: once the fits are
            # cached, the later passes would otherwise run without a poll.
            raise_if_cancelled(fits.should_cancel)
            if not allowed[position][index]:
                continue
            if last and last_tank in required and not fits.tank(last_tank, index, None):
                continue
            best = None
            for previous, (key, chain) in states[-1].items():
                if tank in required and not fits.tank(tank, previous, index):
                    continue
                candidate = extend(key, option)
                if best is None or candidate < best[0]:
                    best = (candidate, (*chain, index))
            if best is not None:
                layer[index] = best
        states.append(layer)
    kept = sum(len(layer) for layer in states)
    if not states[-1]:
        return None
    key, chain = min(states[-1].values(), key=lambda item: item[0])
    return chain, key, kept


def _allowed(
    positions: Sequence[Sequence[ChainOption]], keep: Callable[[int, ChainOption], bool]
) -> list[list[bool]]:
    return [[keep(p, option) for option in options] for p, options in enumerate(positions)]


def _insert_descending(errors: tuple[Fraction, ...], error: Fraction) -> tuple[Fraction, ...]:
    index = 0
    while index < len(errors) and errors[index] >= error:
        index += 1
    return (*errors[:index], error, *errors[index:])


def _choose_within(
    positions: Sequence[Sequence[ChainOption]],
    pattern: tuple[int, ...],
    fits: _Fits,
    required: frozenset[int],
) -> tuple[tuple[int, ...], str, int]:
    """The objective's choice among chains with substitution ``pattern``."""
    states = 0

    def matches(p: int, option: ChainOption) -> bool:
        return int(option.substituted) == pattern[p]

    def bounded(end_bound: Fraction, bound: Fraction):
        return _allowed(
            positions,
            lambda p, o: matches(p, o) and o.error <= (end_bound if o.end else bound),
        )

    def exists(end_bound: Fraction, bound: Fraction) -> bool:
        nonlocal states
        found = _run(
            positions, bounded(end_bound, bound), fits, required, lambda o: 0, lambda k, o: 0
        )
        if found is not None:
            states = max(states, found[2])
        return found is not None

    def smallest(levels: list[Fraction], test: Callable[[Fraction], bool]) -> Fraction:
        """The smallest of ``levels`` (ascending, the last passing) that passes ``test``."""
        low, high = 0, len(levels) - 1
        while low < high:
            middle = (low + high) // 2
            if test(levels[middle]):
                high = middle
            else:
                low = middle + 1
        return levels[low]

    def shunt_and_values(option: ChainOption) -> tuple:
        return (option.shunt_pf, option.values)

    one = Fraction(1)
    if exists(one, one):

        def levels(end: bool) -> list[Fraction]:
            found = {
                option.error
                for p, options in enumerate(positions)
                for option in options
                if option.end == end and matches(p, option) and option.error <= 1
            }
            return sorted(found) or [one]

        # The divider rule first: the smallest worst end error, then the rest under it.
        end_bound = smallest(levels(True), lambda bound: exists(bound, one))
        bound = smallest(levels(False), lambda bound: exists(end_bound, bound))
        found = _run(
            positions,
            bounded(end_bound, bound),
            fits,
            required,
            shunt_and_values,
            lambda key, o: (key[0] + o.shunt_pf, key[1] + o.values),
        )
        assert found is not None
        return found[0], PASS, max(states, found[2])
    found = _run(
        positions,
        _allowed(positions, matches),
        fits,
        required,
        lambda o: ((o.error,), o.shunt_pf, o.values),
        lambda key, o: (
            _insert_descending(key[0], o.error),
            key[1] + o.shunt_pf,
            key[2] + o.values,
        ),
    )
    assert found is not None
    return found[0], LEXIMIN, max(states, found[2])


def _pattern(
    positions: Sequence[Sequence[ChainOption]], fits: _Fits, required: frozenset[int]
) -> tuple[tuple[int, ...], int] | None:
    """The substitution pattern of the entering chains (fewest, then lower positions kept)."""

    def flag(option: ChainOption) -> int:
        return int(option.substituted)

    found = _run(
        positions,
        _allowed(positions, lambda p, o: True),
        fits,
        required,
        lambda o: (flag(o), (flag(o),)),
        lambda key, o: (key[0] + flag(o), (*key[1], flag(o))),
    )
    if found is None:
        return None
    return found[1][1], found[2]


def _hopeless(positions: Sequence[Sequence[ChainOption]], fits: _Fits) -> frozenset[int]:
    """Tanks that no combination of the options beside them fits."""
    hopeless = set()
    for tank in range(fits.layout.tanks):
        before, after = fits.layout.beside(tank)
        lefts = range(len(positions[before])) if before is not None else [None]
        rights = range(len(positions[after])) if after is not None else [None]
        if not any(fits.tank(tank, left, right) for left in lefts for right in rights):
            hopeless.add(tank)
    return frozenset(hopeless)


def select_chain(
    positions: Sequence[Sequence[ChainOption]],
    fit: TankFit,
    should_cancel: CancellationCheck | None = None,
    *,
    ends: bool = False,
) -> ChainChoice:
    """The chain spec section 9 chooses (see the module docstring).

    ``positions`` lists each coupler's options (at least one each); ``fit`` says whether a
    tank (0-based) fits with a given added loading. Without ``ends`` there are
    ``len(positions) + 1`` tanks, the outer two beside one position each; with ``ends`` the
    first and last positions are the end couplers and ``len(positions) - 1`` tanks lie
    between positions. ``should_cancel`` is polled once per tank fit computed (once per pair
    of options).
    """
    if not positions or any(not options for options in positions):
        raise ValueError("Every coupler position needs at least one option")
    if ends and len(positions) < 3:
        raise ValueError("A chain with ends needs both ends and a coupler between them")
    layout = _Layout(len(positions), ends)
    fits = _Fits(positions, fit, should_cancel, layout)
    every = frozenset(range(layout.tanks))
    required = every
    hopeless: frozenset[int] = frozenset()
    found = _pattern(positions, fits, required)
    if found is None:
        hopeless = _hopeless(positions, fits)
        required = every - hopeless
        found = _pattern(positions, fits, required)
    as_asked = found is None
    if as_asked:
        # Nothing fits: no tank constrains the choice, so the fewest substitutions are the
        # positions where nothing as asked exists.
        required = frozenset()
        found = _pattern(positions, fits, required)
        assert found is not None
    pattern, pattern_states = found
    chosen, regime, states = _choose_within(positions, pattern, fits, required)
    return ChainChoice(
        chosen=chosen,
        regime=regime,
        feasible=not as_asked,
        hopeless=hopeless,
        as_asked=as_asked,
        states=max(states, pattern_states),
    )
