"""The adjustable coupling's targets and knob solves (spec sections 6 and 8).

A capacitor T's knob sets the transfer susceptance between its two tanks; a tapped end's knob
sets the loading its port takes from the end tank (not the end's total conductance, which also
counts what its own parts dissipate). Each knob is set by the lossless closed form, or
numerically with its series inductance and every part's loss, within its reachable range.
"""

from __future__ import annotations

import math

import pytest

from filter_lib.shared.build_types import TrimmerSetting
from filter_lib.shared.circuit_model import CircuitElement, NamedCircuit
from filter_lib.shared.coupling_tuning import (
    PORT_CONDUCTANCE_ALLOWANCE_S,
    REACHED_RELATIVE,
    ROLE_COUPLING,
    ROLE_END,
    TRANSFER_SUSCEPTANCE_ALLOWANCE_S,
    KnobPlan,
    _Network,
    aligned_end_loading,
    aligned_tee_loading,
    closed_form_setting,
    end_admittance,
    end_shunt_for,
    knob_range,
    numeric_setting,
    port_delivered_conductance,
    reached,
    solve_knob,
    tapped_conductance,
    tee_shunt_for,
    tee_transfer_admittance,
)
from filter_lib.shared.tank_trimmers import capacitive_branch_top, trimmer_admittance
from filter_lib.shared.trimmer_data import trimmer_parts

TWO_PI = 2.0 * math.pi
PF = 1e-12


def _capacitor(value_f: float, omega: float, q: float | None = None, reference_hz=1.0):
    if q is None:
        return 1j * omega * value_f
    resistance = 1.0 / (TWO_PI * reference_hz * value_f * q)
    return 1.0 / complex(resistance, -1.0 / (omega * value_f))


# --- Targets ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("arm_1", "arm_2", "shunt"), [(3.3, 3.3, 15.0), (2.2, 2.7, 6.8), (10.0, 9.1, 180.0)]
)
def test_an_ideal_tee_s_transfer_susceptance_is_its_series_coupler(arm_1, arm_2, shunt):
    omega = TWO_PI * 144e6
    admittance = tee_transfer_admittance(
        _capacitor(arm_1 * PF, omega), _capacitor(arm_2 * PF, omega), _capacitor(shunt * PF, omega)
    )

    assert admittance.imag / omega == pytest.approx(arm_1 * arm_2 / (arm_1 + arm_2 + shunt) * PF)
    assert admittance.real == pytest.approx(0.0, abs=1e-18)


def test_the_closed_form_shunt_sets_an_ideal_tee_to_its_target():
    omega = TWO_PI * 144e6
    arm_1, arm_2, target = 2.2 * PF, 2.4 * PF, 0.5071 * PF
    shunt = tee_shunt_for(arm_1, arm_2, target)
    coupling = tee_transfer_admittance(
        _capacitor(arm_1, omega), _capacitor(arm_2, omega), _capacitor(shunt, omega)
    )

    assert coupling.imag / omega == pytest.approx(target, rel=1e-12)


def test_an_aligned_tee_loads_each_tank_by_its_diagonal_term():
    arm_1, arm_2, target = 2.2 * PF, 2.4 * PF, 0.5071 * PF
    shunt = tee_shunt_for(arm_1, arm_2, target)
    total = arm_1 + arm_2 + shunt

    assert aligned_tee_loading(arm_1, arm_2, target) == pytest.approx(
        arm_1 * (arm_2 + shunt) / total, rel=1e-12
    )
    assert aligned_tee_loading(arm_2, arm_1, target) == pytest.approx(
        arm_2 * (arm_1 + shunt) / total, rel=1e-12
    )
    # Equal arms at the same corner load each tank by the arm less the coupler.
    assert aligned_tee_loading(arm_1, arm_1, target) == pytest.approx(arm_1 - target)


def test_a_lossless_tapped_end_s_port_loading_is_its_total_conductance():
    frequency, port = 435e6, 50.0
    omega = TWO_PI * frequency
    series, shunt = 4.1747 * PF, 27.9889 * PF
    ya, yb = _capacitor(series, omega), _capacitor(shunt, omega)

    total = end_admittance(ya, yb, port)
    delivered = port_delivered_conductance(ya, yb, port)

    assert delivered == pytest.approx(total.real, rel=1e-12)
    assert delivered == pytest.approx(tapped_conductance(series, shunt, omega, port), rel=1e-12)
    # The section 7 admittance: Im Y / omega = a - a^2 S / (h^2 + S^2).
    h = 1.0 / (omega * port)
    s = series + shunt
    assert total.imag / omega == pytest.approx(series - series**2 * s / (h * h + s * s))


