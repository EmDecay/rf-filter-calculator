"""Sizing the adjustable realizations (spec sections 6 and 8): which arms and tapped-end parts
are offered, what their trimmer must reach over every corner, and what the aligned part adds
to the tanks beside it."""

from __future__ import annotations

import math

import pytest

from filter_lib.design import DesignRequest, design, part_resolution
from filter_lib.shared.adjustable_parts import adjustable_end_options, adjustable_tee_options
from filter_lib.shared.coupling_tuning import (
    aligned_end_loading,
    aligned_tee_loading,
    end_shunt_for,
    tapped_conductance,
    tee_shunt_for,
)
from filter_lib.shared.eseries import DEFAULT_MATCH_POLICY
from filter_lib.shared.tank_trimmers import tuning_frequency

PF = 1e-12


def _request(**overrides) -> DesignRequest:
    values = dict(ripple_db=0.1, bandwidth_hz=5e6)
    values.update(overrides)
    return DesignRequest("bandpass", "chebyshev", "top", 144e6, 50.0, 3, **values)


R1 = design(_request())
FREQUENCY = tuning_frequency(R1.result)
TARGET = R1.result["c_coupling"][0]


def test_every_adjustable_t_reaches_its_coupling_at_every_corner_of_its_arms_and_stray():
    options = adjustable_tee_options(TARGET, DEFAULT_MATCH_POLICY, "E24", FREQUENCY)
    stray = DEFAULT_MATCH_POLICY.stray_capacitance_f

    assert options
    for option in options:
        low = option.arm_f - option.arm_tolerance_f
        high = option.arm_f + option.arm_tolerance_f
        assert low > 2 * TARGET
        assert option.need_f == pytest.approx(
            (tee_shunt_for(low, low, TARGET) - stray, tee_shunt_for(high, high, TARGET))
        )
        split = option.split
        fixed = split.fixed_parts_f
        # One catalogued part at most; the trimmer covers the rest at either end of it.
        assert len(fixed) <= 1
        fixed_low = fixed[0] - split.fixed_tolerances_f[0] if fixed else 0.0
        fixed_high = fixed[0] + split.fixed_tolerances_f[0] if fixed else 0.0
        range_low, range_high = split.trimmer_range_f
        assert range_low <= option.need_f[0] - fixed_high + 1e-24
        assert option.need_f[1] - fixed_low <= range_high + 1e-24
        # Every fit rests on the trimmer's series inductance.
        assert split.series_inductance_h > 0


def test_an_aligned_t_loads_its_tanks_by_its_arms_alone():
    for option in adjustable_tee_options(TARGET, DEFAULT_MATCH_POLICY, "E24", FREQUENCY):
        low = option.arm_f - option.arm_tolerance_f
        high = option.arm_f + option.arm_tolerance_f
        assert option.loading_f == pytest.approx((low - TARGET, high - TARGET))
        assert option.loading_f[0] == pytest.approx(aligned_tee_loading(low, low, TARGET))


def test_an_aligned_t_loads_its_tanks_over_a_narrower_range_than_the_fixed_t():
    fixed = R1.parts.couplers["CK1"].tee
    adjustable = design(_request(coupler_parts="adjustable-tee")).parts.couplers["CK1"].adjustable

    def width(loading):
        return loading[1] - loading[0]

    assert width(adjustable.loading_f) < width(fixed.loading_f)


def test_the_arms_never_exceed_the_t_s_ceiling_and_the_list_is_bounded():
    options = adjustable_tee_options(TARGET, DEFAULT_MATCH_POLICY, "E24", FREQUENCY, room_f=0.0)
    assert all(option.arm_f <= max(10 * PF, 4 * TARGET) + 1e-24 for option in options)
    assert len(options) <= 48
    loadings = [option.loading_f for option in options]
    assert loadings == sorted(loadings, key=lambda item: (item[1], item[0]))


