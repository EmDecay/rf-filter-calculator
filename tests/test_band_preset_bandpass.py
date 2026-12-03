"""Band presets on band-pass designs: calibration onto the mask, containment and remedies.

Spec section 14: the two outward crossings of the passband limit are calibrated onto the
mask edges, containment is checked over the whole mask with every interior minimum refined,
and on a miss two bounded remedies run (plan decision PD3). Each outcome has its own
result: mask met, mask missed (with the deficit and its frequency), not checked (the
calculation limit), solver failure and a refused starting estimate.
"""

from __future__ import annotations

import math
import time
from dataclasses import replace

import pytest

from filter_lib.bandpass import bandpass_design, preset_containment
from filter_lib.bandpass.bandpass_design import (
    calculate_bandpass_preset,
    preset_calibration_failure_message,
)
from filter_lib.bandpass.passband_measurement import _deviation_grid, netlist_gain_db
from filter_lib.bandpass.response_verification import validate_netlist_shape
from filter_lib.bandpass.top_c_calibration import (
    CalibrationInfeasible,
    TopCCalibrationError,
    _solve,
)
from filter_lib.design import DesignRequest, RenderOptions, design, render_lines
from filter_lib.shared.band_presets import (
    MASK_MET,
    MASK_MISSED,
    NOT_CHECKED,
    mask_check_text,
)
from filter_lib.shared.calibration_budget import (
    CALCULATION_LIMIT_MESSAGE,
    CalibrationBudget,
    CalibrationLimitReached,
    calculation_limit_message,
)
from filter_lib.shared.cancellation import DesignCancelled
from filter_lib.shared.response_refinement import (
    outward_crossings,
    refine_crossing,
    slope_falls_outward,
)
from tests import band_preset_oracle as oracle

HALF_POWER_DB = 10 * math.log10(2)


@pytest.fixture(scope="module")
def two_metre():
    """``--band 2m`` band-pass, Chebyshev 0.1 dB, three resonators (named success S5)."""
    return calculate_bandpass_preset("2m", 50.0, 3, "chebyshev", "top", 0.1)


def test_2m_meets_its_mask_with_the_internal_ripple_remedy(two_metre):
    preset = two_metre["band_preset"]

    assert preset["containment"]["status"] == MASK_MET
    assert preset["remedy"] == {
        "kind": "internal_ripple",
        "step": 2,
        "widening": None,
        "targets_hz": [143.6e6, 148.4e6],
    }
    assert preset["internal_ripple_db"] == pytest.approx(0.095)
    # The requested ripple stays the design's ripple; the internal one is a synthesis field.
    assert two_metre["ripple_db"] == 0.1
    assert preset["containment"]["min_gain_db"] >= -0.101
    assert two_metre["requested_parameters"] == {
        "frequency_specification": "band_preset",
        "band": "2m",
        "band_hz": [144e6, 148e6],
        "mask_hz": [143.6e6, 148.4e6],
        "passband_limit_db": 0.1,
    }


def test_without_remedies_2m_misses_by_the_spec_deficit(monkeypatch):
    monkeypatch.setattr(preset_containment, "remedy_trials", lambda *args: [])

    result = calculate_bandpass_preset("2m", 50.0, 3, "chebyshev", "top", 0.1)
    containment = result["band_preset"]["containment"]

    assert containment["status"] == MASK_MISSED
    assert containment["min_gain_db"] == pytest.approx(-0.10476, abs=5e-6)
    assert containment["deficit_db"] == pytest.approx(0.00476, abs=5e-6)
    assert 143.6e6 < containment["min_gain_frequency_hz"] < 148.4e6
    assert mask_check_text(containment) == (
        f"Mask missed (by {containment['deficit_db']:.3g} dB at 144.758 MHz)"
    )