def test_the_closed_form_end_shunt_gives_its_target_and_its_aligned_loading():
    frequency, port = 435e6, 50.0
    omega = TWO_PI * frequency
    target = tapped_conductance(4.1747 * PF, 27.9889 * PF, omega, port)
    for series in (3.3 * PF, 4.1747 * PF, 5.6 * PF):
        shunt = end_shunt_for(series, target, omega, port)
        ya, yb = _capacitor(series, omega), _capacitor(shunt, omega)
        assert port_delivered_conductance(ya, yb, port) == pytest.approx(target, rel=1e-12)
        assert aligned_end_loading(series, target, omega, port) == pytest.approx(
            end_admittance(ya, yb, port).imag / omega, rel=1e-12
        )
    assert end_shunt_for(4.1747 * PF, target, omega, port) == pytest.approx(27.9889 * PF)


def test_a_series_part_too_small_for_the_loading_has_no_end_shunt():
    omega = TWO_PI * 435e6
    target = tapped_conductance(4.1747 * PF, 27.9889 * PF, omega, 50.0)

    assert end_shunt_for(0.5 * PF, target, omega, 50.0) is None


def test_with_part_losses_a_total_conductance_target_leaves_the_external_q_47_percent_high():
    """Spec section 8, Codex's counterexample: at 435 MHz, C1 = 4.18 pF and capacitor Q 100,
    C2 = 35.107 pF gives the specified total conductance, 0.32051 mS, but only 0.21803 mS
    reaches the port, so the external Q is 47 % high with no residual."""
    frequency, port = 435e6, 50.0
    omega = TWO_PI * frequency
    ya = _capacitor(4.18 * PF, omega, 100.0, frequency)
    yb = _capacitor(35.107 * PF, omega, 100.0, frequency)

    total = end_admittance(ya, yb, port).real
    delivered = port_delivered_conductance(ya, yb, port)

    assert total == pytest.approx(0.32051e-3, abs=1e-8)
    assert delivered == pytest.approx(0.21803e-3, abs=1e-8)
    assert total / delivered == pytest.approx(1.47, abs=0.001)


# --- Knob solves -------------------------------------------------------------------------


def _trimmer(name: str):
    return next(part for part in trimmer_parts() if part.part_name == name)


def _tee_circuit(arm_f: float, shunt_f: float | None, stray_f: float, q=None, reference=1.0):
    """Two tanks (nodes 1, 2) joined by a T on junction node 3 with a trimmer to ground."""

    def part(name, node1, node2, value):
        element = CircuitElement(name, node1, node2, "C", value, logical_name="CK1")
        if q is None:
            return element
        resistance = 1.0 / (TWO_PI * reference * value * q)
        return CircuitElement(
            name, node1, node2, "C", value, resistance, "CK1", q, reference, None, False
        )

    elements = [part("CK1A", 1, 3, arm_f), part("CK1B", 3, 2, arm_f)]
    shunt = ["CSTRAY_CK1G"]
    if shunt_f is not None:
        elements.append(part("CK1G", 3, 0, shunt_f))
        shunt.insert(0, "CK1G")
    elements.append(CircuitElement("CSTRAY_CK1G", 3, 0, "C", stray_f, fixed=True))
    elements.append(
        CircuitElement("CTRIM_CK1", 3, 0, "C", 5 * PF, fixed=True, series_inductance_h=10e-9)
    )
    return NamedCircuit("bandpass", 3, tuple(elements), 1, 2), tuple(shunt)


def _tee_plan(target_f, frequency, shunt_names, trimmer=None, q=None, reference=1.0):
    # By default a trimmer whose range holds what 2.2 pF arms need for 0.5071 pF.
    part = _trimmer(trimmer or _wide_trimmer(frequency, 4.94 * PF))
    knob, relied = knob_range(part, 10e-9, frequency, q, reference)
    return KnobPlan(
        role=ROLE_COUPLING,
        name="CK1",
        trimmer_element="CTRIM_CK1",
        series=("CK1A", "CK1B"),
        shunt=shunt_names,
        series_inductance_h=10e-9,
        knob_f=knob,
        range_f=relied,
        frequency_hz=frequency,
        target=TWO_PI * frequency * target_f,
        q=q,
        reference_hz=reference,
    )


