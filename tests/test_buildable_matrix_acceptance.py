"""The buildable VHF/UHF acceptance matrix (spec section 19), asserted from its committed outcomes.

``tests/fixtures/buildable_matrix_expectations.json`` holds one record per matrix cell. Each
outcome field is a value with the phase from which it holds; the phases of the plan fixed
them one by one, each before the code that produces it, from an independent oracle (the
fixture's ``oracles``). ``IMPLEMENTED_THROUGH_PHASE`` is the last phase, so every field and
every named outcome is asserted, and none may still wait to be fixed.

Each cell runs as its command through ``filter-calc`` (``filter_lib.design`` with the request
and render options the command gives) and is compared field by field: the verdict's headline
and each line's code and parts, the parts, the response check, the preset design, the loss
and the build. The named successes and failures are separate tests named after their feature.
The cells themselves are rebuilt here from the matrix of the spec, so a cell or a command that
goes missing from the fixture fails the test.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from filter_lib.design.buildability_text import (
    CANNOT_BE_BUILT,
    EVERY_CHECK_PASSED,
    HEADLINES,
    MISSES_A_LIMIT,
    SELECTION_OFF,
    SOME_CHECKS_NOT_RUN,
)
from filter_lib.shared import toroid_selection
from filter_lib.shared.srf_screen import DESIGN_ALLOWANCE_PCT, DRIFT_ALLOWANCE_PCT
from tests.buildability_oracle import expected_verdict
from tests.cli_parity_helpers import cli_full_report, cli_stdout

# A band-pass preset's values come from a calibration, so a value is compared with the
# oracle's within this relative tolerance (both calibrations converge far tighter).
CALIBRATED_REL = 1e-6

IMPLEMENTED_THROUGH_PHASE = 11
LAST_PHASE = 11
FIXTURE = Path(__file__).parent / "fixtures" / "buildable_matrix_expectations.json"
INDUCTOR_KINDS = ("toroid", "air-coil", "chip")
# The wording that names each failed limit in a kind's no-part reason.
LIMIT_TEXT = {"allowance": f"±{DESIGN_ALLOWANCE_PCT:g}%", "drift": f"±{DRIFT_ALLOWANCE_PCT:g}%"}
LADDER_FIELDS = frozenset({"inductors", "capacitors", "verdict"})
BANDPASS_FIELDS = LADDER_FIELDS | {"response_check", "couplers", "end_coupling", "loss"}

E24 = ["-e", "E24"]
BUILD = ["--sim-build"]
HF_BANDS = ("160m", "80m", "60m", "40m", "30m", "20m", "17m", "15m", "12m", "10m")
VHF_BANDS = ("6m", "2m", "1.25m", "70cm")


def _preset(category: str, band: str, family="ch", order=None, ripple="0.1", build=False):
    order = order or (3 if category == "bp" else 5)
    argv = [category, family, "top" if category == "bp" else "pi", "--band", band]
    argv += ["-n", str(order), *(["-r", ripple] if family == "ch" else []), *E24]
    return argv + (BUILD if build else [])


def _matrix() -> dict[str, tuple[str, list[str]]]:
    """Every cell of spec section 19: its group and its final command."""
    cells: dict[str, tuple[str, list[str]]] = {}
    for band in VHF_BANDS:
        for category in ("lp", "hp", "bp"):
            cells[f"preset-{band}-{category}"] = (
                "vhf-uhf-presets",
                _preset(category, band, build=True),
            )
    for band in ("160m", "80m", "6m", "70cm"):
        cells[f"preset-{band}-bp-r0.5"] = (
            "preset-bp-default-ripple",
            _preset("bp", band, ripple="0.5"),
        )
    for band in HF_BANDS:
        for category in ("lp", "hp"):
            cells[f"preset-{band}-{category}"] = ("hf-presets-ladders", _preset(category, band))
        cells[f"preset-{band}-bp"] = ("hf-presets-bp", _preset("bp", band))
    for band in ("160m", "40m", "10m"):
        cells[f"preset-{band}-bp-build"] = ("hf-preset-builds", _preset("bp", band, build=True))
    for family in ("bw", "bs"):
        for band in ("2m", "40m"):
            for category in ("lp", "hp"):
                cells[f"preset-{band}-{family}-{category}"] = (
                    "preset-families-ladders",
                    _preset(category, band, family=family),
                )
            cells[f"preset-{band}-{family}-bp"] = (
                "preset-families-bp",
                _preset("bp", band, family=family),
            )
    cells["preset-2m-bw-bp-build"] = ("family-build", _preset("bp", "2m", family="bw", build=True))
    cells["preset-2m-bw-bp-n2"] = ("orders", _preset("bp", "2m", family="bw", order=2))
    cells["preset-2m-bp-n9"] = ("orders", _preset("bp", "2m", order=9))
    cells["preset-2m-bw-lp-n2"] = ("orders", _preset("lp", "2m", family="bw", order=2))
    cells["preset-2m-lp-n9"] = ("orders", _preset("lp", "2m", order=9))

    bp3 = ["-n", "3", "-r", "0.1", *E24, *BUILD]
    for name, low, high in (
        ("50.0-50.5", "50", "50.5"),
        ("144.0-145.5", "144", "145.5"),
        ("222.0-223.0", "222", "223"),
        ("430-440", "430", "440"),
        ("432-434", "432", "434"),
    ):
        argv = ["bp", "ch", "top", "--fl", f"{low}MHz", "--fh", f"{high}MHz", *bp3]
        cells[f"narrow-bp-{name}"] = ("narrow-bp", argv)
    cells["regression-r1"] = ("regression", ["bp", "ch", "top", "-f", "144MHz", "-b", "5MHz", *bp3])
    cells["regression-r3"] = (
        "regression",
        ["bp", "ch", "top", "-f", "145MHz", "-b", "1.5MHz", *bp3],
    )
    ladder = ["-n", "5", "-r", "0.1", *E24, *BUILD]
    ninth = ["-n", "9", "-r", "3", *E24, *BUILD]
    cells["range-lp-30mhz-pi"] = ("range-ends", ["lp", "ch", "pi", "30MHz", *ladder])
    cells["range-lp-30mhz-t"] = ("range-ends", ["lp", "ch", "t", "30MHz", *ladder])
    cells["range-hp-450mhz-n5-pi"] = ("range-ends", ["hp", "ch", "pi", "450MHz", *ladder])
    cells["range-hp-450mhz-n9-pi"] = ("range-ends", ["hp", "ch", "pi", "450MHz", *ninth])
    cells["range-hp-450mhz-n9-t"] = ("range-ends", ["hp", "ch", "t", "450MHz", *ninth])
    cells["range-hp-450mhz-n9-t-z200"] = (
        "range-ends",
        ["hp", "ch", "t", "450MHz", "-n", "9", "-r", "3", "-z", "200", *E24, *BUILD],
    )
    for mhz, bandwidth in ((40, "400kHz"), (60, "600kHz"), (70, "700kHz")):
        cells[f"non-us-bp-{mhz}mhz-1pct"] = (
            "non-us",
            ["bp", "ch", "top", "-f", f"{mhz}MHz", "-b", bandwidth, *bp3],
        )
        cells[f"non-us-lp-{mhz}mhz"] = ("non-us", ["lp", "ch", "pi", f"{mhz}MHz", *ladder])
    stress = ["bp", "ch", "top", "-f", "28MHz", "-b", "500Hz", "-n", "3", "-r", "0.1", *E24]
    cells["hf-stress-default"] = ("hf-stress", stress)
    cells["hf-stress-forced"] = (
        "hf-stress-forced",
        [*stress, "--coupler-parts", "direct", "--end-coupling", "series"],
    )
    return cells


# Named outcomes and the cells they name (acceptance-matrix.md); None is chosen later.
NAMED_CELLS = {
    "S1": ("preset-2m-bp", None),
    "S2": ("narrow-bp-430-440", None),
    "S3": ("regression-r1", ["--coupler-parts", "adjustable-tee"]),
    "S4": ("preset-2m-bp-n9", ["--end-coupling", "adjustable-tapped"]),
    "S5": ("preset-2m-bp", None),
    "S6": (["preset-160m-bp", "preset-80m-bp"], None),
    "F1": ("non-us-bp-70mhz-1pct", None),
    "F2": ("range-hp-450mhz-n9-pi", None),
    "F3": ("range-hp-450mhz-n9-t-z200", None),
    "F4": ("range-hp-450mhz-n9-t", None),
    "F5": (["preset-160m-bp", "preset-80m-bp"], None),
}
# Outcomes the evidence gate decided (phase 1): each must stay a value from its phase.
HAND_ENTERED_GROUPS = (
    "narrow-bp",
    "regression",
    "range-ends",
    "non-us",
    "hf-stress",
    "hf-stress-forced",
)
EVIDENCE_VALUES = {
    # From phase 7 the forced cell has its own command (direct couplers), so it lists every
    # capacitor instead of sharing another cell's; its couplers and ends keep the evidence's
    # diagnosis (``test_the_forced_hf_stress_cell_keeps_its_floor_diagnosis``).
    ("hf-stress-forced", "capacitors"): 7,
    ("hf-stress-forced", "couplers"): 7,
    ("hf-stress-forced", "end_coupling"): 8,
    # Phase 10 adds its loss line (its toroid's maker states no Q).
    ("hf-stress-forced", "verdict"): 10,
    ("hf-stress-forced", "loss"): 10,
    **{
        (cell, "loss"): 10
        for cell in (
            "narrow-bp-50.0-50.5",
            "narrow-bp-144.0-145.5",
            "regression-r1",
            "regression-r3",
            "non-us-bp-40mhz-1pct",
            "non-us-bp-60mhz-1pct",
            "non-us-bp-70mhz-1pct",
        )
    },
}


def _fixture() -> dict:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def _cells() -> list[dict]:
    return _fixture()["cells"]


def _named() -> list[dict]:
    fixture = _fixture()
    return fixture["named_successes"] + fixture["named_failures"]


def _phase(field: dict) -> int:
    phase = field.get("holds_from_phase", field.get("fixed_at_start_of_phase"))
    assert isinstance(phase, int), field
    return phase


def _argv(cell: dict, phase: int) -> list[str]:
    """The cell's command as of ``phase``: the last one whose phase has arrived."""
    usable = [command["argv"] for command in cell["commands"] if command["from_phase"] <= phase]
    assert usable, f"{cell['id']} has no command by phase {phase}"
    return usable[-1]


