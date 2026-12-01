"""Tapped end coupling: the divider rule, its existence test, synthesis and calibration.

Spec section 7. The worked check at 430–440 MHz (a = 4.1747 pF, b = 27.9889 pF, 3.5484 pF
left in each end tank) was confirmed independently by Codex; the existence test's three
conditions are tested at equality and on both sides.
"""

from __future__ import annotations

import math

import pytest

from filter_lib.bandpass import bandpass_design
from filter_lib.bandpass.bandpass_design import calculate_bandpass_filter, calculate_bandpass_preset
from filter_lib.bandpass.g_values import get_g_values
from filter_lib.bandpass.tapped_end import (
    CONDITION_STEP_UP,
    CONDITION_TANK,
    CONDITION_TAP,
    DividerInfeasible,
    no_exact_tapped_message,
    tapped_admittance,
    tapped_calibration_failure_message,
    tapped_divider,
)
from filter_lib.bandpass.top_c_calibration import (
    TappedEndInfeasible,
    TopCCalibrationError,
    _calibrate_top_c,
    _jacobian_columns,
)
from filter_lib.bandpass.top_c_synthesis import _synthesize_top_c_raw
from filter_lib.design import design
from filter_lib.design.design_request import DesignRequest
from filter_lib.shared.circuit_builders import build_named_circuit
from tests.bandpass_response_oracle import expected_response_check

F0 = 435e6
OMEGA = 2 * math.pi * F0
R = 50.0
TAPPED = ("tapped", "tapped")


def _divider(rho: float, c_node: float, h: float):
    """A divider whose ``rho``, ``C_node`` and ``h`` are as given (port ``R`` at ``F0``)."""
    resistance = 1.0 / (OMEGA * h)
    inductance = 1.0 / (OMEGA * OMEGA * c_node)
    qe = resistance / (rho * OMEGA * inductance)
    return tapped_divider(c_node, qe, OMEGA, inductance, resistance)


class TestDividerRule:
    def test_the_worked_check_at_435_mhz(self):
        h = 1.0 / (OMEGA * R)
        end = _divider(0.016, h, h)
        assert end.series_f == pytest.approx(4.1735e-12, rel=1e-3)
        assert end.shunt_f == pytest.approx(27.999e-12, rel=1e-3)
        assert end.loading_f == pytest.approx(h / 2, rel=1e-12)

    @pytest.mark.parametrize("rho", [1e-6, 0.016, 0.2, 0.49, 0.6, 0.95])
    def test_the_root_gives_the_external_q_and_half_the_node(self, rho):
        c_node = 8e-12
        h = 7e-12
        end = _divider(rho, c_node, h)
        resistance = 1.0 / (OMEGA * h)
        admittance = tapped_admittance(end.series_f, end.shunt_f, OMEGA, resistance)
        # Re Y = 1/R_p = rho / R and Im Y / omega = phi C_node.
        assert admittance.real == pytest.approx(rho / resistance, rel=1e-9)
        assert admittance.imag / OMEGA == pytest.approx(c_node / 2, rel=1e-9)

    def test_the_other_root_has_a_negative_shunt(self):
        rho, c_node, h = 0.016, 7.32e-12, 7.32e-12
        t = c_node / 2
        b = -math.sqrt(t * t / rho - (1 - rho) * h * h)
        assert b < 0

    @pytest.mark.parametrize("rho", [0.0, -0.1, 1.0, 1.5])
    def test_condition_1_needs_a_step_up(self, rho):
        h = 7e-12
        if rho <= 0:
            with pytest.raises((DividerInfeasible, ZeroDivisionError)):
                _divider(rho, h, h)
            return
        with pytest.raises(DividerInfeasible) as raised:
            _divider(rho, h, h)
        assert raised.value.condition == CONDITION_STEP_UP

    def test_condition_2_at_equality_is_a_series_end(self):
        """At rho = 1/2 and C_node = h, t = h sqrt(rho (1 - rho)) holds exactly in binary64
        (b = 0, a plain series end): refused; just above it a tap exists."""
        # omega = 1, L = 1, R = 50, Qe = 100: rho = 50 / 100 = 1/2 and h = 1/50 exactly.
        with pytest.raises(DividerInfeasible) as raised:
            tapped_divider(0.02, 100.0, 1.0, 1.0, 50.0)
        assert raised.value.condition == CONDITION_TAP
        assert tapped_divider(0.02 * 1.001, 100.0, 1.0, 1.0, 50.0).shunt_f > 0

    def test_condition_2_below_equality_is_refused(self):
        rho, h = 0.25, 7e-12
        c_node = 2 * h * math.sqrt(rho * (1 - rho)) * 0.9
        with pytest.raises(DividerInfeasible) as raised:
            _divider(rho, c_node, h)
        assert raised.value.condition == CONDITION_TAP

    def test_the_messages_are_distinct_and_plain(self):
        texts = {no_exact_tapped_message(c) for c in (1, 2, 3)}
        texts.add(tapped_calibration_failure_message("chebyshev"))
        assert len(texts) == 4
        assert all("_" not in text for text in texts)
        # A step-down limits a series end too, so only conditions 2 and 3 suggest it.
        assert "--end-coupling series" not in no_exact_tapped_message(1)
        assert "Raise the resonator impedance" in no_exact_tapped_message(1)
        for text in (no_exact_tapped_message(2), no_exact_tapped_message(3)):
            assert "--end-coupling series" in text


