"""U.S. amateur band presets: the packaged band edges, each preset's mask and the shared texts.

``band_presets.json`` holds the band edges of 47 CFR 97.301 and 97.303(h), as recorded with
their sources on the evidence page (``docs/component-data-sources-band-edges.md``). A preset
is one complete way to give a design's frequencies: the design keeps the preset's **mask**,
the band plus 10 % of its width on each side, inside the passband. Inside the passband means
every frequency of the mask loses at most the **passband limit**: the ripple for Chebyshev,
0.5 dB for Butterworth and Bessel, below full transmission (the reference, 0 dB for the
exact matched lossless circuit). No code here names a band: every rule about a band, such as
the allocation inside the 60 m band, is data.
"""

from __future__ import annotations

import re
import textwrap
from dataclasses import dataclass
from functools import cache
from typing import Any

from .numeric import is_finite_real
from .packaged_data import load_packaged_json, require_https_url, require_printable_line

_LABEL = "band preset data"
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

MASK_MARGIN_FRACTION = 0.1
NON_CHEBYSHEV_PASSBAND_LIMIT_DB = 0.5
PASSBAND_REFERENCE_DB = 0.0
# How far below the passband limit the exact design may dip anywhere on the mask.
CONTAINMENT_ALLOWANCE_DB = 0.001

BAND_FLAG = "--band"
BAND_PRESET_LABEL = "Band preset"
# The wizard and web choice meaning "no preset: enter the frequencies"; no preset may use it.
CUSTOM_BAND = "Custom"
CUSTOM_BAND_VALUE = "custom"
BAND_EXCLUSIVE_MESSAGE = (
    "Give either a band preset or frequencies, not both: the preset sets the frequencies itself"
)
BAND_OPTION_HELP = (
    "A U.S. amateur band (FCC Part 97). The design keeps the band plus 10% of its width on "
    "each side (the mask) inside the passband: within the ripple for Chebyshev, within 0.5 dB "
    "for Butterworth and Bessel. Custom: enter the frequencies yourself."
)

BANDWIDTH_IS_NOT_BAND_NOTE = (
    "--band is the band preset option, so it no longer abbreviates --bandwidth"
)


def band_cli_help(category: str) -> str:
    """The CLI help for ``--band``: what a preset sets, its source, and exclusivity."""
    frequencies = (
        "-f/--frequency/--freq, -b/--bandwidth, --fl or --fh"
        if category == "bandpass"
        else "the FREQUENCY argument or -f/--frequency/--freq"
    )
    note = f" {BANDWIDTH_IS_NOT_BAND_NOTE}." if category == "bandpass" else ""
    return (
        f"U.S. amateur band preset ({band_presets_label()}): {', '.join(band_preset_names())}. "
        "Sets the frequencies so the band plus 10%% of its width on each side (the mask) is "
        "inside the passband: within the ripple for Chebyshev, within 0.5 dB for Butterworth "
        f"and Bessel. Use instead of {frequencies}.{note}"
    )


MASK_MET = "mask_met"
MASK_MISSED = "mask_missed"
NOT_CHECKED = "not_checked"
CONTAINMENT_STATUSES = (MASK_MET, MASK_MISSED, NOT_CHECKED)
MASK_MET_TEXT = "Mask met"
SHAPE_CONFIRMED_TEXT = "Shape confirmed"
# Header rows wrap at the width the build-simulation bullets use.
HEADER_WRAP_WIDTH = 96


@dataclass(frozen=True)
class BandPresetSource:
    """The recorded copy a preset's edges come from."""

    source_id: str
    title: str
    revision: str
    retrieved: str
    url: str
    sha256: str


@dataclass(frozen=True)
class BandAllocation:
    """Where transmitting is allowed inside a band that a preset passes whole."""

    segments_hz: tuple[tuple[float, float], ...]
    channel_centers_hz: tuple[float, ...]
    max_emission_width_hz: float


@dataclass(frozen=True)
class BandPreset:
    """One band: its name, edges, the rule that states them, and its source."""

    name: str
    low_hz: float
    high_hz: float
    rule: str
    source: BandPresetSource
    allocation: BandAllocation | None = None

    @property
    def mask_hz(self) -> tuple[float, float]:
        """The band plus ``MASK_MARGIN_FRACTION`` of its width on each side."""
        margin = MASK_MARGIN_FRACTION * (self.high_hz - self.low_hz)
        return self.low_hz - margin, self.high_hz + margin


