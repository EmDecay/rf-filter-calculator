"""The adjustable realizations on the matrix's coupling-limited and end-limited cells (C5).

The cells were classified at the start of phase 9 by ``tests/adjustable_cell_definitions.py``
(spec sections 6 and 8) and committed in the fixture's ``limited_cells``. Each listed cell,
built with its adjustable option, meets Z in every case whose trimmers reach their settings,
apart from the diagnosed limits the owner accepted (PD27), which are asserted as found. A cell
on both lists is built with both options (PD26). The named successes S3 (R1) and S4 (the 2 m
n = 9 preset) are asserted by ``test_buildable_matrix_acceptance.py``, not again here.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from filter_lib.shared.build_limits import build_z as product_build_z
from filter_lib.shared.build_types import BuildConfig
from filter_lib.shared.tolerance_screening import run_screening_cases
from tests.adjustable_cell_definitions import (
    MET,
    MISSED,
    adjustable_run,
    built,
    classify,
    held_build_z,
    is_inter_resonator_coupler,
)

FIXTURE = Path(__file__).parent / "fixtures" / "buildable_matrix_expectations.json"
ADJUSTABLE_TEE = ["--coupler-parts", "adjustable-tee"]
ADJUSTABLE_TAPPED = ["--end-coupling", "adjustable-tapped"]


def _fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _argv(cell_id: str) -> list[str]:
    cell = next(cell for cell in _fixture()["cells"] if cell["id"] == cell_id)
    return cell["commands"][-1]["argv"]


LIMITED = _fixture()["limited_cells"]
NAMED = {item["id"]: item for item in _fixture()["named_successes"]}
BOTH = LIMITED["both_options"]["cells"]
DIAGNOSED = LIMITED["diagnosed_limits"]["cells"]
# Asserted as named successes: S3 (adjustable T) and S4 (adjustable tapped end).
NAMED_CELLS = {(NAMED["S3"]["cell"], "tee"), (NAMED["S4"]["cell"], "end")}
COUPLING_CELLS = [
    cell
    for cell in LIMITED["coupling_limited"]
    if cell not in BOTH and cell not in DIAGNOSED and (cell, "tee") not in NAMED_CELLS
]


def test_the_lists_hold_the_named_cells_and_each_diagnosed_limit_is_coupling_limited():
    assert NAMED["S3"]["cell"] in LIMITED["coupling_limited"]
    assert NAMED["S4"]["cell"] in LIMITED["end_limited"]
    assert set(BOTH) == set(LIMITED["coupling_limited"]) & set(LIMITED["end_limited"])
    assert set(LIMITED["both_options"]["end_alone_misses"]) == set(BOTH) - {NAMED["S4"]["cell"]}
    assert set(DIAGNOSED) <= set(LIMITED["coupling_limited"]) - set(BOTH)


@pytest.mark.parametrize("cell_id", COUPLING_CELLS)
def test_a_coupling_limited_cell_meets_z_with_adjustable_ts(cell_id):
    run = adjustable_run(_argv(cell_id), ADJUSTABLE_TEE)

    assert all(c.kind == "adjustable-tee" for c in run.outcome.parts.couplers.values())
    assert run.reachable
    assert [case.case_id for case in run.reachable if case.status != MET] == []


@pytest.mark.parametrize("cell_id", BOTH)
def test_a_cell_limited_both_ways_meets_z_with_both_adjustable_options(cell_id):
    run = adjustable_run(_argv(cell_id), [*ADJUSTABLE_TEE, *ADJUSTABLE_TAPPED])

    parts = run.outcome.parts
    assert all(coupler.kind == "adjustable-tee" for coupler in parts.couplers.values())
    assert all(end.adjustable is not None for end in parts.ends.values())
    assert run.reachable
    assert [case.case_id for case in run.reachable if case.status != MET] == []


@pytest.mark.parametrize("cell_id", LIMITED["both_options"]["end_alone_misses"])
def test_with_the_adjustable_end_alone_the_fixed_ts_still_spread_the_coupling(cell_id):
    """PD26: adjustable-tapped alone sets every end's loading, but the fixed Ts' worst case
    still narrows the all-low corner past Z."""
    run = adjustable_run(_argv(cell_id), ADJUSTABLE_TAPPED)

    assert all(end.adjustable is not None for end in run.outcome.parts.ends.values())
    assert all(run.reached)
    assert [case.case_id for case in run.cases if case.status != MET] == ["coherent:low"]


@pytest.mark.parametrize("cell_id", sorted(DIAGNOSED))
def test_a_diagnosed_limit_misses_z_as_found(cell_id):
    want = DIAGNOSED[cell_id]
    run = adjustable_run(_argv(cell_id), ADJUSTABLE_TEE)

    assert all(run.reached)
    assert all(c.kind == "adjustable-tee" for c in run.outcome.parts.couplers.values())
    missed = [case for case in run.cases if case.status != MET]
    # Exactly the recorded cases miss, and each is a measured miss, not an unmeasured case.
    assert [case.case_id for case in missed] == want["missed_cases"]
    assert all(case.status == MISSED for case in missed)
    bandwidth = run.outcome.result["bw"]
    largest = max(
        max(abs(case.low_shift_hz), abs(case.high_shift_hz), abs(case.bandwidth_error_hz))
        for case in missed
    )
    assert largest / bandwidth * 100 == pytest.approx(want["largest_miss_pct"], abs=0.2)


def test_the_product_s_z_agrees_with_the_independent_one_on_an_adjustable_build():
    run = adjustable_run(_argv("narrow-bp-432-434"), ADJUSTABLE_TEE)
    product = product_build_z(run.outcome.build_analysis, run.outcome.result)

    assert [(z.case_id, z.status) for z in product] == [
        (case.case_id, case.status) for case in run.cases
    ]


def test_the_build_s_hold_parameter_holds_the_couplers_as_the_definition_does():
    outcome = built(_argv("regression-r1"))
    build = outcome.build_analysis
    nominal = build.nominal_realization
    from filter_lib.shared.build_response import build_frequency_grid

    cases = run_screening_cases(
        nominal.circuit,
        outcome.result,
        "bandpass",
        build_frequency_grid(outcome.result, "bandpass", build.config.grid_points),
        build.source_resistance_ohm,
        build.load_resistance_ohm,
        build.config,
        tuning=nominal.tuning,
        nominal_settings=nominal.trimmer_settings,
        hold=("CK1", "CK2"),
    )
    held = held_build_z(outcome, is_inter_resonator_coupler)

    for case in cases:
        factors = dict(case.component_factors)
        assert all(factors[name] == 1.0 for name in factors if name.startswith("CK")), case
    assert [case.case_id for case in cases] == [case.case_id for case in held]


@pytest.mark.parametrize(
    ("cell_id", "coupling", "end"),
    [
        ("regression-r1", True, False),
        ("preset-160m-bp", False, False),
        # Coupling-limited only through its fixed-T build (its own build has direct couplers).
        ("preset-40m-bp", True, False),
        ("non-us-bp-60mhz-1pct", True, True),
    ],
)
def test_the_classification_is_reproduced(cell_id, coupling, end):
    found = classify([arg for arg in _argv(cell_id) if arg != "--sim-build"])

    assert (found.coupling_limited, found.end_limited) == (coupling, end)
    assert (cell_id in LIMITED["coupling_limited"]) == coupling
    assert (cell_id in LIMITED["end_limited"]) == end


def test_the_fixed_and_the_adjustable_build_draw_the_same_factors_for_shared_parts():
    """Spec section 6: fixed and adjustable realizations are compared on one perturbation set.

    Every random draw is keyed by its part's name, so a part both builds have takes the same
    draw in every case, whatever other parts each build has.
    """
    config = BuildConfig(sample_count=6, seed=11)
    fixed = built(_argv("regression-r1"), config).build_analysis
    adjustable = built([*_argv("regression-r1"), *ADJUSTABLE_TEE], config).build_analysis

    def draws(build):
        tolerance = {
            element.name: element.tolerance
            for element in build.nominal_realization.circuit.elements
            if not element.fixed
        }
        return {
            case.case_id: {
                name: (factor - 1.0) / tolerance[name]
                for name, factor in case.component_factors
                if tolerance[name]
            }
            for case in build.cases
            if case.case_id.startswith("sample:")
        }

    fixed_draws, adjustable_draws = draws(fixed), draws(adjustable)
    assert fixed_draws.keys() == adjustable_draws.keys() and len(fixed_draws) == 6
    for case_id, fixed_case in fixed_draws.items():
        shared = fixed_case.keys() & adjustable_draws[case_id].keys()
        assert {"LT1", "LT2", "LT3", "CK1A", "CK1B"} <= shared
        for name in shared:
            assert adjustable_draws[case_id][name] == pytest.approx(fixed_case[name], abs=1e-12)