def test_widening_alone_does_not_help_2m(monkeypatch):
    """Spec section 14: a 1.1 times span made the dip deeper, -0.10476 to -0.10506 dB."""
    trials = []
    real = preset_containment.mask_containment

    def recording(candidate, *args, **kwargs):
        record = real(candidate, *args, **kwargs)
        trials.append(record["min_gain_db"])
        return record

    monkeypatch.setattr(preset_containment, "mask_containment", recording)
    calculate_bandpass_preset("2m", 50.0, 3, "chebyshev", "top", 0.1)

    assert trials[0] == pytest.approx(-0.10476, abs=5e-6)
    assert trials[2] == pytest.approx(-0.10506, abs=5e-6)
    assert trials[1:9] == sorted(trials[1:9], reverse=True)


@pytest.mark.parametrize(
    ("band", "widening", "calibrations"),
    [("160m", 0.30, 7), ("80m", 0.05, 2)],
)
def test_160m_and_80m_meet_the_mask_with_edge_headroom(band, widening, calibrations):
    """Named success S6: mask met; the shape is reported as found."""
    result = calculate_bandpass_preset(band, 50.0, 3, "chebyshev", "top", 0.1)
    preset = result["band_preset"]

    assert preset["containment"]["status"] == MASK_MET
    assert preset["remedy"]["kind"] == "edge_headroom"
    assert preset["remedy"]["widening"] == pytest.approx(widening)
    assert preset["calibrations"] == calibrations
    low, high = preset["remedy"]["targets_hz"]
    mask_low, mask_high = preset["mask_hz"]
    assert low * high == pytest.approx(mask_low * mask_high, rel=1e-12)
    assert high - low == pytest.approx((mask_high - mask_low) * (1 + widening), rel=1e-12)
    # Inside the 25% tested range, so the measured shape decides: it misses ("mask met,
    # shape not confirmed"), shown as found, not hidden.
    assert result["fbw"] < 0.25
    assert result["response_validation_status"] == "not_confirmed"
    assert result["synthesis_validation"]["failed_checks"] == ["passband_shape", "ripple"]
    assert result["synthesis_validation"]["max_passband_shape_error_db"] > 0.30


def test_the_shape_check_arguments_are_pinned(two_metre):
    """Remedy 4b regression: the measured half-power centre and bandwidth and the requested
    ripple (0.1027 dB); the internal ripple would give 0.0929 dB and the mask's geometric
    centre 0.3350 dB, which fails."""
    validation = two_metre["synthesis_validation"]
    f0, bw = two_metre["f0"], two_metre["bw"]
    internal = {**two_metre, "ripple_db": two_metre["band_preset"]["internal_ripple_db"]}
    mask_low, mask_high = two_metre["band_preset"]["mask_hz"]

    assert validation["max_passband_shape_error_db"] == pytest.approx(0.1027, abs=5e-5)
    assert two_metre["response_validation_status"] == "validated"
    assert validate_netlist_shape(internal, f0, bw)["max_passband_shape_error_db"] == (
        pytest.approx(0.0929, abs=5e-5)
    )
    geometric = validate_netlist_shape(two_metre, math.sqrt(mask_low * mask_high), bw)
    assert geometric["max_passband_shape_error_db"] == pytest.approx(0.3350, abs=5e-5)
    assert not geometric["shape_validated"]


def test_the_result_holds_the_calculated_half_power_landmarks(two_metre):
    f_low, f_high = two_metre["f_low"], two_metre["f_high"]
    gain_db = netlist_gain_db(two_metre)

    assert two_metre["band_preset"]["half_power_hz"] == [f_low, f_high]
    assert two_metre["f0"] == pytest.approx(math.sqrt(f_low * f_high), rel=1e-15)
    assert two_metre["bw"] == f_high - f_low
    assert two_metre["fbw"] == two_metre["bw"] / two_metre["f0"]
    peak = max(gain_db.sweep([145e6 + k * 1e4 for k in range(201)]))
    for edge in (f_low, f_high):
        assert gain_db(edge) == pytest.approx(peak - HALF_POWER_DB, abs=1e-5)
    # The oracle's independent design has the same landmarks.
    want = oracle.design_bandpass("chebyshev", 3, 0.1, (143.6e6, 148.4e6)).half_power_hz
    assert [f_low, f_high] == pytest.approx(want, rel=1e-8)