class TestSynthesis:
    g = get_g_values("chebyshev", 3, 0.1)

    def test_series_keys_are_unchanged(self):
        series = _synthesize_top_c_raw(F0, 0.02, R, 3, self.g, None, None)
        assert "c_tap_in" not in series and "c_tap_out" not in series

    def test_a_tapped_end_takes_half_the_end_tank(self):
        tapped = _synthesize_top_c_raw(F0, 0.02, R, 3, self.g, None, None, TAPPED)
        c_node = tapped["C_resonant"]
        assert tapped["c_tank"][0] == pytest.approx(c_node / 2 - tapped["c_coupling"][0])
        assert tapped["c_tank"][1] == pytest.approx(c_node - sum(tapped["c_coupling"]))

    def test_one_end_only(self):
        mixed = _synthesize_top_c_raw(F0, 0.02, R, 3, self.g, None, None, ("tapped", "series"))
        assert mixed["c_tap_in"] > 0 and "c_tap_out" not in mixed

    def test_n_2(self):
        g = get_g_values("butterworth", 2)
        tapped = _synthesize_top_c_raw(F0, 0.02, R, 2, g, None, None, TAPPED)
        assert tapped["c_tank"][0] == pytest.approx(
            tapped["C_resonant"] / 2 - tapped["c_coupling"][0]
        )

    def test_condition_3_a_tank_left_with_nothing_is_refused(self):
        """Two resonators at 80 %: the coupler leaves each tank positive, but not the half
        the tap leaves (at 70 % it still fits)."""
        g = get_g_values("butterworth", 2)
        with pytest.raises(DividerInfeasible) as raised:
            _synthesize_top_c_raw(10e6, 0.8, R, 2, g, None, None, TAPPED)
        assert raised.value.condition == CONDITION_TANK
        assert _synthesize_top_c_raw(10e6, 0.7, R, 2, g, None, None, TAPPED)["c_tank"][0] > 0

    def test_unknown_end_kinds_are_refused(self):
        with pytest.raises(ValueError, match="end_kinds"):
            _synthesize_top_c_raw(F0, 0.02, R, 3, self.g, None, None, ("tapped", "shunt"))

    def test_the_circuit_puts_the_port_at_the_tap(self):
        tapped = _synthesize_top_c_raw(F0, 0.02, R, 3, self.g, None, None, TAPPED)
        circuit = build_named_circuit(tapped, "bandpass")
        by_name = {element.name: element for element in circuit.elements}
        assert (by_name["CIN1"].node1, by_name["CIN1"].node2) == (circuit.in_node, 1)
        assert (by_name["CIN2"].node1, by_name["CIN2"].node2) == (circuit.in_node, 0)
        assert (by_name["COUT1"].node1, by_name["COUT1"].node2) == (3, circuit.out_node)
        assert (by_name["COUT2"].node1, by_name["COUT2"].node2) == (circuit.out_node, 0)
        assert "CIN" not in by_name and "COUT" not in by_name


