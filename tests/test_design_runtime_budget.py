"""The whole ``design()`` of the costliest preset fits the web's time limit (plan rule 10).

A nine-resonator ``70cm`` band-pass at 0.1 dB runs both remedies out (19 calibrations,
"mask missed"), and with direct couplers its coupling advice reruns the preset until the
design's calibration budget, ``CALIBRATION_CEILING`` calibrations, is spent (with capacitor
Ts, which fit its tanks, it needs no advice). A nine-resonator UHF design whose Ts cannot fit
its tanks triggers the advice, and every trial reruns the coupler search. A nine-resonator
``1.25m`` preset whose series ends would be below 1 pF runs its whole preset search twice
(the series reference, then tapped ends) before its advice spends the rest of the budget.

The coupler search polls the cancellation check once per arm value and once per tank fit; the
latency tests set the flag inside it and time how soon the design stops.
"""

from __future__ import annotations

import time

import pytest

from filter_lib.design import (
    DesignCancelled,
    DesignRequest,
    design,
    design_service,
    part_resolution,
)
from filter_lib.shared.band_presets import MASK_MISSED
from filter_lib.shared.calibration_budget import CALIBRATION_CEILING, CalibrationBudget
from tests.test_build_simulation import WEB_TIMEOUT_S, _machine_speed_factor

# On the reference machine the design takes about 6 s; the limit scales with the machine.
REFERENCE_DESIGN_S = 6.0


@pytest.mark.runtime_budget
def test_nine_resonators_with_remedies_exhausted_and_the_advice_fit_the_budget(monkeypatch):
    budgets: list[CalibrationBudget] = []

    def tracked() -> CalibrationBudget:
        budgets.append(CalibrationBudget())
        return budgets[-1]

    monkeypatch.setattr(design_service, "CalibrationBudget", tracked)
    request = DesignRequest(
        "bandpass", "chebyshev", "top", None, 50.0, 9, 0.1, band="70cm", coupler_parts="direct"
    )

    speed = _machine_speed_factor()
    started = time.perf_counter()
    outcome = design(request)
    elapsed = time.perf_counter() - started

    preset = outcome.result["band_preset"]
    containment = preset["containment"]
    assert containment["status"] == MASK_MISSED
    assert preset["calibrations"] == 19
    # The closest trial is kept: 15 % edge headroom, as tests/band_preset_oracle.py finds.
    assert (preset["remedy"]["kind"], preset["remedy"]["step"]) == ("edge_headroom", 3)
    assert containment["min_gain_db"] == pytest.approx(-0.107494, abs=5e-6)
    assert containment["deficit_db"] == pytest.approx(0.007494, abs=5e-6)
    assert containment["min_gain_frequency_hz"] == pytest.approx(429.98092e6, rel=1e-6)
    [budget] = budgets
    # The advice spent the rest of the budget and says it stopped there.
    assert budget.used == CALIBRATION_CEILING == 40
    assert outcome.coupling_advice.stopped_at_limit
    limit = min(WEB_TIMEOUT_S, 4 * REFERENCE_DESIGN_S) * speed
    assert elapsed < limit, f"{elapsed:.1f} s, over the {limit:.1f} s this machine is allowed"


# 435 MHz, 4 MHz wide, nine 200 ohm tanks: the interior tanks get no trimmer fit whatever the
# couplers are, so the Ts beside them count as failed and the advice runs.
FAILED_TEES = DesignRequest(
    "bandpass",
    "chebyshev",
    "top",
    435e6,
    50.0,
    9,
    0.1,
    bandwidth_hz=4e6,
    resonator_impedance=200.0,
)
# On the reference machine that design, with its eight advice trials, takes about 10 s.
REFERENCE_FAILED_TEES_S = 10.0


@pytest.mark.runtime_budget
def test_nine_resonators_with_failed_tees_and_the_advice_fit_the_budget():
    speed = _machine_speed_factor()
    started = time.perf_counter()
    outcome = design(FAILED_TEES)
    elapsed = time.perf_counter() - started

    assert all(coupler.kind == "tee" for coupler in outcome.parts.couplers.values())
    assert any(tank.split is None for tank in outcome.parts.tanks.values())
    advice = outcome.coupling_advice
    assert advice is not None and {"CK1", "CK8"} <= set(advice.short_couplers)
    assert advice.trials
    limit = min(WEB_TIMEOUT_S, 4 * REFERENCE_FAILED_TEES_S) * speed
    assert elapsed < limit, f"{elapsed:.1f} s, over the {limit:.1f} s this machine is allowed"