def _due() -> list[tuple[str, str]]:
    return [
        (cell["id"], name)
        for cell in _cells()
        for name, field in cell["expected"].items()
        if "value" in field and field["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
    ]


def test_the_fixture_lists_exactly_the_cells_of_the_matrix():
    cells = _cells()
    matrix = _matrix()

    assert len({cell["id"] for cell in cells}) == len(cells) == len(matrix) == 87
    for cell in cells:
        group, final = matrix[cell["id"]]
        assert cell["group"] == group, cell["id"]
        assert cell["commands"][-1]["argv"] == final, cell["id"]
        assert cell["build"] == ("--sim-build" in final), cell["id"]


def test_every_cell_carries_the_fields_of_its_kind():
    for cell in _cells():
        final = cell["commands"][-1]["argv"]
        fields = set(BANDPASS_FIELDS if final[0] == "bp" else LADDER_FIELDS)
        if "--band" in final:
            fields.add("design")
        if cell["build"]:
            fields.add("build")
        assert set(cell["expected"]) == fields, cell["id"]
        assert set(_fixture()["oracles"]) >= fields


def test_every_field_is_a_value_or_a_marker_of_a_valid_phase():
    for cell in _cells():
        for name, field in cell["expected"].items():
            where = f"{cell['id']}: {name}"
            assert set(field) in ({"holds_from_phase", "value"}, {"fixed_at_start_of_phase"}), where
            assert 1 <= _phase(field) <= LAST_PHASE, where
            assert _phase(field) <= cell["final_in_phase"] <= LAST_PHASE, where


def test_every_value_has_a_command_by_the_phase_it_holds_from():
    for cell in _cells():
        phases = [command["from_phase"] for command in cell["commands"]]
        assert phases == sorted(set(phases)) and phases[0] >= 1, cell["id"]
        for field in cell["expected"].values():
            if "value" in field:
                _argv(cell, field["holds_from_phase"])


def test_every_named_outcome_names_matrix_cells_and_a_phase():
    ids = {cell["id"] for cell in _cells()}
    named = _named()

    assert [item["id"] for item in named] == list(NAMED_CELLS)
    for item in named:
        cell, extra = NAMED_CELLS[item["id"]]
        if cell is not None:
            assert item["cell"] == cell, item["id"]
        assert item.get("extra_argv") == extra, item["id"]
    for item in named:
        assert ("holds_from_phase" in item) != ("fixed_at_start_of_phase" in item), item["id"]
        assert 1 <= _phase(item) <= LAST_PHASE, item["id"]
        cells = item["cell"] if isinstance(item["cell"], list) else [item["cell"]]
        if cells == [None]:
            # A cell chosen later (S4, F5) must be named by the phase that fixes it.
            assert "fixed_at_start_of_phase" in item, item["id"]
        else:
            assert set(cells) <= ids, item["id"]


# Hand-entered cells whose inductor outcome a later phase refixed, and why: under ``auto`` the
# 430–440 MHz design taps its ends (phase 8), which moves its calibrated tank frequency and so
# its tank inductance by 33 ppm; the picks are the phase 3 picks (the chip ranking's margin is
# between parts of one catalog value, which the shift moves alike).
INDUCTORS_REFIXED = {"narrow-bp-430-440": 8}


def test_the_outcomes_the_evidence_decided_stay_fixed():
    cells = {cell["id"]: cell for cell in _cells()}
    for cell in cells.values():
        if cell["group"] in HAND_ENTERED_GROUPS:
            field = cell["expected"]["inductors"]
            phase = INDUCTORS_REFIXED.get(cell["id"], 3)
            assert field.get("holds_from_phase") == phase and "value" in field, cell["id"]
    for (cell, name), phase in EVIDENCE_VALUES.items():
        field = cells[cell]["expected"][name]
        assert field.get("holds_from_phase") == phase and "value" in field, (cell, name)


def test_the_forced_hf_stress_cell_keeps_its_floor_diagnosis():
    cell = next(cell for cell in _cells() if cell["id"] == "hf-stress-forced")
    capacitors = cell["expected"]["capacitors"]["value"]["every_capacitor"]
    for name in ("Cs12", "Cs23", "Ce_in", "Ce_out"):
        assert capacitors[name]["part"] is None
        assert capacitors[name]["reason"] == "below the smallest sourced value (0.5 pF)"
    for name, want in cell["expected"]["couplers"]["value"].items():
        assert want["realization"] == want["asked"] == "direct", name


def test_no_outcome_due_by_this_phase_is_still_waiting_to_be_fixed():
    waiting = [
        f"{cell['id']}: {name}"
        for cell in _cells()
        for name, field in cell["expected"].items()
        if field.get("fixed_at_start_of_phase", LAST_PHASE + 1) <= IMPLEMENTED_THROUGH_PHASE
    ]
    waiting += [
        item["id"]
        for item in _named()
        if item.get("fixed_at_start_of_phase", LAST_PHASE + 1) <= IMPLEMENTED_THROUGH_PHASE
    ]

    assert waiting == []


def test_every_verdict_follows_the_truth_table():
    """Each fixed verdict is the truth table applied to the cell's other fixed outcomes.

    The tanks for which no trimmer fits are the verdict's own ``tanks_without_fit`` (the one
    fact no other field holds; the verdict checker compares it with the tank sizing). A cell
    whose capacitors field lists only its couplers and ends has the verdict of the cell with
    its command, until its own options arrive.
    """
    cells = _cells()
    checked = 0
    for cell in cells:
        field = cell["expected"]["verdict"]
        if "value" not in field or field["holds_from_phase"] > IMPLEMENTED_THROUGH_PHASE:
            continue
        verdict = field["value"]
        expected = {
            name: item["value"] for name, item in cell["expected"].items() if "value" in item
        }
        if "every_capacitor" not in expected["capacitors"]:
            argv = _argv(cell, IMPLEMENTED_THROUGH_PHASE)
            [twin] = [
                other
                for other in cells
                if other is not cell
                and _argv(other, IMPLEMENTED_THROUGH_PHASE) == argv
                and "every_capacitor" in other["expected"]["capacitors"]["value"]
            ]
            assert verdict == twin["expected"]["verdict"]["value"], cell["id"]
            continue
        tanks = verdict.get("tanks_without_fit")
        assert verdict == expected_verdict(expected, cell["build"], tanks), cell["id"]
        checked += 1
    assert checked == 87


def _part_level(argv: list[str]) -> list[str]:
    """The cell's command without its build: parts are resolved from the design alone."""
    return [arg for arg in argv if arg != "--sim-build"]


_JSON_RUNS: dict[tuple[str, ...], dict] = {}


def _part_level_json(monkeypatch, capsys, argv: list[str]) -> dict:
    """The cell's part-level design JSON, run once per command for every field's checker."""
    key = tuple(_part_level(argv))
    if key not in _JSON_RUNS:
        _JSON_RUNS[key] = json.loads(cli_stdout(monkeypatch, capsys, *key, "--format", "json"))
    return _JSON_RUNS[key]


def _calibrated(argv: list[str]) -> bool:
    """Whether the cell's values come from a band-pass preset's calibration."""
    return argv[0] == "bp" and "--band" in argv


def _value_close(got: float, want: float, argv: list[str]) -> bool:
    """Within the fixture's six decimals; a calibrated value also within ``CALIBRATED_REL``."""
    if _calibrated(argv):
        return got == pytest.approx(want, rel=CALIBRATED_REL, abs=1e-6)
    return got == pytest.approx(want, abs=1e-6)


def _check_inductors(monkeypatch, capsys, argv: list[str], expected: dict) -> None:
    """Each inductor's value, its shown pick, and each kind's first part or the limits it failed.

    Like the capacitors, the inductors are resolved from the design alone, so the check runs
    the cell without its build.
    """
    data = _part_level_json(monkeypatch, capsys, argv)
    inductors = {item["name"]: item for item in data["components"]["inductors"]}
    assert set(inductors) == set(expected)
    for name, want in expected.items():
        assert _value_close(inductors[name]["value_henries"] * 1e9, want["target_nh"], argv), name
        record = inductors[name]["inductor_suggestions"]
        kinds = {kind["kind"]: kind for kind in record["kinds"]}
        for kind in INDUCTOR_KINDS:
            got = kinds[kind]
            if "part" in want[kind]:
                assert got["suggestions"], (name, kind, "expected a part, got none")
                assert got["suggestions"][0]["part_name"] == want[kind]["part"], (name, kind)
                continue
            assert got["suggestions"] == [], (name, kind)
            failed = set(want[kind].get("failed_limits", []))
            for limit, text in LIMIT_TEXT.items():
                assert (text in got["reason_none"]) == (limit in failed), (name, kind, limit)
        best = record["best"]
        if want["default"] is None:
            assert best is None, name
            continue
        assert best["kind"] == want["default"]["kind"], name
        shown = kinds[best["kind"]]["suggestions"]
        assert 1 <= best["rank"] <= len(shown), name
        assert shown[best["rank"] - 1]["part_name"] == want["default"]["part"], name


def _check_capacitors(monkeypatch, capsys, argv: list[str], expected: dict) -> None:
    """Each capacitor's chosen parts and their tolerances, or why it has no part.

    Parts are resolved from the design alone, so the check runs the cell without its build.
    ``every_capacitor`` lists every capacitor of the design; ``couplers_and_ends`` only those.
    A band-pass tank also names the neighbours its need holds at their calculated values.
    """
    data = _part_level_json(monkeypatch, capsys, argv)
    rows = {
        row["name"]: row
        for group in data["components"].values()
        for row in group
        if "value_farads" in row
    }
    tanks = {tank["name"]: tank for tank in (data.get("tank_trimmers") or {"tanks": []})["tanks"]}
    [(scope, wanted)] = expected.items()
    assert scope in ("every_capacitor", "couplers_and_ends"), scope
    if scope == "every_capacitor":
        assert set(rows) == set(wanted)
    for name, want in wanted.items():
        row = rows[name]
        match = row["standard_match"]
        if "target_pf" in want:
            assert _value_close(row["value_farads"] * 1e12, want["target_pf"], argv), name
        if "part" in want:
            assert want["part"] is None
            assert match["selected"] is None, name
            assert want["reason"] in " ".join(match["warnings"]), name
            if "fallback_tolerance_pf" in want:
                fallback = want["fallback_tolerance_pf"]
                assert match["tolerance_unavailable"] is (fallback is None), name
                if fallback is not None:
                    got = match["fallback_tolerance_farads"] * 1e12
                    assert got == pytest.approx(fallback, rel=1e-9), name
        else:
            components = match["selected"]["components"]
            got = [part["value_farads"] * 1e12 for part in components]
            assert got == pytest.approx(want["parts_pf"], rel=1e-12), name
            tolerances = [part["tolerance_farads"] * 1e12 for part in components]
            assert tolerances == pytest.approx(want["tolerances_pf"], rel=1e-9), name
            assert match["tolerance_basis"] == want["basis"], name
        if "tank_need_held_fixed" in want:
            held = [item["part"] for item in tanks[name]["held_fixed"]]
            assert held == want["tank_need_held_fixed"], name


def _check_design(monkeypatch, capsys, argv: list[str], expected: dict) -> None:
    """A band preset's mask and limit, its cutoff (ladders) or its calibrated design and
    remedy (band-pass), and its mask check, from the design JSON's ``band_preset``."""
    preset = _part_level_json(monkeypatch, capsys, argv)["band_preset"]
    assert preset["mask_hz"] == pytest.approx(expected["mask_hz"], rel=1e-12)
    assert preset["passband_limit_db"] == expected["passband_limit_db"]
    assert preset["containment"]["status"] == expected["containment"]
    if "cutoff_hz" in expected:
        assert preset["cutoff_hz"] == pytest.approx(expected["cutoff_hz"], rel=1e-12)
        return
    assert preset["remedy"]["kind"] == expected["remedy"]
    assert preset["remedy"]["step"] == expected["remedy_step"]
    assert preset["calibrations"] == expected["calibrations"]
    if expected["internal_ripple_db"] is None:
        assert preset["internal_ripple_db"] is None
    else:
        assert preset["internal_ripple_db"] == pytest.approx(expected["internal_ripple_db"])
    assert preset["half_power_hz"] == pytest.approx(expected["half_power_hz"], rel=CALIBRATED_REL)
    assert preset["containment"]["min_gain_db"] == pytest.approx(expected["min_gain_db"], abs=2e-4)


def _check_response_check(monkeypatch, capsys, argv: list[str], expected: dict) -> None:
    """A band-pass design's response check status and the checks it failed, in order.

    The check judges the calculated design, so it runs the cell without its build.
    """
    data = _part_level_json(monkeypatch, capsys, argv)
    assert data["response_validation_status"] == expected["status"]
    assert data["synthesis_validation"]["failed_checks"] == expected["failed_checks"]


_FULL_RUNS: dict[tuple[str, ...], dict] = {}


def _cell_json(monkeypatch, capsys, argv: list[str]) -> dict:
    """The cell's design JSON as the cell runs it (with its build, if it has one)."""
    key = tuple(argv)
    if "--sim-build" not in key:
        return _part_level_json(monkeypatch, capsys, argv)
    if key not in _FULL_RUNS:
        _FULL_RUNS[key] = json.loads(cli_stdout(monkeypatch, capsys, *key, "--format", "json"))
    return _FULL_RUNS[key]


# Z (spec section 13); a built case's band must reach its level with no allowance.
Z_FRACTION = 0.1
CATEGORIES = {"lp": "lowpass", "hp": "highpass", "bp": "bandpass"}


def _qualified(value, qualified) -> bool:
    return value is not None and (qualified is None or qualified[0] <= value <= qualified[1])


def _case_outcome(case: dict, data: dict, category: str, qualified) -> dict:
    """One case of the build JSON judged against the build limits from its own figures.

    The case is judged after retuning (its tuning's measurement) when it has trimmers. A
    failure: a trimmer clamped, a split within the qualified frequencies, a landmark beyond Z
    (band-pass edges or bandwidth; a ladder's -3 dB cutoff against the calculated circuit's), the
    preset's band below the case's reference peak less the limit. Otherwise not checked: unresolved, a split
    shown only beyond the qualified frequencies, a landmark not measured, a band not judged.
    """
    judged = (case["tuning"] or case)["measurement"]
    failures, not_checked = [], []
    if case["tuning"] is not None and not case["tuning"]["all_trimmers_in_range"]:
        failures.append("trimmer_out_of_range")
    settled = judged["measurement_converged"] or judged["separate_ranges_held"]
    fraction = None
    if judged["connected_region_count"] > 1 and settled:
        if _shown_inside(judged, qualified):
            failures.append("split_passband")
        else:
            not_checked.append("split_outside_qualified_range")
    elif not judged["measurement_converged"]:
        not_checked.append("unresolved_cases")
    elif judged["edge_at_simulation_grid_boundary"] or not _qualified(
        judged["reference_peak_frequency_hz"], qualified
    ):
        not_checked.append("landmark_not_measured")
    else:
        if category == "bandpass":
            low, high = judged["f_low_hz"], judged["f_high_hz"]
            if _qualified(low, qualified) and _qualified(high, qualified):
                reference = data["bandwidth_hz"]
                shifts = (
                    low - data["f_low_hz"],
                    high - data["f_high_hz"],
                    (high - low) - reference,
                )
                fraction = max(abs(shift) for shift in shifts) / reference
        else:
            # PD28: the case's -3 dB cutoff against the calculated circuit's own.
            exact = data["simulated"]["measurement"]
            landmark = judged["cutoff_hz"]
            reference = exact["cutoff_hz"]
            usable = (
                exact["measurement_converged"] and not exact["edge_at_simulation_grid_boundary"]
            )
            if usable and reference is not None and _qualified(landmark, qualified):
                fraction = abs(landmark - reference) / reference
        if fraction is None:
            not_checked.append("landmark_not_measured")
        elif fraction > Z_FRACTION:
            failures.append("passband_moved")
    margin = None
    mask = case["limits"]["mask"]
    if data.get("band_preset") is not None:
        # A case whose band was not measured has no figures, and is never judged as passing.
        band = mask.get("band_hz") or (None, None)
        judgeable = (
            "band_hz" in mask
            and judged["measurement_converged"]
            and _qualified(judged["reference_peak_frequency_hz"], qualified)
            and _qualified(band[0], qualified)
            and _qualified(band[1], qualified)
            and mask["minimum_converged"]
        )
        if judgeable:
            limit = data["band_preset"]["passband_limit_db"]
            margin = mask["minimum_gain_db"] - (judged["reference_peak_gain_db"] - limit)
            if margin < 0:
                failures.append("built_mask_missed")
        elif "unresolved_cases" not in not_checked:
            not_checked.append("built_mask_not_checked")
    status = "missed" if failures else "not_checked" if not_checked else "met"
    return {
        "id": case["case_id"],
        "status": status,
        "failures": failures,
        "not_checked": not_checked,
        "fraction": fraction,
        "margin": margin,
    }


def _shown_inside(measurement: dict, qualified) -> bool:
    """Whether a split's reference peak and two of its ranges lie within the qualified range."""
    if qualified is None:
        return True
    low, high = qualified
    peak = measurement["reference_peak_frequency_hz"]
    if peak is None or not low <= peak <= high:
        return False
    inside = [
        (item["f_low_hz"] is None or item["f_low_hz"] <= high)
        and (item["f_high_hz"] is None or item["f_high_hz"] >= low)
        for item in measurement["half_power_regions"]
    ]
    return sum(inside) > 1


def _check_build(monkeypatch, capsys, argv: list[str], expected: dict) -> None:
    """The build's facts the verdict reads, from its own per-case records.

    Each case is judged from its JSON figures against Z and the preset's mask and classified
    once (``_case_outcome``); the record counts each reason within its class and names the
    limiting case of Z (largest shift, percent) and of the mask (margin, dB).
    """
    data = _cell_json(monkeypatch, capsys, argv)
    qualified = data["nominal_build"]["qualified_range_hz"]
    cases = data["tolerance_analysis"]["cases"]
    outcomes = [_case_outcome(case, data, CATEGORIES[argv[0]], qualified) for case in cases]
    # The classification each case publishes is the one its own figures give.
    for case, outcome in zip(cases, outcomes):
        published = case["limits"]
        assert published["status"] == outcome["status"], case["case_id"]
        assert published["failures"] == outcome["failures"], case["case_id"]
        assert published["not_checked"] == outcome["not_checked"], case["case_id"]

    def count(reason: str) -> int:
        failure = reason in ("trimmer_out_of_range", "split_passband", "passband_moved")
        failure = failure or reason == "built_mask_missed"
        status, key = ("missed", "failures") if failure else ("not_checked", "not_checked")
        return sum(item["status"] == status and reason in item[key] for item in outcomes)

    got = {
        "cases": len(outcomes),
        "split_passband_cases": count("split_passband"),
        "nominal_split": "split_passband" in outcomes[0]["failures"],
        "split_outside_qualified_range_cases": count("split_outside_qualified_range"),
        "trimmer_out_of_range_cases": count("trimmer_out_of_range"),
        "unresolved_cases": count("unresolved_cases"),
        "passband_moved_cases": count("passband_moved"),
        "landmark_not_measured_cases": count("landmark_not_measured"),
        "mask_missed_cases": count("built_mask_missed"),
        "mask_not_checked_cases": count("built_mask_not_checked"),
    }
    # The published summary, whole: every count, and both limiting cases with their figures.
    summary = data["tolerance_analysis"]["build_limits"]
    failures = ("split_passband", "trimmer_out_of_range", "passband_moved", "built_mask_missed")
    unchecked = (
        "split_outside_qualified_range",
        "unresolved_cases",
        "landmark_not_measured",
        "built_mask_not_checked",
    )
    assert summary["failure_cases"] == {code: count(code) for code in failures}
    assert summary["not_checked_cases"] == {code: count(code) for code in unchecked}
    assert summary["met_cases"] == sum(item["status"] == "met" for item in outcomes)
    measured_cases = [item for item in outcomes if item["fraction"] is not None]
    widest = max(measured_cases, key=lambda item: item["fraction"], default=None)
    if widest is None:
        assert summary["z_limiting_case"] is None
    else:
        assert summary["z_limiting_case"]["case_id"] == widest["id"]
        assert summary["z_limiting_case"]["largest_shift_fraction"] == pytest.approx(
            widest["fraction"], rel=1e-9
        )
    margins = [item for item in outcomes if item["margin"] is not None]
    closest = min(margins, key=lambda item: item["margin"], default=None)
    if closest is None:
        assert summary["mask_limiting_case"] is None
    else:
        assert summary["mask_limiting_case"]["case_id"] == closest["id"]
        assert summary["mask_limiting_case"]["margin_db"] == pytest.approx(
            closest["margin"], abs=1e-12
        )
    if data.get("band_preset") is None:
        del got["mask_missed_cases"], got["mask_not_checked_cases"]
    want = {key: value for key, value in expected.items() if not key.endswith("_limiting_case")}
    assert got == want
    measured = [item for item in outcomes if item["fraction"] is not None]
    worst = max(measured, key=lambda item: item["fraction"], default=None)
    if expected["z_limiting_case"] is None:
        assert worst is None
    else:
        assert worst["id"] == expected["z_limiting_case"]["case"]
        assert worst["fraction"] * 100 == pytest.approx(
            expected["z_limiting_case"]["largest_shift_pct"], abs=1e-3
        )
    if "mask_limiting_case" in expected:
        judged = [item for item in outcomes if item["margin"] is not None]
        lowest = min(judged, key=lambda item: item["margin"], default=None)
        if expected["mask_limiting_case"] is None:
            assert lowest is None
        else:
            assert lowest["id"] == expected["mask_limiting_case"]["case"]
            assert lowest["margin"] == pytest.approx(
                expected["mask_limiting_case"]["margin_db"], abs=1e-3
            )


def _check_loss(monkeypatch, capsys, argv: list[str], expected: dict) -> None:
    """The Qu needed for 1, 2 and 3 dB and the stated-Q scenario row, from the design JSON
    (within 0.01 in Q and 0.01 dB of the oracle's rounded figures)."""
    data = _part_level_json(monkeypatch, capsys, argv)
    solved = {
        f"{item['added_loss_db']:g}": item["resonator_qu"]
        for item in data["qu_needed"]["added_center_loss"]
    }
    for loss_db, qu in expected["qu_for_added_loss_db"].items():
        if qu is None:
            assert solved[loss_db] is None, loss_db
        else:
            assert solved[loss_db] == pytest.approx(qu, abs=0.01), loss_db
    [row] = data["stated_q_loss"]
    scenario = expected["scenario"]
    assert row["part_name"] == scenario["part"]
    if "not_checked" in scenario:
        assert row["status"] == ("no_part" if scenario["part"] is None else "no_stated_q")
        assert row["added_center_loss_db"] is None
        return
    assert row["status"] == "evaluated"
    assert row["stated_q_min"] == scenario["stated_q_min"]
    assert row["q_test_frequency_hz"] == pytest.approx(scenario["q_test_frequency_mhz"] * 1e6)
    assert row["added_center_loss_db"] == pytest.approx(scenario["added_loss_db"], abs=0.01)
    assert row["q_stated_at_model_frequency"] is scenario["q_at_f0_stated"]
    assert (row["added_center_loss_db"] <= 1.5) is scenario["meets_loss_limit_1_5_db"]


# Each verdict line's kind and the key of the fixture's verdict value it is listed under.
VERDICT_KEYS = {
    "because": "because",
    "missed_limit": "missed",
    "not_checked": "not_checked",
    "assumes": "assumes",
}


# The JSON headline code of each fixture headline (spec section 13's order).
HEADLINE_CODES = {
    "H1": CANNOT_BE_BUILT,
    "H2": SELECTION_OFF,
    "H3": MISSES_A_LIMIT,
    "H4": SOME_CHECKS_NOT_RUN,
    "H5": EVERY_CHECK_PASSED,
}
# A build line's count of cases, and the build record's field it must state.
CASE_COUNTS = {
    "split_passband": "split_passband_cases",
    "split_outside_qualified_range": "split_outside_qualified_range_cases",
    "trimmer_out_of_range": "trimmer_out_of_range_cases",
    "unresolved_cases": "unresolved_cases",
    "passband_moved": "passband_moved_cases",
    "landmark_not_measured": "landmark_not_measured_cases",
    "built_mask_missed": "mask_missed_cases",
    "built_mask_not_checked": "mask_not_checked_cases",
}


def _verdict_codes(verdict: dict) -> dict:
    """A verdict object's line codes with the parts they name, in the fixture's form.

    Every part a line names is kept, so a line repeated or given to the wrong part differs.
    """
    codes = {"because": {}, "missed": [], "not_checked": [], "assumes": {}}
    for line in verdict["lines"]:
        key = VERDICT_KEYS[line["kind"]]
        if key == "because":
            for part in line["parts"]:
                codes["because"].setdefault(part, []).append(line["code"])
        elif key == "assumes":
            codes["assumes"].setdefault(line["code"], []).extend(line["parts"])
        elif line["parts"]:
            # A missed limit about parts (the coupler limit) names them.
            assert key == "missed", line
            codes[key].append([line["code"], line["parts"]])
        else:
            codes[key].append(line["code"])
    codes["because"] = {part: sorted(found) for part, found in codes["because"].items()}
    codes["assumes"] = {code: sorted(parts) for code, parts in sorted(codes["assumes"].items())}
    return codes


def _tanks_without_fit(data: dict) -> list[str]:
    """The band-pass tanks the tank sizing found no trimmer for (not those with no part)."""
    tanks = data["tank_trimmers"]["tanks"]
    return [tank["name"] for tank in tanks if not tank["splits"] and tank["reason_none"] is None]


def _check_verdict(monkeypatch, capsys, argv: list[str], expected: dict) -> None:
    """The headline, each line's code and parts, and each count a build line states, as the
    cell runs (with its build, if any); the tanks without a fit against the tank sizing."""
    data = _cell_json(monkeypatch, capsys, argv)
    verdict = data["buildability"]
    assert verdict["headline"] == HEADLINE_CODES[expected["headline"]]
    assert verdict["headline_text"] == HEADLINES[verdict["headline"]]
    want = {key: value for key, value in expected.items() if key != "headline"}
    want["because"] = {part: sorted(found) for part, found in want["because"].items()}
    got = _verdict_codes(verdict)
    if "tanks_without_fit" in want:
        assert _tanks_without_fit(data) == want["tanks_without_fit"]
        got["tanks_without_fit"] = want["tanks_without_fit"]
    assert got == want
    if "--sim-build" in argv:
        [cell] = [cell for cell in _cells() if _argv(cell, IMPLEMENTED_THROUGH_PHASE) == argv]
        record = cell["expected"]["build"]["value"]
        for line in verdict["lines"]:
            if line["code"] in CASE_COUNTS:
                stated = re.findall(r"\b(\d+) of the (\d+) simulated cases", line["text"])
                count = record[CASE_COUNTS[line["code"]]]
                assert stated == [(str(count), str(record["cases"]))], line


def _check_couplers(monkeypatch, capsys, argv: list[str], expected: dict) -> None:
    """How each coupler between resonators is built: a T's arms, shunt and worst case, or the
    direct part (with what was asked), as the cell's part-level design JSON states it."""
    data = _part_level_json(monkeypatch, capsys, argv)
    rows = {row["name"]: row for row in data["components"]["coupling_capacitors"]}
    assert set(rows) == set(expected)
    for name, want in expected.items():
        row = rows[name]
        record = row["coupler_parts"]
        assert record["used"] == want["realization"], name
        assert record["asked"] == want["asked"], name
        assert _value_close(row["value_farads"] * 1e12, want["target_pf"], argv), name
        if want["realization"] == "tee":
            tee = record["tee"]
            assert tee["arm"]["value_farads"] * 1e12 == pytest.approx(want["arms_pf"]), name
            assert tee["shunt"]["value_farads"] * 1e12 == pytest.approx(want["shunt_pf"]), name
            before = tee["coupling_before_stray_farads"] * 1e12
            assert before == pytest.approx(want["before_stray_pf"], abs=1e-6), name
            stray = tee["coupling_with_stray_farads"] * 1e12
            assert stray == pytest.approx(want["with_stray_pf"], abs=1e-6), name
            assert record["worst_case_pct"] == pytest.approx(want["worst_case_pct"], abs=1e-4)
            continue
        selected = row["standard_match"]["selected"]
        if "part" in want:
            assert want["part"] is None and selected is None, name
            if "reason" in want:
                assert want["reason"] in " ".join(row["standard_match"]["warnings"]), name
        else:
            got = [part["value_farads"] * 1e12 for part in selected["components"]]
            assert got == pytest.approx(want["parts_pf"], rel=1e-12), name
            assert record["worst_case_pct"] == pytest.approx(want["worst_case_pct"], abs=1e-4)


def _check_end_coupling(monkeypatch, capsys, argv: list[str], expected: dict) -> None:
    """How each end is built: a series end's plain choice, or a tapped end's pair (each part
    and its tolerance) or no pair, and each end's external-Q worst case, as the cell's
    part-level design JSON states it."""
    data = _part_level_json(monkeypatch, capsys, argv)
    rows = {row["name"]: row for row in data["components"]["end_coupling_capacitors"]}
    assert set(rows) == set(expected["parts"])
    kinds = {data["end_coupling"]["input"], data["end_coupling"]["output"]}
    assert kinds == {expected["realization"]}
    worst: dict[str, object] = {}
    for name, want in expected["parts"].items():
        row = rows[name]
        record = row["end_parts"]
        assert record["kind"] == expected["realization"], name
        assert _value_close(row["value_farads"] * 1e12, want["target_pf"], argv), name
        worst.setdefault(record["end"], record["worst_case_pct"])
        if record["kind"] == "series":
            selected = row["standard_match"]["selected"]
            if "part" in want:
                assert want["part"] is None and selected is None, name
                assert want["reason"] in " ".join(row["standard_match"]["warnings"]), name
            else:
                got = [part["value_farads"] * 1e12 for part in selected["components"]]
                assert got == pytest.approx(want["parts_pf"], rel=1e-12), name
            continue
        pair = record["pair"]
        if "part" in want:
            assert want["part"] is None and pair is None and record["no_catalogued_pair"], name
            continue
        part = pair[record["part"]]
        assert part["value_farads"] * 1e12 == pytest.approx(want["part_pf"], rel=1e-12), name
        assert part["tolerance_farads"] * 1e12 == pytest.approx(want["tolerance_pf"], rel=1e-9)
    for end, pct in expected["worst_case_pct"].items():
        if pct is None:
            assert worst[end] is None, end
        else:
            assert worst[end] == pytest.approx(pct, abs=1e-4), end


CHECKERS = {
    "loss": _check_loss,
    "end_coupling": _check_end_coupling,
    "inductors": _check_inductors,
    "capacitors": _check_capacitors,
    "design": _check_design,
    "response_check": _check_response_check,
    "build": _check_build,
    "verdict": _check_verdict,
    "couplers": _check_couplers,
}


@pytest.mark.parametrize(("cell_id", "field"), _due())
def test_outcomes_due_by_this_phase_hold(monkeypatch, capsys, cell_id, field):
    cell = next(cell for cell in _cells() if cell["id"] == cell_id)
    assert field in CHECKERS, f"no checker for the {field} field yet"

    CHECKERS[field](
        monkeypatch,
        capsys,
        _argv(cell, IMPLEMENTED_THROUGH_PHASE),
        cell["expected"][field]["value"],
    )


def _every_inductor_has_a_part(item: dict) -> None:
    cell = next(cell for cell in _cells() if cell["id"] == item["cell"])
    field = cell["expected"]["inductors"]
    assert field["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
    assert all(inductor["default"] for inductor in field["value"].values())


def _sub_pf_series_capacitors(item: dict) -> None:
    """Every capacitor of the cell (all series parts of a high-pass T) is below 1 pF, unchosen."""
    cell = next(cell for cell in _cells() if cell["id"] == item["cell"])
    field = cell["expected"]["capacitors"]
    assert field["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
    capacitors = field["value"]["every_capacitor"]
    assert capacitors
    for want in capacitors.values():
        assert want["part"] is None and want["target_pf"] < 1


def _mask_met(item: dict) -> None:
    """Every named band-pass preset cell meets its mask (its design field)."""
    names = item["cell"] if isinstance(item["cell"], list) else [item["cell"]]
    for name in names:
        cell = next(cell for cell in _cells() if cell["id"] == name)
        field = cell["expected"]["design"]
        assert field["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
        assert field["value"]["containment"] == "mask_met", name


def _mask_met_shape_not_confirmed(item: dict) -> None:
    """Each named wide preset meets its mask, and its measured shape misses a limit."""
    _mask_met(item)
    for name in item["cell"]:
        cell = next(cell for cell in _cells() if cell["id"] == name)
        field = cell["expected"]["response_check"]
        assert field["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
        assert field["value"]["status"] == "not_confirmed", name
        assert "passband_shape" in field["value"]["failed_checks"], name


def _split_passband_reported(item: dict) -> None:
    """The named cell's build splits its passband, the nominal case among them: each split case
    is a failure of the build limits, counted once (no case is both failed and not checked),
    and the verdict reports it as a missed limit (headline 3)."""
    cell = next(cell for cell in _cells() if cell["id"] == item["cell"])
    build = cell["expected"]["build"]
    verdict = cell["expected"]["verdict"]
    assert build["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
    assert verdict["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
    assert build["value"]["split_passband_cases"] > 0 and build["value"]["nominal_split"]
    assert build["value"]["unresolved_cases"] == 0
    assert verdict["value"]["headline"] == "H3"
    assert "split_passband" in verdict["value"]["missed"]


def _loss_reported(item: dict) -> None:
    """The named band-pass's coil, at its stated minimum Q, gives more added loss than the
    loss limit, and its verdict misses the loss limit (headline 3)."""
    cell = next(cell for cell in _cells() if cell["id"] == item["cell"])
    loss = cell["expected"]["loss"]
    verdict = cell["expected"]["verdict"]
    assert loss["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
    assert verdict["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
    assert loss["value"]["scenario"]["meets_loss_limit_1_5_db"] is False
    assert verdict["value"]["headline"] == "H3"
    assert "loss_limit" in verdict["value"]["missed"]


def _tee_on_preset(item: dict) -> None:
    """The named preset band-pass builds every coupler between resonators as a capacitor T of
    catalogued parts, with every tank fitted, and so can be built with catalogued parts."""
    cell = next(cell for cell in _cells() if cell["id"] == item["cell"])
    couplers = cell["expected"]["couplers"]
    verdict = cell["expected"]["verdict"]
    assert couplers["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
    assert couplers["value"]
    assert all(want["realization"] == "tee" for want in couplers["value"].values())
    assert verdict["value"]["tanks_without_fit"] == []
    assert verdict["value"]["headline"] in ("H3", "H4", "H5")


def _tapped_ends_build(item: dict) -> None:
    """The named band-pass builds both ends as tapped pairs of catalogued parts, with every
    tank fitted, passes its response check, and so can be built with catalogued parts."""
    cell = next(cell for cell in _cells() if cell["id"] == item["cell"])
    ends = cell["expected"]["end_coupling"]
    verdict = cell["expected"]["verdict"]
    response = cell["expected"]["response_check"]
    assert ends["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
    assert ends["value"]["realization"] == "tapped"
    assert all("part_pf" in want for want in ends["value"]["parts"].values())
    assert response["value"]["status"] == "validated"
    assert verdict["value"]["tanks_without_fit"] == []
    assert verdict["value"]["headline"] in ("H3", "H4", "H5")


def _adjustable_meets_z(item: dict):
    """The named cell, built with its adjustable option, has a nonempty set of cases whose
    trimmers all reach their settings, and every one of them meets Z (spec section 13), as an
    independent Z measures it (``tests/adjustable_cell_definitions.py``)."""
    from tests.adjustable_cell_definitions import MET, adjustable_run

    cell = next(cell for cell in _cells() if cell["id"] == item["cell"])
    run = adjustable_run(_argv(cell, IMPLEMENTED_THROUGH_PHASE), item["extra_argv"])
    assert run.reachable
    assert [case.case_id for case in run.reachable if case.status != MET] == []
    return run


def _knobs_in_every_case(run, role: str, names: set[str]) -> None:
    """Every named trimmer of ``role`` is set in the build and in each case's retuning, so no
    case passes without the adjustment it is named after."""
    build = run.outcome.build_analysis
    nominal = {s.tank for s in build.nominal_realization.trimmer_settings if s.role == role}
    assert nominal == names
    for case in build.cases:
        assert case.tuning is not None, case.case_id
        assert {s.tank for s in case.tuning.settings if s.role == role} == names, case.case_id


def _adjustable_tee_success(item: dict) -> None:
    """S3: every coupler between resonators is an adjustable T whose trimmer is set in the
    build and in every case, each reaching its setting in the reachable cases, and the cell
    meets Z."""
    run = _adjustable_meets_z(item)
    couplers = run.outcome.parts.couplers
    assert couplers and all(coupler.kind == "adjustable-tee" for coupler in couplers.values())
    _knobs_in_every_case(run, "coupling", set(couplers))
    for case, ok in zip(run.outcome.build_analysis.cases, run.reached):
        if ok:
            assert all(s.in_range for s in case.tuning.settings if s.role == "coupling")
    assert item["cell"] in _fixture()["limited_cells"]["coupling_limited"]


def _adjustable_end_success(item: dict) -> None:
    """S4: both ends are adjustable tapped ends, every end trimmer reaches its setting in every
    reachable case (so X_end is met: the external Q is the calculated design's), and the
    end-limited cell meets Z."""
    run = _adjustable_meets_z(item)
    ends = run.outcome.parts.ends
    assert set(ends) == {"CIN", "COUT"}
    assert all(end.adjustable is not None for end in ends.values())
    assert all(end.worst_case == 0 for end in ends.values())
    _knobs_in_every_case(run, "end", set(ends))
    for case, ok in zip(run.outcome.build_analysis.cases, run.reached):
        if ok:
            assert all(s.in_range for s in case.tuning.settings if s.role == "end"), case.case_id
    assert item["cell"] in _fixture()["limited_cells"]["end_limited"]


def _final_argv(cell_id: str) -> list[str]:
    [cell] = [cell for cell in _cells() if cell["id"] == cell_id]
    return _argv(cell, IMPLEMENTED_THROUGH_PHASE)


def _has_direct_part_or_reason(row: dict) -> None:
    """A plain (direct or series) part: catalogued, or no part with the reason it has none."""
    match = row["standard_match"]
    if match["selected"] is None:
        assert match["warnings"], row["name"]
    else:
        assert match["selected"]["components"], row["name"]


BANDPASS_CELLS = [cell["id"] for cell in _cells() if cell["commands"][-1]["argv"][0] == "bp"]


@pytest.mark.parametrize("cell_id", BANDPASS_CELLS)
def test_c2_every_bandpass_coupler_shows_catalogued_parts_or_names_the_failed_limit(
    monkeypatch, capsys, cell_id
):
    """Spec C2: every coupler, between resonators and at the ends, is built from catalogued
    parts or says which limit left it without one; the table never prints a bare "Use: none"."""
    argv = _part_level(_final_argv(cell_id))
    data = _part_level_json(monkeypatch, capsys, argv)
    couplers = data["components"]["coupling_capacitors"]
    ends = data["components"]["end_coupling_capacitors"]
    assert couplers and ends
    for row in couplers:
        record = row["coupler_parts"]
        if record["used"] == "tee":
            tee = record["tee"]
            assert tee["arm"]["value_farads"] >= 1e-12, row["name"]
            assert tee["shunt"]["value_farads"] >= 1e-12, row["name"]
        else:
            assert record["used"] == "direct", row["name"]
            _has_direct_part_or_reason(row)
    unpaired = set()
    for row in ends:
        record = row["end_parts"]
        if record["kind"] == "tapped":
            if record["pair"] is None:
                assert record["no_catalogued_pair"], row["name"]
                unpaired.add(row["name"])
        else:
            assert record["kind"] == "series", row["name"]
            _has_direct_part_or_reason(row)
    if unpaired:
        named = {
            part
            for line in data["buildability"]["lines"]
            if line["code"] == "no_tapped_pair"
            for part in line["parts"]
        }
        assert unpaired <= named
    uses = _use_rows(cli_full_report(monkeypatch, capsys, *argv))
    for row in (*couplers, *ends):
        # Each coupler's own row: a part, or "none" with the reason in brackets.
        use = uses.get(row["name"], "")
        assert use, row["name"]
        assert use != "none" and (not use.startswith("none") or "(" in use), (row["name"], use)


def _use_rows(table: str) -> dict[str, str]:
    """Each component's ``Use:`` value in the table, keyed by the name of its row."""
    lines = table.splitlines()
    rows = {}
    for index, line in enumerate(lines[:-1]):
        named = re.match(r"^(\S+) calculated ", line)
        following = lines[index + 1]
        if named and following.startswith("  Use:"):
            rows[named.group(1)] = following.split("Use:", 1)[1].strip()
    return rows


@pytest.mark.parametrize("cell_id", [cell["id"] for cell in _cells()])
def test_c7_every_inductor_gets_a_suggestion_or_the_failed_limit(monkeypatch, capsys, cell_id):
    """Spec C7: each kind lists a part for each inductor or states the limit that failed."""
    data = _part_level_json(monkeypatch, capsys, _part_level(_final_argv(cell_id)))
    inductors = data["components"]["inductors"]
    assert inductors
    for inductor in inductors:
        kinds = inductor["inductor_suggestions"]["kinds"]
        assert [kind["kind"] for kind in kinds] == list(INDUCTOR_KINDS), inductor["name"]
        for kind in kinds:
            if kind["suggestions"]:
                continue
            # The reason states the limit that failed: with its figures (a rated frequency
            # range, a catalogue's range, an allowance), or the toroid screen's whole-turn
            # and winding-fit limits; never a bare word.
            reason = kind["reason_none"] or ""
            stated = _STATED_LIMIT.search(reason) or reason in _TOROID_LIMITS
            assert stated, (inductor["name"], kind["kind"], reason)


_STATED_LIMIT = re.compile(r"\d(?:\.\d+)?\s?(?:[kMG]Hz|[nµu]H|%)")
_TOROID_LIMITS = {
    toroid_selection.no_suitable_core_reason(frozenset(rejected))
    for rejected in (
        {toroid_selection._MISSES_INDUCTANCE},
        {toroid_selection._MISSES_FIT},
        {toroid_selection._MISSES_INDUCTANCE, toroid_selection._MISSES_FIT},
    )
}


# Named outcomes (spec section 19): each is its own test, named after its feature, so a
# regression names the feature. Each asserts the fixture's fields that the outcome rests on and
# runs the cell again to assert the feature itself. An honest fallback (a direct part where a T
# was asked, a series end, a part kept without a tank fit) never counts as a success.


def _named_item(outcome: str) -> dict:
    [item] = [item for item in _named() if item["id"] == outcome]
    assert item["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE
    return item


def _named_argv(name: str) -> list[str]:
    [cell] = [cell for cell in _cells() if cell["id"] == name]
    return _argv(cell, IMPLEMENTED_THROUGH_PHASE)


def _named_names(item: dict) -> list[str]:
    return item["cell"] if isinstance(item["cell"], list) else [item["cell"]]


def _every_tank_fitted(data: dict) -> None:
    tanks = data["tank_trimmers"]["tanks"]
    assert tanks and all(tank["splits"] for tank in tanks), [tank["name"] for tank in tanks]


def test_s1_a_preset_bandpass_builds_its_couplers_as_capacitor_tees(monkeypatch, capsys):
    item = _named_item("S1")
    _tee_on_preset(item)
    data = _part_level_json(monkeypatch, capsys, _named_argv(item["cell"]))
    records = [row["coupler_parts"] for row in data["components"]["coupling_capacitors"]]
    assert records
    for record in records:
        assert (record["mode"], record["asked"], record["used"]) == ("auto", "tee", "tee")
        assert record["fallback_tanks"] == [] and record["tanks_beside_fit"]
        assert not record["kept_as_asked_without_fit"]
        # Catalogued parts of 1 pF or more.
        assert record["tee"]["arm"]["value_farads"] >= 1e-12
        assert record["tee"]["shunt"]["value_farads"] >= 1e-12
    _every_tank_fitted(data)
    assert data["buildability"]["headline"] != CANNOT_BE_BUILT


def test_s2_tapped_ends_build_the_430_to_440_mhz_bandpass(monkeypatch, capsys):
    item = _named_item("S2")
    _tapped_ends_build(item)
    data = _part_level_json(monkeypatch, capsys, _named_argv(item["cell"]))
    ends = data["end_coupling"]
    assert (ends["requested"], ends["input"], ends["output"]) == ("auto", "tapped", "tapped")
    rows = data["components"]["end_coupling_capacitors"]
    assert len(rows) == 4
    for row in rows:
        record = row["end_parts"]
        assert record["kind"] == "tapped" and record["pair"] is not None, row["name"]
        assert not record["no_catalogued_pair"] and record["tank_beside_fits"], row["name"]
        assert not record["kept_without_fit"], row["name"]
    assert data["response_validation_status"] == "validated"
    _every_tank_fitted(data)
    assert data["buildability"]["headline"] != CANNOT_BE_BUILT


def test_s3_adjustable_tees_meet_z_on_r1_over_a_nonempty_reachable_set():
    _adjustable_tee_success(_named_item("S3"))


def test_s4_adjustable_tapped_ends_meet_z_on_an_end_limited_cell():
    _adjustable_end_success(_named_item("S4"))


def _mask_met_live(monkeypatch, capsys, name: str) -> dict:
    """The cell's preset design meets its mask: the lowest gain over the whole mask is at least
    the reference less the passband limit, within 0.001 dB (spec C10)."""
    data = _part_level_json(monkeypatch, capsys, _named_argv(name))
    preset = data["band_preset"]
    assert preset["containment"]["status"] == "mask_met", name
    assert preset["containment"]["min_gain_db"] >= -preset["passband_limit_db"] - 1e-3, name
    return data


def test_s5_the_2m_preset_bandpass_meets_its_mask(monkeypatch, capsys):
    item = _named_item("S5")
    _mask_met(item)
    _mask_met_live(monkeypatch, capsys, item["cell"])


def test_s6_the_160m_and_80m_preset_bandpasses_meet_their_masks_with_shape_as_found(
    monkeypatch, capsys
):
    item = _named_item("S6")
    _mask_met(item)
    for name in _named_names(item):
        data = _mask_met_live(monkeypatch, capsys, name)
        # The shape is reported as the response check finds it; it is never claimed confirmed
        # without a circuit that shows it (the fixture's response check, from its oracle).
        [cell] = [cell for cell in _cells() if cell["id"] == name]
        want = cell["expected"]["response_check"]["value"]
        assert data["response_validation_status"] == want["status"], name
        assert data["synthesis_validation"]["failed_checks"] == want["failed_checks"], name


def test_f1_the_70_mhz_1pct_bandpass_is_diagnosed_by_its_loss(monkeypatch, capsys):
    item = _named_item("F1")
    _loss_reported(item)
    data = _part_level_json(monkeypatch, capsys, _named_argv(item["cell"]))
    [row] = data["stated_q_loss"]
    assert row["status"] == "evaluated" and row["added_center_loss_db"] > 1.5
    verdict = data["buildability"]
    assert verdict["headline"] == MISSES_A_LIMIT
    assert "loss_limit" in [
        line["code"] for line in verdict["lines"] if line["kind"] == "missed_limit"
    ]


def test_f2_the_450_mhz_ninth_order_pi_highpass_has_a_part_for_every_inductor(monkeypatch, capsys):
    """F2 expected an inductor-coverage diagnosis unless the evidence gate qualified parts; it
    qualified a part for every inductor, so no inductor is a cause of the verdict."""
    item = _named_item("F2")
    _every_inductor_has_a_part(item)
    data = _part_level_json(monkeypatch, capsys, _named_argv(item["cell"]))
    inductors = data["components"]["inductors"]
    assert inductors
    for inductor in inductors:
        assert inductor["inductor_suggestions"]["best"] is not None, inductor["name"]
    codes = {line["code"] for line in data["buildability"]["lines"]}
    assert "no_inductor" not in codes


def test_f3_the_450_mhz_t_highpass_at_200_ohm_is_diagnosed_by_its_sub_pf_series_capacitors(
    monkeypatch, capsys
):
    item = _named_item("F3")
    _sub_pf_series_capacitors(item)
    data = _part_level_json(monkeypatch, capsys, _named_argv(item["cell"]))
    capacitors = data["components"]["capacitors"]
    assert capacitors
    verdict = data["buildability"]
    assert verdict["headline"] == CANNOT_BE_BUILT
    causes = {
        part: line["code"]
        for line in verdict["lines"]
        if line["kind"] == "because"
        for part in line["parts"]
    }
    for capacitor in capacitors:
        name = capacitor["name"]
        assert capacitor["value_farads"] < 1e-12 and capacitor["standard_match"]["selected"] is None
        assert causes[name] in ("below_one_pf", "below_smallest_sourced"), name


def test_f4_the_450_mhz_ninth_order_t_highpass_build_fails_z_with_split_passbands(
    monkeypatch, capsys
):
    item = _named_item("F4")
    _split_passband_reported(item)
    data = _cell_json(monkeypatch, capsys, _named_argv(item["cell"]))
    limits = data["tolerance_analysis"]["build_limits"]
    assert limits["failure_cases"]["split_passband"] > 0
    nominal = data["tolerance_analysis"]["cases"][0]
    assert nominal["case_id"] == "nominal" and "split_passband" in nominal["limits"]["failures"]
    verdict = data["buildability"]
    assert verdict["headline"] == MISSES_A_LIMIT
    missed = [line["code"] for line in verdict["lines"] if line["kind"] == "missed_limit"]
    assert "split_passband" in missed


def test_f5_wide_presets_report_mask_met_and_shape_not_confirmed(monkeypatch, capsys):
    from filter_lib.bandpass.response_check_text import PASSBAND_SHAPE_TEXT
    from filter_lib.shared.band_presets import MASK_MET_TEXT

    item = _named_item("F5")
    _mask_met_shape_not_confirmed(item)
    shape_text = PASSBAND_SHAPE_TEXT.split(":")[0]
    for name in _named_names(item):
        _mask_met_live(monkeypatch, capsys, name)
        table = cli_stdout(monkeypatch, capsys, *_part_level(_named_argv(name)))
        assert f"Mask Check:          {MASK_MET_TEXT}\n" in table, name
        [shape] = [line for line in table.splitlines() if line.startswith("Shape Check:")]
        assert shape.split(None, 2)[2].lower().startswith(shape_text), name


NAMED_TESTS = {
    "S1": test_s1_a_preset_bandpass_builds_its_couplers_as_capacitor_tees,
    "S2": test_s2_tapped_ends_build_the_430_to_440_mhz_bandpass,
    "S3": test_s3_adjustable_tees_meet_z_on_r1_over_a_nonempty_reachable_set,
    "S4": test_s4_adjustable_tapped_ends_meet_z_on_an_end_limited_cell,
    "S5": test_s5_the_2m_preset_bandpass_meets_its_mask,
    "S6": test_s6_the_160m_and_80m_preset_bandpasses_meet_their_masks_with_shape_as_found,
    "F1": test_f1_the_70_mhz_1pct_bandpass_is_diagnosed_by_its_loss,
    "F2": test_f2_the_450_mhz_ninth_order_pi_highpass_has_a_part_for_every_inductor,
    "F3": test_f3_the_450_mhz_t_highpass_at_200_ohm_is_diagnosed_by_its_sub_pf_series_capacitors,
    "F4": test_f4_the_450_mhz_ninth_order_t_highpass_build_fails_z_with_split_passbands,
    "F5": test_f5_wide_presets_report_mask_met_and_shape_not_confirmed,
}


def test_every_named_outcome_has_its_own_test():
    assert list(NAMED_TESTS) == [item["id"] for item in _named()]
    for item in _named():
        assert item["holds_from_phase"] <= IMPLEMENTED_THROUGH_PHASE, item["id"]
