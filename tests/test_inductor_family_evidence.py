"""The inductor-family evidence appendix, its screen results and the matrix expectations agree.

``docs/component-data-sources-inductor-families.md`` records the catalog rows that the
packaged catalog holds beside the main page's; ``tests/fixtures/inductor_family_screen_results.json``
records how every variant screens over the acceptance designs. The results are recomputed here
with an independent exact screen (``tests/inductor_screen_oracle.py``), and the appendix tables
and the expected picks of the acceptance matrix are checked against them. The product's own
screen must reproduce the same results (``tests/test_inductor_family_coverage.py``).
"""

from __future__ import annotations

import json
import re
from fractions import Fraction
from functools import cache
from pathlib import Path

import pytest

from tests import inductor_screen_oracle as oracle

ROOT = Path(__file__).resolve().parents[1]
APPENDIX = ROOT / "docs" / "component-data-sources-inductor-families.md"
MAIN_PAGE = ROOT / "docs" / "component-data-sources.md"
RESULTS = ROOT / "tests" / "fixtures" / "inductor_family_screen_results.json"
MATRIX = ROOT / "tests" / "fixtures" / "buildable_matrix_expectations.json"
CATALOG = ROOT / "filter_lib" / "shared" / "chip_inductor_data.json"
KINDS = ("air-coil", "chip")
CODE_NAMES = {"A": "allowance", "B": "allowance+drift", "D": "drift", "S": "srf_reached"}
_DECIMAL = r"\d+(?:\.\d+)?"
_CODE = rf"[A-Z] {_DECIMAL} (?:%|nH)"
# The appendix row grammar: decimal values, unit-tagged tolerance codes.
_ROW = re.compile(
    rf"^\| (?P<part>[^ |_]+_[^ |_]*) \| (?P<l>{_DECIMAL}) nH at (?P<fm>{_DECIMAL}) MHz \| "
    rf"(?P<codes>{_CODE}(?:, {_CODE})*) \| (?P<srf>{_DECIMAL}) MHz \| "
    rf"(?P<q>\d+) at (?P<qf>{_DECIMAL}) MHz \| \[(?P<source>[A-Z0-9-]+)\] "
    r"p\. (?P<pages>\d+(?:, \d+)*) \|$"
)
_SOURCE = re.compile(r"^\| (?P<id>[A-Z0-9-]+) \| [^|]+ \| [^|]+ \| \S+ \| [0-9a-f]{64} \|$")
_PREVIEW_LABEL = re.compile(
    r"^`(?P<band>[^`]+)` (?P<typ>LP|HP) (?P<family>Chebyshev 0\.1 dB|Butterworth|Bessel) "
    r"n = (?P<order>\d+)$"
)
_PREVIEW_ENTRY = re.compile(r"^(?P<names>L\d+(?:, L\d+)*) [\d.]+ nH: (?P<pick>\S+)")
SECTIONS = {"### Chip inductors": "chip", "### Air-core coils": "air-coil"}
FAMILIES = {"Chebyshev 0.1 dB": "ch", "Butterworth": "bw", "Bessel": "bs"}


def _lines() -> list[str]:
    return APPENDIX.read_text(encoding="utf-8").splitlines()


def _rows() -> list[dict]:
    rows, kind = [], None
    for line in _lines():
        if line.startswith("#"):
            kind = SECTIONS.get(line)
        elif kind and line.startswith("| ") and not line.startswith(("| Part", "|---")):
            match = _ROW.match(line)
            assert match, line
            rows.append({**match.groupdict(), "kind": kind})
    return rows


@cache
def _variants() -> dict[str, oracle.Variant]:
    """Every orderable variant of the appendix rows and of the packaged catalog."""
    variants = {}
    for row in _rows():
        for code in row["codes"].split(", "):
            letter, value, unit = code.split(" ")
            part = row["part"].replace("_", letter, 1)
            variants[part] = oracle.variant(
                part, row["kind"], row["l"], row["fm"], row["srf"], value, unit
            )
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    units = {"pct": "%", "nh": "nH"}
    for row in catalog["parts"]:
        family = catalog["families"][row["family"]]
        for letter in row["tolerance_codes"]:
            part = row["part_number"].replace("_", letter, 1)
            code = family["tolerance_codes"][letter]
            item = oracle.variant(
                part,
                family["kind"],
                row["inductance_nh"],
                row["test_frequency_mhz"],
                row["srf_min_mhz"],
                code["value"],
                units[code["unit"]],
            )
            # A packaged variant is the documented one, where the appendix documents it.
            assert variants.setdefault(part, item) == item, part
    return variants