def test_the_closed_form_knob_and_the_numeric_solve_agree_without_losses():
    frequency = 144e6
    circuit, shunt = _tee_circuit(2.2 * PF, None, 0.2 * PF)
    plan = _tee_plan(0.5071 * PF, frequency, shunt)
    network = _Network(circuit, plan)

    closed = closed_form_setting(network)
    numeric = numeric_setting(network)

    assert numeric == pytest.approx(closed, rel=1e-9)
    assert network.value(closed) == pytest.approx(plan.target, rel=1e-12)


def test_a_knob_stays_on_the_rising_part_below_its_series_resonance():
    frequency = 435e6
    part = _trimmer("AT 9410G-0")
    knob, relied = knob_range(part, 10e-9, frequency, None, 1.0)
    omega = TWO_PI * frequency
    top = capacitive_branch_top(10e-9, omega, None, 1.0)

    assert relied is not None
    assert part.cmin_max_f <= knob[0] < knob[1] <= min(part.cmax_min_f, top)
    susceptances = [
        trimmer_admittance(knob[0] + (knob[1] - knob[0]) * k / 20, 10e-9, omega, None, 1.0).imag
        for k in range(21)
    ]
    assert susceptances == sorted(susceptances)
    assert susceptances[0] / omega == pytest.approx(relied[0])
    assert susceptances[-1] / omega == pytest.approx(relied[1])


@pytest.mark.parametrize("q", [None, 200.0], ids=["lossless", "q-200"])
def test_a_reachable_coupling_knob_reaches_its_target(q):
    frequency = 144e6
    circuit, shunt = _tee_circuit(2.2 * PF, None, 0.2 * PF, q=q, reference=frequency)
    plan = _tee_plan(0.5071 * PF, frequency, shunt, q=q, reference=frequency)

    setting = solve_knob(circuit, plan)

    assert isinstance(setting, TrimmerSetting)
    assert setting.role == ROLE_COUPLING and setting.tank == "CK1"
    assert setting.in_range
    assert setting.residual <= REACHED_RELATIVE
    assert setting.achieved_s == pytest.approx(plan.target, rel=1e-9)
    assert plan.knob_f[0] <= setting.setting_f <= plan.knob_f[1]
    if q is None:
        assert setting.leftover_conductance_s == pytest.approx(0.0, abs=1e-18)
    else:
        # With losses only the susceptance is set; the transfer conductance is left over.
        assert setting.leftover_conductance_s > 0.0


@pytest.mark.parametrize(
    ("target_pf", "end"), [(0.9, 0), (0.12, 1)], ids=["too-weak", "too-strong"]
)
def test_an_unreachable_coupling_knob_is_clamped_to_its_nearer_stop_and_flagged(target_pf, end):
    frequency = 144e6
    circuit, shunt = _tee_circuit(2.2 * PF, None, 0.2 * PF)
    plan = _tee_plan(target_pf * PF, frequency, shunt)

    setting = solve_knob(circuit, plan)

    assert not setting.in_range
    assert setting.setting_f == pytest.approx(plan.knob_f[end])
    assert setting.residual > REACHED_RELATIVE


def test_a_trimmer_with_no_rising_part_is_never_in_range():
    frequency = 144e6
    circuit, shunt = _tee_circuit(2.2 * PF, None, 0.2 * PF)
    plan = _tee_plan(0.5071 * PF, frequency, shunt)
    plan = KnobPlan(**{**plan.__dict__, "range_f": None, "knob_f": (plan.knob_f[0],) * 2})

    setting = solve_knob(circuit, plan)

    assert not setting.in_range
    assert setting.setting_f == plan.knob_f[0]


def test_a_value_counts_as_reached_just_inside_its_residual_and_not_just_outside():
    target = 4.5e-4
    inside = target * (1 + 0.999 * REACHED_RELATIVE)
    outside = target * (1 + 1.001 * REACHED_RELATIVE)

    assert reached(inside, target, TRANSFER_SUSCEPTANCE_ALLOWANCE_S)
    assert not reached(outside, target, TRANSFER_SUSCEPTANCE_ALLOWANCE_S)
    assert reached(target * (1 - 0.999 * REACHED_RELATIVE), target, PORT_CONDUCTANCE_ALLOWANCE_S)
    assert not reached(
        target * (1 - 1.001 * REACHED_RELATIVE), target, PORT_CONDUCTANCE_ALLOWANCE_S
    )


