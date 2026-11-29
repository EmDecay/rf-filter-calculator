"""The packaged inductor catalog matches its evidence pages and refuses malformed data.

The catalog holds the chip inductors of the main evidence page's recommended catalog and the
chip inductors and catalog air-core coils of its inductor-family appendix. Every packaged row
is one documented row, every documented row is packaged, and every source is the copy one of
the two pages indexes.
"""

from __future__ import annotations

import json
import re
from collections import Counter
from fractions import Fraction
from importlib.resources import files
from pathlib import Path

import pytest

from filter_lib.shared import chip_inductor_data, packaged_data
from filter_lib.shared.chip_inductor_data import catalog_parts, catalog_range_h

DOCS = Path(__file__).resolve().parents[1] / "docs"
MAIN_PAGE = DOCS / "component-data-sources.md"
APPENDIX = DOCS / "component-data-sources-inductor-families.md"
# The tables of catalog rows, and the kind each holds.
SECTIONS = {
    (MAIN_PAGE, "### Recommended catalog"): "chip",
    (APPENDIX, "### Chip inductors"): "chip",
    (APPENDIX, "### Air-core coils"): "air-coil",
}
_DECIMAL = r"\d+(?:\.\d+)?"
_CODE = rf"[A-Z] {_DECIMAL} (?:%|nH)"
# One catalog row: decimals as the maker prints them, unit-tagged tolerance codes, and on
# the main page an optional note of a code that is printed but not offered.
_ROW = re.compile(
    rf"^\| (?P<part>[^ |_]+_[^ |_]*) \| (?P<l>{_DECIMAL}) nH at (?P<fm>{_DECIMAL}) MHz \| "
    rf"(?P<codes>{_CODE}(?:, {_CODE})*)(?: \((?P<note>[^)]*)\))? \| "
    rf"(?P<srf>{_DECIMAL}) MHz \| (?P<q>\d+) at (?P<qf>{_DECIMAL}) MHz \| "
    r"\[(?P<source>[A-Z0-9-]+)\] (?P<page>p\. \d+(?:, \d+)*) \|$"
)
_SOURCE = re.compile(
    r"^\| (?P<id>[A-Z0-9-]+) \| [^|]+ \| [^|]+ \| (?P<url>\S+) \| (?P<sha>[0-9a-f]{64}) \|$"
)
_UNITS = {"%": "pct", "nH": "nh"}


def _data() -> dict:
    return json.loads(files("filter_lib.shared").joinpath("chip_inductor_data.json").read_text())


def _evidence_rows() -> dict[str, dict]:
    """Every documented catalog row, by part-number pattern, with its kind."""
    rows = {}
    for (page, heading), kind in SECTIONS.items():
        lines = page.read_text(encoding="utf-8").splitlines()
        index = lines.index(heading) + 1
        while index < len(lines) and not lines[index].startswith("#"):
            match = _ROW.match(lines[index])
            if match:
                assert match["part"] not in rows, match["part"]
                rows[match["part"]] = {**match.groupdict(), "kind": kind}
            index += 1
    return rows


def _evidence_sources() -> dict[str, tuple[str, str]]:
    sources = {}
    for page in (MAIN_PAGE, APPENDIX):
        for line in page.read_text(encoding="utf-8").splitlines():
            match = _SOURCE.match(line)
            if match:
                sources[match["id"]] = (match["url"], match["sha"])
    return sources


def _decimal(text) -> Fraction:
    return Fraction(str(text))


def test_the_catalog_is_the_documented_chip_and_air_coil_families():
    parts = catalog_parts()
    kinds = Counter(part.kind for part in parts)

    assert {part.family.name for part in catalog_parts("chip")} == {
        "0603CS",
        "1008CS",
        "LQW15AN_80",
        "LQW18AN_00",
        "LQW18AN_80",
    }
    assert {part.family.name for part in catalog_parts("air-coil")} == {
        "Low Profile Mini Spring",
        "Maxi Spring",
        "Micro Spring",
        "Midi Spring",
        "Mini Spring",
    }
    assert len(_data()["parts"]) == 360
    # Every offered tolerance code of the 360 rows.
    assert (len(parts), kinds["chip"], kinds["air-coil"]) == (868, 753, 115)
    assert catalog_range_h("chip") == (1.3e-9, 8.2e-6)
    assert catalog_range_h("air-coil") == (1.65e-9, 538e-9)
    assert {part.tolerance_code for part in parts if part.tolerance_unit == "nh"} == {"B", "C", "D"}
    # 0603CS-47NXH is printed but not offered on Coilcraft's web part page.
    assert "0603CS-47NXHRW" not in {part.part_number for part in parts}
    assert [part.part_number for part in parts] == sorted(part.part_number for part in parts)


