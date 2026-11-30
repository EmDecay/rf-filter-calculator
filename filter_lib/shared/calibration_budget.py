"""The one calibration budget a band-pass design shares with its remedies and advice.

``design()`` makes a ``CalibrationBudget`` and passes it to synthesis and to the coupling
advice. Every band-pass calibration (one bounded Newton solve of the tank frequency and the
prototype bandwidth) spends one unit: the main design, each band-preset remedy trial and each
advice trial. When the budget is spent, the next calibration raises ``CalibrationLimitReached``
instead of running. That is its own outcome, never a missed mask or a solver failure: the
design reports its mask check as not checked, and the advice says it stopped at the limit.
"""

from __future__ import annotations

from dataclasses import dataclass, field

CALIBRATION_CEILING = 40


def calculation_limit_message(ceiling: int = CALIBRATION_CEILING) -> str:
    """Why a check did not run: the design's calibration budget was spent first."""
    return (
        f"Not checked: the calculation limit ({ceiling} calibrations per design) was reached first"
    )


CALCULATION_LIMIT_MESSAGE = calculation_limit_message()


class CalibrationLimitReached(Exception):  # noqa: N818 - an outcome, not an error
    """The design's calibration budget is spent; no further calibration runs.

    Not a ``ValueError``, so the calibration step search, which rejects a step on a
    ``ValueError``, never takes it for a bad step.
    """


@dataclass
class CalibrationBudget:
    """How many calibrations a design may still run; ``used`` counts those it ran."""

    ceiling: int = CALIBRATION_CEILING
    used: int = field(default=0, init=False)

    def __post_init__(self) -> None:
        if isinstance(self.ceiling, bool) or not isinstance(self.ceiling, int) or self.ceiling < 1:
            raise ValueError("The calibration ceiling must be a whole number of at least 1")

    @property
    def remaining(self) -> int:
        return self.ceiling - self.used

    def spend(self) -> None:
        """Count one calibration, or raise ``CalibrationLimitReached`` when none is left."""
        if self.used >= self.ceiling:
            raise CalibrationLimitReached(calculation_limit_message(self.ceiling))
        self.used += 1
