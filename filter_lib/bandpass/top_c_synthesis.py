"""Raw, uncalibrated Top-C component synthesis."""

import math
from typing import Any

from ..shared.end_coupling import END_SERIES, END_TAPPED, ENDS
from ..shared.numeric import require_positive_finite
from .coupling_math import (
    _calculate_end_coupling_at_frequency,
    calculate_coupling_capacitors,
    calculate_coupling_coefficients,
    calculate_external_q,
    calculate_tank_capacitors,
    negative_tank_message,
    tank_capacitor_names,
)
from .resonator_math import _resolve_resonator_components
from .tapped_end import CONDITION_TANK, DividerInfeasible, tapped_divider

BandpassResult = dict[str, Any]
# Both ends series: the design before tapped end coupling, and the default.
SERIES_ENDS = (END_SERIES, END_SERIES)


def _synthesize_top_c_raw(
    f_tank: float,
    fbw_synth: float,
    z0: float,
    n_resonators: int,
    g_values: list[float],
    resonator_impedance: float | None,
    resonator_inductance: float | None,
    end_kinds: tuple[str, str] = SERIES_ENDS,
) -> BandpassResult:
    """Generate one uncompromised Top-C candidate without claiming its edges.

    ``end_kinds`` freezes each end (input, output) as ``series`` or ``tapped``. A tapped end's
    values come from the divider rule (``tapped_end``): its part to the tank in ``c_end_in``
    (``c_end_out``), its part to ground in ``c_tap_in`` (``c_tap_out``), and it takes
    ``TAP_FRACTION`` of the end tank's capacitance. A series end's keys are as before, and a
    result with both ends series has no ``c_tap_*`` keys. Raises ``DividerInfeasible`` when a
    tapped end fails the existence test (a ``ValueError``: a rejected calibration step).
    """
    require_positive_finite(fbw_synth, "fbw_synth")
    if len(end_kinds) != 2 or any(kind not in (END_SERIES, END_TAPPED) for kind in end_kinds):
        raise ValueError("end_kinds must name each end as series or tapped")

    k_values = calculate_coupling_coefficients(g_values, fbw_synth)
    qe_in, qe_out = calculate_external_q(g_values, fbw_synth)
    inductance, capacitance, resonator_z, selection = _resolve_resonator_components(
        f_tank, z0, resonator_impedance, resonator_inductance
    )
    c_coupling = calculate_coupling_capacitors(k_values, capacitance)
    c_tank = calculate_tank_capacitors(n_resonators, capacitance, c_coupling)

    omega = 2 * math.pi * f_tank
    ends: dict[str, tuple[float, float | None]] = {}
    for end, kind, qe, tank in zip(ENDS, end_kinds, (qe_in, qe_out), (0, n_resonators - 1)):
        if kind == END_TAPPED:
            tapped = tapped_divider(capacitance, qe, omega, inductance, z0)
            ends[end] = (tapped.series_f, tapped.shunt_f)
            c_tank[tank] -= tapped.loading_f
        else:
            c_end, delta = _calculate_end_coupling_at_frequency(qe, f_tank, inductance, z0)
            ends[end] = (c_end, None)
            c_tank[tank] -= delta

    # Coupling compensation alone left every tank positive, so only the end tanks can fail here.
    negative_caps = [index for index, value in enumerate(c_tank) if value <= 0]
    tapped_tanks = {
        tank for kind, tank in zip(end_kinds, (0, n_resonators - 1)) if kind == END_TAPPED
    }
    if tapped_tanks & set(negative_caps):
        # Condition 3 of the existence test: a tap leaves its end tank nothing.
        raise DividerInfeasible(CONDITION_TANK)
    if negative_caps:
        raise ValueError(
            negative_tank_message(tank_capacitor_names(negative_caps), end_tanks_only=True)
        )

    (c_end_in, c_tap_in), (c_end_out, c_tap_out) = ends["input"], ends["output"]
    taps = {
        key: value
        for key, value in (("c_tap_in", c_tap_in), ("c_tap_out", c_tap_out))
        if value is not None
    }
    return {
        "z0": z0,
        "n_resonators": n_resonators,
        "f_tank_hz": f_tank,
        "fbw_synth": fbw_synth,
        "g_values": g_values,
        "k_values": k_values,
        "qe_in": qe_in,
        "qe_out": qe_out,
        "L_resonant": inductance,
        "C_resonant": capacitance,
        "resonator_impedance": resonator_z,
        "resonator_selection": selection,
        "c_coupling": c_coupling,
        "c_tank": c_tank,
        "c_end_in": c_end_in,
        "c_end_out": c_end_out,
        **taps,
    }


def tapped_existence_condition(candidate: BandpassResult) -> int | None:
    """The existence-test condition a tapped end of ``candidate`` fails, or ``None``.

    The test of ``tapped_end`` judged again on a synthesized candidate (its own tank
    frequency, inductance, external Q and end tanks): a calibration judges its converged
    point with it. A candidate without a tapped end passes.
    """
    omega = 2 * math.pi * candidate["f_tank_hz"]
    for tap_key, qe_key, tank in (
        ("c_tap_in", "qe_in", 0),
        ("c_tap_out", "qe_out", candidate["n_resonators"] - 1),
    ):
        if candidate.get(tap_key) is None:
            continue
        try:
            tapped_divider(
                candidate["C_resonant"],
                candidate[qe_key],
                omega,
                candidate["L_resonant"],
                candidate["z0"],
            )
        except DividerInfeasible as exc:
            return exc.condition
        if not candidate["c_tank"][tank] > 0:
            return CONDITION_TANK
    return None