class TestCalibration:
    def test_the_430_440_mhz_design_matches_the_worked_check_and_passes(self):
        result = calculate_bandpass_filter(435e6, 10e6, R, 3, "chebyshev", "top", ripple_db=0.1)
        assert result["end_coupling"]["input"] == result["end_coupling"]["output"] == "tapped"
        assert result["c_end_in"] == pytest.approx(4.1747e-12, rel=1e-3)
        assert result["c_tap_in"] == pytest.approx(27.9889e-12, rel=1e-3)
        assert result["c_tank"][0] == pytest.approx(3.5484e-12, rel=1e-3)
        assert result["response_validation_status"] == "validated"
        assert expected_response_check(result) == {"status": "validated", "failed_checks": []}

    def test_auto_keeps_series_when_the_series_end_is_at_least_1_pf(self):
        result = calculate_bandpass_filter(14.2e6, 350e3, R, 3, "chebyshev", "top", ripple_db=0.1)
        assert result["end_coupling"] == {
            "requested": "auto",
            "input": "series",
            "output": "series",
            "series_reference_f": {"input": result["c_end_in"], "output": result["c_end_out"]},
            "series_kept_reason": None,
        }

    def test_auto_freezes_each_end_from_the_series_reference(self, monkeypatch):
        """Equal terminations give equal ends, so each end's frozen decision is shown by
        lowering the threshold between the two calibrated end capacitors of an asymmetric
        Bessel design (one end tapped, the other series)."""
        series = calculate_bandpass_filter(144e6, 2e6, R, 3, "bessel", "top", end_coupling="series")
        low, high = sorted((series["c_end_in"], series["c_end_out"]))
        monkeypatch.setattr(bandpass_design, "AUTO_TAPPED_BELOW_F", (low + high) / 2)
        result = calculate_bandpass_filter(144e6, 2e6, R, 3, "bessel", "top")
        tapped_end = "input" if series["c_end_in"] < series["c_end_out"] else "output"
        assert result["end_coupling"][tapped_end] == "tapped"
        assert result["end_coupling"]["output" if tapped_end == "input" else "input"] == "series"
        assert result["response_validation_status"] == expected_response_check(result)["status"]

    def test_series_alone_is_one_calibration_and_tapped_two(self):
        from filter_lib.shared.calibration_budget import CalibrationBudget

        budget = CalibrationBudget()
        calculate_bandpass_filter(14.2e6, 350e3, R, 3, "chebyshev", "top", 0.1, budget=budget)
        assert budget.used == 1
        budget = CalibrationBudget()
        calculate_bandpass_filter(435e6, 10e6, R, 3, "chebyshev", "top", 0.1, budget=budget)
        assert budget.used == 2

    def test_a_tank_too_low_to_couple_the_ports_is_the_first_condition(self):
        """A 1 Ω tank cannot step 50 Ω up for either end kind: a forced tap says so as its
        existence test's first condition, with the tank's minimum."""
        with pytest.raises(ValueError) as raised:
            calculate_bandpass_filter(
                10e6,
                1e6,
                R,
                3,
                "butterworth",
                "top",
                resonator_impedance=1.0,
                end_coupling="tapped",
            )
        message = str(raised.value)
        assert message.startswith("No exact tapped-end design exists for this filter")
        assert "must be stepped up" in message and "Use more than about" in message
        assert "--end-coupling series" not in message

    def test_a_forced_tapped_design_with_no_exact_divider_is_refused(self):
        """A 400 Ω tank at 5 %: a tap needs a tank impedance below R·Qe/4 (about 260 Ω)."""
        with pytest.raises(ValueError, match="^No exact tapped-end design exists") as raised:
            calculate_bandpass_filter(
                10e6,
                0.5e6,
                R,
                3,
                "chebyshev",
                "top",
                ripple_db=0.1,
                resonator_impedance=400,
                end_coupling="tapped",
            )
        assert "too little for a tap" in str(raised.value)

    def test_auto_keeps_series_and_says_why_when_no_exact_divider_exists(self, monkeypatch):
        monkeypatch.setattr(bandpass_design, "AUTO_TAPPED_BELOW_F", 1.0)
        result = calculate_bandpass_filter(
            10e6, 0.5e6, R, 3, "chebyshev", "top", ripple_db=0.1, resonator_impedance=400
        )
        assert result["end_coupling"]["input"] == "series"
        assert "no exact tapped-end design exists" in result["end_coupling"]["series_kept_reason"]
        assert any("Tapped end coupling was not used" in w for w in result["warnings"])

    def test_auto_keeps_series_when_the_tapped_calibration_fails(self, monkeypatch):
        original = bandpass_design._calibrate_top_c

        def fail_tapped(*args, end_kinds, **kwargs):
            if "tapped" in end_kinds:
                raise TopCCalibrationError("Top-C calibration did not converge")
            return original(*args, end_kinds=end_kinds, **kwargs)

        monkeypatch.setattr(bandpass_design, "_calibrate_top_c", fail_tapped)
        result = calculate_bandpass_filter(435e6, 10e6, R, 3, "chebyshev", "top", ripple_db=0.1)
        assert result["end_coupling"]["input"] == "series"
        assert result["end_coupling"]["series_kept_reason"] == "its calibration did not converge"

    def test_a_forced_tapped_solver_failure_is_its_own_message(self, monkeypatch):
        def fail(*_args, **_kwargs):
            raise TopCCalibrationError("Top-C calibration did not converge")

        monkeypatch.setattr(bandpass_design, "_calibrate_top_c", fail)
        with pytest.raises(ValueError) as raised:
            calculate_bandpass_filter(
                435e6, 10e6, R, 3, "chebyshev", "top", ripple_db=0.1, end_coupling="tapped"
            )
        assert str(raised.value) == tapped_calibration_failure_message("chebyshev")
        assert "did not converge" in str(raised.value.__cause__)

    def test_existence_failing_at_the_converged_point_is_no_exact_design(self, monkeypatch):
        from filter_lib.bandpass import top_c_calibration

        monkeypatch.setattr(top_c_calibration, "tapped_existence_condition", lambda c: 3)
        with pytest.raises(ValueError, match="^No exact tapped-end design exists"):
            calculate_bandpass_filter(
                435e6, 10e6, R, 3, "chebyshev", "top", ripple_db=0.1, end_coupling="tapped"
            )

    @pytest.mark.parametrize("side", [+1, -1])
    def test_a_probe_crossing_the_existence_boundary_is_a_rejected_step(self, side):
        """One probe on either side fails the divider; the other side's difference is used."""
        g = get_g_values("chebyshev", 3, 0.1)
        start = [math.log(435e6), math.log(0.0229)]

        def evaluate(log_f, log_fbw):
            if side * (log_fbw - start[1]) > 0:
                raise DividerInfeasible(CONDITION_TAP)
            candidate = _synthesize_top_c_raw(
                math.exp(log_f), math.exp(log_fbw), R, 3, g, None, None, TAPPED
            )
            return candidate, (log_f - start[0], log_fbw - start[1])

        _candidate, residual = evaluate(*start)
        columns = _jacobian_columns(evaluate, start, residual)
        assert columns[1] == pytest.approx((0.0, 1.0), abs=1e-9)

    def test_both_probes_failing_is_a_solver_failure_not_a_bare_error(self):
        def evaluate(log_f, log_fbw):
            if (log_f, log_fbw) != (0.0, 0.0):
                raise DividerInfeasible(CONDITION_TAP)
            return {}, (0.1, 0.1)

        with pytest.raises(TopCCalibrationError, match="either side"):
            _jacobian_columns(evaluate, [0.0, 0.0], (0.1, 0.1))

    def test_a_start_failing_the_existence_test_is_the_designs_outcome(self):
        g = get_g_values("chebyshev", 3, 0.1)
        with pytest.raises(TappedEndInfeasible) as raised:
            _calibrate_top_c(
                10e6, 0.5e6, 9.75e6, 10.25e6, 0.05, R, 3, g, 400.0, None, end_kinds=TAPPED
            )
        assert raised.value.condition == CONDITION_TAP