def test_the_edge_gate_checks_the_level_crossings_and_can_fail(two_metre):
    validation = two_metre["synthesis_validation"]
    targets = two_metre["band_preset"]["remedy"]["targets_hz"]

    assert validation["edge_validated"]
    assert validation["level_db"] == -0.1
    assert validation["level_crossing_targets_hz"] == targets
    assert validation["scope"] == "mask_level_crossings_passband_shape_and_near_stopband_samples"
    assert (
        max(abs(validation["lower_edge_error_rel"]), abs(validation["upper_edge_error_rel"])) < 1e-9
    )

    shifted = (targets[0] * 1.002, targets[1] * 1.002)
    failed = validate_netlist_shape(
        two_metre, two_metre["f0"], two_metre["bw"], level_crossings=(shifted, -0.1)
    )
    assert not failed["edge_validated"]
    assert not failed["validated"]


def test_a_failed_edge_gate_is_a_plain_solver_failure(monkeypatch):
    real = bandpass_design.validate_netlist_shape

    def shifted(result, f0, bw, **kwargs):
        (low, high), level = kwargs.pop("level_crossings")
        return real(result, f0, bw, level_crossings=((low * 1.01, high * 1.01), level), **kwargs)

    monkeypatch.setattr(bandpass_design, "validate_netlist_shape", shifted)
    with pytest.raises(ValueError) as caught:
        calculate_bandpass_preset("2m", 50.0, 3, "butterworth", "top")
    assert str(caught.value) == preset_calibration_failure_message("butterworth")
    assert isinstance(caught.value.__cause__, TopCCalibrationError)


def test_a_solver_failure_is_its_own_plain_outcome(monkeypatch):
    def failing(*args, **kwargs):
        raise TopCCalibrationError("Top-C calibration did not converge on both mask edges")

    monkeypatch.setattr(bandpass_design, "calibrate_level_crossings", failing)
    with pytest.raises(ValueError) as caught:
        calculate_bandpass_preset("2m", 50.0, 3, "chebyshev", "top", 0.1)

    message = str(caught.value)
    assert message == preset_calibration_failure_message("chebyshev")
    assert "mask" in message and "-3 dB" not in message


def test_a_refused_starting_estimate_suggests_a_larger_ripple_or_more_resonators():
    with pytest.raises(ValueError) as caught:
        calculate_bandpass_preset("80m", 50.0, 3, "chebyshev", "top", 1e-6)

    message = str(caught.value)
    assert "129.66%" in message
    assert "does not prove the filter is impossible" in message
    assert "a larger ripple or more resonators" in message
    assert isinstance(caught.value.__cause__, CalibrationInfeasible)


def test_an_inadmissible_probe_is_a_rejected_step_but_a_design_failure_passes_through():
    """A probe that raises ``ValueError`` (a missed bracket, a wrong slope) is backed off;
    a design-level failure raised mid-solve reaches the caller with its own type."""
    probes = []

    def evaluate(x, y):
        probes.append((x, y))
        if len(probes) == 3:
            raise ValueError("the response does not cross the level on both skirts")
        return {}, (x - 1.0, y - 2.0)

    _candidate, iterations, coordinates = _solve(evaluate, [1.1, 2.1], 1e-12, "no")
    assert coordinates == pytest.approx([1.0, 2.0], abs=1e-12)
    assert iterations >= 1

    def infeasible_mid_solve(x, y):
        probes.append((x, y))
        if len(probes) > 2:
            raise CalibrationInfeasible("the design itself cannot be calibrated")
        return {}, (x - 1.0, y - 2.0)

    probes.clear()
    with pytest.raises(CalibrationInfeasible):
        _solve(infeasible_mid_solve, [1.1, 2.1], 1e-12, "no")
    assert len(probes) == 3


