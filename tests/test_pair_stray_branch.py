"""The assumed stray across a parallel pair, in the build simulation and SPICE.

It is one fixed capacitor across the pair's terminals, named with a ``C`` prefix so a SPICE
reader sees a capacitor. The tolerance cases never vary it, so adding it changes neither
the case list nor the seeded draws of the real parts.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from filter_lib.bandpass import calculate_bandpass_filter
from filter_lib.design import DesignRequest, design, export_spice
from filter_lib.shared.build_simulation import BuildConfig, analyze_build, realize_nominal_build
from filter_lib.shared.circuit_display_names import series_inductance_name
from filter_lib.shared.eseries import MatchPolicy
from tests.parts_helpers import parts_for

FAST = BuildConfig(grid_points=51, sample_count=4, seed=11)


def _calculated_inductor_parts(result: dict, policy: MatchPolicy | None = None):
    """E24 band-pass capacitors with every inductor built at its calculated value."""
    return parts_for(result, "bandpass", "E24", policy, build_inductors="calculated")


def _spice_elements(deck: str) -> list[tuple[str, str, str, float]]:
    """``(name, node 1, node 2, value)`` of every part line of a deck."""
    rows = []
    for line in deck.splitlines():
        if not line or line.startswith(("*", ".")) or line.startswith(("VINPUT", "RSOURCE")):
            continue
        name, node1, node2, value = line.split()
        if name.startswith(("RLOAD", "RLOSS")):
            continue
        rows.append((name, node1, node2, float(value)))
    return rows


@pytest.mark.parametrize(
    "request_fields",
    [
        {"category": "lowpass", "topology": "pi", "frequency_hz": 146e6, "order": 5},
        {
            "category": "bandpass",
            "topology": "top",
            "frequency_hz": 14.2e6,
            "bandwidth_hz": 350e3,
            "order": 3,
        },
    ],
    ids=["lowpass", "bandpass"],
)
def test_spice_deck_holds_the_solver_branches_with_their_kinds(request_fields):
    outcome = design(DesignRequest(filter_type="butterworth", impedance=50.0, **request_fields))
    realization = realize_nominal_build(
        outcome.result, outcome.category, BuildConfig(), parts=outcome.parts
    )

    deck = iter(_spice_elements(export_spice(outcome, "nominal_build")))

    elements = realization.circuit.elements
    for element in elements:
        name, node1, node2, value = next(deck)
        # SPICE reads an element's kind from its first letter.
        assert (name, name[0]) == (element.name, element.kind)
        assert node1 == str(element.node1)
        # abs=0: pytest.approx's default absolute tolerance would accept a 0 F stray.
        assert value == pytest.approx(element.value, rel=1e-11, abs=0)
        if element.series_inductance_h:
            # A trimmer's series inductance is its own deck line through a series node.
            series = (series_inductance_name(name), node2, str(element.node2))
            inductance = next(deck)
            assert inductance[:3] == series
            assert inductance[3] == pytest.approx(element.series_inductance_h, rel=1e-11)
        else:
            assert node2 == str(element.node2)
    assert next(deck, None) is None
    # A chip inductor's self-capacitance and a tank's trimmer are fixed too
    # (tests/test_self_capacitance_branch.py, tests/test_tank_tuning.py).
    strays = [
        element for element in elements if element.fixed and element.name.startswith("CSTRAY_")
    ]
    assert strays
    assert all(e.name.startswith(("CSTRAY_", "CSELF_", "CTRIM_")) for e in elements if e.fixed)
    # The default 0.2 pF across a pair; beside a trimmer, 0.2 pF for each of the tank's fixed
    # parts in its resolved split.
    for element in strays:
        tank = outcome.parts.tank(element.name.removeprefix("CSTRAY_"))
        count = len(tank.split.fixed_parts_f) if tank and tank.split else 1
        assert element.value == pytest.approx(count * 0.2e-12, rel=1e-12, abs=0)


def test_tolerance_cases_leave_the_stray_unchanged_and_vary_only_real_parts():
    result = calculate_bandpass_filter(14.2e6, 350e3, 50, 3, "butterworth", "top")

    analysis = analyze_build(result, "bandpass", FAST, parts=_calculated_inductor_parts(result))

    strays = {e.name for e in analysis.nominal_realization.circuit.elements if e.fixed}
    parts = {e.name for e in analysis.nominal_realization.circuit.elements if not e.fixed}
    assert strays
    for case in analysis.cases:
        varied = {name for name, _factor in case.component_factors}
        assert varied == parts
        assert not varied & strays


def test_adding_the_stray_moves_no_case_or_seeded_draw_of_the_real_parts():
    result = calculate_bandpass_filter(14.2e6, 350e3, 50, 3, "butterworth", "top")

    # Without tank trimmers, whose fixed parts and settings would change with the stray.
    with_stray = analyze_build(
        result, "bandpass", FAST, parts=replace(_calculated_inductor_parts(result), tanks={})
    )
    without = analyze_build(
        result,
        "bandpass",
        FAST,
        parts=replace(
            _calculated_inductor_parts(result, MatchPolicy(stray_capacitance_f=0)), tanks={}
        ),
    )

    assert not any(e.fixed for e in without.nominal_realization.circuit.elements)
    assert [case.case_id for case in with_stray.cases] == [case.case_id for case in without.cases]
    assert [case.component_factors for case in with_stray.cases] == [
        case.component_factors for case in without.cases
    ]


def test_a_zero_stray_adds_no_element():
    outcome = design(
        DesignRequest("lowpass", "butterworth", "pi", 146e6, 50.0, 5, stray_capacitance_f=0.0)
    )

    deck = export_spice(outcome, "nominal_build")

    assert "CSTRAY_" not in deck
    assert "C1A " in deck  # 13.47 pF is still a pair


def test_a_fixed_element_keeps_its_value_even_when_a_factor_names_it():
    from filter_lib.shared.tolerance_screening import perturb_circuit

    result = calculate_bandpass_filter(14.2e6, 350e3, 50, 3, "butterworth", "top")
    circuit = realize_nominal_build(
        result, "bandpass", FAST, parts=_calculated_inductor_parts(result)
    ).circuit
    stray = next(element for element in circuit.elements if element.fixed)

    perturbed = perturb_circuit(circuit, ((stray.name, 2.0),))

    assert next(e for e in perturbed.elements if e.name == stray.name).value == stray.value


@pytest.mark.parametrize(
    ("stray", "note"),
    [
        # A 10 pF stray rules out every pair, so no row shows it.
        (
            "10pF",
            "  Stray across a pair's second part: 10.00 pF (assumed); no parallel pair chosen.",
        ),
        # Pairs are chosen, but with no stray to show on them.
        ("0", "  Stray across a pair's second part: none."),
    ],
)
def test_the_build_states_the_stray_that_shaped_the_choice(monkeypatch, capsys, stray, note):
    from tests.cli_parity_helpers import cli_full_report

    argv = ("lp", "bw", "pi", "146MHz", "-n", "5", "--raw", "--sim-build")
    output = cli_full_report(
        monkeypatch, capsys, *argv, "--analysis-points", "51", "--stray-capacitance", stray
    )

    assert note in output.splitlines()


def test_no_stray_note_when_the_rows_show_it(monkeypatch, capsys):
    from tests.cli_parity_helpers import cli_full_report

    argv = ("lp", "bw", "pi", "146MHz", "-n", "5", "--raw", "--sim-build")
    output = cli_full_report(monkeypatch, capsys, *argv, "--analysis-points", "51")

    assert "plus 200.00 fF stray (assumed)" in output
    assert "Stray across a pair's second part" not in output
