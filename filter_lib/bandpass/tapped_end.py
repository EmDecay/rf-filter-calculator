"""Tapped-capacitor end coupling: the divider rule and its existence test (spec section 7).

The port (resistance ``R``) connects to a tap node; ``a`` (C1) runs from the tap to the end
tank and ``b`` (C2) from the tap to ground. With ``h = 1/(omega R)`` and ``S = a + b``, the end
network loads the tank with

- ``Re Y = (1/R) a^2 / (h^2 + S^2)``,
- ``Im Y / omega = a - a^2 S / (h^2 + S^2)``.

**The divider rule.** The end node's capacitance at the tank frequency is
``C_node = 1/(omega^2 L)``. The end network supplies the fraction ``phi`` of it
(``TAP_FRACTION``, one half) and the external Q: ``Re Y = 1/R_p`` with ``R_p = Qe omega L``.
With ``rho = R / R_p`` and ``t = phi C_node`` the positive root is

- ``b = sqrt(t^2 / rho - (1 - rho) h^2)``,
- ``a = (rho b + t) / (1 - rho)``.

**The strict existence test** (every condition must hold, else ``DividerInfeasible``):

1. ``0 < rho < 1`` (the tap must step the port resistance up);
2. ``t > h sqrt(rho (1 - rho))``; at equality ``b = 0``, which is a plain series end;
3. the end tank's remaining capacitance, ``(1 - phi) C_node`` less its inter-resonator coupler
   terms, is positive (checked by synthesis, which knows those terms).

``DividerInfeasible`` is a ``ValueError``: inside a calibration probe it is a rejected step.
The calibration judges existence itself at its start and at its converged point and raises
``CalibrationInfeasible`` there, which the step search does not catch.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..shared.end_coupling import END_COUPLING_FLAG, END_SERIES
from .design_constants import TAP_FRACTION

# The existence test's conditions, as ``DividerInfeasible.condition`` names them.
CONDITION_STEP_UP = 1
CONDITION_TAP = 2
CONDITION_TANK = 3

# Why a tapped end cannot give a design's loading, by the condition that failed.
_REASONS = {
    CONDITION_STEP_UP: (
        "the source and load resistance must be stepped up to couple the resonators, and at "
        "this bandwidth and resonator impedance it would have to be stepped down"
    ),
    CONDITION_TAP: (
        "half the end resonator's capacitance is too little for a tap at this bandwidth and "
        "resonator impedance (the capacitor from the tap to ground would vanish)"
    ),
    CONDITION_TANK: (
        "the tap takes half the end resonator's capacitance, and the couplers between "
        "resonators take the rest, leaving the end resonator capacitor zero or negative"
    ),
}


_SERIES_HINT = f"series end coupling ({END_COUPLING_FLAG} {END_SERIES})"
# What to change, by the condition that failed: a step-down limits a series end just the same,
# so only the tank or the bandwidth helps there.
_REMEDIES = {
    CONDITION_STEP_UP: "Raise the resonator impedance or inductance, or reduce the bandwidth.",
    CONDITION_TAP: f"Lower the resonator impedance or inductance, or use {_SERIES_HINT}.",
    CONDITION_TANK: f"Reduce the bandwidth, or use {_SERIES_HINT}.",
}


def no_exact_tapped_message(condition: int) -> str:
    """A design that tapped end coupling cannot realize at all (the existence test failed).

    Distinct from ``tapped_calibration_failure_message`` (the solver did not converge) and
    from the verdict's "no catalogued parts fit the exact tapped values".
    """
    return (
        "No exact tapped-end design exists for this filter: "
        f"{_REASONS[condition]}. {_REMEDIES[condition]}"
    )


def tank_too_low_for_tap_message(tank_message: str) -> str:
    """A forced tapped design whose supplied tank is too low to couple the ports: the existence
    test's first condition, with the tank's own minimum (``TankTooLowError``)."""
    return (
        f"No exact tapped-end design exists for this filter: {_REASONS[CONDITION_STEP_UP]}. "
        f"{tank_message}"
    )


def tapped_calibration_failure_message(filter_type: str) -> str:
    """A tapped design whose calibration did not converge (a solver failure, not a proof that
    no tapped design exists)."""
    remedy = (
        "a smaller ripple, a different bandwidth or number of resonators"
        if filter_type == "chebyshev"
        else "a different bandwidth or number of resonators"
    )
    return (
        "Could not calibrate this design with tapped end coupling: the solver did not converge "
        f"on the requested passband edges. Try {remedy}, or series end coupling "
        f"({END_COUPLING_FLAG} {END_SERIES})."
    )


def series_kept_note(reason: str) -> str:
    """``auto`` chose a tapped end but kept the series design: why (a warning line)."""
    return (
        "Tapped end coupling was not used, although a series end capacitor is below 1 pF: "
        f"{reason}. The ends use series capacitors."
    )


def no_exact_tapped_reason(condition: int) -> str:
    """The existence test's failed condition as a reason ``series_kept_note`` can name."""
    return f"no exact tapped-end design exists, because {_REASONS[condition]}"


# Why ``auto`` kept series ends when the tapped calibration failed or hit the limit.
TAPPED_SOLVER_FAILED_REASON = "its calibration did not converge"
TAPPED_LIMIT_REASON = "the calculation limit was reached first"


class DividerInfeasible(ValueError):  # noqa: N818 - an outcome of the existence test
    """The existence test failed; ``condition`` names the condition (1, 2 or 3)."""

    def __init__(self, condition: int) -> None:
        super().__init__(no_exact_tapped_message(condition))
        self.condition = condition


@dataclass(frozen=True)
class TappedEnd:
    """One tapped end's exact values: ``series_f`` (a, tap to tank), ``shunt_f`` (b, tap to
    ground) and ``loading_f``, the capacitance it presents to the tank (``phi C_node``)."""

    series_f: float
    shunt_f: float
    loading_f: float


def tapped_admittance(a: float, b: float, omega: float, resistance: float) -> complex:
    """The admittance lossless ``a`` and ``b`` with a port of ``resistance`` present to the tank."""
    h = 1.0 / (omega * resistance)
    s = a + b
    denominator = h * h + s * s
    return complex(a * a / (resistance * denominator), omega * (a - a * a * s / denominator))


def tapped_divider(
    c_node: float,
    external_q: float,
    omega: float,
    inductance: float,
    resistance: float,
    fraction: float = TAP_FRACTION,
) -> TappedEnd:
    """The divider rule's positive root for one end (see the module docstring).

    Raises ``DividerInfeasible`` when condition 1 or 2 fails; condition 3 is the caller's.
    """
    h = 1.0 / (omega * resistance)
    rho = resistance / (external_q * omega * inductance)
    if not 0.0 < rho < 1.0:
        raise DividerInfeasible(CONDITION_STEP_UP)
    t = fraction * c_node
    # Condition 2 is ``b^2 > 0``; at equality the end is a plain series capacitor.
    b_squared = t * t / rho - (1.0 - rho) * h * h
    if not (t > h * math.sqrt(rho * (1.0 - rho)) and b_squared > 0.0):
        raise DividerInfeasible(CONDITION_TAP)
    b = math.sqrt(b_squared)
    a = (rho * b + t) / (1.0 - rho)
    if not all(math.isfinite(value) and value > 0.0 for value in (a, b)):
        raise DividerInfeasible(CONDITION_TAP)
    return TappedEnd(series_f=a, shunt_f=b, loading_f=t)