def test_the_outward_crossing_skips_a_wrong_slope_root_at_nine_resonators(monkeypatch):
    """Codex's n = 9 case: the original 2m design dips below the limit inside the band, so
    the sweep crosses the level at the outer side of a trough, where the gain rises going
    outward. The calibration takes only the skirt crossings, where it falls outward."""
    monkeypatch.setattr(preset_containment, "remedy_trials", lambda *args: [])
    result = calculate_bandpass_preset("2m", 50.0, 9, "chebyshev", "top", 0.1)
    gain_db = netlist_gain_db(result)
    freqs = _deviation_grid(result["f0"], result["bw"], 4001)
    values = gain_db.sweep(freqs)
    level = -0.1
    mask_low, mask_high = result["band_preset"]["mask_hz"]
    assert result["band_preset"]["containment"]["status"] == MASK_MISSED

    # Walk down from the centre to the first trough below the level, then to its outer side.
    index = min(range(len(freqs)), key=lambda i: abs(freqs[i] - result["f0"]))
    while values[index] >= level:
        index -= 1
    while values[index - 1] < level:
        index -= 1
    outer_side = refine_crossing(gain_db, freqs[index - 1], freqs[index], level, 1e-3)
    assert mask_low < outer_side < result["f0"]
    assert not slope_falls_outward(gain_db, outer_side, level, "low", 1.0)

    low, high = outward_crossings(gain_db, freqs, level, values=values)
    assert low == pytest.approx(mask_low, rel=1e-8)
    assert high == pytest.approx(mask_high, rel=1e-8)
    assert slope_falls_outward(gain_db, low, level, "low", 1.0)
    assert slope_falls_outward(gain_db, high, level, "high", 1.0)


def test_a_sweep_without_a_skirt_bracket_is_refused():
    with pytest.raises(ValueError, match="does not cross the level"):
        outward_crossings(lambda f: 0.0, [1.0, 2.0, 3.0], -1.0)
    with pytest.raises(ValueError, match="does not cross the level"):
        outward_crossings(lambda f: -5.0, [1.0, 2.0, 3.0], -1.0)


def test_the_budget_running_out_is_not_checked_never_mask_missed():
    budget = CalibrationBudget(ceiling=3)

    result = calculate_bandpass_preset("2m", 50.0, 3, "chebyshev", "top", 0.1, budget=budget)
    containment = result["band_preset"]["containment"]

    assert budget.used == 3
    assert result["band_preset"]["calibrations"] == 3
    assert containment["status"] == NOT_CHECKED
    # The message names the budget's own ceiling; a design's budget has 40.
    assert containment["reason"] == calculation_limit_message(3)
    assert CALCULATION_LIMIT_MESSAGE == calculation_limit_message(40)
    assert containment["deficit_db"] is None
    assert mask_check_text(containment) == calculation_limit_message(3)
    # The best trial found before the limit is still described.
    assert containment["min_gain_db"] == pytest.approx(-0.10476, abs=5e-6)


def test_the_advice_stops_at_the_calculation_limit(monkeypatch):
    from filter_lib.design import design_service

    monkeypatch.setattr(design_service, "CalibrationBudget", lambda: CalibrationBudget(12))
    outcome = design(
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            None,
            50.0,
            3,
            ripple_db=0.1,
            band="2m",
            coupler_parts="direct",
        )
    )

    advice = outcome.coupling_advice
    assert outcome.result["band_preset"]["containment"]["status"] == MASK_MET
    assert advice.stopped_at_limit
    text = "\n".join(render_lines(outcome, RenderOptions(detail="full")))
    assert "The search stopped at the calculation limit" in " ".join(text.split())


def test_a_preset_request_is_unchanged_by_its_design():
    request = DesignRequest("bandpass", "butterworth", "top", None, 50.0, 3, band="2m")
    copy = replace(request)

    outcome = design(request)

    assert outcome.request == copy == request
    assert (request.frequency_hz, request.bandwidth_hz) == (None, None)