# 1.25 m, nine 300 ohm tanks: under auto the series reference's ends are below 1 pF, so the
# preset search runs again with tapped ends; those find no pair that fits beside their Ts, so
# the advice runs, and it stops at the calculation limit.
TAPPED_PRESET = DesignRequest(
    "bandpass", "chebyshev", "top", None, 50.0, 9, 0.1, band="1.25m", resonator_impedance=300.0
)
# On the reference machine that design takes about 7 s.
REFERENCE_TAPPED_PRESET_S = 7.0


@pytest.mark.runtime_budget
def test_nine_resonators_with_auto_tapped_ends_and_the_advice_fit_the_budget(monkeypatch):
    budgets: list[CalibrationBudget] = []

    def tracked() -> CalibrationBudget:
        budgets.append(CalibrationBudget())
        return budgets[-1]

    monkeypatch.setattr(design_service, "CalibrationBudget", tracked)
    speed = _machine_speed_factor()
    started = time.perf_counter()
    outcome = design(TAPPED_PRESET)
    elapsed = time.perf_counter() - started

    ends = outcome.result["end_coupling"]
    assert ends["input"] == ends["output"] == "tapped"
    assert ends["series_reference_f"]["input"] < 1e-12
    [budget] = budgets
    assert budget.used == CALIBRATION_CEILING
    advice = outcome.coupling_advice
    assert advice is not None and {"CIN", "COUT"} <= set(advice.short_couplers)
    assert advice.stopped_at_limit
    limit = min(WEB_TIMEOUT_S, 4 * REFERENCE_TAPPED_PRESET_S) * speed
    assert elapsed < limit, f"{elapsed:.1f} s, over the {limit:.1f} s this machine is allowed"


# 430-440 MHz under auto: tapped ends and Ts, chosen together.
UHF_TAPPED = DesignRequest("bandpass", "chebyshev", "top", 435e6, 50.0, 3, 0.1, bandwidth_hz=10e6)


@pytest.mark.runtime_budget
@pytest.mark.parametrize("entry", ["tapped_candidates", "select_chain"])
def test_a_cancel_inside_the_end_search_stops_the_design_quickly(monkeypatch, entry):
    """The flag is set as the tapped pairs or the chain with ends start; the design stops
    within a fraction of a second."""
    state, should_cancel = _cancel_inside(monkeypatch, entry)
    with pytest.raises(DesignCancelled):
        design(UHF_TAPPED, should_cancel=should_cancel)
    assert state["set_at"] is not None
    assert time.perf_counter() - state["set_at"] < 0.25 * _machine_speed_factor()


def _cancel_inside(monkeypatch, name: str):
    """A cancellation flag set when part resolution enters ``name``; the time it was set."""
    state = {"set_at": None}
    inner = getattr(part_resolution, name)

    def entering(*args, **kwargs):
        if state["set_at"] is None:
            state["set_at"] = time.perf_counter()
        return inner(*args, **kwargs)

    monkeypatch.setattr(part_resolution, name, entering)
    return state, lambda: state["set_at"] is not None


@pytest.mark.runtime_budget
@pytest.mark.parametrize("entry", ["tee_options", "select_chain"])
def test_a_cancel_inside_the_coupler_search_stops_the_design_quickly(monkeypatch, entry):
    """The flag is set as the candidates or the chain search start; the design stops within
    a fraction of a second, not after the search."""
    state, should_cancel = _cancel_inside(monkeypatch, entry)
    with pytest.raises(DesignCancelled):
        design(FAILED_TEES, should_cancel=should_cancel)
    assert state["set_at"] is not None
    assert time.perf_counter() - state["set_at"] < 0.25 * _machine_speed_factor()


# 2 m, nine resonators: the default design's couplers and ends both miss their limits, so the
# verdict's two adjustable offers are searched (once each); then the same design with both
# adjustable options, whose couplers and ends are adjustable.
NINE_2M = dict(band="2m")
# On the reference machine each takes about 4.6 s.
REFERENCE_OFFER_S = 5.0


