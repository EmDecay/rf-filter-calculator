"""The whole ``design()`` of the costliest preset fits the web's time limit (plan rule 10).

A nine-resonator ``70cm`` band-pass at 0.1 dB runs both remedies out (19 calibrations,
"mask missed"), and its coupling advice reruns the preset until the design's calibration
budget, ``CALIBRATION_CEILING`` calibrations, is spent. Later phases add the tapped-end
reference and their advice trials to the same budget and extend this test.
"""

from __future__ import annotations

import time

import pytest

from filter_lib.design import DesignRequest, design, design_service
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
    request = DesignRequest("bandpass", "chebyshev", "top", None, 50.0, 9, 0.1, band="70cm")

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