def test_the_inductor_check_window_ends_at_the_calculated_upper_edge(two_metre):
    outcome = design(
        DesignRequest("bandpass", "chebyshev", "top", None, 50.0, 3, ripple_db=0.1, band="2m")
    )
    window = outcome.parts.check_window

    assert (window.low_hz, window.high_hz) == (0.0, outcome.result["f_high"])
    assert window.high_hz > outcome.result["band_preset"]["mask_hz"][1]


def test_a_cancelled_preset_stops_within_a_bound():
    """``should_cancel`` is polled inside the crossing and minimum refinements."""
    started = time.perf_counter()

    def after_half_a_second():
        return time.perf_counter() - started > 0.5

    with pytest.raises(DesignCancelled):
        calculate_bandpass_preset(
            "70cm", 50.0, 9, "chebyshev", "top", 0.1, should_cancel=after_half_a_second
        )
    assert time.perf_counter() - started < 1.5


def test_the_header_names_the_preset_and_both_results():
    outcome = design(
        DesignRequest("bandpass", "chebyshev", "top", None, 50.0, 3, ripple_db=0.1, band="80m")
    )
    lines = render_lines(outcome, RenderOptions(detail="full"))
    text = "\n".join(lines)

    assert (
        "Band Preset:         80m, 3.5 MHz to 4 MHz (U.S. (FCC Part 97) amateur allocations)"
        in text
    )
    assert "Mask:                3.45 MHz to 4.05 MHz" in text
    assert "Passband Limit:      0.1 dB loss at most over the whole mask" in text
    assert "Edge Headroom:" in text
    assert "Mask Check:          Mask met" in text
    # Each failed check on its own line, under the value column.
    assert (
        "Shape Check:         Passband shape not confirmed: shape error 0.51 dB (limit 0.30 dB)\n"
        "                     Passband ripple not confirmed: ripple 0.46 dB (limit 0.30 dB, the "
        "requested\n                     0.1 dB plus 0.2 dB)\n"
    ) in text
    assert "Response Check:" not in text
    joined = " ".join(text.split())
    # The edges sit 5% wider than the mask (edge headroom), so the text does not say "on".
    assert "The passband edges are placed to keep the band's mask inside" in joined
    assert "on the band's mask" not in joined


def test_the_60m_header_names_its_allocation():
    outcome = design(DesignRequest("bandpass", "butterworth", "top", None, 50.0, 3, band="60m"))
    text = " ".join("\n".join(render_lines(outcome, RenderOptions())).split())

    assert (
        "Allocation: transmitting is allowed only in 5.3515 MHz to 5.3665 MHz and channels "
        "centred at 5.332 MHz, 5.348 MHz, 5.373 MHz, 5.405 MHz (at most 2.8 kHz wide); the "
        "filter passes the whole band, gaps included"
    ) in text


def test_a_remedy_trial_that_cannot_be_calibrated_is_skipped(monkeypatch):
    real = bandpass_design.calibrate_level_crossings
    calls = []

    def first_remedy_fails(targets, *args, **kwargs):
        calls.append(targets)
        if len(calls) == 2:
            args[-1].spend()  # the failed calibration still ran
            raise TopCCalibrationError("Top-C calibration did not converge on both mask edges")
        return real(targets, *args, **kwargs)

    monkeypatch.setattr(bandpass_design, "calibrate_level_crossings", first_remedy_fails)
    result = calculate_bandpass_preset("80m", 50.0, 3, "chebyshev", "top", 0.1)
    preset = result["band_preset"]

    # The 5 % trial failed and was skipped; 10 % then meets the mask.
    assert preset["containment"]["status"] == MASK_MET
    assert preset["remedy"]["kind"] == "edge_headroom"
    assert preset["remedy"]["widening"] == pytest.approx(0.10)
    assert preset["calibrations"] == len(calls) == 3


