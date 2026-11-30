"""The joint coupler search (``shared/coupler_chain.py``) against whole-chain enumeration.

The brute force here enumerates every chain and applies spec section 9's rules as written
(substitutions, the lower-position rule, then the objective in its two regimes); it shares no
code with the dynamic program. The named cases of spec section 9 are tests of their own.
"""

from __future__ import annotations

import random
from fractions import Fraction
from itertools import product

import pytest

from filter_lib.shared.cancellation import DesignCancelled
from filter_lib.shared.coupler_chain import (
    LEXIMIN,
    PASS,
    ChainOption,
    select_chain,
)


def _option(error, *, loading=(1.0, 1.0), shunt=0, values=(1,), substituted=False, held=False):
    return ChainOption(
        kind="direct" if substituted else "tee",
        substituted=substituted,
        error=Fraction(error),
        shunt_pf=Fraction(shunt),
        values=tuple(Fraction(v) for v in values),
        loading_f=loading,
        held_fixed=held,
    )


def _tank_loads(chain, tank):
    m = len(chain)
    options = [chain[p] for p in (tank - 1, tank) if 0 <= p < m]
    if any(option.held_fixed for option in options):
        return None
    return (
        sum(option.loading_f[0] for option in options),
        sum(option.loading_f[1] for option in options),
    )


def _brute(positions, fit):
    """Spec section 9 over every chain, written out."""
    m = len(positions)
    chains = list(product(*(range(len(options)) for options in positions)))

    def feasible(chain, required):
        options = [positions[p][i] for p, i in enumerate(chain)]
        for tank in required:
            loads = _tank_loads(options, tank)
            if loads is None or not fit(tank, *loads):
                return False
        return True

    every = set(range(m + 1))
    entering = [c for c in chains if feasible(c, every)]
    as_asked = False
    if not entering:
        hopeless = set()
        for tank in every:
            if not any(feasible(c, {tank}) for c in chains):
                hopeless.add(tank)
        entering = [c for c in chains if feasible(c, every - hopeless)]
    if not entering:
        as_asked = True
        entering = chains

    def flags(chain):
        return tuple(int(positions[p][i].substituted) for p, i in enumerate(chain))

    best = min((sum(flags(c)), flags(c)) for c in entering)
    entering = [c for c in entering if (sum(flags(c)), flags(c)) == best]

    def errors(chain):
        return [positions[p][i].error for p, i in enumerate(chain)]

    def tail(chain):
        options = [positions[p][i] for p, i in enumerate(chain)]
        return (
            sum(option.shunt_pf for option in options),
            tuple(value for option in options for value in option.values),
        )

    passing = [c for c in entering if all(e <= 1 for e in errors(c))]
    if passing:
        key = min((max(errors(c)), *tail(c)) for c in passing)
        return {c for c in passing if (max(errors(c)), *tail(c)) == key}, PASS, as_asked
    key = min((tuple(sorted(errors(c), reverse=True)), *tail(c)) for c in entering)
    return (
        {c for c in entering if (tuple(sorted(errors(c), reverse=True)), *tail(c)) == key},
        LEXIMIN,
        as_asked,
    )


def _random_case(rng: random.Random, m: int):
    positions = []
    for _ in range(m):
        count = rng.randint(1, 5)
        options = []
        for index in range(count):
            substituted = index == count - 1 and count > 1 and rng.random() < 0.5
            options.append(
                _option(
                    Fraction(rng.randint(1, 16), 8),
                    loading=(rng.choice((1.0, 2.0, 3.0)), rng.choice((3.0, 4.0, 5.0))),
                    shunt=rng.choice((0, 10, 20)),
                    values=(rng.randint(1, 3), rng.randint(1, 3)),
                    substituted=substituted,
                    held=substituted and rng.random() < 0.2,
                )
            )
        positions.append(options)
    capacity = [rng.choice((4.0, 6.0, 8.0, 10.0)) for _ in range(m + 1)]
    floor = [rng.choice((0.0, 1.0, 2.0)) for _ in range(m + 1)]

    def fit(tank, low, high):
        # A synthetic tank: fits when the added loading stays within its own window.
        return floor[tank] <= low and high <= capacity[tank]

    return positions, fit


@pytest.mark.parametrize("seed", range(400))
def test_the_search_matches_whole_chain_enumeration(seed):
    rng = random.Random(seed)
    positions, fit = _random_case(rng, rng.randint(1, 4))
    choice = select_chain(positions, fit)
    best, regime, as_asked = _brute(positions, fit)
    assert choice.chosen in best
    assert choice.regime == regime
    assert choice.as_asked == as_asked