def _edge(value: object, label: str) -> float:
    if not is_finite_real(value) or value <= 0:
        raise RuntimeError(f"{label} must be a positive finite number")
    return float(value)


def _source(source_id: str, raw: object) -> BandPresetSource:
    label = f"Band preset source {source_id!r}"
    if not isinstance(raw, dict):
        raise RuntimeError(f"{label} must be an object")
    sha256 = raw.get("sha256")
    if not isinstance(sha256, str) or not _SHA256.fullmatch(sha256):
        raise RuntimeError(
            f"{label} needs the SHA-256 of the copy read (64 lowercase hexadecimal digits, as "
            "the evidence page records it)"
        )
    retrieved = require_printable_line(raw.get("retrieved"), label)
    if not _DATE.fullmatch(retrieved):
        raise RuntimeError(f"{label} needs its retrieval date as YYYY-MM-DD")
    return BandPresetSource(
        source_id=require_printable_line(source_id, label),
        title=require_printable_line(raw.get("title"), label),
        revision=require_printable_line(raw.get("revision"), label),
        retrieved=retrieved,
        url=require_https_url(raw.get("url"), label),
        sha256=sha256,
    )


def _allocation(raw: object, low: float, high: float, label: str) -> BandAllocation | None:
    if raw is None:
        return None
    label = f"{label} allocation"
    if not isinstance(raw, dict) or set(raw) != {
        "segments_hz",
        "channel_centers_hz",
        "max_emission_width_hz",
    }:
        raise RuntimeError(
            f"{label} must give its segments, channel centers and maximum emission width"
        )
    segments = raw["segments_hz"]
    centers = raw["channel_centers_hz"]
    if not isinstance(segments, list) or not isinstance(centers, list) or not (segments or centers):
        raise RuntimeError(f"{label} must list its segments and channel centers")
    width = _edge(raw["max_emission_width_hz"], f"{label} maximum emission width")
    parsed_segments = []
    for segment in segments:
        if not isinstance(segment, list) or len(segment) != 2:
            raise RuntimeError(f"{label} segments must be [low, high] pairs")
        start, end = (_edge(value, f"{label} segment edge") for value in segment)
        if not low <= start < end <= high:
            raise RuntimeError(f"{label} segments must lie inside the band, low edge first")
        parsed_segments.append((start, end))
    parsed_centers = tuple(_edge(value, f"{label} channel center") for value in centers)
    # Each channel's widest emission, centred on it, must fit inside the band.
    if list(parsed_centers) != sorted(set(parsed_centers)) or any(
        not low <= center - width / 2 < center + width / 2 <= high for center in parsed_centers
    ):
        raise RuntimeError(f"{label} channel centers must be distinct, ascending and in the band")
    return BandAllocation(tuple(parsed_segments), parsed_centers, width)


def _preset(raw: object, sources: dict[str, BandPresetSource]) -> BandPreset:
    if not isinstance(raw, dict):
        raise RuntimeError("Every band preset must be an object")
    name = require_printable_line(raw.get("name"), "Band preset name")
    label = f"Band preset {name!r}"
    if name.strip() != name or " " in name:
        raise RuntimeError(f"{label} must be one word")
    if name.casefold() in (CUSTOM_BAND.casefold(), CUSTOM_BAND_VALUE):
        raise RuntimeError(f"{label}: {CUSTOM_BAND!r} is reserved for entering frequencies")
    low = _edge(raw.get("low_hz"), f"{label} low edge")
    high = _edge(raw.get("high_hz"), f"{label} high edge")
    if low >= high:
        raise RuntimeError(f"{label} needs its low edge below its high edge")
    source_id = raw.get("source")
    if source_id not in sources:
        raise RuntimeError(f"{label} cites a source that was not recorded")
    preset = BandPreset(
        name=name,
        low_hz=low,
        high_hz=high,
        rule=require_printable_line(raw.get("rule"), label),
        source=sources[source_id],
        allocation=_allocation(raw.get("allocation"), low, high, label),
    )
    mask_low, mask_high = preset.mask_hz
    if not (is_finite_real(mask_low) and is_finite_real(mask_high) and 0 < mask_low < mask_high):
        raise RuntimeError(f"{label} has a mask that is not positive and finite")
    return preset