def test_a_first_calibration_that_cannot_start_is_a_solver_failure(monkeypatch):
    def no_bracket(*args, **kwargs):
        raise ValueError("the response does not cross the level on both skirts of the sweep")

    monkeypatch.setattr(bandpass_design, "calibrate_level_crossings", no_bracket)
    with pytest.raises(ValueError) as caught:
        calculate_bandpass_preset("2m", 50.0, 3, "butterworth", "top")

    assert str(caught.value) == preset_calibration_failure_message("butterworth")
    assert isinstance(caught.value.__cause__, TopCCalibrationError)


def _cancel_after(calls: int):
    """A cancellation check that reports false ``calls`` times, then true."""
    counter = iter(range(calls + 1))
    return lambda: next(counter, calls) >= calls


def test_the_mask_minimum_refinement_polls_cancellation(two_metre):
    """The minimum search polls only through the circuit's gain function, also inside the
    refinement of each minimum (after the 201-point sweep)."""
    with pytest.raises(DesignCancelled):
        preset_containment.mask_containment(
            two_metre, (143.6e6, 148.4e6), 0.1, should_cancel=_cancel_after(210)
        )


def test_the_preset_passes_its_cancellation_to_the_final_check(monkeypatch):
    """Cancelled on entry to the response check, the preset stops there."""
    cancelled = []
    real = bandpass_design.validate_netlist_shape

    def entering(*args, **kwargs):
        cancelled.append(True)
        return real(*args, **kwargs)

    monkeypatch.setattr(bandpass_design, "validate_netlist_shape", entering)
    with pytest.raises(DesignCancelled):
        calculate_bandpass_preset(
            "2m", 50.0, 3, "butterworth", "top", should_cancel=lambda: bool(cancelled)
        )
    assert cancelled


def test_the_final_crossing_check_polls_cancellation(two_metre):
    targets = two_metre["band_preset"]["remedy"]["targets_hz"]

    with pytest.raises(DesignCancelled):
        validate_netlist_shape(
            two_metre,
            two_metre["f0"],
            two_metre["bw"],
            level_crossings=(targets, -0.1),
            should_cancel=_cancel_after(1),
        )


def test_a_preset_stops_at_the_first_poll_after_the_flag():
    """Cancellation set during the first probe stops the design at the next poll."""
    polls = []

    def after_the_first_sweep():
        polls.append(None)
        return len(polls) > 3

    with pytest.raises(DesignCancelled):
        calculate_bandpass_preset(
            "2m", 50.0, 3, "butterworth", "top", should_cancel=after_the_first_sweep
        )
    assert len(polls) == 4


def test_a_crossing_whose_slope_does_not_fall_outward_is_refused(monkeypatch):
    """The slope check is wired into the crossing search: a probe that fails it is not an
    edge (and a calibration made only of such probes cannot converge)."""
    from filter_lib.shared import response_refinement

    def bump(frequency):
        return -10.0 + 20.0 * math.exp(-((frequency - 3.0) ** 2))

    assert outward_crossings(bump, [1.0, 2.0, 3.0, 4.0, 5.0], -1.0)
    monkeypatch.setattr(response_refinement, "slope_falls_outward", lambda *args: False)
    with pytest.raises(ValueError, match="does not fall outward"):
        outward_crossings(bump, [1.0, 2.0, 3.0, 4.0, 5.0], -1.0)
    with pytest.raises(ValueError) as caught:
        calculate_bandpass_preset("2m", 50.0, 3, "butterworth", "top")
    assert str(caught.value) == preset_calibration_failure_message("butterworth")


def test_the_advice_keeps_no_rerun_the_limit_cut_short(monkeypatch):
    """A rerun whose remedies the budget cut is not the design a standalone rerun gives, so
    it is never advised (Codex: ``--band 70cm -n 9`` advised a value that then failed)."""
    outcome = design(
        DesignRequest(
            "bandpass", "chebyshev", "top", None, 50.0, 9, 0.1, band="70cm", coupler_parts="direct"
        )
    )
    advice = outcome.coupling_advice

    assert advice.stopped_at_limit
    assert [trial.setting for trial in advice.trials] == ["6.7nH"]
    assert not advice.advised


