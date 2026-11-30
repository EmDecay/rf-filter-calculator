"""The sourced inductor catalog packaged as ``chip_inductor_data.json``.

Wirewound chip inductors (Coilcraft 0603CS and 1008CS, Murata LQW18AN_00, LQW18AN_80 and
LQW15AN_80) and catalog air-core coils (Coilcraft Micro, Mini, Low Profile Mini, Midi and
Maxi Spring) whose datasheets guarantee each part's inductance tolerance, minimum
self-resonant frequency (SRF) and minimum Q. Each family names its inductor kind (``chip``
or ``air-coil``). The evidence for every row is in ``docs/component-data-sources.md``
(Chip inductors, Recommended catalog) and its appendix
``docs/component-data-sources-inductor-families.md``; a data change updates those pages in
the same change.

A catalog row is one family and inductance value; its part-number pattern carries ``_``
where the tolerance code goes. ``catalog_parts()`` lists every orderable variant, one per
offered tolerance code. A code states its tolerance in percent (``pct``) or in nanohenries
(``nh``, an absolute deviation such as Murata's ±0.1 nH). An absolute code is kept exactly,
as the decimal the data file states (numbers have at most 15 significant digits, so each
reads back exactly), and also as the percentage of the part's inductance it is. Only guaranteed limits are packaged: the tolerance is a rated maximum, the SRF and Q are
minimums. The minimum Q is shown, never used for ranking.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from functools import cache
from typing import Any

from .packaged_data import (
    QUALIFYING_GUARANTEES,
    load_packaged_json,
    require_finite_number,
    require_guarantee_type,
    require_https_url,
    require_printable_line,
)

_LABEL = "inductor catalog data"
SCHEMA_VERSION = 2
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_PAGE = re.compile(r"^p\. \d+(, \d+)*$")
_TOLERANCE_CODE = re.compile(r"^[A-Z]$")
# The inductor kinds a catalog family can belong to (``inductor_suggestion.INDUCTOR_KINDS``).
CATALOG_KINDS = ("air-coil", "chip")
# A tolerance code's unit: percent of the inductance, or an absolute deviation in nH.
PERCENT = "pct"
NANOHENRY = "nh"
TOLERANCE_UNITS = (PERCENT, NANOHENRY)
_UNIT_TEXT = {PERCENT: "%", NANOHENRY: " nH"}


@dataclass(frozen=True)
class CatalogSource:
    """The datasheet or specification a family's guarantees come from."""

    source_id: str
    publisher: str
    title: str
    revision: str
    url: str
    sha256: str


@dataclass(frozen=True)
class CatalogFamily:
    """One manufacturer's family: its kind, package (chips), source and measurement."""

    name: str
    kind: str
    manufacturer: str
    package: str | None
    source: CatalogSource
    measurement: str


@dataclass(frozen=True)
class ToleranceCode:
    """A maker's tolerance code: the number it prints and that number's unit."""

    value: float
    unit: str


@dataclass(frozen=True)
class CatalogPart:
    """One orderable part: a catalog value with one tolerance code.

    ``inductance_h`` is the catalog value at ``test_frequency_hz``; ``srf_min_hz`` and
    ``q_min`` are the guaranteed minimums (Q at ``q_test_frequency_hz``). ``page`` locates
    the row in the source. The tolerance is the maker's code ``tolerance_code`` with its
    printed value and unit; ``tolerance_pct`` is that tolerance in percent of the catalog
    value, and an absolute code also gives it exactly in henries (``tolerance_h``), which the
    screen compares.
    """

    part_number: str
    family: CatalogFamily
    inductance_h: float
    test_frequency_hz: float
    tolerance_pct: float
    srf_min_hz: float
    q_min: float
    q_test_frequency_hz: float
    page: str
    tolerance_code: str
    tolerance_value: float
    tolerance_unit: str
    tolerance_h: Fraction | None = None

    @property
    def kind(self) -> str:
        return self.family.kind

    @property
    def tolerance_text(self) -> str:
        """The tolerance as the maker states it: ``±2%`` or ``±0.1 nH``."""
        return f"±{self.tolerance_value:g}{_UNIT_TEXT[self.tolerance_unit]}"