def test_every_packaged_row_is_one_documented_row():
    evidence = _evidence_rows()
    data = _data()

    assert len(evidence) == len(data["parts"]) == len({row["part_number"] for row in data["parts"]})
    for row in data["parts"]:
        documented = evidence[row["part_number"]]
        family = data["families"][row["family"]]
        where = row["part_number"]
        assert family["kind"] == documented["kind"], where
        assert family["source"] == documented["source"], where
        assert documented["page"] == row["page"], where
        for key, field in (
            ("inductance_nh", "l"),
            ("test_frequency_mhz", "fm"),
            ("srf_min_mhz", "srf"),
            ("q_min", "q"),
            ("q_test_frequency_mhz", "qf"),
        ):
            assert _decimal(row[key]) == _decimal(documented[field]), (where, key)
        offered = []
        for code in documented["codes"].split(", "):
            letter, value, unit = code.split(" ")
            offered.append(letter)
            stated = family["tolerance_codes"][letter]
            assert stated["unit"] == _UNITS[unit], (where, letter)
            assert _decimal(stated["value"]) == _decimal(value), (where, letter)
        assert row["tolerance_codes"] == offered, where


def test_every_source_is_the_copy_an_evidence_page_records():
    documented = _evidence_sources()
    data = _data()

    assert {family["source"] for family in data["families"].values()} == set(data["sources"])
    for source_id, source in data["sources"].items():
        assert documented[source_id] == (source["url"], source["sha256"])


def test_every_family_states_its_kind_guaranteed_limits_and_measurement():
    for name, family in _data()["families"].items():
        assert family["kind"] in ("chip", "air-coil"), name
        assert family["tolerance_guarantee"] == "maximum"
        assert family["srf_guarantee"] == family["q_guarantee"] == "minimum"
        assert family["measurement"]
        # A chip's title names its package; a catalog air coil is named by its series.
        assert ("package" in family) == (family["kind"] == "chip"), name


def test_catalog_values_load_as_the_decimal_they_state():
    part = next(part for part in catalog_parts() if part.part_number == "0603CS-22NXJRW")

    # 22 × 1e-9 is 2.2000000000000002e-08; the loader keeps the stated decimal.
    assert repr(part.inductance_h) == "2.2e-08"
    assert (part.test_frequency_hz, part.srf_min_hz) == (250e6, 3e9)
    assert (part.tolerance_code, part.tolerance_unit, part.tolerance_h) == ("J", "pct", None)
    assert (part.tolerance_pct, part.tolerance_text) == (5.0, "±5%")


@pytest.mark.parametrize(
    ("number", "exact_nh", "percent", "text"),
    [
        # ±0.2 nH on 4 nH is 5 % exactly; ±0.1 nH on 5 nH is 2 %.
        ("LQW15AN4N0C80D", Fraction(2, 10), 5.0, "±0.2 nH"),
        ("LQW15AN5N0B80D", Fraction(1, 10), 2.0, "±0.1 nH"),
        # ±0.2 nH on 3.9 nH is 200/39 %, which no float states exactly.
        ("LQW15AN3N9C80D", Fraction(2, 10), float(Fraction(200, 39)), "±0.2 nH"),
        ("LQW18AN2N2D00D", Fraction(5, 10), float(Fraction(500, 22)), "±0.5 nH"),
    ],
)
def test_an_absolute_code_is_kept_exactly_beside_its_percentage(number, exact_nh, percent, text):
    part = next(part for part in catalog_parts() if part.part_number == number)

    assert part.tolerance_unit == "nh"
    assert part.tolerance_h == exact_nh / 10**9
    assert part.tolerance_pct == percent
    assert part.tolerance_text == text


def test_an_air_coil_family_has_no_package():
    part = next(part for part in catalog_parts("air-coil") if part.part_number == "A05TFLC")

    assert (part.kind, part.family.name, part.family.package) == ("air-coil", "Mini Spring", None)
    assert part.family.manufacturer == "Coilcraft"