class TestExactDesignIndependence:
    @pytest.mark.parametrize("eseries", [None, "E12", "E24", "E96"])
    def test_every_part_policy_gives_the_same_tapped_design(self, eseries):
        base = DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            435e6,
            R,
            3,
            ripple_db=0.1,
            bandwidth_hz=10e6,
            eseries="E24",
            end_coupling="tapped",
        )
        reference = design(base).result
        other = design(
            DesignRequest(
                "bandpass",
                "chebyshev",
                "top",
                435e6,
                R,
                3,
                ripple_db=0.1,
                bandwidth_hz=10e6,
                eseries=eseries,
                end_coupling="tapped",
            )
        ).result
        keys = ("c_end_in", "c_tap_in", "c_end_out", "c_tap_out", "c_tank", "c_coupling")
        assert [other[key] for key in keys] == [reference[key] for key in keys]


class TestPresets:
    def test_a_forced_tapped_preset_meets_its_mask(self):
        result = calculate_bandpass_preset(
            "2m", R, 3, "chebyshev", "top", ripple_db=0.1, end_coupling="tapped"
        )
        assert result["end_coupling"]["input"] == "tapped"
        assert result["band_preset"]["containment"]["status"] == "mask_met"
        assert result["response_validation_status"] == expected_response_check(result)["status"]


def test_a_preset_remedy_with_no_exact_tap_is_skipped_not_the_whole_design(monkeypatch):
    """2 m's first calibration misses its mask; if every remedy's tap had no exact design, the
    first tapped design is still the result (its mask missed), not a refusal."""
    original = bandpass_design.calibrate_level_crossings

    def remedies_fail(targets_hz, level_db, grid, start, *args, **kwargs):
        from filter_lib.shared.band_presets import band_preset

        if tuple(targets_hz) != band_preset("2m").mask_hz:
            raise TappedEndInfeasible(CONDITION_TANK)
        if args[2] != get_g_values("chebyshev", 3, 0.1):
            raise TappedEndInfeasible(CONDITION_TANK)
        return original(targets_hz, level_db, grid, start, *args, **kwargs)

    monkeypatch.setattr(bandpass_design, "calibrate_level_crossings", remedies_fail)
    result = calculate_bandpass_preset(
        "2m", R, 3, "chebyshev", "top", ripple_db=0.1, end_coupling="tapped"
    )
    assert result["end_coupling"]["input"] == "tapped"
    assert result["band_preset"]["remedy"]["kind"] == "none"
    assert result["band_preset"]["containment"]["status"] == "mask_missed"
