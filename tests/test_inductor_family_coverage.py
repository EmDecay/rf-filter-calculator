"""The packaged catalog reproduces the inductor-family evidence, design by design.

``tests/fixtures/inductor_family_screen_results.json`` records how every orderable variant of
the evidence rows screens for every distinct target and check window of the acceptance matrix
(3.741 to 523.886 nH) and of the preset ladder windows. It was written by an independent exact
screen (``tests/inductor_screen_oracle.py``) before the rows were packaged. Here the product's
own screen and ranking must give the same result for every variant, every design must ask for
exactly those targets and windows, and each kind's first part and the default pick must be the
recorded ones, so an air coil displaces a chip exactly where the evidence says it does.

The preset windows are also derived here from the band edges, independently of the commands
the fixture records, so the screen is proven on the windows presets will use.
"""

from __future__ import annotations

import json
import math
import shlex
from fractions import Fraction
from functools import cache
from pathlib import Path

import pytest

from filter_lib.shared.chip_inductor_data import catalog_parts
from filter_lib.shared.chip_selection import (
    qualifying_parts,
    screen_catalog_part,
    suggest_catalog_parts,
)
from filter_lib.shared.srf_screen import (
    LIMIT_ALLOWANCE,
    LIMIT_DRIFT,
    CheckWindow,
    _inward,
    check_window,
)
from tests.cli_parity_helpers import cli_stdout

RESULTS = Path(__file__).parent / "fixtures" / "inductor_family_screen_results.json"
KINDS = ("air-coil", "chip")
CODE_NAMES = {"A": "allowance", "B": "allowance+drift", "D": "drift", "S": "srf_reached"}


@cache
def _results() -> dict:
    return json.loads(RESULTS.read_text(encoding="utf-8"))


def _targets() -> list[dict]:
    return _results()["targets"]


def _code(screen) -> str:
    """The fixture's one-letter class of a product screen result."""
    if screen.passed:
        return "P"
    if screen.worst_case_pct is None:
        return "S"
    return {
        frozenset({LIMIT_ALLOWANCE}): "A",
        frozenset({LIMIT_DRIFT}): "D",
        frozenset({LIMIT_ALLOWANCE, LIMIT_DRIFT}): "B",
    }[screen.failed_limits]


def _window(record: dict) -> CheckWindow:
    low, high = record["window_hz"]
    return CheckWindow(low, high)


def test_the_catalog_screens_exactly_the_variants_the_evidence_screened():
    for kind in KINDS:
        assert set(_results()["variants"][kind]) == {
            part.part_number for part in catalog_parts(kind)
        }


@pytest.mark.parametrize("index", range(88))
def test_the_product_screen_reproduces_every_variant_result(index):
    record = _targets()[index]
    target = float(record["target_h"])
    window = _window(record)
    for kind in KINDS:
        by_number = {part.part_number: part for part in catalog_parts(kind)}
        listed = _results()["variants"][kind]
        screens = [screen_catalog_part(target, window, by_number[number]) for number in listed]
        assert "".join(_code(screen) for screen in screens) == record[kind]["classes"], kind
        passing = []
        for item in qualifying_parts(kind, target, window):
            screen = item.screen
            low, high = screen.allowance_range_hz
            passing.append(
                [
                    item.part.part_number,
                    *(round(value, 4) for value in screen.worst_case_pct),
                    *(round(value * 100, 4) for value in screen.drift_at_ends),
                    _inward(low, "ROUND_CEILING") if low else 0.0,
                    _inward(high, "ROUND_FLOOR"),
                ]
            )
        assert passing == record[kind]["passing"], kind
        counts: dict[str, int] = {}
        for screen in screens:
            code = _code(screen)
            if code != "P":
                counts[CODE_NAMES[code]] = counts.get(CODE_NAMES[code], 0) + 1
        assert dict(sorted(counts.items())) == record[kind]["rejected"], kind


def _commands() -> list[str]:
    return sorted({record["command"] for record in _targets()})


@cache
def _records_by_command() -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = {}
    for record in _targets():
        grouped.setdefault(record["command"], []).append(record)
    return grouped


def _inductor_rows(document: dict) -> dict[str, dict]:
    return {row["name"]: row for row in document["components"]["inductors"]}


@pytest.mark.parametrize("command", _commands())
def test_every_design_shows_the_recorded_picks(monkeypatch, capsys, command):
    argv = shlex.split(command)[1:]
    document = json.loads(cli_stdout(monkeypatch, capsys, *argv, "--format", "json"))
    rows = _inductor_rows(document)
    for record in _records_by_command()[command]:
        for name in record["inductors"]:
            row = rows[name]
            # Mirror-image inductors (L1 and L5) can differ in their last bits; the record
            # screened the first one's value.
            assert row["value_henries"] == pytest.approx(float(record["target_h"]), rel=1e-12)
            suggestions = row["inductor_suggestions"]
            kinds = {group["kind"]: group for group in suggestions["kinds"]}
            toroids = kinds["toroid"]["suggestions"]
            assert (toroids[0]["part_name"] if toroids else None) == record["toroid"], name
            default = record["toroid"]
            for kind in KINDS:
                shown = kinds[kind]["suggestions"]
                passing = record[kind]["passing"]
                assert [item["part_name"] for item in shown] == [item[0] for item in passing[:3]], (
                    command,
                    name,
                    kind,
                )
                for item in shown:
                    assert item["build"]["check_window_hz"] == record["window_hz"], name
                default = default or (passing[0][0] if passing else None)
            # The default pick (the build's and the tank sizing's) is the first kind with
            # a part in the fixed order toroid, air coil, chip: an air coil that qualifies
            # comes before the chip.
            best = suggestions["best"]
            if default is None:
                assert best is None, (command, name)
            else:
                picked = kinds[best["kind"]]["suggestions"][best["rank"] - 1]
                assert picked["part_name"] == default, (command, name)