@pytest.mark.runtime_budget
@pytest.mark.parametrize(
    ("coupler_parts", "end_coupling", "offers"),
    [
        ("auto", "auto", {"adjustable-tee", "adjustable-tapped"}),
        ("adjustable-tee", "adjustable-tapped", set()),
    ],
    ids=["default-with-offers", "both-adjustable"],
)
def test_nine_resonators_with_the_adjustable_search_fit_the_budget(
    coupler_parts, end_coupling, offers
):
    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        None,
        50.0,
        9,
        0.1,
        coupler_parts=coupler_parts,
        end_coupling=end_coupling,
        **NINE_2M,
    )
    speed = _machine_speed_factor()
    started = time.perf_counter()
    outcome = design(request)
    elapsed = time.perf_counter() - started

    assert set(outcome.parts.offers) == offers
    if coupler_parts == "adjustable-tee":
        assert all(c.kind == "adjustable-tee" for c in outcome.parts.couplers.values())
        assert all(end.adjustable is not None for end in outcome.parts.ends.values())
    limit = min(WEB_TIMEOUT_S, 4 * REFERENCE_OFFER_S) * speed
    assert elapsed < limit, f"{elapsed:.1f} s, over the {limit:.1f} s this machine is allowed"


@pytest.mark.runtime_budget
@pytest.mark.parametrize(
    ("entry", "options"),
    [
        ("adjustable_tee_options", {"coupler_parts": "adjustable-tee"}),
        ("adjustable_end_options", {"end_coupling": "adjustable-tapped"}),
        ("_adjustable_offers", {}),
    ],
)
def test_a_cancel_inside_the_adjustable_search_stops_the_design_quickly(
    monkeypatch, entry, options
):
    """The flag is set as the adjustable Ts, the adjustable ends or the offer search start; the
    design stops within a fraction of a second."""
    state, should_cancel = _cancel_inside(monkeypatch, entry)
    request = DesignRequest(
        "bandpass", "chebyshev", "top", None, 50.0, 9, 0.1, band="2m", **options
    )
    with pytest.raises(DesignCancelled):
        design(request, should_cancel=should_cancel)
    assert state["set_at"] is not None
    assert time.perf_counter() - state["set_at"] < 0.25 * _machine_speed_factor()


# Phase 10's loops (plan rule 10): the Qu needed is solved once per synthesis, and a band
# preset's build measures each case's sourced band. A nine-resonator 2 m preset build (95
# cases, each band refined) fits the web's time limit, and a cancel inside either loop stops
# the design within a fraction of a second.
NINE_2M_BUILD = DesignRequest(
    "bandpass",
    "chebyshev",
    "top",
    None,
    50.0,
    9,
    0.1,
    band="2m",
    eseries="E24",
    run_build_analysis=True,
)


@pytest.mark.runtime_budget
def test_a_nine_resonator_preset_build_with_its_band_measured_fits_the_web_timeout():
    speed = _machine_speed_factor()
    started = time.perf_counter()
    outcome = design(NINE_2M_BUILD)
    elapsed = time.perf_counter() - started

    cases = outcome.build_analysis.cases
    assert len(cases) == 95
    assert all(case.mask is not None and case.mask.converged for case in cases)
    limit = WEB_TIMEOUT_S * speed
    assert elapsed < limit, f"{elapsed:.1f} s, over the {limit:.1f} s this machine is allowed"


def _cancel_on_entry(monkeypatch, module, name: str):
    """A cancellation flag set when ``module.name`` is first called; the time it was set."""
    state = {"set_at": None}
    inner = getattr(module, name)

    def entering(*args, **kwargs):
        if state["set_at"] is None:
            state["set_at"] = time.perf_counter()
        return inner(*args, **kwargs)

    monkeypatch.setattr(module, name, entering)
    return state, lambda: state["set_at"] is not None


@pytest.mark.runtime_budget
def test_a_cancel_inside_the_band_measurement_stops_the_build_quickly(monkeypatch):
    from filter_lib.shared import tolerance_screening

    # The band measurement's own polling, in this process (a worker would not see the patch;
    # tests/test_parallel_build_cases.py times a cancel among workers).
    monkeypatch.setattr(tolerance_screening, "MAX_CASE_WORKERS", 1)
    state, should_cancel = _cancel_on_entry(monkeypatch, tolerance_screening, "measure_mask")
    with pytest.raises(DesignCancelled):
        design(NINE_2M_BUILD, should_cancel=should_cancel)
    assert state["set_at"] is not None
    assert time.perf_counter() - state["set_at"] < 0.25 * _machine_speed_factor()


@pytest.mark.runtime_budget
def test_a_cancel_inside_the_qu_solve_stops_the_design_quickly(monkeypatch):
    from filter_lib.bandpass import model_diagnostics

    state, should_cancel = _cancel_on_entry(monkeypatch, model_diagnostics, "qu_needed")
    with pytest.raises(DesignCancelled):
        design(NINE_2M_BUILD, should_cancel=should_cancel)
    assert state["set_at"] is not None
    assert time.perf_counter() - state["set_at"] < 0.25 * _machine_speed_factor()
