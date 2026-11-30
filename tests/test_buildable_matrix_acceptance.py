"""The buildable VHF/UHF acceptance matrix, asserted phase by phase from its committed outcomes.

``tests/fixtures/buildable_matrix_expectations.json`` holds one record per matrix cell. Each
outcome field is either a value with the phase from which it holds, or the phase at whose
start it is fixed. ``IMPLEMENTED_THROUGH_PHASE`` is how far the features exist: every field
that holds by then is asserted, and a field still waiting to be fixed must belong to a later
phase. Each phase raises the constant, fixes its own fields before its code runs, and adds the
checker for any field kind it makes due.

The cells themselves are rebuilt here from the matrix of the spec (section 19), so a cell or a
command that goes missing from the fixture fails the test.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from filter_lib.shared.srf_screen import DESIGN_ALLOWANCE_PCT, DRIFT_ALLOWANCE_PCT
from tests.cli_parity_helpers import cli_stdout

# A band-pass preset's values come from a calibration, so a value is compared with the
# oracle's within this relative tolerance (both calibrations converge far tighter).
CALIBRATED_REL = 1e-6

IMPLEMENTED_THROUGH_PHASE = 5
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
    "S4": (None, None),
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
    ("hf-stress-forced", "capacitors"): 2,
    ("hf-stress-forced", "couplers"): 7,
    ("hf-stress-forced", "end_coupling"): 8,
    ("hf-stress-forced", "verdict"): 6,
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


def test_the_outcomes_the_evidence_decided_stay_fixed():
    cells = {cell["id"]: cell for cell in _cells()}
    for cell in cells.values():
        if cell["group"] in HAND_ENTERED_GROUPS:
            field = cell["expected"]["inductors"]
            assert field.get("holds_from_phase") == 3 and "value" in field, cell["id"]
    for (cell, name), phase in EVIDENCE_VALUES.items():
        field = cells[cell]["expected"][name]
        assert field.get("holds_from_phase") == phase and "value" in field, (cell, name)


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


CHECKERS = {
    "inductors": _check_inductors,
    "capacitors": _check_capacitors,
    "design": _check_design,
    "response_check": _check_response_check,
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


# Named outcomes that hold through a cell's own fields; the rest get checkers in their phases.
NAMED_CHECKERS = {
    "F2": _every_inductor_has_a_part,
    "F3": _sub_pf_series_capacitors,
    "F5": _mask_met_shape_not_confirmed,
    "S5": _mask_met,
    "S6": _mask_met,
}


@pytest.mark.parametrize(
    "outcome",
    [
        item["id"]
        for item in _named()
        if item.get("holds_from_phase", LAST_PHASE + 1) <= IMPLEMENTED_THROUGH_PHASE
    ],
)
def test_named_outcomes_due_by_this_phase_hold(outcome):
    item = next(item for item in _named() if item["id"] == outcome)
    assert outcome in NAMED_CHECKERS, f"no checker for {outcome} yet"

    NAMED_CHECKERS[outcome](item)