@cache
def _results() -> dict:
    return json.loads(RESULTS.read_text(encoding="utf-8"))


def _source_ids(page: Path) -> set[str]:
    return {
        match["id"]
        for line in page.read_text(encoding="utf-8").splitlines()
        if (match := _SOURCE.match(line))
    }


def _default(record: dict) -> str | None:
    """The first kind with a part in the fixed order (toroid, air coil, chip)."""
    if record["toroid"]:
        return record["toroid"]
    for kind in KINDS:
        if record[kind]["passing"]:
            return record[kind]["passing"][0][0]
    return None


def _table(header: str) -> list[list[str]]:
    lines = _lines()
    start = lines.index(header) + 2
    rows = []
    while start < len(lines) and lines[start].startswith("| "):
        rows.append([cell.strip() for cell in lines[start].strip().strip("|").split(" | ")])
        start += 1
    return rows


def test_every_appendix_row_follows_the_row_grammar():
    rows = _rows()

    assert sum(row["kind"] == "chip" for row in rows) == 192
    assert sum(row["kind"] == "air-coil" for row in rows) == 49
    assert len({row["part"] for row in rows}) == len(rows)
    for row in rows:
        letters = [code[0] for code in row["codes"].split(", ")]
        assert letters == sorted(set(letters)), row["part"]
        assert float(row["fm"]) < float(row["srf"]), row["part"]


def test_every_cited_source_is_in_a_source_index():
    indexed = _source_ids(APPENDIX) | _source_ids(MAIN_PAGE)

    assert {row["source"] for row in _rows()} <= indexed


def test_the_results_screen_exactly_the_documented_variants():
    known = _variants()

    for kind in KINDS:
        listed = _results()["variants"][kind]
        assert len(listed) == len(set(listed))
        assert set(listed) == {part for part, item in known.items() if item.kind == kind}


@pytest.mark.parametrize("index", range(88))
def test_every_variant_result_matches_an_independent_screen(index):
    record = _results()["targets"][index]
    target = Fraction(record["target_h"])
    low, high = (Fraction(repr(float(value))) for value in record["window_hz"])
    assert round(float(target) * 1e9, 6) == record["target_nh"]
    for kind in KINDS:
        listed = _results()["variants"][kind]
        outcomes = [oracle.screen(_variants()[part], target, low, high) for part in listed]
        assert record[kind]["classes"] == "".join(outcome.code for outcome in outcomes)
        passing = sorted(
            (
                (max(abs(value) for value in outcome.worst_pct), part, outcome)
                for part, outcome in zip(listed, outcomes, strict=True)
                if outcome.code == "P"
            ),
            key=lambda item: item[:2],
        )
        expected = []
        for _rank, part, outcome in passing:
            figures = [round(value, 4) for value in (*outcome.worst_pct, *outcome.drift_pct)]
            expected.append([part, *figures, *oracle.qualified_range(_variants()[part], target)])
        assert record[kind]["passing"] == expected
        counts: dict[str, int] = {}
        for outcome in outcomes:
            if outcome.code != "P":
                counts[CODE_NAMES[outcome.code]] = counts.get(CODE_NAMES[outcome.code], 0) + 1
        assert record[kind]["rejected"] == dict(sorted(counts.items()))


def test_the_coverage_table_states_the_results():
    records = {
        (item["design"], tuple(item["inductors"])): item
        for item in _results()["targets"]
        if item["set"] == "hand-entered"
    }
    rows = _table(
        "| Design | Inductor (target) | Window | Toroid | Air coil (count) | Chip (count) | "
        "Default pick |"
    )

    assert len(rows) == len(records)
    for design, inductors, _window, toroid, air, chip, default in rows:
        record = records[(design, tuple(inductors.split(" (")[0].split(", ")))]
        assert toroid == (record["toroid"] or "none"), design
        for text, kind in ((air, "air-coil"), (chip, "chip")):
            passing = record[kind]["passing"]
            if passing:
                assert text.startswith(f"{passing[0][0]} ({len(passing)}),"), (design, kind)
            else:
                assert text.startswith("none:"), (design, kind)
        assert default.split(" (")[0] == (_default(record) or "none"), design


