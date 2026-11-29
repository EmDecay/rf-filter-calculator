"""E-series preferred-value matching and the builder-facing recommendation policy.

Raw search (``find_closest_single``/``find_parallel_combo``) returns the nearest
preferred values. ``match_component`` then applies the calculator policy: a single
part within 1 % wins, a parallel pair must improve the absolute error by at least
0.5 percentage points, and additive (capacitor) targets below 1 pF require an
explicit expert override. Expected values below are worked by hand from the
IEC 60063 tables.
"""

import math
import sys
from fractions import Fraction

import pytest

from filter_lib.shared.eseries import (
    BELOW_SMALLEST_SOURCED_STATUS,
    DEFAULT_MATCH_POLICY,
    E_SERIES,
    LEGACY_SINGLE_WITHIN_PCT,
    TOLERANCE_NOT_SOURCED,
    MatchPolicy,
    find_closest_single,
    find_parallel_combo,
    match_component,
)
from tests.capacitor_interval_oracle import best_choice

PF = 1e-12
NF = 1e-9


class TestPreferredValueTables:
    @pytest.mark.parametrize(("series", "size"), [("E12", 12), ("E24", 24), ("E96", 96)])
    def test_series_is_one_strictly_increasing_decade(self, series, size):
        values = E_SERIES[series]

        assert len(values) == size
        assert values[0] == 1.0
        assert all(low < high for low, high in zip(values, values[1:]))
        assert values[-1] < 10.0

    def test_e12_and_e24_match_the_iec_60063_tables(self):
        """E24 is not the rounded geometric series: 2.7-4.7 and 8.2 are historical values."""
        iec_e24 = [
            1.0, 1.1, 1.2, 1.3, 1.5, 1.6, 1.8, 2.0, 2.2, 2.4, 2.7, 3.0,
            3.3, 3.6, 3.9, 4.3, 4.7, 5.1, 5.6, 6.2, 6.8, 7.5, 8.2, 9.1,
        ]  # fmt: skip

        assert E_SERIES["E24"] == iec_e24
        assert E_SERIES["E24"] != [round(10 ** (k / 24), 1) for k in range(24)]
        assert E_SERIES["E12"] == iec_e24[::2]

    def test_e96_is_the_three_digit_geometric_series(self):
        assert E_SERIES["E96"] == [round(10 ** (k / 96), 2) for k in range(96)]

    @pytest.mark.parametrize("series", ["E12", "E24", "E96"])
    @pytest.mark.parametrize(
        "decade", [-321, -310, -300, -15, -13, -12, -11, -10, -9, -6, 0, 3, 300, 306]
    )
    def test_every_part_is_the_binary64_value_nearest_its_decimal(self, series, decade):
        """82 pF was 8.199999999999999e-11 after two binary64 roundings; machine output now
        prints every preferred value exactly as it is written."""
        for mantissa in E_SERIES[series]:
            written = float(f"{mantissa!r}e{decade}")

            value, error = find_closest_single(written, series)

            assert value == written
            assert error == 0.0


class TestClosestSingle:
    @pytest.mark.parametrize("series", ["E12", "E24", "E96"])
    def test_every_preferred_value_matches_itself_in_any_decade(self, series):
        for decade in (-12, -6, 0, 3):
            for value in E_SERIES[series]:
                target = value * 10.0**decade
                matched, error = find_closest_single(target, series)
                assert matched == pytest.approx(target, rel=1e-12, abs=0)
                assert error == pytest.approx(0.0, abs=1e-9)

    @pytest.mark.parametrize(
        ("target_pf", "series", "expected_pf", "expected_error_pct"),
        [
            (108.0, "E24", 110.0, 1.851852),  # 110 is closer than 100 (-7.41 %)
            (95.0, "E24", 91.0, -4.210526),  # 91 is closer than 100 (+5.26 %)
            (123.0, "E12", 120.0, -2.439024),  # E12 has no 1.3
            (123.0, "E96", 124.0, 0.813008),  # E96 has no 1.20
            (347.0, "E12", 330.0, -4.899135),
            (347.0, "E24", 360.0, 3.746398),
            (347.0, "E96", 348.0, 0.288184),
        ],
    )
    def test_nearest_value_and_signed_error_relative_to_target(
        self, target_pf, series, expected_pf, expected_error_pct
    ):
        matched, error = find_closest_single(target_pf * PF, series)

        assert matched == pytest.approx(expected_pf * PF, rel=1e-12, abs=0)
        assert error == pytest.approx(expected_error_pct, abs=1e-6)

    @pytest.mark.parametrize(
        ("target_pf", "series", "expected_error_pct"),
        [
            (9.8, "E12", 2.040816),  # E12 tops out at 8.2 pF (-16.3 %) within the decade.
            (9.6, "E24", 4.166667),  # 9.1 pF is -5.21 %.
            (9.9, "E96", 1.010101),  # 9.76 pF is -1.41 %.
        ],
    )
    def test_next_decade_value_wins_near_upper_boundary(
        self, target_pf, series, expected_error_pct
    ):
        matched, error = find_closest_single(target_pf * PF, series)

        assert matched == pytest.approx(10 * PF, rel=1e-12, abs=0)
        assert error == pytest.approx(expected_error_pct, abs=1e-6)

    @pytest.mark.parametrize("target", [5e-324, 1e-320, 1e308])
    def test_extreme_preferred_values_match_exactly(self, target):
        assert find_closest_single(target, "E24") == (target, 0.0)

    def test_candidates_that_overflow_are_skipped(self):
        """At the float maximum the in-decade 1.8e308 is infinite, so 1.6e308 is chosen."""
        matched, error = find_closest_single(sys.float_info.max, "E24")

        assert matched == pytest.approx(1.6e308, rel=1e-12)
        assert error == pytest.approx(-10.997046, abs=1e-6)


