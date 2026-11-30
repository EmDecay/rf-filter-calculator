"""Design targets that keep a band preset's mask inside the passband.

A ladder needs one cutoff: Chebyshev puts its ripple edge on the mask edge; Butterworth and
Bessel put their -3 dB cutoff beyond it, by the ratio ``x`` at which the family's response,
normalized to -3 dB at 1, loses exactly the passband limit (``x < 1``):

- Butterworth: ``x = (10^(A/10) - 1)^(1/(2n))``;
- Bessel: the root of ``|theta_n(0)|^2 / |theta_n(j w)|^2 = 10^(-A/10)``, with ``w`` measured
  in units of the polynomial's own -3 dB frequency, both found by bisection on the exact
  integer polynomial (the tabulated ``BESSEL_SCALE`` has only four or five digits).

A low-pass cutoff is ``I_high / x`` and a high-pass cutoff ``I_low * x``; the exact ladder's
containment is then checked over the whole mask (``ladder_mask_containment``). A band-pass
preset starts from the prototype scaling of the same rule (``prototype_half_power_fbw``) and
is then calibrated on the circuit (``bandpass/preset_containment.py``).
"""

from __future__ import annotations

import math
from functools import cache

from ..shared.band_presets import containment
from ..shared.cancellation import CancellationCheck, raise_if_cancelled
from ..shared.circuit_builders import build_hp_netlist, build_lp_netlist
from ..shared.cli_aliases import COMPONENT_COUNT_MESSAGE
from ..shared.nodal_solver import solve_transducer_power_gain
from ..shared.numeric import require_count, ripple_log_epsilon
from ..shared.response_refinement import refine_minimum
from ..shared.transfer_functions import BESSEL_COEFFS, magnitude_to_db

_HALF_POWER = 2.0


def _bessel_power_ratio(order: int, w: float) -> float:
    """``|theta_n(j w)|^2 / theta_n(0)^2`` for the reverse Bessel polynomial of ``order``."""
    coeffs = BESSEL_COEFFS[order]
    real = math.fsum(c * (-1) ** (k // 2) * w**k for k, c in enumerate(coeffs) if k % 2 == 0)
    imag = math.fsum(c * (-1) ** (k // 2) * w**k for k, c in enumerate(coeffs) if k % 2 == 1)
    return (real * real + imag * imag) / (coeffs[0] * coeffs[0])


def _increasing_root(fn, target: float, low: float, high: float) -> float:
    """Bisect an increasing ``fn`` for ``fn(w) == target`` to the last binary64 digit."""
    while fn(high) < target:
        high *= 2.0
    for _ in range(2000):
        middle = low + (high - low) / 2
        if middle in (low, high):
            break
        if fn(middle) < target:
            low = middle
        else:
            high = middle
    return low + (high - low) / 2


@cache
def _bessel_half_power_w(order: int) -> float:
    return _increasing_root(lambda w: _bessel_power_ratio(order, w), _HALF_POWER, 0.0, 1.0)


def level_ratio(filter_type: str, order: int, limit_db: float) -> float:
    """``x``: where the family's -3 dB-normalized response loses ``limit_db`` (Butterworth,
    Bessel). Chebyshev has no ratio: its ripple edge is the level edge itself."""
    require_count(order, COMPONENT_COUNT_MESSAGE)
    power = 10.0 ** (limit_db / 10.0)
    if filter_type == "butterworth":
        return math.expm1(limit_db * math.log(10.0) / 10.0) ** (1.0 / (2 * order))
    if filter_type == "bessel":
        half_power_w = _bessel_half_power_w(order)
        level_w = _increasing_root(
            lambda w: _bessel_power_ratio(order, w), power, 0.0, half_power_w
        )
        return level_w / half_power_w
    raise ValueError(f"No level ratio for {filter_type}")


def ladder_cutoff_hz(
    category: str, filter_type: str, order: int, mask_hz: tuple[float, float], limit_db: float
) -> float:
    """The cutoff that puts the edge of the passband limit on the mask edge."""
    low, high = mask_hz
    if filter_type == "chebyshev":
        return high if category == "lowpass" else low
    x = level_ratio(filter_type, order, limit_db)
    return high / x if category == "lowpass" else low * x


def prototype_half_power_fbw(
    filter_type: str, order: int, ripple_db: float, mask_hz: tuple[float, float], limit_db: float
) -> float:
    """The half-power fractional bandwidth the prototype scaling gives a band-pass preset.

    The mask's fractional width about its geometric centre, widened to the -3 dB points:
    by ``cosh(acosh(1/eps)/n)`` for Chebyshev, whose ripple edge is the limit edge, and by
    ``1/x`` for Butterworth and Bessel. It is only the starting estimate of the calibration.
    """
    low, high = mask_hz
    mask_fbw = (high - low) / math.sqrt(low * high)
    if filter_type == "chebyshev":
        inverse_epsilon = math.exp(-ripple_log_epsilon(ripple_db))
        return mask_fbw * math.cosh(math.acosh(inverse_epsilon) / order)
    return mask_fbw / level_ratio(filter_type, order, limit_db)


def prototype_fbw(
    filter_type: str, order: int, ripple_db: float, mask_hz: tuple[float, float], limit_db: float
) -> float:
    """The prototype bandwidth the calibration starts from: the ripple band for Chebyshev
    (its g-values are normalized to the ripple edge), the -3 dB band otherwise."""
    low, high = mask_hz
    if filter_type == "chebyshev":
        return (high - low) / math.sqrt(low * high)
    return prototype_half_power_fbw(filter_type, order, ripple_db, mask_hz, limit_db)


def ladder_mask_containment(
    result: dict,
    category: str,
    preset_fields: dict,
    should_cancel: CancellationCheck | None = None,
) -> dict:
    """The mask check of a calculated ladder: its lowest circuit gain over the whole mask.

    The exact circuit (every calculated value, equal terminations) is solved directly, so
    the check holds whatever the analytic response's own rounding.
    """
    build = build_lp_netlist if category == "lowpass" else build_hp_netlist
    n_nodes, branches, in_node, out_node = build(result)
    z0 = result["impedance"]

    def gain_db(frequency: float) -> float:
        raise_if_cancelled(should_cancel)
        (gain,) = solve_transducer_power_gain(
            n_nodes, branches, z0, z0, in_node, out_node, [frequency]
        )
        return magnitude_to_db(math.sqrt(gain))

    low, high = preset_fields["mask_hz"]
    min_gain_db, at_hz = refine_minimum(gain_db, low, high)
    return containment(min_gain_db, at_hz, preset_fields["passband_limit_db"])