def test_an_unknown_catalog_kind_is_refused():
    with pytest.raises(ValueError, match="catalog kind"):
        catalog_parts("toroid")


def _reload_with(monkeypatch, tmp_path, change) -> None:
    """Load the packaged catalog after ``change(data)`` edits a copy of it."""
    data = _data()
    change(data)
    (tmp_path / "chip_inductor_data.json").write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(packaged_data, "files", lambda _package: tmp_path)
    chip_inductor_data._all_parts.cache_clear()
    try:
        chip_inductor_data.catalog_parts()
    finally:
        chip_inductor_data._all_parts.cache_clear()


def _sha(data) -> str:
    return data["sources"]["CC-0603CS"]["sha256"]


def _row(data, number="0603CS-10NX_RW"):
    return next(row for row in data["parts"] if row["part_number"] == number)


def _family(data, name="0603CS"):
    return data["families"][name]


def _code(data, family, letter):
    return data["families"][family]["tolerance_codes"][letter]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: _row(d).update(inductance_nh=0), "must be positive"),
        (lambda d: _row(d).update(q_min=True), "finite number"),
        (lambda d: _row(d).update(q_min=10**400), "finite number"),
        (lambda d: _row(d).update(srf_min_mhz=250), "at or above its minimum SRF"),
        (lambda d: _row(d).update(part_number="0603CS-10NXRW"), "one '_'"),
        (lambda d: _row(d).update(part_number="0603CS-10NX_R\nW"), "single line"),
        (lambda d: _row(d).update(family="0402CS"), "unknown family"),
        (lambda d: _row(d).update(tolerance_codes=["F"]), "does not define"),
        (lambda d: _row(d).update(tolerance_codes=["G", "G"]), "does not define"),
        (lambda d: _row(d).update(page="page 2"), "page of its source row"),
        (lambda d: d["parts"].append(dict(_row(d))), "listed once"),
        (lambda d: _family(d).update(srf_guarantee="typical"), "not a guaranteed limit"),
        (lambda d: _family(d).update(q_guarantee="typical"), "not a guaranteed limit"),
        (lambda d: _family(d).pop("q_guarantee"), "unknown guarantee type"),
        (lambda d: _family(d).update(srf_guarantee="maximum"), "srf must be a guaranteed minimum"),
        (lambda d: _family(d).update(q_guarantee="maximum"), "q must be a guaranteed minimum"),
        (
            lambda d: _family(d).update(tolerance_guarantee="minimum"),
            "tolerance must be a guaranteed maximum",
        ),
        (lambda d: _family(d).update(kind="toroid"), "must name its kind"),
        (lambda d: _family(d).pop("kind"), "must name its kind"),
        (lambda d: _family(d).pop("package"), "single line"),
        (lambda d: _family(d, "Midi Spring").update(package=""), "single line"),
        (lambda d: _family(d).update(tolerance_codes={}), "must name each code"),
        (
            lambda d: _family(d).update(tolerance_codes={"G\n": {"value": 2, "unit": "pct"}}),
            "single capital letters",
        ),
        (
            lambda d: _family(d).update(tolerance_codes={"g": {"value": 2, "unit": "pct"}}),
            "single capital letters",
        ),
        # A code is a value and a unit: a bare number, a missing or extra key are refused.
        (lambda d: _family(d)["tolerance_codes"].update(G=2), "a value and a unit"),
        (lambda d: _code(d, "0603CS", "G").pop("unit"), "a value and a unit"),
        (lambda d: _code(d, "0603CS", "G").update(basis="x"), "a value and a unit"),
        (lambda d: _code(d, "0603CS", "G").update(unit="ppm"), "pct or nh"),
        (lambda d: _code(d, "0603CS", "G").update(unit="%"), "pct or nh"),
        (lambda d: _code(d, "0603CS", "G").update(value=True), "finite number"),
        (lambda d: _code(d, "0603CS", "G").update(value="2"), "finite number"),
        (lambda d: _code(d, "0603CS", "G").update(value=10**400), "finite number"),
        (lambda d: _code(d, "0603CS", "G").update(value=0), "must be positive"),
        (lambda d: _code(d, "0603CS", "G").update(value=-2), "must be positive"),
        (lambda d: _code(d, "0603CS", "G").update(value=100), "below 100%"),
        # An absolute code must stay below the inductance of every part that offers it
        # (2.2 nH offers C), so both tolerance ends are positive.
        (lambda d: _code(d, "LQW18AN_80", "C").update(value=2.2), "at or above its inductance"),
        (lambda d: _code(d, "LQW18AN_80", "C").update(value=3), "at or above its inductance"),
        (lambda d: _code(d, "LQW18AN_80", "C").update(value=0), "must be positive"),
        (
            lambda d: d["sources"]["CC-0603CS"].update(sha256=_sha(d) + "\n"),
            "SHA-256",
        ),
        (lambda d: _row(d).update(page="p. 2\n"), "single line"),
        (lambda d: _family(d).update(q_guarantee="typ"), "unknown guarantee type"),
        (lambda d: _family(d).update(source="CC-0402CS"), "source that was not read"),
        (lambda d: _family(d).update(measurement="two\nlines"), "single line"),
        (lambda d: d["sources"]["CC-0603CS"].update(url="http://www.coilcraft.com/x"), "HTTPS"),
        (lambda d: d["sources"]["CC-0603CS"].update(sha256="abc"), "SHA-256"),
        (lambda d: d["sources"]["CC-0603CS"].update(title=""), "single line"),
        (lambda d: d.update(schema_version=1), "expected version 2"),
    ],
)
def test_loader_refuses_malformed_data(monkeypatch, tmp_path, change, message):
    with pytest.raises(RuntimeError, match=message):
        _reload_with(monkeypatch, tmp_path, change)