def presets_from_data(raw: Any) -> tuple[BandPreset, ...]:
    """Check the parsed contents of ``band_presets.json`` and return its presets in order."""
    if not isinstance(raw, dict):
        raise RuntimeError(f"The {_LABEL} must be an object")
    require_printable_line(raw.get("label"), "Band preset label")
    sources_raw = raw.get("sources")
    if not isinstance(sources_raw, dict) or not sources_raw:
        raise RuntimeError("The band presets must record their sources")
    sources = {key: _source(key, value) for key, value in sources_raw.items()}
    rows = raw.get("presets")
    if not isinstance(rows, list) or not rows:
        raise RuntimeError("The band presets must list at least one preset")
    presets = tuple(_preset(row, sources) for row in rows)
    names = [preset.name.casefold() for preset in presets]
    if len(names) != len(set(names)):
        raise RuntimeError("Every band preset name must be listed once")
    return presets


@cache
def _data() -> dict[str, Any]:
    return load_packaged_json(
        __package__, "band_presets.json", schema_version=1, label=_LABEL, max_significant_digits=15
    )


@cache
def band_presets() -> tuple[BandPreset, ...]:
    """Every packaged preset, in the data file's order (lowest band first)."""
    return presets_from_data(_data())


def band_presets_label() -> str:
    """What the presets are: "U.S. (FCC Part 97) amateur allocations"."""
    return _data()["label"]


def band_preset_names() -> tuple[str, ...]:
    return tuple(preset.name for preset in band_presets())


def unknown_band_message(value: object) -> str:
    return f"Unknown band preset {value!r}; choose one of: {', '.join(band_preset_names())}"


def require_band(value: object) -> str:
    """Return ``value`` when it names a packaged preset; otherwise raise a plain ValueError."""
    if not isinstance(value, str) or value not in band_preset_names():
        raise ValueError(unknown_band_message(value))
    return value


def band_preset(name: str) -> BandPreset:
    """The packaged preset called ``name`` (checked with ``require_band``)."""
    require_band(name)
    return next(preset for preset in band_presets() if preset.name == name)


def band_choice_label(preset: BandPreset) -> str:
    """How the wizard and web list a preset: ``2m (144 MHz to 148 MHz)``."""
    return f"{preset.name} ({_span_text(preset.low_hz, preset.high_hz)})"


def band_choices() -> tuple[tuple[str, str], ...]:
    """The wizard and web choice: ``(value, label)`` pairs, "Custom" first (the default)."""
    return ((CUSTOM_BAND_VALUE, CUSTOM_BAND),) + tuple(
        (preset.name, band_choice_label(preset)) for preset in band_presets()
    )


def band_from_choice(value: str) -> str | None:
    """The preset a wizard or web choice names, or ``None`` for "Custom"."""
    if value == CUSTOM_BAND_VALUE:
        return None
    return require_band(value)


def passband_limit_db(filter_type: str, ripple_db: float | None) -> float:
    """The loss allowed over the mask: the ripple for Chebyshev, else 0.5 dB."""
    if filter_type == "chebyshev":
        if ripple_db is None:
            raise ValueError("Chebyshev needs its ripple for a band preset")
        return ripple_db
    return NON_CHEBYSHEV_PASSBAND_LIMIT_DB


def containment(min_gain_db: float, min_gain_hz: float, limit_db: float) -> dict[str, Any]:
    """The mask check of a design whose lowest gain over the mask is ``min_gain_db``."""
    level = PASSBAND_REFERENCE_DB - limit_db
    met = min_gain_db >= level - CONTAINMENT_ALLOWANCE_DB
    return {
        "status": MASK_MET if met else MASK_MISSED,
        "min_gain_db": min_gain_db,
        "min_gain_frequency_hz": min_gain_hz,
        "deficit_db": None if met else level - min_gain_db,
        "reason": None,
    }


def not_checked(reason: str, best: dict[str, Any] | None = None) -> dict[str, Any]:
    """A mask check that could not finish; ``best`` is the closest check made before it."""
    record = {
        "status": NOT_CHECKED,
        "min_gain_db": None,
        "min_gain_frequency_hz": None,
        "deficit_db": None,
        "reason": reason,
    }
    if best is not None:
        record.update(
            min_gain_db=best["min_gain_db"], min_gain_frequency_hz=best["min_gain_frequency_hz"]
        )
    return record


