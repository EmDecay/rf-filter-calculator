"""Band presets on low-pass and high-pass ladders: the derived cutoff and the mask check.

A preset's ladder is the unchanged ladder synthesis at a cutoff derived from the mask
(spec section 14): Chebyshev puts the ripple edge on the mask edge; Butterworth and Bessel
put the -3 dB cutoff beyond it so the mask edge loses exactly the passband limit. Every
preset is checked here by iterating the data file, never by naming a band.
"""

from __future__ import annotations

import re

import pytest

from filter_lib.design import DesignRequest, design, synthesize
from filter_lib.design.preset_targets import (
    ladder_cutoff_hz,
    level_ratio,
    prototype_half_power_fbw,
)
from filter_lib.shared.band_presets import (
    CONTAINMENT_ALLOWANCE_DB,
    MASK_MET,
    band_preset_names,
    band_presets,
)
from filter_lib.shared.cancellation import DesignCancelled
from filter_lib.shared.cli_aliases import COMPONENT_COUNT_MESSAGE, chebyshev_odd_count_message
from tests import band_preset_oracle as oracle

LADDERS = ("lowpass", "highpass")
FAMILIES = ("butterworth", "chebyshev", "bessel")


def _request(category, family, band, order=5, ripple=0.1, **kwargs):
    return DesignRequest(
        category,
        family,
        "pi",
        None,
        50.0,
        order,
        ripple_db=ripple if family == "chebyshev" else None,
        band=band,
        **kwargs,
    )


@pytest.mark.parametrize("family", ["butterworth", "bessel"])
@pytest.mark.parametrize("order", range(2, 10))
def test_the_level_ratio_is_the_oracles(family, order):
    assert level_ratio(family, order, 0.5) == pytest.approx(
        oracle.level_ratio(family, order, 0.5), rel=1e-13
    )


def test_the_70cm_butterworth_lowpass_cutoff_is_559_06_mhz():
    cutoff = ladder_cutoff_hz("lowpass", "butterworth", 5, (417e6, 453e6), 0.5)

    assert cutoff == pytest.approx(453e6 / (10**0.05 - 1) ** 0.1, rel=1e-15)
    assert round(cutoff / 1e6, 2) == 559.06


def test_a_chebyshev_ladder_puts_its_ripple_edge_on_the_mask_edge():
    mask = (143.6e6, 148.4e6)

    assert ladder_cutoff_hz("lowpass", "chebyshev", 5, mask, 0.1) == mask[1]
    assert ladder_cutoff_hz("highpass", "chebyshev", 5, mask, 0.1) == mask[0]


def test_the_prototype_estimates_are_the_spec_figures():
    estimate = prototype_half_power_fbw

    assert estimate("chebyshev", 3, 0.1, (1.78e6, 2.02e6), 0.1) == pytest.approx(0.1758, abs=5e-5)
    assert estimate("chebyshev", 3, 0.1, (3.45e6, 4.05e6), 0.1) == pytest.approx(0.2230, abs=5e-5)
    assert estimate("chebyshev", 3, 0.5, (3.45e6, 4.05e6), 0.5) == pytest.approx(0.1874, abs=5e-5)
    assert estimate("chebyshev", 3, 1e-6, (3.45e6, 4.05e6), 1e-6) == pytest.approx(1.2966, abs=5e-5)


@pytest.mark.parametrize("category", LADDERS)
@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("band", band_preset_names())
def test_every_preset_ladder_meets_its_mask_at_the_oracles_cutoff(category, family, band):
    preset = next(preset for preset in band_presets() if preset.name == band)
    result = synthesize(_request(category, family, band))
    record = result["band_preset"]

    limit = 0.1 if family == "chebyshev" else 0.5
    want = oracle.ladder_cutoff(category, family, 5, oracle.mask(*oracle.band_edges(band)), limit)
    assert result["freq_hz"] == record["cutoff_hz"] == pytest.approx(want, rel=1e-12)
    assert record["mask_hz"] == list(preset.mask_hz)
    assert record["band_hz"] == [preset.low_hz, preset.high_hz]
    assert record["passband_limit_db"] == limit
    assert record["passband_reference_db"] == 0.0
    containment = record["containment"]
    assert containment["status"] == MASK_MET
    assert containment["min_gain_db"] >= -limit - CONTAINMENT_ALLOWANCE_DB
    assert preset.mask_hz[0] <= containment["min_gain_frequency_hz"] <= preset.mask_hz[1]


@pytest.mark.parametrize("category", LADDERS)
def test_a_preset_ladder_is_the_hand_entered_ladder_at_its_cutoff(category):
    preset = synthesize(_request(category, "bessel", "40m"))
    typed = synthesize(DesignRequest(category, "bessel", "pi", preset["freq_hz"], 50.0, 5))

    assert preset["capacitors"] == typed["capacitors"]
    assert preset["inductors"] == typed["inductors"]
    assert "band_preset" not in typed


def test_the_order_rules_still_apply_to_a_derived_ladder():
    with pytest.raises(ValueError, match=f"^{COMPONENT_COUNT_MESSAGE}$"):
        synthesize(_request("lowpass", "bessel", "2m", order=10))
    with pytest.raises(ValueError, match=re.escape(chebyshev_odd_count_message("order"))):
        synthesize(_request("lowpass", "chebyshev", "2m", order=4))


@pytest.mark.parametrize("category", LADDERS)
def test_the_inductor_check_window_comes_from_the_derived_cutoff(category):
    """The window is the derived cutoff's (DC-cutoff, cutoff-2x cutoff), not the mask edge."""
    outcome = design(_request(category, "butterworth", "70cm"))
    window = outcome.parts.check_window
    cutoff = outcome.result["freq_hz"]
    mask_low, mask_high = outcome.result["band_preset"]["mask_hz"]

    if category == "lowpass":
        assert (window.low_hz, window.high_hz) == (0.0, cutoff)
        assert cutoff > mask_high
    else:
        assert (window.low_hz, window.high_hz) == (cutoff, 2 * cutoff)
        assert cutoff < mask_low


def test_a_cancelled_ladder_mask_check_stops():
    calls = iter(range(10**6))

    def cancel_after_some():
        return next(calls) > 5

    with pytest.raises(DesignCancelled):
        synthesize(_request("lowpass", "chebyshev", "2m"), should_cancel=cancel_after_some)