def test_every_adjustable_tapped_end_sets_its_loading_over_both_ends_of_its_part_to_the_tank():
    tapped = design(_request(end_coupling="tapped"))
    target = (tapped.result["c_end_in"], tapped.result["c_tap_in"])
    frequency = tuning_frequency(tapped.result)
    omega = 2 * math.pi * frequency
    goal = tapped_conductance(*target, omega, 50.0)

    options = adjustable_end_options(target, 50.0, frequency, DEFAULT_MATCH_POLICY, "E24")

    assert options
    for option in options:
        low = option.series_f - option.series_tolerance_f
        high = option.series_f + option.series_tolerance_f
        assert option.target_s == pytest.approx(goal)
        assert option.need_f == pytest.approx(
            (end_shunt_for(low, goal, omega, 50.0), end_shunt_for(high, goal, omega, 50.0))
        )
        assert option.loading_f == pytest.approx(
            (
                aligned_end_loading(low, goal, omega, 50.0),
                aligned_end_loading(high, goal, omega, 50.0),
            )
        )
        assert option.loading_f[0] < option.loading_f[1]


def test_a_tapped_end_too_full_for_its_tank_has_no_adjustable_part():
    tapped = design(_request(end_coupling="tapped"))
    target = (tapped.result["c_end_in"], tapped.result["c_tap_in"])
    frequency = tuning_frequency(tapped.result)

    options = adjustable_end_options(
        target, 50.0, frequency, DEFAULT_MATCH_POLICY, "E24", room_f=0.5 * PF
    )

    assert options == []


def test_adjustable_ts_are_chosen_with_every_tank_fitted_and_no_error():
    parts = design(_request(coupler_parts="adjustable-tee")).parts

    for coupler in parts.couplers.values():
        assert coupler.kind == coupler.asked == "adjustable-tee"
        assert coupler.worst_case == 0
    assert all(tank.split is not None for tank in parts.tanks.values())


def test_without_an_adjustable_fit_the_t_is_the_substitute_and_says_why(monkeypatch):
    monkeypatch.setattr(part_resolution, "adjustable_tee_options", lambda *a, **k: [])
    outcome = design(_request(coupler_parts="adjustable-tee"))

    coupler = outcome.parts.couplers["CK1"]
    assert coupler.asked == "adjustable-tee" and coupler.kind == "tee"
    codes = [finding.code for finding in outcome.findings]
    assert "adjustable_tee_fallback" in codes


def test_without_an_adjustable_end_the_fixed_pair_is_the_substitute_and_says_why(monkeypatch):
    monkeypatch.setattr(part_resolution, "adjustable_end_options", lambda *a, **k: [])
    outcome = design(_request(end_coupling="adjustable-tapped"))

    end = outcome.parts.ends["CIN"]
    assert end.adjustable is None and end.substituted and end.tapped is not None
    assert "adjustable_end_fallback" in [finding.code for finding in outcome.findings]


def test_adjustable_tapped_is_the_tapped_design():
    tapped = design(_request(end_coupling="tapped")).result
    adjustable = design(_request(end_coupling="adjustable-tapped")).result

    for key in ("c_end_in", "c_tap_in", "c_tank", "c_coupling", "f_tank_hz"):
        assert adjustable[key] == tapped[key], key
    assert adjustable["end_coupling"]["requested"] == "adjustable-tapped"


def test_the_end_tank_filter_sees_every_adjustable_t_before_the_cut(monkeypatch):
    """The chain search asks for the uncut list, keeps what fits each end tank, then cuts: a
    lone fitting option can never be cut away before the filter sees it."""
    limits, cut_inputs = [], []
    real_options = part_resolution.adjustable_tee_options
    real_spread = part_resolution.spread_adjustable

    def options(*args, **kwargs):
        limits.append(kwargs.get("limit", "default"))
        return real_options(*args, **kwargs)

    def spread(items, *args):
        cut_inputs.append(list(items))
        return real_spread(items, *args)

    monkeypatch.setattr(part_resolution, "adjustable_tee_options", options)
    monkeypatch.setattr(part_resolution, "spread_adjustable", spread)
    design(_request(coupler_parts="adjustable-tee"))

    assert limits and all(limit is None for limit in limits)
    assert cut_inputs and all(cut_inputs)