def preset_record(preset: BandPreset, limit_db: float) -> dict[str, Any]:
    """The preset fields every result carries: band, mask, limit and reference, source."""
    allocation = preset.allocation
    return {
        "name": preset.name,
        "label": band_presets_label(),
        "rule": preset.rule,
        "source": {
            "id": preset.source.source_id,
            "url": preset.source.url,
            "revision": preset.source.revision,
            "retrieved": preset.source.retrieved,
            "sha256": preset.source.sha256,
        },
        "band_hz": [preset.low_hz, preset.high_hz],
        "mask_hz": list(preset.mask_hz),
        "passband_limit_db": limit_db,
        "passband_reference_db": PASSBAND_REFERENCE_DB,
        "allocation": None
        if allocation is None
        else {
            "segments_hz": [list(segment) for segment in allocation.segments_hz],
            "channel_centers_hz": list(allocation.channel_centers_hz),
            "max_emission_width_hz": allocation.max_emission_width_hz,
        },
    }


def mask_check_text(record: dict[str, Any]) -> str:
    """The containment line: "Mask met", "Mask missed (by X dB at F)" or why not checked."""
    from .formatting import format_calculated_frequency

    status = record["status"]
    if status == MASK_MET:
        return MASK_MET_TEXT
    if status == MASK_MISSED:
        deficit = record["deficit_db"]
        at = format_calculated_frequency(record["min_gain_frequency_hz"])
        return f"Mask missed (by {deficit:.3g} dB at {at})"
    return record["reason"]


def _span_text(low_hz: float, high_hz: float) -> str:
    from .formatting import format_restated_frequency

    return f"{format_restated_frequency(low_hz)} to {format_restated_frequency(high_hz)}"


def _allocation_text(allocation: dict[str, Any]) -> str:
    from .formatting import format_restated_frequency

    parts = [_span_text(*segment) for segment in allocation["segments_hz"]]
    centers = allocation["channel_centers_hz"]
    if centers:
        listed = ", ".join(format_restated_frequency(center) for center in centers)
        parts.append(f"channels centred at {listed}")
    width = format_restated_frequency(allocation["max_emission_width_hz"])
    return (
        f"transmitting is allowed only in {' and '.join(parts)} (at most {width} wide); "
        "the filter passes the whole band, gaps included"
    )


def header_line(label: str, text: str) -> list[str]:
    """One header row, wrapped under its value column (the build bullets' width).

    An empty ``label`` starts a further line of the row above, under its value column.
    """
    return textwrap.wrap(
        text,
        width=HEADER_WRAP_WIDTH,
        initial_indent=f"{label + ':':<21}" if label else " " * 21,
        subsequent_indent=" " * 21,
        break_on_hyphens=False,
    )


def band_preset_lines(record: dict[str, Any]) -> list[str]:
    """The header row naming a band preset and its band."""
    band = _span_text(*record["band_hz"])
    return header_line("Band Preset", f"{record['name']}, {band} ({record['label']})")


def allocation_lines(record: dict[str, Any]) -> list[str]:
    """The header row of a band preset's allocation; none when the band has no gaps."""
    if record.get("allocation") is None:
        return []
    return header_line("Allocation", _allocation_text(record["allocation"]))


def preset_header_lines(record: dict[str, Any]) -> list[str]:
    """The header lines naming a band preset: its band, mask and passband limit."""
    return [
        *band_preset_lines(record),
        *header_line(
            "Mask",
            f"{_span_text(*record['mask_hz'])}, the band plus "
            f"{MASK_MARGIN_FRACTION * 100:g}% of its width on each side",
        ),
        *header_line(
            "Passband Limit",
            f"{record['passband_limit_db']:g} dB loss at most over the whole mask",
        ),
        *allocation_lines(record),
    ]


def mask_check_line(record: dict[str, Any]) -> str:
    """The header's Mask Check row of a band preset (``record``: the preset's header record)."""
    return f"Mask Check:          {mask_check_text(record['containment'])}"


def preset_remedy_lines(record: dict[str, Any]) -> list[str]:
    """What a band-pass preset changed to keep its mask inside (nothing without a remedy)."""
    remedy = record.get("remedy") or {}
    if remedy.get("kind") == "edge_headroom":
        targets = _span_text(*remedy["targets_hz"])
        return header_line(
            "Edge Headroom",
            f"passband limit placed at {targets}, {remedy['widening'] * 100:g}% wider than "
            "the mask, to keep the mask inside",
        )
    if record.get("internal_ripple_db") is not None:
        return header_line(
            "Internal Ripple",
            f"{record['internal_ripple_db']:.6g} dB, designed below the requested ripple to "
            "keep the mask inside",
        )
    return []