_MATCHERS = {
    "single": lambda target, series: find_closest_single(target, series),
    "parallel": lambda target, series: find_parallel_combo(target, series, mode="additive"),
    "match": lambda target, series: match_component(target, series, parallel_mode="additive"),
}


class TestInputValidation:
    @pytest.mark.parametrize("target", [0, -1e-12, float("nan"), float("inf"), True, "1e-12", None])
    @pytest.mark.parametrize("matcher", sorted(_MATCHERS))
    def test_target_must_be_a_positive_finite_real(self, matcher, target):
        with pytest.raises(ValueError, match="positive and finite"):
            _MATCHERS[matcher](target, "E24")

    @pytest.mark.parametrize("series", ["E48", "e24", None, 24, []])
    @pytest.mark.parametrize("matcher", sorted(_MATCHERS))
    def test_series_must_be_e12_e24_or_e96(self, matcher, series):
        with pytest.raises(ValueError, match="Unknown series"):
            _MATCHERS[matcher](PF, series)

    @pytest.mark.parametrize("mode", [None, "auto", "series"])
    def test_parallel_mode_is_required(self, mode):
        """Component physics (sum vs reciprocal sum) cannot be inferred from a value."""
        with pytest.raises(ValueError, match="Mode is required"):
            find_parallel_combo(50 * PF, "E24", mode=mode)
        with pytest.raises(ValueError, match="Mode is required"):
            match_component(50 * PF, "E24", parallel_mode=mode)

    @pytest.mark.parametrize("mode", ["additive", "harmonic"])
    @pytest.mark.parametrize("ratio_limit", [0.5, True, "10", None, float("nan"), float("inf")])
    def test_ratio_limit_must_be_finite_and_at_least_one(self, mode, ratio_limit):
        with pytest.raises(ValueError, match="ratio_limit must be finite and >= 1"):
            find_parallel_combo(1e-9, "E24", mode=mode, ratio_limit=ratio_limit)

    @pytest.mark.parametrize("minimum_value", [0.0, -PF, float("nan"), True, "1e-12"])
    def test_minimum_part_value_must_be_positive_and_finite(self, minimum_value):
        with pytest.raises(ValueError, match="minimum_value must be positive and finite"):
            find_parallel_combo(PF, "E24", mode="additive", minimum_value=minimum_value)

    @pytest.mark.parametrize("policy", [0, object(), {"allow_sub_pf": True}])
    def test_match_component_requires_policy_instance(self, policy):
        with pytest.raises(ValueError, match="MatchPolicy"):
            match_component(PF, parallel_mode="additive", policy=policy)

    @pytest.mark.parametrize(
        ("field", "value"),
        [
            ("min_parallel_improvement_pct_points", True),
            ("min_parallel_improvement_pct_points", -0.5),
            ("min_parallel_improvement_pct_points", float("nan")),
            ("minimum_capacitance_f", True),
            ("minimum_capacitance_f", 0.0),
            ("minimum_capacitance_f", float("inf")),
            ("allow_sub_pf", 1),
            ("allow_sub_pf", None),
        ],
    )
    def test_policy_rejects_invalid_fields(self, field, value):
        with pytest.raises(ValueError, match=field):
            MatchPolicy(**{field: value})

    @pytest.mark.parametrize(
        ("field", "value", "message"),
        [
            ("grade", "loose", "Capacitor grade must be standard or tight"),
            ("tolerance_override_pct", 100, "Capacitor tolerance must be at least 0%"),
            ("tolerance_override_pct", True, "Capacitor tolerance must be at least 0%"),
            ("tolerance_override_pct", float("nan"), "Capacitor tolerance must be at least 0%"),
            ("stray_capacitance_f", -1e-15, "Stray capacitance must be from 0 to 10 pF"),
            ("stray_capacitance_f", 11e-12, "Stray capacitance must be from 0 to 10 pF"),
            ("stray_capacitance_f", float("inf"), "Stray capacitance must be from 0 to 10 pF"),
        ],
    )
    def test_policy_rejects_invalid_capacitor_policy(self, field, value, message):
        with pytest.raises(ValueError, match=message):
            MatchPolicy(**{field: value})

    def test_the_one_percent_single_part_window_is_no_longer_an_option(self):
        """The worst-case rule has no single-part window; the nominal rule keeps a fixed 1%."""
        with pytest.raises(TypeError):
            MatchPolicy(prefer_single_within_pct=0)  # type: ignore[call-arg]
        assert LEGACY_SINGLE_WITHIN_PCT == 1.0


