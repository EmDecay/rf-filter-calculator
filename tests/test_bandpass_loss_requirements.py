"""Band-pass loss visibility (spec section 11): the Qu needed, the stated-Q scenario rows, the
loss limit Y and the solve's cancellation.

The Qu needed is checked against R1's figures (555.96, 276.79, 183.73 for 1, 2 and 3 dB,
re-derived in phase 1) and against the independent model of ``tests/bandpass_loss_oracle.py``;
each way the solve reports "unavailable" is forced on a stand-in loss function.
"""

from __future__ import annotations

import json
import math
import threading
import time

import pytest

from filter_lib.bandpass import model_diagnostics as diagnostics
from filter_lib.bandpass.loss_display import (
    Q_AT_F0_NOT_STATED,
    loss_block_lines,
    qu_needed_lines,
    scenario_row_text,
)
from filter_lib.bandpass.model_diagnostics import (
    EVALUATED,
    LOSS_LIMIT_DB,
    NO_PART,
    NO_STATED_Q,
    NOT_MONOTONIC,
    OUTSIDE_BRACKET,
    QU_RESIDUAL_DB,
    RESIDUAL_ABOVE_LIMIT,
    SOLVED,
    LossFigures,
    LossScenario,
    added_center_loss_db,
    qu_needed,
)
from filter_lib.design import buildability_text as text
from filter_lib.design import design
from filter_lib.design.buildability import _loss_findings
from filter_lib.shared.cancellation import DesignCancelled
from tests import bandpass_loss_oracle as oracle
from tests.build_limits_oracle import request_for
from tests.cli_parity_helpers import cli_stdout

R1 = ["bp", "ch", "top", "-f", "144MHz", "-b", "5MHz", "-n", "3", "-r", "0.1", "-e", "E24"]
TOROIDS = ["bp", "ch", "top", "--band", "40m", "-n", "3", "-r", "0.1", "-e", "E24"]


@pytest.fixture(scope="module")
def r1():
    return design(request_for(R1))


def _solved(record: dict) -> list[float | None]:
    return [item["resonator_qu"] for item in record["added_center_loss"]]


def test_r1_needs_the_figures_phase_1_derived(r1):
    record = r1.result["qu_needed"]

    assert record["monotonic_over_bracket"] is True
    assert record["bracket"] == [1.0, 1e9] and record["residual_limit_db"] == QU_RESIDUAL_DB
    assert [item["status"] for item in record["added_center_loss"]] == [SOLVED] * 3
    assert _solved(record) == pytest.approx([555.96, 276.79, 183.73], abs=0.01)
    assert all(abs(item["residual_db"]) <= QU_RESIDUAL_DB for item in record["added_center_loss"])
    assert qu_needed_lines(r1.result) == [
        "Resonator Qu needed for added loss at f₀: 556 for 1 dB, 277 for 2 dB, 184 for 3 dB"
    ]


def test_r1_loses_13_478_db_at_a_uniform_q_of_38(r1):
    """Spec section 11's figure (a coil stated at Q 38 at 200 MHz, before the air coils)."""
    assert added_center_loss_db(r1.result, 38.0) == pytest.approx(13.478, abs=5e-4)


@pytest.mark.parametrize("qu", [None, 0.0, 1e10, math.nan, True, "100"])
def test_the_added_loss_takes_only_a_q_in_the_published_range(r1, qu):
    with pytest.raises(ValueError, match="^Qu must be between 0.01 and 1e9$"):
        added_center_loss_db(r1.result, qu)


@pytest.mark.parametrize(
    "argv",
    [
        R1,
        [
            "bp",
            "ch",
            "top",
            "--fl",
            "430MHz",
            "--fh",
            "440MHz",
            "-n",
            "3",
            "-r",
            "0.1",
            "-e",
            "E24",
        ],
        ["bp", "bs", "top", "-f", "28MHz", "-b", "1MHz", "-n", "5", "-e", "E24"],
    ],
    ids=["r1", "tapped-430-440", "bessel-n5"],
)
def test_the_qu_needed_matches_the_independent_model(argv):
    outcome = design(request_for(argv))
    product = _solved(outcome.result["qu_needed"])
    independent = [oracle.qu_needed(outcome.result, target) for target in (1, 2, 3)]

    assert product == pytest.approx(independent, rel=1e-6)
    for qu in product:
        assert oracle.added_centre_loss_db(outcome.result, qu) == pytest.approx(
            product.index(qu) + 1, abs=QU_RESIDUAL_DB
        )


