"""Keep a band preset's mask inside a band-pass passband: containment and its two remedies.

A preset band-pass design calibrates the two outward crossings of the passband limit onto the
mask edges, then checks containment: the lowest calculated gain over the whole mask, with
every interior minimum refined independently of the edge solve
(``response_refinement.refine_minimum``), must be at least the limit less
``CONTAINMENT_ALLOWANCE_DB``. A Chebyshev design can dip below the limit inside the band even
with its edges in place, so a failed check tries two bounded remedies, in order (plan
decision PD3):

- **edge headroom** widens the target span about the mask's geometric centre by 5 % steps,
  up to 40 %;
- **internal ripple** (Chebyshev only) designs to a smaller ripple than requested, 2.5 % of
  the requested ripple at a time down to 75 % of it, from the original span.

The first trial that meets the mask is the design. When both remedies run out, the design is
the trial with the highest lowest gain, reported as "mask missed" with its deficit. Each trial
is one calibration from the design's budget; when the budget runs out first, the mask check
is "not checked", never "mask missed". A trial starts from the coordinates of the previous
solution (never its targets); a remedy trial that cannot be calibrated is skipped.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from ..shared.band_presets import MASK_MET, containment, not_checked
from ..shared.calibration_budget import CalibrationLimitReached
from ..shared.cancellation import CancellationCheck, raise_if_cancelled
from ..shared.response_refinement import refine_minimum
from .passband_measurement import netlist_gain_db

WIDENING_STEP = 0.05
MAX_WIDENING = 0.40
RIPPLE_STEP_FRACTION = 0.025
MIN_RIPPLE_FRACTION = 0.75

NO_REMEDY = "none"
EDGE_HEADROOM = "edge_headroom"
INTERNAL_RIPPLE = "internal_ripple"


@dataclass(frozen=True)
class PresetTrial:
    """One calibration target: the remedy and its step, the edge targets, the ripple."""

    remedy: str
    step: int
    targets_hz: tuple[float, float]
    internal_ripple_db: float | None = None

    @property
    def widening(self) -> float | None:
        """How much wider than the mask the edge-headroom targets are (a fraction)."""
        return self.step * WIDENING_STEP if self.remedy == EDGE_HEADROOM else None


@dataclass(frozen=True)
class MaskSearch:
    """The chosen design, its trial and mask check, and how many trials were tried."""

    candidate: dict[str, Any]
    trial: PresetTrial
    containment: dict[str, Any]
    trials: int
    iterations: int


# calibrate(trial, start) -> (candidate, iterations, final coordinates)
Calibrate = Callable[
    [PresetTrial, tuple[float, float]], tuple[dict[str, Any], int, tuple[float, float]]
]


def widened_targets(mask_hz: tuple[float, float], widening: float) -> tuple[float, float]:
    """Targets whose span is ``1 + widening`` times the mask's, about its geometric centre."""
    low, high = mask_hz
    span = (high - low) * (1.0 + widening)
    product = low * high
    target_high = span / 2.0 + math.sqrt(span * span / 4.0 + product)
    return product / target_high, target_high


def remedy_trials(
    mask_hz: tuple[float, float], filter_type: str, ripple_db: float | None
) -> list[PresetTrial]:
    """Every remedy trial in the order they are tried (after the original targets)."""
    widenings = round(MAX_WIDENING / WIDENING_STEP)
    trials = [
        PresetTrial(EDGE_HEADROOM, step, widened_targets(mask_hz, step * WIDENING_STEP))
        for step in range(1, widenings + 1)
    ]
    if filter_type == "chebyshev" and ripple_db is not None:
        steps = round((1.0 - MIN_RIPPLE_FRACTION) / RIPPLE_STEP_FRACTION)
        trials += [
            PresetTrial(
                INTERNAL_RIPPLE,
                step,
                mask_hz,
                ripple_db * (1.0 - step * RIPPLE_STEP_FRACTION),
            )
            for step in range(1, steps + 1)
        ]
    return trials


def mask_containment(
    candidate: dict[str, Any],
    mask_hz: tuple[float, float],
    limit_db: float,
    should_cancel: CancellationCheck | None = None,
) -> dict[str, Any]:
    """The mask check of one calculated design (``band_presets.containment``)."""
    gain_db = netlist_gain_db(candidate, should_cancel)
    min_gain_db, at_hz = refine_minimum(gain_db, *mask_hz)
    return containment(min_gain_db, at_hz, limit_db)


def search_mask(
    calibrate: Calibrate,
    start: tuple[float, float],
    mask_hz: tuple[float, float],
    limit_db: float,
    filter_type: str,
    ripple_db: float | None,
    should_cancel: CancellationCheck | None = None,
) -> MaskSearch:
    """Calibrate the original targets, then the remedies until one meets the mask.

    A failure of the original calibration propagates (the caller reports it as a solver
    failure). ``CalibrationLimitReached`` from the original calibration propagates too; from
    a remedy it ends the search with the mask check not checked.
    """
    original = PresetTrial(NO_REMEDY, 0, mask_hz, None)
    candidate, iterations, coordinates = calibrate(original, start)
    record = mask_containment(candidate, mask_hz, limit_db, should_cancel)
    trials = 1
    if record["status"] == MASK_MET:
        return MaskSearch(candidate, original, record, trials, iterations)
    best = MaskSearch(candidate, original, record, trials, iterations)
    starts = {EDGE_HEADROOM: coordinates, INTERNAL_RIPPLE: coordinates}
    for trial in remedy_trials(mask_hz, filter_type, ripple_db):
        raise_if_cancelled(should_cancel)
        try:
            candidate, iterations, coordinates = calibrate(trial, starts[trial.remedy])
        except CalibrationLimitReached as limit:
            return MaskSearch(
                best.candidate,
                best.trial,
                not_checked(str(limit), best.containment),
                trials,
                best.iterations,
            )
        except ValueError:
            # A remedy trial that cannot be calibrated is skipped; it still counts as tried.
            trials += 1
            continue
        trials += 1
        starts[trial.remedy] = coordinates
        record = mask_containment(candidate, mask_hz, limit_db, should_cancel)
        if record["status"] == MASK_MET:
            return MaskSearch(candidate, trial, record, trials, iterations)
        if record["min_gain_db"] > best.containment["min_gain_db"]:
            best = MaskSearch(candidate, trial, record, trials, iterations)
    # Every trial missed: the closest one is the design, reported as "mask missed".
    return MaskSearch(best.candidate, best.trial, best.containment, trials, best.iterations)