class TestParallelCombinations:
    def test_additive_pair_sums_to_target(self):
        """99 pF = 24 pF + 75 pF (or 43 + 56) exactly."""
        (low, high), value, error = find_parallel_combo(99 * PF, "E24", mode="additive")

        assert (low, high) in [
            pytest.approx((24 * PF, 75 * PF), rel=1e-12, abs=0),
            pytest.approx((43 * PF, 56 * PF), rel=1e-12, abs=0),
        ]
        assert value == pytest.approx(low + high, rel=1e-15, abs=0)
        assert value == pytest.approx(99 * PF, rel=1e-12, abs=0)
        assert error == pytest.approx(0.0, abs=1e-9)

    def test_harmonic_pair_combines_reciprocally(self):
        """0.75 uH = 1 uH || 3 uH = 1.2 uH || 2 uH = 1.5 uH || 1.5 uH exactly."""
        (low, high), value, error = find_parallel_combo(0.75e-6, "E24", mode="harmonic")

        assert low <= high
        assert low > 0.75e-6
        assert value == pytest.approx(low * high / (low + high), rel=1e-12, abs=0)
        assert value == pytest.approx(0.75e-6, rel=1e-12, abs=0)
        assert error == pytest.approx(0.0, abs=1e-9)

    @pytest.mark.parametrize(
        ("target", "mode"),
        [
            (11.0, "additive"),  # 1 + 10 = 11: E12 has no 11, and no other pair is exact.
            (10.0 / 11.0, "harmonic"),  # 1 || 10 = 10/11; 1.2 || 3.9 misses by +1 %.
        ],
    )
    def test_ratio_limit_is_inclusive_at_exactly_ten_to_one(self, target, mode):
        """Decade-0 parts make 10.0 / 1.0 exactly 10 in binary64, so the limit itself is tested."""
        (low, high), value, error = find_parallel_combo(target, "E12", mode=mode)

        assert (low, high) == (1.0, 10.0)
        assert value == pytest.approx(target, rel=1e-15, abs=0)
        assert error == pytest.approx(0.0, abs=1e-12)

    @pytest.mark.parametrize("mode", ["additive", "harmonic"])
    @pytest.mark.parametrize("decade", range(-15, 4))
    def test_exact_ten_to_one_pairs_are_inside_the_limit_in_every_decade(self, decade, mode):
        """v + 10v and v || 10v are exact for every E12 v; scaled parts once divided to 10 + 1 ulp.

        In binary64, 100 pF / 10 pF is 10.000000000000002 while 1 nF / 100 pF is 10.0, so the
        decision used to depend on the decade. Each target below has an exact 10:1 pair.
        """
        for value in E_SERIES["E12"]:
            low, high = float(f"{value}e{decade}"), float(f"{value}e{decade + 1}")
            target = low + high if mode == "additive" else low * high / (low + high)

            pair, _, error = find_parallel_combo(target, "E12", mode=mode)

            assert error == pytest.approx(0.0, abs=1e-9), (value, pair)
            assert pair[1] / pair[0] < 10 * (1 + 1e-12)

    @pytest.mark.parametrize("series", ["E12", "E24", "E96"])
    @pytest.mark.parametrize("mode", ["additive", "harmonic"])
    @pytest.mark.parametrize("target", [5e-324, 1e-323, 2e-323, 1e-321])
    def test_subnormal_targets_never_combine_a_zero_valued_part(self, target, mode, series):
        """Candidates a decade below a subnormal target underflow to 0.0; such a "part" would
        complete an exact additive pair with no capacitor at all."""
        result = find_parallel_combo(target, series, mode=mode)

        if result is not None:
            (low, high), value, _ = result
            assert low > 0 and high > 0 and value > 0

    @pytest.mark.parametrize("decade", [-12, -9, -6, 0])
    def test_a_fractional_ratio_limit_excludes_wider_additive_pairs(self, decade):
        """At 4.34 the unrestricted best is 0.47 + 3.9 (8.3:1); a 3.3 limit gives 1.0 + 3.3."""
        target = float(f"4.34e{decade}")

        wide, _, _ = find_parallel_combo(target, "E12", mode="additive")
        limited, _, _ = find_parallel_combo(target, "E12", mode="additive", ratio_limit=3.3)

        assert wide == pytest.approx(
            (float(f"0.47e{decade}"), float(f"3.9e{decade}")), rel=1e-12, abs=0
        )
        assert limited == pytest.approx(
            (float(f"1e{decade}"), float(f"3.3e{decade}")), rel=1e-12, abs=0
        )

    @pytest.mark.parametrize("decade", [-9, -6, -3])
    def test_exact_harmonic_ties_go_to_the_most_balanced_pair(self, decade):
        """0.75 = 1 || 3 = 1.2 || 2 = 1.5 || 1.5 exactly in E24; the equal pair is chosen."""
        (low, high), value, error = find_parallel_combo(
            float(f"0.75e{decade}"), "E24", mode="harmonic"
        )

        assert (low, high) == (float(f"1.5e{decade}"), float(f"1.5e{decade}"))
        assert value == float(f"0.75e{decade}")
        assert error == 0.0

    @pytest.mark.parametrize("mode", ["additive", "harmonic"])
    @pytest.mark.parametrize(
        "target", [3.183e-10, 1.1e-10, 7.77e-12, 2.9e-9, 4.44e-7, 1.234e-5, 6.1e-15]
    )
    def test_pair_value_is_the_correctly_rounded_exact_combination(self, target, mode):
        """47 pF + 270 pF printed as 3.1700000000000004e-10; the pair value now rounds once
        from the exact combination of the two written parts."""
        (low, high), value, _ = find_parallel_combo(target, "E24", mode=mode)
        low_exact, high_exact = Fraction(repr(low)), Fraction(repr(high))
        exact = (
            low_exact + high_exact
            if mode == "additive"
            else low_exact * high_exact / (low_exact + high_exact)
        )

        assert value == float(exact)

    @pytest.mark.parametrize("decade", [-13, -12, -11, -10, -9, -6, 0])
    def test_exact_ties_go_to_the_most_balanced_pair_in_every_decade(self, decade):
        """143 = 13 + 130 = 33 + 110 = 43 + 100 = 68 + 75 in E24, all exact.

        With the ratio limit decided exactly, the first pair found (13 + 130, at 10:1)
        used to win; the balanced 68 + 75 is chosen in every decade.
        """
        target = float(f"143e{decade}")

        (low, high), _, error = find_parallel_combo(target, "E24", mode="additive")

        assert (low, high) == pytest.approx(
            (float(f"68e{decade}"), float(f"75e{decade}")), rel=1e-12, abs=0
        )
        assert error == pytest.approx(0.0, abs=1e-9)

    # At 11 pF the 1 pF part's ±0.25 pF tolerance makes another choice better under the
    # worst-case rule; every other decade gives the same exact 10:1 pair.
    @pytest.mark.parametrize("scale", [1e-12, 1e-11, 1e-10, 1e-9, 1e-6, 1.0, 1e3])
    def test_recommended_ten_to_one_pair_does_not_depend_on_the_decade(self, scale):
        """110·s = 10·s + 100·s exactly; E12's nearest singles, 100·s and 120·s, miss by 9.1 %.

        At s = 1 pF the pair was rejected and 27 pF + 82 pF (-0.91 %) recommended instead.
        """
        match = match_component(110 * scale, "E12", parallel_mode="additive")

        assert match.recommended_kind == "parallel"
        assert match.parallel == pytest.approx((10 * scale, 100 * scale), rel=1e-12, abs=0)
        assert match.parallel_error_pct == pytest.approx(0.0, abs=1e-9)

    def test_recommended_harmonic_ten_to_one_pair_does_not_depend_on_the_decade(self):
        """1 uH || 10 uH = 0.909 uH exactly; 1.2 uH || 3.9 uH (+0.94 %) was chosen instead."""
        match = match_component(10 / 11 * 1e-6, "E12", parallel_mode="harmonic")

        assert match.recommended_kind == "parallel"
        assert match.parallel == pytest.approx((1e-6, 10e-6), rel=1e-12, abs=0)
        assert match.parallel_error_pct == pytest.approx(0.0, abs=1e-9)

    @pytest.mark.parametrize("decade", [-12, -9, 0, 3])
    def test_ratio_limit_is_read_as_the_decimal_written(self, decade):
        """4.3 = 1.0 + 3.3 is E12's only exact pair; a 3.3 limit admits exactly that 3.3:1 spread.

        The binary64 value of 3.3 is slightly below 3.3, so reading it exactly would exclude
        the pair, and the scaled-float quotient differs by decade.
        """
        target = float(f"4.3e{decade}")

        pair, _, error = find_parallel_combo(target, "E12", mode="additive", ratio_limit=3.3)

        assert pair == pytest.approx(
            (float(f"1e{decade}"), float(f"3.3e{decade}")), rel=1e-12, abs=0
        )
        assert error == pytest.approx(0.0, abs=1e-9)

    @pytest.mark.parametrize(
        ("target", "mode", "equal_part"),
        [
            (2.4, "additive", 1.2),  # 1.1 + 1.3 is also exact but unequal.
            (0.75e-6, "harmonic", 1.5e-6),  # 1 uH || 3 uH is also exact but unequal.
        ],
    )
    def test_ratio_limit_of_one_allows_only_equal_parts(self, target, mode, equal_part):
        (low, high), value, error = find_parallel_combo(target, "E24", mode=mode, ratio_limit=1)

        assert (low, high) == pytest.approx((equal_part, equal_part), rel=1e-12, abs=0)
        assert value == pytest.approx(target, rel=1e-12, abs=0)
        assert error == pytest.approx(0.0, abs=1e-9)

    def test_harmonic_minimum_part_value_is_inclusive(self):
        """0.75 = 1.5 || 1.5; 1 || 3 and 1.2 || 2 use parts below the 1.5 floor."""
        pair, value, error = find_parallel_combo(0.75, "E24", mode="harmonic", minimum_value=1.5)

        assert pair == (1.5, 1.5)
        assert value == pytest.approx(0.75, rel=1e-15, abs=0)
        assert error == pytest.approx(0.0, abs=1e-12)

    def test_ratio_limit_excludes_wider_pairs(self):
        """99.2 pF is exactly 8.2 pF + 91 pF, a spread of 11.1 that the default limit forbids."""
        (low, high), value, error = find_parallel_combo(
            99.2 * PF, "E24", mode="additive", ratio_limit=12
        )
        assert (low, high) == pytest.approx((8.2 * PF, 91 * PF), rel=1e-12, abs=0)
        assert error == pytest.approx(0.0, abs=1e-9)

        (low, high), value, error = find_parallel_combo(99.2 * PF, "E24", mode="additive")
        assert high / low <= 10
        assert value == pytest.approx(99 * PF, rel=1e-12, abs=0)
        assert error == pytest.approx(-0.201613, abs=1e-6)

    @pytest.mark.parametrize(
        ("target", "mode", "minimum_value"),
        [(PF, "additive", 1e-9), (1e-6, "harmonic", 1e-3)],
    )
    def test_no_pair_when_every_candidate_is_below_minimum(self, target, mode, minimum_value):
        assert find_parallel_combo(target, "E24", mode=mode, minimum_value=minimum_value) is None

    @pytest.mark.parametrize(
        ("target", "mode", "minimum_value", "expected_pair"),
        [
            # 0.62 pF + 0.75 pF would be exact; the smallest legal sum is 1 + 1 pF.
            (1.37 * PF, "additive", PF, (PF, PF)),
            # 1.3 uH || 3 uH is within 0.33 %, but 1.3 uH is below the floor.
            (0.91e-6, "harmonic", 1.5e-6, (1.8e-6, 1.8e-6)),
        ],
    )
    def test_minimum_part_value_applies_to_both_parts(
        self, target, mode, minimum_value, expected_pair
    ):
        unconstrained = find_parallel_combo(target, "E24", mode=mode)
        assert min(unconstrained[0]) < minimum_value

        pair, _, _ = find_parallel_combo(target, "E24", mode=mode, minimum_value=minimum_value)
        assert pair == pytest.approx(expected_pair, rel=1e-12, abs=0)

    def test_harmonic_search_skips_companions_beyond_float_range(self):
        """Every companion needed to reach 1e308 in parallel overflows, so there is no pair."""
        assert find_parallel_combo(1e308, "E24", mode="harmonic") is None

    def test_harmonic_pair_value_survives_reciprocal_overflow(self):
        """1/v overflows for subnormal parts, which once collapsed the pair to 0.0 (-100 %)."""
        target = 1e-310
        (low, high), value, error = find_parallel_combo(target, "E24", mode="harmonic")

        scale = 1e300
        scaled_low, scaled_high = low * scale, high * scale
        expected = scaled_low * scaled_high / (scaled_low + scaled_high) / scale
        assert value > 0
        assert value == pytest.approx(expected, rel=1e-12, abs=0)
        assert error == pytest.approx((value - target) / target * 100, rel=1e-12, abs=0)
        assert abs(error) < 5

        match = match_component(target, "E24", parallel_mode="harmonic")
        assert match.raw_parallel_improvement_pct_points == pytest.approx(
            abs(match.single_error_pct) - abs(error), rel=1e-12, abs=0
        )
        assert match.raw_parallel_improvement_pct_points > -5