def _with_loss(monkeypatch, function) -> None:
    """Replace the model's added loss (as a function of Qu) for every design after this."""
    monkeypatch.setattr(diagnostics, "_added_loss", lambda circuit, z0, f0: function)


def test_a_loss_that_does_not_fall_steadily_is_unavailable(monkeypatch, r1):
    # A bump between Qu 10 and 20 (Codex found one near Qu 0.01, below the bracket).
    _with_loss(monkeypatch, lambda qu: 600 / qu + (100.0 if 10 < qu < 20 else 0.0))
    record = qu_needed(r1.result)

    assert record["monotonic_over_bracket"] is False
    assert {item["reason"] for item in record["added_center_loss"]} == {NOT_MONOTONIC}
    assert _solved(record) == [None, None, None]
    assert qu_needed_lines(record and {"qu_needed": record}) == [
        "Resonator Qu needed for added loss at f₀: unavailable (the added loss does not fall "
        "steadily as Qu rises from 1 to 1e+09)"
    ]


def test_a_target_the_bracket_does_not_reach_is_unavailable(monkeypatch, r1):
    # At most 1.5 dB at Qu 1: 1 dB is reached, 2 and 3 dB are not.
    _with_loss(monkeypatch, lambda qu: 1.5 / qu)
    record = qu_needed(r1.result)

    assert [item["status"] for item in record["added_center_loss"]] == [
        SOLVED,
        "unavailable",
        "unavailable",
    ]
    assert [item.get("reason") for item in record["added_center_loss"][1:]] == [OUTSIDE_BRACKET] * 2
    assert _solved(record)[0] == pytest.approx(1.5)
    [line] = qu_needed_lines({"qu_needed": record})
    assert line.startswith("Resonator Qu needed for added loss at f₀: 2 for 1 dB, unavailable for")


def test_a_solve_that_does_not_settle_within_the_residual_is_unavailable(monkeypatch, r1):
    # Falls steadily, but steps over 1 dB at Qu 100: no Qu gives 1 dB within 0.001 dB.
    _with_loss(monkeypatch, lambda qu: (1.1 if qu < 100 else 0.9) - 1e-6 * math.log(qu))
    record = qu_needed(r1.result)

    assert record["monotonic_over_bracket"] is True
    assert record["added_center_loss"][0]["status"] == "unavailable"
    assert record["added_center_loss"][0]["reason"] == RESIDUAL_ABOVE_LIMIT


def test_a_scenario_row_names_the_part_its_test_frequency_and_the_model_frequency(r1):
    [row] = r1.loss.scenarios

    assert (row.part_name, row.stated_q, row.status) == ("1812SMS-56NGLC", 100.0, EVALUATED)
    assert row.q_test_frequency_hz == 150e6 and row.model_frequency_hz == 144e6
    assert row.added_loss_db == pytest.approx(5.45, abs=0.005)
    assert scenario_row_text(row) == (
        "1812SMS-56NGLC (L1–L3): stated minimum Q 100 at 150 MHz, modelled at 144 MHz: 5.45 dB "
        f"added loss; {Q_AT_F0_NOT_STATED}"
    )
    at_its_frequency = design(request_for(["bp", "ch", "top", "-f", "150MHz", *R1[5:]]))
    [stated] = at_its_frequency.loss.scenarios
    assert stated.q_stated_at_model_frequency
    assert Q_AT_F0_NOT_STATED not in scenario_row_text(stated)


def test_a_coil_whose_maker_states_no_q_has_no_figure():
    outcome = design(request_for(TOROIDS))
    [row] = outcome.loss.scenarios

    assert (row.part_name, row.status, row.added_loss_db) == ("T68-2", NO_STATED_Q, None)
    assert loss_block_lines(outcome.result, outcome.loss)[-1] == (
        "  T68-2 (L1–L3): its maker states no Q, so its loss is not checked"
    )
    [line] = [finding for finding in outcome.findings if finding.code == "loss_not_stated"]
    assert line.text == text.loss_not_stated_line("T68-2", ("L1", "L2", "L3"))


def test_inductors_without_a_part_are_not_checked():
    outcome = design(request_for([*R1, "--inductor-suggestions", "none"]))
    [row] = outcome.loss.scenarios

    assert row.status == NO_PART and row.part_name is None
    assert "loss_no_part" in [finding.code for finding in outcome.findings]


# --- The loss limit Y: which figure decides (spec section 11) ----------------------------


def _codes(outcome) -> list[str]:
    return [finding.code for finding in outcome.findings]