def test_the_preset_preview_states_the_results():
    records = {
        (item["design"], tuple(item["inductors"])): item
        for item in _results()["targets"]
        if item["set"] != "hand-entered"
    }
    stated = 0
    for label, _cutoff, _window, entries in _table(
        "| Preset ladder | Derived cutoff | Window | Inductor: default pick (kind) |"
    ):
        match = _PREVIEW_LABEL.match(label)
        assert match, label
        order = "" if match["order"] == "5" else f"-n{match['order']}"
        design = f"{match['band']}-{FAMILIES[match['family']]}{order}-{match['typ'].lower()}"
        for entry in entries.split("; "):
            parts = _PREVIEW_ENTRY.match(entry)
            assert parts, entry
            record = records[(design, tuple(parts["names"].split(", ")))]
            assert parts["pick"] == (_default(record) or "**no"), (design, entry)
            stated += 1

    assert stated == len(records)


# Hand-entered cells whose inductance moved when auto tapped their ends (phase 8).
TAPPED_SINCE_THE_EVIDENCE = {"narrow-bp-430-440"}


def test_the_matrix_expectations_follow_the_results():
    by_cell: dict[str | None, list[dict]] = {}
    for record in _results()["targets"]:
        by_cell.setdefault(record["matrix_cell"], []).append(record)
    cells = json.loads(MATRIX.read_text(encoding="utf-8"))["cells"]
    assert set(by_cell) - {None} <= {cell["id"] for cell in cells}
    checked = 0
    previewed = 0
    for cell in cells:
        inductors = cell["expected"]["inductors"]
        if "value" not in inductors:
            continue
        argv = cell["commands"][-1]["argv"]
        if argv[0] == "bp" and "--band" in argv:
            # A band-pass preset's inductance comes from its calibration (phase 4), which
            # the evidence gate could not screen ahead; tests/band_preset_oracle.py fixes it.
            assert cell["id"] not in by_cell
            continue
        # The forced HF stress cell screens the same design as the default one.
        records = by_cell[cell["id"].replace("hf-stress-forced", "hf-stress-default")]
        for name, want in inductors["value"].items():
            record = next(item for item in records if name in item["inductors"])
            where = (cell["id"], name)
            if "bs" in argv[1:2] and "--band" in argv:
                # The preview read the Bessel -0.5 dB point from the calculator's circuit
                # (0.4175888); the preset uses the exact Bessel polynomial's (0.4175895).
                assert record["target_nh"] == pytest.approx(want["target_nh"], rel=2e-6), where
            elif cell["id"] in TAPPED_SINCE_THE_EVIDENCE:
                # The evidence screened the series design; under auto this cell's ends are tapped
                # (phase 8), which moves its calibrated tank frequency and so its inductance by
                # 33 ppm. The parts below must still be the same.
                assert record["target_nh"] == pytest.approx(want["target_nh"], rel=5e-5), where
            else:
                assert record["target_nh"] == want["target_nh"], where
            toroid = {"part": record["toroid"]} if record["toroid"] else {"none": True}
            assert want["toroid"] == toroid, where
            for kind in KINDS:
                passing = record[kind]["passing"]
                assert want[kind].get("part") == (passing[0][0] if passing else None), where
            assert (want["default"] or {}).get("part") == _default(record), where
            if "--band" in argv:
                previewed += 1
            else:
                checked += cell["group"] != "hf-stress-forced"
    hand_entered = sum(
        len(item["inductors"]) for item in _results()["targets"] if item["set"] == "hand-entered"
    )
    preview = sum(
        len(item["inductors"])
        for item in _results()["targets"]
        if item["set"] != "hand-entered" and item["matrix_cell"] is not None
    )

    assert checked == hand_entered == 60
    # Every preset ladder inductor fixed in phase 4 is one the evidence gate screened ahead.
    assert previewed == preview