def _positive(value: object, label: str) -> float:
    number = require_finite_number(value, label)
    if number <= 0:
        raise RuntimeError(f"{label} must be positive")
    return float(number)


def _decimal(value: float) -> Fraction:
    """The decimal a loaded number states (``0.1`` is exactly 1/10)."""
    return Fraction(repr(value))


def _scaled(value: float, exponent: int) -> float:
    """``value × 10**exponent`` as the float nearest the exact decimal (22 nH is 2.2e-08)."""
    return float(_decimal(value) * Fraction(10) ** exponent)


def _source(source_id: str, raw: dict[str, Any]) -> CatalogSource:
    label = f"Inductor catalog source {source_id!r}"
    sha256 = raw.get("sha256")
    if not isinstance(sha256, str) or not _SHA256.fullmatch(sha256):
        raise RuntimeError(f"{label} needs a SHA-256 of the copy read")
    return CatalogSource(
        source_id=require_printable_line(source_id, label),
        publisher=require_printable_line(raw.get("publisher"), label),
        title=require_printable_line(raw.get("title"), label),
        revision=require_printable_line(raw.get("revision"), label),
        url=require_https_url(raw.get("url"), label),
        sha256=sha256,
    )


def _family(name: str, raw: dict[str, Any], sources: dict[str, CatalogSource]) -> CatalogFamily:
    label = f"Inductor catalog family {name!r}"
    kind = raw.get("kind")
    if kind not in CATALOG_KINDS:
        raise RuntimeError(f"{label} must name its kind: {' or '.join(CATALOG_KINDS)}")
    # A tolerance is a maximum; the SRF and Q are minimums.
    for key, direction in (
        ("tolerance_guarantee", "maximum"),
        ("srf_guarantee", "minimum"),
        ("q_guarantee", "minimum"),
    ):
        guarantee = require_guarantee_type(raw.get(key), label)
        if guarantee not in QUALIFYING_GUARANTEES:
            raise RuntimeError(f"{label} {key.split('_')[0]} is not a guaranteed limit")
        if guarantee != direction:
            raise RuntimeError(f"{label} {key.split('_')[0]} must be a guaranteed {direction}")
    source_id = raw.get("source")
    if source_id not in sources:
        raise RuntimeError(f"{label} cites a source that was not read")
    # A chip's title names its package; a catalog air coil's name is its series.
    package = raw.get("package")
    if kind == "chip" or package is not None:
        package = require_printable_line(package, label)
    return CatalogFamily(
        name=require_printable_line(name, label),
        kind=kind,
        manufacturer=require_printable_line(raw.get("manufacturer"), label),
        package=package,
        source=sources[source_id],
        measurement=require_printable_line(raw.get("measurement"), label),
    )


def _tolerance_codes(name: str, raw: object) -> dict[str, ToleranceCode]:
    label = f"Inductor catalog family {name!r} tolerance codes"
    if not isinstance(raw, dict) or not raw:
        raise RuntimeError(f"{label} must name each code, its value and its unit")
    codes = {}
    for code, entry in raw.items():
        if not isinstance(code, str) or not _TOLERANCE_CODE.fullmatch(code):
            raise RuntimeError(f"{label} must be single capital letters")
        if not isinstance(entry, dict) or set(entry) != {"value", "unit"}:
            raise RuntimeError(f"{label} must give each code a value and a unit")
        unit = entry["unit"]
        if unit not in TOLERANCE_UNITS:
            raise RuntimeError(f"{label} must state each unit as {' or '.join(TOLERANCE_UNITS)}")
        value = _positive(entry["value"], label)
        if unit == PERCENT and value >= 100:
            raise RuntimeError(f"{label} must be below 100%")
        codes[code] = ToleranceCode(value, unit)
    return codes