def test_without_a_build_the_worst_scenario_row_decides(r1):
    [line] = [finding for finding in r1.findings if finding.code == "loss_limit"]
    assert "with 1812SMS-56NGLC (L1–L3) at its stated minimum Q of 100" in line.text
    assert "The model needs a resonator Q of 370 to stay within the limit." in line.text
    assert text.DISTRIBUTED_RESONATORS in line.text
    # The 6 m preset's coil gives 1.48 dB: within the limit, so no line.
    six = design(
        request_for(["bp", "ch", "top", "--band", "6m", "-n", "3", "-r", "0.1", "-e", "E24"])
    )
    assert "loss_limit" not in _codes(six) and "loss_not_stated" not in _codes(six)


def _build(*extra: str):
    return design(request_for([*R1, "--sim-build", "--analysis-points", "101", *extra]))


def test_a_build_with_q_for_every_resonator_decides_by_its_own_loss():
    good = _build("--inductor-q", "1000")
    poor = _build("--inductor-q", "50")

    # The coil's stated Q gives 5.45 dB, but the build's own Q is what it simulated.
    assert "loss_limit" not in _codes(good)
    [line] = [finding for finding in poor.findings if finding.code == "loss_limit"]
    assert line.text.startswith("Missed limit: the loss in the build simulation: ")
    worst = max(
        -(case.tuning or case).measurement.reference_peak_gain_db
        for case in poor.build_analysis.cases
    )
    assert worst > LOSS_LIMIT_DB
    assert text.over_limit_db(worst, LOSS_LIMIT_DB) in line.text


def test_a_build_with_lossless_coils_leaves_the_scenario_to_decide():
    capacitors_only = _build("--capacitor-q", "500")

    [line] = [finding for finding in capacitors_only.findings if finding.code == "loss_limit"]
    assert line.text.startswith("Missed limit: the loss with the chosen coils: ")


def test_stated_q_on_every_resonator_decides_by_the_build_and_a_toroid_does_not():
    stated = _build("--inductor-q", "stated")
    [line] = [finding for finding in stated.findings if finding.code == "loss_limit"]
    assert line.text.startswith("Missed limit: the loss in the build simulation: ")
    toroids = design(
        request_for([*TOROIDS, "--sim-build", "--analysis-points", "101", "--inductor-q", "stated"])
    )
    assert "loss_not_stated" in _codes(toroids) and "loss_limit" not in _codes(toroids)


def test_a_coil_with_no_stated_q_is_not_checked_while_the_others_still_count():
    rows = (
        LossScenario("T50-2", "toroid", ("LT1",), NO_STATED_Q, 144e6),
        LossScenario("1812SMS-56NGLC", "air-coil", ("LT2",), EVALUATED, 144e6, 100.0, 150e6, 2.4),
    )
    missed, not_checked = _loss_findings(LossFigures(rows, 412.0), None)

    assert [line.code for line in missed] == ["loss_limit"]
    assert "1812SMS-56NGLC (L2)" in missed[0].text
    assert [line.code for line in not_checked] == ["loss_not_stated"]
    assert "T50-2 (L1)" in not_checked[0].text


def test_the_json_carries_the_qu_needed_and_the_scenario_rows(monkeypatch, capsys):
    data = json.loads(cli_stdout(monkeypatch, capsys, *R1, "--format", "json"))

    assert _solved(data["qu_needed"]) == pytest.approx([555.96, 276.79, 183.73], abs=0.01)
    [row] = data["stated_q_loss"]
    assert row["part_name"] == "1812SMS-56NGLC" and row["inductors"] == ["L1", "L2", "L3"]
    assert row["status"] == EVALUATED and row["stated_q_min"] == 100.0
    assert row["q_stated_at_model_frequency"] is False and row["capacitors_lossless"] is True
    assert row["added_center_loss_db"] == pytest.approx(5.4465, abs=1e-4)


# --- Cancellation (plan rule 10): the Qu solve stops within a bound --------------------------


def _cancel_after(polls: int):
    count = [0]

    def check() -> bool:
        count[0] += 1
        return count[0] > polls

    return check


@pytest.mark.parametrize("polls", [0, 5, 120])
def test_the_qu_solve_stops_promptly_when_cancelled(polls):
    outcome = design(
        request_for(["bp", "ch", "top", "--band", "2m", "-n", "9", "-r", "0.1", "-e", "E24"])
    )
    started = time.perf_counter()
    with pytest.raises(DesignCancelled):
        qu_needed(outcome.result, should_cancel=_cancel_after(polls))
    # One step is a single nine-resonator circuit evaluation (well under a millisecond).
    assert time.perf_counter() - started < 0.5


