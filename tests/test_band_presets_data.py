"""The packaged band presets against the evidence page, and the loader's checks.

Every preset of ``band_presets.json`` must be one row of the band table of
``docs/component-data-sources-band-edges.md``, with the same edges and mask, and cite a
source of its index with the same URL and SHA-256. Malformed records are refused with a
plain error that names the data set.
"""

from __future__ import annotations

import copy
import json
import re
from fractions import Fraction
from importlib.resources import files
from pathlib import Path

import pytest

from filter_lib.shared.band_presets import (
    CUSTOM_BAND,
    band_choices,
    band_preset,
    band_preset_names,
    band_presets,
    band_presets_label,
    presets_from_data,
    require_band,
)
from tests.band_preset_oracle import EVIDENCE_PAGE, evidence_bands

_SOURCE = re.compile(
    r"^\| (?P<id>[A-Z0-9-]+) \| [^|]+ \| (?P<revision>[^|]+) \| (?P<url>\S+) \| "
    r"(?P<sha>[0-9a-f]{64}) \|$",
    re.M,
)


def _raw() -> dict:
    return json.loads(files("filter_lib.shared").joinpath("band_presets.json").read_text())


def test_every_preset_is_one_row_of_the_evidence_page_in_its_order():
    evidence = evidence_bands()

    assert band_preset_names() == tuple(evidence)
    for preset in band_presets():
        row = evidence[preset.name]
        assert (Fraction(preset.low_hz), Fraction(preset.high_hz)) == row["band_hz"]
        # The mask the page states is the one the loader derives, to the page's digits.
        assert preset.mask_hz == pytest.approx([float(edge) for edge in row["mask_hz"]], rel=1e-12)
        assert preset.rule in row["rule"]


def test_every_source_is_the_indexed_copy():
    index = {match["id"]: match for match in _SOURCE.finditer(EVIDENCE_PAGE.read_text("utf-8"))}

    sources = {preset.source for preset in band_presets()}
    assert {source.source_id for source in sources} == {"ECFR-97-301", "ECFR-97-303"}
    for source in sources:
        row = index[source.source_id]
        assert (source.url, source.sha256) == (row["url"], row["sha"])
        assert source.revision == row["revision"].strip()


def test_the_presets_are_labelled_and_the_60m_band_is_the_fcc_band():
    assert band_presets_label() == "U.S. (FCC Part 97) amateur allocations"
    sixty = band_preset("60m")
    # Plan decision PD17: the FCC's 60 m band, whose mask is 5322.91-5413.99 kHz.
    assert (sixty.low_hz, sixty.high_hz) == (5330.5e3, 5406.4e3)
    assert sixty.mask_hz == pytest.approx((5322.91e3, 5413.99e3), rel=1e-12)
    allocation = sixty.allocation
    assert allocation.segments_hz == ((5351.5e3, 5366.5e3),)
    assert allocation.channel_centers_hz == (5332e3, 5348e3, 5373e3, 5405e3)
    assert allocation.max_emission_width_hz == 2800


def test_the_choice_lists_custom_first_then_every_preset():
    choices = band_choices()

    assert choices[0] == ("custom", CUSTOM_BAND)
    assert [value for value, _label in choices[1:]] == list(band_preset_names())
    assert dict(choices)["2m"] == "2m (144 MHz to 148 MHz)"


@pytest.mark.parametrize("value", ["3m", "", "Custom", "custom", "2M", None, 2, True])
def test_an_unknown_preset_is_a_plain_value_error(value):
    with pytest.raises(ValueError, match="^Unknown band preset .*; choose one of: 160m, 80m"):
        require_band(value)


def _preset(data: dict, name: str) -> dict:
    return next(row for row in data["presets"] if row["name"] == name)