def test_a_tiny_target_is_judged_by_its_own_absolute_allowance():
    target = 1e-12  # far below rounding at 1e-9 relative
    assert reached(target + 0.9 * TRANSFER_SUSCEPTANCE_ALLOWANCE_S, target, 1e-18)
    assert not reached(target + 1.1 * TRANSFER_SUSCEPTANCE_ALLOWANCE_S, target, 1e-18)


def _end_circuit(series_f, shunt_f, q=None, reference=1.0):
    """An end tank (node 1) and its tap (node 2) with the port at the tap."""

    def part(name, node1, node2, value):
        if q is None:
            return CircuitElement(name, node1, node2, "C", value, logical_name=name)
        resistance = 1.0 / (TWO_PI * reference * value * q)
        return CircuitElement(name, node1, node2, "C", value, resistance, name, q, reference)

    elements = [part("CIN1", 1, 2, series_f)]
    shunt = ()
    if shunt_f is not None:
        elements.append(part("CIN2", 2, 0, shunt_f))
        shunt = ("CIN2",)
    elements.append(
        CircuitElement("CTRIM_CIN", 2, 0, "C", 5 * PF, fixed=True, series_inductance_h=10e-9)
    )
    return NamedCircuit("bandpass", 2, tuple(elements), 2, 1), shunt


def _end_plan(target_s, frequency, shunt, trimmer, q=None, reference=1.0, port=50.0):
    part = _trimmer(trimmer)
    knob, relied = knob_range(part, 10e-9, frequency, q, reference)
    return KnobPlan(
        role=ROLE_END,
        name="CIN",
        trimmer_element="CTRIM_CIN",
        series=("CIN1",),
        shunt=shunt,
        series_inductance_h=10e-9,
        knob_f=knob,
        range_f=relied,
        frequency_hz=frequency,
        target=target_s,
        q=q,
        reference_hz=reference,
        port_ohm=port,
    )


def _wide_trimmer(frequency: float, need_f: float) -> str:
    """A packaged trimmer whose range at ``frequency`` holds ``need_f`` with room either side."""
    for part in trimmer_parts():
        _knob, relied = knob_range(part, 10e-9, frequency, 100.0, frequency)
        if relied is not None and relied[0] < 0.8 * need_f and 1.2 * need_f < relied[1]:
            return part.part_name
    raise AssertionError("no packaged trimmer for this test")


@pytest.mark.parametrize("q", [None, 100.0], ids=["lossless", "q-100"])
def test_an_end_knob_sets_the_port_loading_not_the_total_conductance(q):
    frequency, port = 435e6, 50.0
    omega = TWO_PI * frequency
    target = tapped_conductance(4.18 * PF, 28.0 * PF, omega, port)
    circuit, shunt = _end_circuit(4.18 * PF, 15 * PF, q=q, reference=frequency)
    trimmer = _wide_trimmer(frequency, 13 * PF)
    plan = _end_plan(target, frequency, shunt, trimmer, q=q, reference=frequency)

    setting = solve_knob(circuit, plan)

    assert setting.role == ROLE_END and setting.in_range
    assert setting.achieved_s == pytest.approx(target, rel=1e-9)
    if q is None:
        assert setting.leftover_conductance_s == pytest.approx(0.0, abs=1e-15)
        assert setting.required_f == pytest.approx(setting.effective_f, rel=1e-9)
    else:
        # The parts dissipate as well: the end's total conductance is the target plus that.
        assert setting.leftover_conductance_s > 0.05 * target


def test_an_end_knob_beyond_its_trimmer_is_clamped_and_flagged():
    frequency, port = 435e6, 50.0
    omega = TWO_PI * frequency
    target = tapped_conductance(4.18 * PF, 28.0 * PF, omega, port)
    circuit, shunt = _end_circuit(4.18 * PF, None)
    plan = _end_plan(target, frequency, shunt, "AT 9410G-0")

    setting = solve_knob(circuit, plan)

    assert not setting.in_range
    assert setting.setting_f == pytest.approx(plan.knob_f[1])
    assert setting.achieved_s > target