def test_the_loss_figures_stop_when_cancelled_from_another_thread(r1):
    flag = threading.Event()
    flag.set()
    with pytest.raises(DesignCancelled):
        diagnostics.loss_figures(r1.result, r1.parts, should_cancel=flag.is_set)


# --- Codex phase 10 review: which figure decides Y, and the solve's edges ---------------------


def test_the_design_s_resonator_q_counts_as_q_for_every_resonator():
    """``--qc`` sets the complete resonator Qu (1000) through the design's Q model, so the
    build's own loss (0.22 dB) decides; a build capacitor Q alone leaves the coils to decide."""
    from_design = _build("--qc", "1000")

    assert "loss_limit" not in _codes(from_design)
    capacitors_only = _build("--capacitor-q", "500")
    assert "loss_limit" in _codes(capacitors_only)


def test_a_build_whose_peaks_are_not_qualified_does_not_settle_the_loss():
    """Every case's reference peak lies above the coils' qualified range: the build cannot
    settle Y, and the coils' stated Q does not decide in its place."""
    outcome = design(
        request_for(
            [
                "bp",
                "bw",
                "top",
                "-f",
                "400MHz",
                "-b",
                "95MHz",
                "-n",
                "3",
                "-e",
                "E24",
                "--sim-build",
                "--inductor-q",
                "1",
                "--analysis-points",
                "101",
            ]
        )
    )

    [line] = [finding for finding in outcome.findings if finding.code == "loss_not_checked"]
    assert line.text == text.build_loss_not_checked_line(len(outcome.build_analysis.cases))
    assert "loss_limit" not in _codes(outcome)


def test_a_stated_q_outside_the_accepted_range_is_not_used(monkeypatch, r1):
    from filter_lib.shared.chip_selection import StatedQ

    monkeypatch.setattr(diagnostics, "stated_q", lambda pick: StatedQ(1e10, 150e6))
    [row] = diagnostics.stated_q_scenarios(r1.result, r1.parts)

    assert row.status == diagnostics.UNUSABLE_RATING and row.added_loss_db is None
    missed, not_checked = _loss_findings(LossFigures((row,), 370.0), None)
    assert missed == []
    assert [line.code for line in not_checked] == ["loss_unavailable"]
    assert text.unusable_rating_reason(1e10) in not_checked[0].text


def test_a_target_on_the_bracket_s_end_is_solved_there(monkeypatch, r1):
    _with_loss(monkeypatch, lambda qu: 1.0 / qu)
    record = qu_needed(r1.result)

    first = record["added_center_loss"][0]
    assert (first["status"], first["resonator_qu"], first["residual_db"]) == (SOLVED, 1.0, 0.0)


def test_the_scenario_rows_poll_the_cancellation_check(r1):
    unsteady = {
        **r1.result,
        "qu_needed": {**r1.result["qu_needed"], "monotonic_over_bracket": False},
    }
    with pytest.raises(DesignCancelled):
        diagnostics.loss_figures(unsteady, r1.parts, should_cancel=lambda: True)


def test_stated_q_leaves_a_calculated_value_or_an_unusable_rating_lossless(monkeypatch):
    from dataclasses import replace as dc_replace

    from filter_lib.shared import chip_selection
    from filter_lib.shared.build_loss_models import (
        NO_Q_CALCULATED,
        Q_LOSSLESS,
        unusable_q_reason,
    )
    from filter_lib.shared.build_types import BuildConfig

    request = dc_replace(
        request_for(R1),
        run_build_analysis=True,
        realization=BuildConfig(grid_points=101, inductor_q_mode="stated"),
    )
    calculated = design(dc_replace(request, build_inductors="calculated"))
    records = calculated.build_analysis.nominal_realization.inductor_qs
    assert {(item.source, item.reason) for item in records} == {(Q_LOSSLESS, NO_Q_CALCULATED)}

    monkeypatch.setattr(
        chip_selection, "stated_q", lambda pick: chip_selection.StatedQ(1e10, 150e6)
    )
    unusable = design(request)
    records = unusable.build_analysis.nominal_realization.inductor_qs
    assert {(item.source, item.reason) for item in records} == {
        (Q_LOSSLESS, unusable_q_reason(1e10))
    }
    # Not every resonator has a Q, so the build does not decide the loss limit.
    assert "loss_not_checked" not in _codes(unusable)


def test_the_cancellation_check_is_polled_even_for_a_row_without_a_figure():
    toroids = design(request_for(TOROIDS))
    with pytest.raises(DesignCancelled):
        diagnostics.stated_q_scenarios(toroids.result, toroids.parts, should_cancel=lambda: True)