def _broken(change) -> dict:
    data = copy.deepcopy(_raw())
    change(data)
    return data


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: _preset(d, "2m").update(name="6m"), "listed once"),
        (lambda d: _preset(d, "2m").update(name="6M"), "listed once"),
        (lambda d: _preset(d, "2m").update(name="Custom"), "reserved"),
        (lambda d: _preset(d, "2m").update(name="custom"), "reserved"),
        (lambda d: _preset(d, "2m").update(name="2 m"), "one word"),
        (lambda d: _preset(d, "2m").update(name="2m\u0007"), "printable"),
        (lambda d: _preset(d, "2m").update(low_hz=True), "positive finite"),
        (lambda d: _preset(d, "2m").update(low_hz=10**400), "positive finite"),
        (lambda d: _preset(d, "2m").update(low_hz=-144e6), "positive finite"),
        (lambda d: _preset(d, "2m").update(low_hz="144MHz"), "positive finite"),
        (lambda d: _preset(d, "2m").update(low_hz=148e6), "below its high edge"),
        (lambda d: _preset(d, "2m").update(low_hz=1e-300, high_hz=1e308), "mask"),
        (lambda d: _preset(d, "2m").update(source="ECFR-97-999"), "source"),
        (lambda d: _preset(d, "2m").update(rule=""), "printable"),
        (lambda d: d["sources"]["ECFR-97-301"].update(url="http://www.ecfr.gov/x"), "HTTPS"),
        (lambda d: d["sources"]["ECFR-97-301"].update(sha256="abc"), "SHA-256"),
        (lambda d: d["sources"]["ECFR-97-301"].update(sha256="G" * 64), "SHA-256"),
        # The evidence page records the lowercase form; another spelling is not that record.
        (
            lambda d: d["sources"]["ECFR-97-301"].update(
                sha256=d["sources"]["ECFR-97-301"]["sha256"].upper()
            ),
            "lowercase",
        ),
        (lambda d: d["sources"]["ECFR-97-301"].update(retrieved="29 Nov 2026"), "YYYY-MM-DD"),
        (lambda d: d.update(presets=[]), "at least one"),
        (lambda d: d.update(sources={}), "sources"),
        (lambda d: _preset(d, "60m")["allocation"].pop("segments_hz"), "segments"),
        (lambda d: _preset(d, "60m")["allocation"].update(segments_hz=[[5351500]]), "pairs"),
        (
            lambda d: _preset(d, "60m")["allocation"].update(segments_hz=[[5300000, 5366500]]),
            "inside the band",
        ),
        (
            lambda d: _preset(d, "60m")["allocation"].update(channel_centers_hz=[5348000, 5332000]),
            "ascending",
        ),
        (
            lambda d: _preset(d, "60m")["allocation"].update(channel_centers_hz=[5331000]),
            "in the band",
        ),
        (
            lambda d: _preset(d, "60m")["allocation"].update(max_emission_width_hz=0),
            "positive finite",
        ),
    ],
)
def test_a_malformed_record_is_refused(change, message):
    with pytest.raises(RuntimeError, match=message):
        presets_from_data(_broken(change))


def test_the_packaged_data_loads_unchanged():
    assert presets_from_data(_raw()) == band_presets()


def test_no_code_names_a_band():
    """A preset is data: no module of the package names one (the extension contract)."""
    package = Path(__file__).resolve().parents[1] / "filter_lib"
    names = "|".join(re.escape(name) for name in band_preset_names())
    pattern = re.compile(rf"""["'](?:{names})["']""")
    offenders = [
        str(path.relative_to(package))
        for path in package.rglob("*.py")
        if pattern.search(path.read_text(encoding="utf-8"))
    ]
    assert offenders == []


def test_the_user_guide_table_is_the_packaged_data():
    """The guide's presets table repeats the data for readers; it must not drift from it."""
    docs = Path(__file__).resolve().parents[1] / "docs"
    guide = (docs / "user-guide-presets-and-verdict.md").read_text("utf-8")
    row = re.compile(
        r"^\| `(?P<name>[^`]+)` \| (?P<low>[0-9.]+)–(?P<high>[0-9.]+) (?P<unit>kHz|MHz)[^|]* \| "
        r"(?P<mask_low>[0-9.]+)–(?P<mask_high>[0-9.]+) (?P<mask_unit>kHz|MHz) \|$",
        re.M,
    )
    scale = {"kHz": 1e3, "MHz": 1e6}
    rows = {match["name"]: match for match in row.finditer(guide)}

    assert list(rows) == list(band_preset_names())
    for preset in band_presets():
        match = rows[preset.name]
        band = [float(match[key]) * scale[match["unit"]] for key in ("low", "high")]
        mask = [float(match[key]) * scale[match["mask_unit"]] for key in ("mask_low", "mask_high")]
        assert band == pytest.approx([preset.low_hz, preset.high_hz], rel=1e-12), preset.name
        assert mask == pytest.approx(list(preset.mask_hz), rel=1e-12), preset.name