@pytest.mark.parametrize(
    ("stray_pf", "target_pf", "reached_target", "stop"),
    [(0.05, 0.0005, True, None), (0.2, 0.5071, False, 1)],
    ids=["rising-with-loss", "unreachable"],
)
def test_with_heavy_losses_the_solve_finds_a_crossing_in_either_direction(
    stray_pf, target_pf, reached_target, stop
):
    """Codex's counterexamples: with capacitor Q 0.1 the T's transfer susceptance rises with
    the setting (-0.00192, 0.00026, 0.00114 pF at the low stop, 2 pF and the high stop), so a
    target between the stops is crossed going up; one beyond both stops is clamped at the
    stop whose value is nearer it (the high one, -0.00538 pF against -0.02025 pF)."""
    frequency = 144e6
    circuit, shunt = _tee_circuit(1.6 * PF, None, stray_pf * PF, q=0.1, reference=frequency)
    plan = _tee_plan(target_pf * PF, frequency, shunt, "KP4HV", q=0.1, reference=frequency)

    setting = solve_knob(circuit, plan)

    assert setting.in_range is reached_target
    if reached_target:
        assert setting.residual <= REACHED_RELATIVE
        assert plan.knob_f[0] < setting.setting_f < plan.knob_f[1]
    else:
        assert setting.setting_f == plan.knob_f[stop]


def test_a_narrow_peak_whose_two_crossings_lie_close_together_is_still_reached():
    """Codex's second counterexample: 0.5 pF arms, 0.01 pF stray, Q 0.1. The value peaks near
    a 1.01 pF setting just above 0.00062225 pF, so both crossings of that target lie within a
    few femtofarads of the peak; the exact solve finds them where a scan would step over."""
    frequency = 144e6
    circuit, shunt = _tee_circuit(0.5 * PF, None, 0.01 * PF, q=0.1, reference=frequency)
    plan = _tee_plan(0.00062225 * PF, frequency, shunt, "KP4HV", q=0.1, reference=frequency)

    setting = solve_knob(circuit, plan)

    assert setting.in_range and setting.residual <= REACHED_RELATIVE
    assert setting.setting_f == pytest.approx(1.0e-12, rel=0.02)


def test_a_clamped_adjustable_tee_reports_the_coupling_it_reaches(monkeypatch):
    """A build whose coupling trimmer stops at the end of its range: the T's nominal value is
    the coupling the trimmer reaches (achieved transfer susceptance over omega), not the
    calculated coupler it was asked for, in the realization and its JSON record."""
    import json
    from dataclasses import replace

    from filter_lib.design import DesignRequest, RenderOptions, design, render_lines
    from filter_lib.shared import nominal_realization
    from filter_lib.shared.build_types import BuildConfig

    real = nominal_realization.realize_adjustable_tee

    def unreachable(*args, **kwargs):
        physical, substitution, plan = real(*args, **kwargs)
        if plan.name == "CK1":
            plan = replace(plan, target=plan.target * 5)  # five times the coupling
        return physical, substitution, plan

    monkeypatch.setattr(nominal_realization, "realize_adjustable_tee", unreachable)
    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        144e6,
        50.0,
        3,
        0.1,
        bandwidth_hz=5e6,
        eseries="E24",
        coupler_parts="adjustable-tee",
        run_build_analysis=True,
        realization=BuildConfig(grid_points=101),
    )
    outcome = design(request)
    analysis = outcome.build_analysis
    rows = {item.logical_name: item for item in analysis.nominal_realization.substitutions}

    clamped, aligned = rows["CK1"], rows["CK2"]
    setting = clamped.trimmer.setting
    assert not setting.in_range
    omega = 2 * math.pi * clamped.trimmer.tuning_frequency_hz
    assert clamped.nominal_value == pytest.approx(setting.achieved_s / omega, rel=1e-12, abs=0)
    assert abs(clamped.nominal_value / clamped.calculated_value - 1) > 0.1
    assert aligned.trimmer.setting.in_range
    assert aligned.nominal_value == aligned.calculated_value
    payload = json.loads(render_lines(outcome, RenderOptions(output_format="json"))[0])
    [record] = [
        item for item in payload["nominal_build"]["substitutions"] if item["logical_name"] == "CK1"
    ]
    assert record["nominal_value_si"] == clamped.nominal_value