def test_a_catalog_air_coil_displaces_the_chip_where_both_qualify():
    displaced = {
        record["design"]
        for record in _targets()
        if record["set"] == "hand-entered"
        and not record["toroid"]
        and record["air-coil"]["passing"]
        and record["chip"]["passing"]
    }

    # The evidence page names these designs (Coverage of the hand-entered matrix designs).
    assert {
        "bp-144.0-145.5",
        "bp-222.0-223.0",
        "bp-430-440",
        "bp-432-434",
        "r1",
        "r3",
    } <= displaced


# Band edges (MHz) of the presets the preview checks, from the band-edge appendix, and the
# mask they give: each edge moved out by 10 % of the band's width.
BANDS = {"2m": (144.0, 148.0), "70cm": (420.0, 450.0), "6m": (50.0, 54.0)}


def _mask(band: str) -> tuple[Fraction, Fraction]:
    low, high = (Fraction(str(value)) for value in BANDS[band])
    pad = (high - low) / 10
    return (low - pad) * 10**6, (high + pad) * 10**6


def _butterworth_half_db_ratio(order: int) -> float:
    """``x`` with the -0.5 dB point at ``x × f_c``: ``(10^(0.5/10) - 1)^(1/(2n))``."""
    return (10 ** (0.5 / 10) - 1) ** (1 / (2 * order))


@pytest.mark.parametrize(
    ("design", "category", "cutoff_hz"),
    [
        # Chebyshev puts its ripple edge on the padded mask edge.
        ("2m-ch-lp", "lowpass", float(_mask("2m")[1])),
        ("2m-ch-hp", "highpass", float(_mask("2m")[0])),
        ("6m-ch-hp", "highpass", float(_mask("6m")[0])),
        ("70cm-ch-lp", "lowpass", float(_mask("70cm")[1])),
        # Butterworth puts its -0.5 dB point there.
        ("2m-bw-lp", "lowpass", float(_mask("2m")[1]) / _butterworth_half_db_ratio(5)),
        ("2m-bw-hp", "highpass", float(_mask("2m")[0]) * _butterworth_half_db_ratio(5)),
        ("70cm-bw-lp", "lowpass", float(_mask("70cm")[1]) / _butterworth_half_db_ratio(5)),
    ],
)
def test_the_preset_windows_follow_from_the_band_edges(design, category, cutoff_hz):
    window = check_window({"freq_hz": cutoff_hz}, category)
    [record, *_] = [item for item in _targets() if item["design"] == design]

    assert [window.low_hz, window.high_hz] == pytest.approx(record["window_hz"], rel=1e-12)
    if design == "70cm-bw-lp":
        # The spec's example: a 70cm Butterworth low-pass at n = 5 is checked from DC to
        # 559.06 MHz.
        assert window.low_hz == 0.0
        assert round(window.high_hz / 1e6, 2) == 559.06
        assert window.describe() == "DC to 559.1 MHz"


@pytest.mark.parametrize(
    ("design", "category", "edge", "ratio"),
    [
        # Bessel uses the order's own -0.5 dB point, read from the n = 5 circuit (rounded
        # to five digits on the evidence page).
        ("2m-bs-lp", "lowpass", 1, 0.41759),
        ("2m-bs-hp", "highpass", 0, 2.3947),
    ],
)
def test_the_bessel_preset_windows_follow_from_the_band_edges(design, category, edge, ratio):
    cutoff = float(_mask("2m")[edge]) / ratio
    window = check_window({"freq_hz": cutoff}, category)
    [record, *_] = [item for item in _targets() if item["design"] == design]

    assert [window.low_hz, window.high_hz] == pytest.approx(record["window_hz"], rel=2e-5)


def test_the_high_pass_window_ends_at_twice_the_cutoff():
    for record in _targets():
        low, high = record["window_hz"]
        if low:
            assert math.isclose(high, 2 * low, rel_tol=1e-15), record["design"]


def test_a_part_within_its_allowances_at_one_frequency_only_is_offered():
    # 0906-2KLC (1.65 nH ±10 % at 800 MHz) for 1.65 nH: at its test frequency it has no drift
    # and reaches exactly +10 %, so it is within both allowances there and nowhere else.
    window = CheckWindow(800e6, 800e6)
    suggestions = suggest_catalog_parts("air-coil", 1.65e-9, window).suggestions
    [coil] = [item for item in suggestions if item.part_name == "0906-2KLC"]

    assert coil.allowance_range_hz == (800e6, 800e6)
    assert coil.error_budget.worst_case_pct[1] == 10.0