def test_no_chain_passing_every_limit_is_chosen_by_leximin():
    # Codex's rev 4 case: an error of 1.6 beside a choice of 0.25 or 0.75; nothing passes, so
    # leximin takes 0.25.
    positions = [
        [_option(Fraction(16, 10))],
        [_option(Fraction(1, 4), values=(1,)), _option(Fraction(3, 4), values=(2,))],
    ]
    choice = select_chain(positions, lambda tank, low, high: True)
    assert choice.regime == LEXIMIN
    assert choice.chosen == (0, 0)


def test_when_chains_pass_every_limit_the_smallest_worst_error_decides():
    # Every chain passes, so the worst error decides (0.80), then the shunt and the values;
    # the other coupler need not take its own smallest error. (Spec section 9's divider rule
    # ranks the end couplers' error first; the ends join the search with tapped ends.)
    positions = [
        [_option(Fraction(90, 100), values=(1,)), _option(Fraction(80, 100), values=(2,))],
        [_option(Fraction(25, 100), values=(1,)), _option(Fraction(75, 100), values=(2,))],
    ]
    choice = select_chain(positions, lambda tank, low, high: True)
    assert choice.regime == PASS
    assert choice.chosen[0] == 1  # 0.80 is the smaller worst error
    # The other coupler takes the smaller shunt or values within that bound (both <= 0.80).
    assert choice.chosen[1] == 0


def test_a_forced_tee_over_its_limit_is_kept_against_a_direct_part_within_it():
    tee = _option(Fraction(11, 10))
    direct = _option(Fraction(9, 10), substituted=True)
    choice = select_chain([[tee, direct]], lambda tank, low, high: True)
    assert choice.chosen == (0,)
    assert choice.regime == LEXIMIN


def test_two_tees_that_cannot_share_a_tank_keep_the_lower_position():
    big = (3.0, 3.0)
    small = (0.5, 0.5)
    positions = [
        [_option(Fraction(1, 2), loading=big), _option(1, loading=small, substituted=True)],
        [_option(Fraction(1, 2), loading=big), _option(1, loading=small, substituted=True)],
    ]

    def fit(tank, low, high):
        # Each T fits alone beside the middle tank, not both.
        return tank != 1 or high <= 4.0

    choice = select_chain(positions, fit)
    assert choice.chosen == (0, 1)


def test_equal_cost_ties_go_to_the_first_listed_and_stay_stable():
    positions = [[_option(Fraction(1, 2)), _option(Fraction(1, 2))]] * 3
    first = select_chain(positions, lambda tank, low, high: True)
    assert first.chosen == (0, 0, 0)
    assert select_chain(positions, lambda tank, low, high: True) == first


def test_a_tank_no_option_can_fit_does_not_disable_the_others():
    positions = [
        [
            _option(Fraction(1, 2), loading=(3.0, 3.0)),
            _option(1, loading=(1.0, 1.0), substituted=True),
        ],
        [_option(Fraction(1, 2), loading=(1.0, 1.0))],
    ]

    def fit(tank, low, high):
        if tank == 2:
            return False  # an end tank that fails whatever is chosen
        return high <= 2.0

    choice = select_chain(positions, fit)
    assert choice.hopeless == frozenset({2})
    assert choice.feasible
    assert choice.chosen == (1, 0)


def test_when_nothing_fits_every_coupler_keeps_what_was_asked():
    big, small = (3.0, 3.0), (1.0, 1.0)
    positions = [
        [_option(Fraction(1, 2), loading=big), _option(1, loading=small, substituted=True)]
    ] * 2

    def fit(tank, low, high):
        # Tank 1 needs the direct part beside it, tank 2 both Ts: each can fit, not both.
        if tank == 0:
            return high <= 1.5
        if tank == 1:
            return low >= 5.5
        return True

    choice = select_chain(positions, fit)
    assert choice.as_asked and not choice.feasible
    assert choice.hopeless == frozenset()
    assert choice.chosen == (0, 0)


def test_kept_states_are_bounded_at_nine_resonators():
    rng = random.Random(9)
    positions = [
        [
            _option(Fraction(rng.randint(1, 30), 10), loading=(1.0, rng.uniform(1.0, 3.0)))
            for _ in range(24)
        ]
        + [_option(1, substituted=True)]
        for _ in range(8)
    ]
    choice = select_chain(positions, lambda tank, low, high: high <= 5.0)
    assert choice.states <= 8 * 25


def test_cancellation_is_polled_per_tank_fit():
    calls = {"count": 0}

    def cancel():
        calls["count"] += 1
        return calls["count"] > 3

    positions = [[_option(Fraction(1, 2))] * 5] * 8
    with pytest.raises(DesignCancelled):
        select_chain(positions, lambda tank, low, high: False, cancel)