def test_an_absolute_code_just_below_the_inductance_loads(monkeypatch, tmp_path):
    # 2.1 nH on the 2.2 nH part leaves a positive low end (0.1 nH).
    _reload_with(monkeypatch, tmp_path, lambda d: _code(d, "LQW18AN_80", "C").update(value=2.1))


@pytest.mark.parametrize(("key", "value"), [("srf_min_mhz", "nan"), ("inductance_nh", "inf")])
def test_loader_refuses_non_finite_numbers_while_parsing(monkeypatch, tmp_path, key, value):
    with pytest.raises(ValueError, match="Non-finite JSON constant"):
        _reload_with(monkeypatch, tmp_path, lambda d: _row(d).update({key: float(value)}))


def test_loader_refuses_a_non_finite_tolerance_while_parsing(monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="Non-finite JSON constant"):
        _reload_with(
            monkeypatch,
            tmp_path,
            lambda d: _code(d, "LQW15AN_80", "B").update(value=float("nan")),
        )


def _reload_with_number(monkeypatch, tmp_path, place, text: str) -> None:
    """Load the catalog with one number written exactly as ``text`` (``place`` sets a marker
    where it goes), since re-dumping a float would shorten it."""
    data = _data()
    place(data, "__NUMBER__")
    raw = json.dumps(data).replace('"__NUMBER__"', text)
    (tmp_path / "chip_inductor_data.json").write_text(raw, encoding="utf-8")
    monkeypatch.setattr(packaged_data, "files", lambda _package: tmp_path)
    chip_inductor_data._all_parts.cache_clear()
    try:
        chip_inductor_data.catalog_parts()
    finally:
        chip_inductor_data._all_parts.cache_clear()


@pytest.mark.parametrize(
    ("place", "text"),
    [
        # 0.20000000000000001 nH reads as the float 0.2, which would be screened as 1/5 nH.
        (lambda d, marker: _code(d, "LQW18AN_80", "C").update(value=marker), "0.20000000000000001"),
        (lambda d, marker: _row(d).update(inductance_nh=marker), "10.000000000000001"),
        (lambda d, marker: _row(d).update(srf_min_mhz=marker), "4800000000000000001"),
    ],
    ids=["tolerance", "inductance", "integer"],
)
def test_a_number_with_more_digits_than_a_float_keeps_is_refused(
    monkeypatch, tmp_path, place, text
):
    with pytest.raises(ValueError, match="more than 15 significant digits"):
        _reload_with_number(monkeypatch, tmp_path, place, text)


def test_a_number_with_fifteen_significant_digits_loads_as_stated(monkeypatch, tmp_path):
    _reload_with_number(
        monkeypatch,
        tmp_path,
        lambda d, marker: _code(d, "LQW18AN_80", "C").update(value=marker),
        "0.200000000000000",
    )