class TestRecommendationPolicy:
    def test_default_policy_contract(self):
        assert DEFAULT_MATCH_POLICY == MatchPolicy(
            min_parallel_improvement_pct_points=0.5,
            minimum_capacitance_f=1e-12,
            allow_sub_pf=False,
            grade="standard",
            tolerance_override_pct=None,
            stray_capacitance_f=0.2e-12,
        )

    # The nominal rule (single part within 1 %, else a pair 0.5 points closer) still chooses
    # capacitors the sourced series does not make, such as these values in nF (above 10 nF).
    def test_single_part_within_one_percent_wins_even_when_a_pair_is_better(self):
        # 100 nF is +0.990 %; 24 nF + 75 nF = 99 nF would be -0.020 %.
        match = match_component(99.0197 * NF, "E24", parallel_mode="additive")

        assert match.status == TOLERANCE_NOT_SOURCED
        assert match.single_error_pct == pytest.approx(0.990005, abs=1e-6)
        assert match.parallel_improvement_pct_points == pytest.approx(0.970110, abs=1e-6)
        assert match.recommended_kind == "single"
        assert match.recommendation_reason == "single_within_preferred_error"
        assert match.prefers_parallel is False
        assert match.selected_components == (match.single_value,)
        assert match.parallel is None and match.parallel_value is None

    def test_single_part_just_outside_one_percent_yields_to_a_better_pair(self):
        # 100 nF is +1.010 %; 24 nF + 75 nF = 99 nF is -0.0001 %.
        match = match_component(99.0001 * NF, "E24", parallel_mode="additive")

        assert match.status == TOLERANCE_NOT_SOURCED
        assert match.single_error_pct == pytest.approx(1.009999, abs=1e-6)
        assert match.recommended_kind == "parallel"
        assert match.recommendation_reason == "parallel_materially_improves_error"
        assert match.prefers_parallel is True
        assert match.selected_value == match.parallel_value
        assert match.parallel_value == pytest.approx(99 * NF, rel=1e-12, abs=0)
        assert match.selected_components == match.parallel

    @pytest.mark.parametrize(
        ("target_pf", "improvement", "kind", "reason"),
        [
            # 240 pF is +1.0952 %; 236 pF is -0.5897 %. 236 pF is 36 + 200 or 56 + 180
            # exactly, and the exact tie goes to the more balanced 56 pF + 180 pF.
            (237.40, 0.505476, "parallel", "parallel_materially_improves_error"),
            # 240 pF is +1.0909 %; 236 pF is -0.5939 %.
            (237.41, 0.497030, "single", "parallel_improvement_below_policy_threshold"),
        ],
    )
    def test_pair_must_improve_absolute_error_by_half_a_percentage_point(
        self, target_pf, improvement, kind, reason
    ):
        match = match_component(target_pf * NF, "E24", parallel_mode="additive")

        assert match.status == TOLERANCE_NOT_SOURCED
        assert match.parallel_improvement_pct_points == pytest.approx(improvement, abs=1e-6)
        assert match.recommended_kind == kind
        assert match.recommendation_reason == reason
        if kind == "single":
            assert match.parallel is None
            assert match.parallel_value is None
            assert match.parallel_error_pct is None
        else:
            assert match.parallel == pytest.approx((56 * NF, 180 * NF), rel=1e-12, abs=0)

    def test_policy_thresholds_are_inclusive(self):
        """A reported improvement exactly at the threshold satisfies it (nominal rule)."""
        reference = match_component(138.8 * NF, "E24", parallel_mode="additive")
        improvement = reference.parallel_improvement_pct_points

        def kind(**policy_fields):
            policy = MatchPolicy(**policy_fields)
            return match_component(
                138.8 * NF, "E24", parallel_mode="additive", policy=policy
            ).recommended_kind

        assert kind(min_parallel_improvement_pct_points=improvement) == "parallel"
        assert (
            kind(min_parallel_improvement_pct_points=math.nextafter(improvement, math.inf))
            == "single"
        )

    @pytest.mark.parametrize(
        ("mode", "expected_pair_pf", "expected_error_pct"),
        [
            ("additive", (39.0, 100.0), 0.144092),  # 39 + 100 = 139 pF
            ("harmonic", (240.0, 330.0), 0.106173),  # 240 || 330 = 138.947 pF
        ],
    )
    def test_materially_better_pair_is_selected(self, mode, expected_pair_pf, expected_error_pct):
        # The single 130 pF part is -6.340 % from 138.8 pF.
        match = match_component(138.8 * PF, "E24", parallel_mode=mode)

        assert match.single_value == pytest.approx(130 * PF, rel=1e-12, abs=0)
        assert match.single_error_pct == pytest.approx(-6.340058, abs=1e-6)
        assert match.recommended_kind == "parallel"
        assert match.parallel == pytest.approx(
            tuple(v * PF for v in expected_pair_pf), rel=1e-12, abs=0
        )
        assert match.parallel_error_pct == pytest.approx(expected_error_pct, abs=1e-6)

    @pytest.mark.parametrize("scale", [1e-12, 1e-9, 1e-6])
    def test_recommendation_is_decade_invariant(self, scale):
        match = match_component(138.8 * scale, "E24", parallel_mode="additive")

        assert match.recommended_kind == "parallel"
        assert match.single_error_pct == pytest.approx(-6.340058, abs=1e-6)
        assert match.parallel == pytest.approx((39 * scale, 100 * scale), rel=1e-12, abs=0)

    def test_one_picofarad_is_automatically_selectable(self):
        match = match_component(PF, "E24", parallel_mode="additive")

        assert match.status == "recommended"
        assert match.recommended_kind == "single"
        assert match.selected_components == (PF,)
        assert match.warnings == ()

    @pytest.mark.parametrize("target", [math.nextafter(PF, 0), 0.62 * PF, 0.5 * PF])
    def test_capacitance_below_one_picofarad_requires_expert_override(self, target):
        match = match_component(target, "E24", parallel_mode="additive")

        assert match.status == "expert_override_required"
        assert match.recommended_kind == "none"
        assert match.recommendation_reason == "target_below_automatic_capacitance_floor"
        assert match.selected_value is None
        assert match.selected_components is None
        assert match.best_value == target  # exact target, never a disallowed part
        assert match.parallel is None
        assert match.warnings == (
            "Below 1 pF no part is chosen automatically. Choose one manually, or turn on "
            '"Allow capacitors below 1 pF" (--allow-sub-pf).',
        )

    def test_capacitance_floor_applies_only_to_additive_matching(self):
        match = match_component(0.62 * PF, "E24", parallel_mode="harmonic")

        assert match.status == "recommended"
        assert match.recommended_kind == "single"
        assert match.selected_value == pytest.approx(0.62 * PF, rel=1e-12, abs=0)

    @pytest.mark.parametrize("target", [math.nextafter(0.5 * PF, 0), 0.0899 * PF, 5e-324])
    def test_capacitance_below_half_a_picofarad_never_gets_a_part(self, target):
        for policy in (DEFAULT_MATCH_POLICY, MatchPolicy(allow_sub_pf=True)):
            match = match_component(target, "E24", parallel_mode="additive", policy=policy)

            assert match.status == BELOW_SMALLEST_SOURCED_STATUS
            assert match.recommendation_reason == "target_below_smallest_sourced_value"
            assert match.selected_components is None and match.best_value == target
            assert match.warnings[0] == (
                "No part is chosen: the calculated value is below the smallest sourced value "
                '(0.5 pF), even with "Allow capacitors below 1 pF". Choose one manually.'
            )
            # The reference is the smallest sourced part; its error is left out when it is too
            # large for a float (a subnormal target), never replaced by an unsourced value.
            assert match.nearest_value == 0.5 * PF
            assert (match.nearest_error_pct is None) is (target == 5e-324)

    def test_default_floor_excludes_sub_pf_parts_from_pairs(self):
        """1.37 pF: every pair of >= 1 pF parts sums to >= 2 pF, so no pair without the switch."""
        default = match_component(1.37 * PF, "E24", parallel_mode="additive")
        assert default.recommended_kind == "single"
        assert default.selected_value == pytest.approx(1.3 * PF, rel=1e-12, abs=0)
        assert default.recommendation_reason == "single_worst_case_is_best"

        # With it, pairs of fine steps (0.5 + 0.9 pF) compete; 1.3 pF still scores best.
        expert = match_component(
            1.37 * PF, "E24", parallel_mode="additive", policy=MatchPolicy(allow_sub_pf=True)
        )
        expected, _score = best_choice(Fraction("1.37"), allow_sub_pf=True)
        assert expected == (Fraction("1.3"),)
        assert expert.selected_components == (1.3e-12,)
        assert expert.status == "recommended"

    def test_expert_override_selects_a_sourced_fine_step(self):
        match = match_component(
            0.62 * PF, "E24", parallel_mode="additive", policy=MatchPolicy(allow_sub_pf=True)
        )

        assert match.status == "recommended" and match.tolerance_sourced is True
        assert match.recommended_kind == "single"
        assert match.selected_components == (0.6e-12,)

    def test_pair_search_skips_overflowing_candidates_at_float_maximum(self):
        match = match_component(sys.float_info.max, "E24", parallel_mode="additive")

        assert match.recommended_kind == "parallel"
        # 1.8e307 + 1.6e308 and 6.8e307 + 1.1e308 are both exactly 1.78e308; the tie goes
        # to the more balanced pair.
        assert match.parallel == pytest.approx((6.8e307, 1.1e308), rel=1e-12)
        assert math.isfinite(match.parallel_value)
        assert match.parallel_error_pct == pytest.approx(-0.984213, abs=1e-6)

    def test_policy_summary_describes_thresholds_and_floor(self):
        assert DEFAULT_MATCH_POLICY.summary() == (
            "worst-case;grade=standard;"
            "grade-tolerance=0.5-0.9pF:0.1pF/1-5pF:0.25pF/5.1-9.9pF:0.5pF/10-10000pF:5%;"
            "part-tolerance=larger-of-grade-and-override;tolerance-override=none;"
            "not-sourced-tolerance=5%(assumed);"
            "not-sourced-floor=<=0.9pF:0.1pF/1-5pF:0.25pF/5.1-9.9pF:0.5pF/>=10pF:5%;"
            "stray=0.2pF(assumed);parallel-improvement>=0.5pp;minimum-cap=1pF"
        )
        expert = MatchPolicy(
            min_parallel_improvement_pct_points=0,
            allow_sub_pf=True,
            grade="tight",
            tolerance_override_pct=3,
            stray_capacitance_f=0,
        )
        assert expert.summary() == (
            "worst-case;grade=tight;"
            "grade-tolerance=0.5-0.9pF:0.05pF/1-5pF:0.1pF/5.1-9.9pF:0.25pF/10-910pF:2%/1000-10000pF:5%;"
            "part-tolerance=larger-of-grade-and-override;"
            "tolerance-override=3%;not-sourced-tolerance=3%(assumed);"
            "not-sourced-floor=<=0.9pF:0.05pF/1-5pF:0.1pF/5.1-9.9pF:0.25pF/10-910pF:2%/"
            ">=1000pF:5%;"
            "stray=0pF(assumed);parallel-improvement>=0pp;minimum-cap=0.5pF"
        )
        assert expert.as_dict() == {
            "rule": "worst_case_interval",
            "capacitor_series": "Murata GRM1885C1H…A01",
            "capacitor_grade": "tight",
            "grade_tolerances": "±0.05 pF (0.5–0.9 pF), ±0.1 pF (1–5 pF), ±0.25 pF "
            "(5.1–9.9 pF), ±2% (10–910 pF), ±5% (1000–10000 pF)",
            "tolerance_override_pct": 3,
            "assumed_tolerance_pct_when_not_sourced": 3,
            "grade_floors": "±0.05 pF (up to 0.9 pF), ±0.1 pF (1–5 pF), ±0.25 pF "
            "(5.1–9.9 pF), ±2% (10–910 pF), ±5% (from 1000 pF)",
            "smallest_sourced_capacitance_f": 5e-13,
            "stray_capacitance_f": 0,
            "stray_capacitance_basis": "assumption",
            "min_parallel_improvement_pct_points": 0,
            "minimum_capacitance_f": 1e-12,
            "allow_sub_pf": True,
        }