def _variant(
    pattern: str,
    family: CatalogFamily,
    code: str,
    tolerance: ToleranceCode,
    numbers: dict[str, float],
    page: str,
    label: str,
) -> CatalogPart:
    inductance = _decimal(numbers["inductance_nh"])
    tolerance_h = None
    if tolerance.unit == NANOHENRY:
        deviation = _decimal(tolerance.value)
        # Both tolerance ends stay positive: the deviation is below the inductance.
        if deviation >= inductance:
            raise RuntimeError(f"{label} has a tolerance of {code} at or above its inductance")
        tolerance_h = deviation / 10**9
        tolerance_pct = float(100 * deviation / inductance)
        # Every reader of the percentage needs it below 100 % as a float too.
        if not tolerance_pct < 100:
            raise RuntimeError(f"{label} has a tolerance of {code} at or above its inductance")
    else:
        tolerance_pct = tolerance.value
    return CatalogPart(
        part_number=pattern.replace("_", code),
        family=family,
        inductance_h=_scaled(numbers["inductance_nh"], -9),
        test_frequency_hz=_scaled(numbers["test_frequency_mhz"], 6),
        tolerance_pct=tolerance_pct,
        srf_min_hz=_scaled(numbers["srf_min_mhz"], 6),
        q_min=numbers["q_min"],
        q_test_frequency_hz=_scaled(numbers["q_test_frequency_mhz"], 6),
        page=page,
        tolerance_code=code,
        tolerance_value=tolerance.value,
        tolerance_unit=tolerance.unit,
        tolerance_h=tolerance_h,
    )


def _variants(
    raw: dict[str, Any],
    families: dict[str, CatalogFamily],
    codes: dict[str, dict[str, ToleranceCode]],
) -> list[CatalogPart]:
    label = f"Inductor catalog row {raw.get('part_number')!r}"
    pattern = require_printable_line(raw.get("part_number"), label)
    if pattern.count("_") != 1 or any(character.isspace() for character in pattern):
        raise RuntimeError(f"{label} needs one '_' where the tolerance code goes")
    family_name = raw.get("family")
    if family_name not in families:
        raise RuntimeError(f"{label} names an unknown family")
    page = require_printable_line(raw.get("page"), label)
    if not _PAGE.fullmatch(page):
        raise RuntimeError(f"{label} needs the page of its source row")
    offered = raw.get("tolerance_codes")
    family_codes = codes[family_name]
    if (
        not isinstance(offered, list)
        or not offered
        or len(set(offered)) != len(offered)
        or any(code not in family_codes for code in offered)
    ):
        raise RuntimeError(f"{label} offers a tolerance code its family does not define")
    numbers = {
        key: _positive(raw.get(key), f"{label} {key}")
        for key in (
            "inductance_nh",
            "test_frequency_mhz",
            "srf_min_mhz",
            "q_min",
            "q_test_frequency_mhz",
        )
    }
    if numbers["srf_min_mhz"] <= numbers["test_frequency_mhz"]:
        raise RuntimeError(f"{label} has its test frequency at or above its minimum SRF")
    return [
        _variant(pattern, families[family_name], code, family_codes[code], numbers, page, label)
        for code in offered
    ]


@cache
def _all_parts() -> tuple[CatalogPart, ...]:
    # At most 15 significant digits, so each number reads back as the decimal it states.
    raw = load_packaged_json(
        __package__,
        "chip_inductor_data.json",
        schema_version=SCHEMA_VERSION,
        label=_LABEL,
        max_significant_digits=15,
    )
    sources = {key: _source(key, value) for key, value in raw["sources"].items()}
    families = {key: _family(key, value, sources) for key, value in raw["families"].items()}
    codes = {
        key: _tolerance_codes(key, value.get("tolerance_codes"))
        for key, value in raw["families"].items()
    }
    parts = [part for row in raw["parts"] for part in _variants(row, families, codes)]
    numbers = [part.part_number for part in parts]
    if len(numbers) != len(set(numbers)):
        raise RuntimeError(f"Every part number in the {_LABEL} must be listed once")
    return tuple(sorted(parts, key=lambda part: part.part_number))


def _require_kind(kind: str | None) -> None:
    if kind is not None and kind not in CATALOG_KINDS:
        raise ValueError(f"A catalog kind is one of: {', '.join(CATALOG_KINDS)}")


def catalog_parts(kind: str | None = None) -> tuple[CatalogPart, ...]:
    """Every orderable part in the packaged catalog, by part number; ``kind`` keeps one kind."""
    _require_kind(kind)
    parts = _all_parts()
    return parts if kind is None else tuple(part for part in parts if part.kind == kind)


def catalog_range_h(kind: str) -> tuple[float, float]:
    """The smallest and largest catalog inductance of ``kind``."""
    values = [part.inductance_h for part in catalog_parts(kind)]
    return min(values), max(values)