def test_a_steep_preset_converges_with_the_finer_retry_and_spends_two_units():
    """Codex: ``--band 17m -n 9 -r 0.00001`` failed with the standard derivative step."""
    budget = CalibrationBudget()

    result = calculate_bandpass_preset("17m", 50.0, 9, "chebyshev", "top", 0.00001, budget=budget)

    assert result["band_preset"]["containment"]["status"] == MASK_MET
    assert result["response_validation_status"] == "validated"
    assert result["band_preset"]["calibrations"] == budget.used == 2


def test_a_starting_circuit_keeps_its_physical_reason():
    """Too large a tank inductance makes end tanks negative: the hand-entered message."""
    with pytest.raises(ValueError, match="resonator capacitors Cp1, Cp3 would be negative"):
        calculate_bandpass_preset(
            "2m", 50.0, 3, "chebyshev", "top", 0.1, resonator_inductance=10e-6
        )


@pytest.mark.parametrize(
    ("family", "ripple", "remedy"),
    [
        ("chebyshev", 0.1, "a larger ripple or more resonators"),
        ("butterworth", 0.1, "more resonators."),
    ],
)
def test_a_converged_design_too_wide_has_its_own_message(monkeypatch, family, ripple, remedy):
    monkeypatch.setattr(bandpass_design, "_half_power_landmarks", lambda *args: (1e6, 4e6))

    with pytest.raises(ValueError) as caught:
        calculate_bandpass_preset("2m", 50.0, 3, family, "top", ripple)

    message = str(caught.value)
    assert message.startswith(
        "Cannot calculate this design: its calculated -3 dB bandwidth is 150.00%"
    )
    assert "starting estimate" not in message
    assert message.endswith(f"Try {remedy}" if remedy.endswith(".") else f"Try {remedy}.")
    if family != "chebyshev":
        assert "ripple" not in message


def test_the_advice_names_its_own_ceiling_and_says_no_rerun_completed(monkeypatch):
    from filter_lib.design import design_service

    monkeypatch.setattr(design_service, "CalibrationBudget", lambda: CalibrationBudget(12))
    outcome = design(
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            None,
            50.0,
            3,
            ripple_db=0.1,
            band="2m",
            coupler_parts="direct",
        )
    )
    text = " ".join("\n".join(render_lines(outcome, RenderOptions(detail="full"))).split())

    assert outcome.coupling_advice.trials == ()
    assert "The search stopped at the calculation limit (12 calibrations per design)" in text
    assert "before any recalculated design completed" in text


def test_the_budget_counts_only_what_it_spent():
    with pytest.raises(TypeError):
        CalibrationBudget(40, -1)
    budget = CalibrationBudget(2)
    budget.spend()
    budget.spend()
    with pytest.raises(CalibrationLimitReached, match=r"\(2 calibrations per design\)"):
        budget.spend()
    assert budget.used == 2


def test_the_oracle_and_the_product_keep_the_same_closest_trial(monkeypatch):
    """When every trial misses, both keep the trial with the highest lowest gain (here the
    10% headroom of a schedule cut to two widenings and no ripple steps)."""
    monkeypatch.setattr(oracle, "WIDENING_STEPS", [0.05, 0.10])
    monkeypatch.setattr(oracle, "RIPPLE_STEPS", [])
    want = oracle.design_bandpass("chebyshev", 3, 0.1, oracle.mask(*oracle.band_edges("160m")))
    real = preset_containment.remedy_trials
    monkeypatch.setattr(preset_containment, "remedy_trials", lambda *args: real(*args)[:2])

    got = calculate_bandpass_preset("160m", 50.0, 3, "chebyshev", "top", 0.1)["band_preset"]

    assert (want.containment, want.remedy, want.step) == ("mask_missed", "edge_headroom", 2)
    assert (got["containment"]["status"], got["remedy"]["kind"], got["remedy"]["step"]) == (
        "mask_missed",
        "edge_headroom",
        2,
    )
    assert got["containment"]["min_gain_db"] == pytest.approx(want.design.min_gain_db, abs=1e-5)
