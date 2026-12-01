"""How a band-pass filter's ends couple to the source and load (``--end-coupling``).

An end is **series**: one capacitor ``CIN`` (``Ce_in``) from the port to the end tank, as
before; or **tapped**: the port connects to a tap node, ``CIN1`` (``Ce_in1``) runs from the tap
to the end tank and ``CIN2`` (``Ce_in2``) from the tap to ground (``COUT1``/``COUT2`` at the
output). A tapped end changes the calculated design itself (its values come from the divider
rule, ``bandpass/tapped_end.py``), so the option is a design input, not a part policy.

``auto`` taps an end whose series capacitor, calibrated first, would be below 1 pF (plan
decision PD8: a design constant, never the part policy's smallest value); ``series`` and
``tapped`` force the kind at both ends. ``adjustable-tapped`` forces the tapped design too, and
builds each end's part to ground as a fixed part plus a trimmer (or the trimmer alone) that
alignment sets (``adjustable_parts``); its calculated design is the tapped one.

A synthesis result carries a tapped end as its series part in ``c_end_in`` (``c_end_out``) and
its shunt part in ``c_tap_in`` (``c_tap_out``); a series end has no ``c_tap_*`` key, so a
series design's result is unchanged. ``end_capacitor_items`` is the one reader every output
uses for the end capacitors' names and values.
"""

from __future__ import annotations

from collections.abc import Mapping

END_AUTO = "auto"
END_SERIES = "series"
END_TAPPED = "tapped"
END_ADJUSTABLE_TAPPED = "adjustable-tapped"
END_COUPLING_CHOICES = (END_AUTO, END_SERIES, END_TAPPED, END_ADJUSTABLE_TAPPED)
DEFAULT_END_COUPLING = END_AUTO
END_COUPLING_FLAG = "--end-coupling"
END_COUPLING_MESSAGE = "End coupling must be auto, series, tapped, or adjustable-tapped"
# ``auto`` taps an end whose calibrated series capacitor is below this (plan decision PD8).
AUTO_TAPPED_BELOW_F = 1e-12

# The two ends, as the result and the JSON name them.
INPUT = "input"
OUTPUT = "output"
ENDS = (INPUT, OUTPUT)
# Each end's logical coupler (the circuit name of a series end) and its table name.
END_COUPLERS = {INPUT: "CIN", OUTPUT: "COUT"}
END_TABLE_NAMES = {"CIN": "Ce_in", "COUT": "Ce_out"}
_SERIES_KEYS = {INPUT: "c_end_in", OUTPUT: "c_end_out"}
_TAP_KEYS = {INPUT: "c_tap_in", OUTPUT: "c_tap_out"}


def require_end_coupling(value: object) -> str:
    """Return ``value`` when it is an ``--end-coupling`` choice, else raise ``ValueError``."""
    if not isinstance(value, str) or value not in END_COUPLING_CHOICES:
        raise ValueError(END_COUPLING_MESSAGE)
    return value


def synthesis_end_coupling(mode: str) -> str:
    """The end coupling synthesis calculates for ``mode``: ``adjustable-tapped`` is the tapped
    design (only its parts differ)."""
    return END_TAPPED if mode == END_ADJUSTABLE_TAPPED else mode


def has_end_coupling(result: Mapping) -> bool:
    """Whether the result has end capacitors (every Top-C design made by synthesis does)."""
    return result.get("c_end_in") is not None and result.get("c_end_out") is not None


def end_kind(result: Mapping, end: str) -> str:
    """``series`` or ``tapped`` for one end of a result with end capacitors."""
    return END_TAPPED if result.get(_TAP_KEYS[end]) is not None else END_SERIES


def tapped_series_name(coupler: str) -> str:
    """The circuit name of a tapped end's part from the tap to the end tank (``CIN1``)."""
    return f"{coupler}1"


def tapped_shunt_name(coupler: str) -> str:
    """The circuit name of a tapped end's part from the tap to ground (``CIN2``)."""
    return f"{coupler}2"


def end_parts(result: Mapping, end: str) -> list[tuple[str, str, float]]:
    """One end's capacitors as ``(table name, circuit name, value)``.

    A series end is ``Ce_in``/``CIN``; a tapped end is its part to the tank (``Ce_in1``/
    ``CIN1``), then its part to ground (``Ce_in2``/``CIN2``).
    """
    coupler = END_COUPLERS[end]
    table = END_TABLE_NAMES[coupler]
    series = result[_SERIES_KEYS[end]]
    if end_kind(result, end) == END_SERIES:
        return [(table, coupler, series)]
    return [
        (f"{table}1", tapped_series_name(coupler), series),
        (f"{table}2", tapped_shunt_name(coupler), result[_TAP_KEYS[end]]),
    ]


def end_capacitor_items(result: Mapping) -> list[tuple[str, str, float]]:
    """Every end capacitor as ``(table name, circuit name, value)``, input end first.

    Empty for a result without end capacitors (a hand-made one).
    """
    if not has_end_coupling(result):
        return []
    return [*end_parts(result, INPUT), *end_parts(result, OUTPUT)]


def end_coupler_of(circuit_name: str) -> str | None:
    """The logical end coupler (``CIN``/``COUT``) a circuit element belongs to, if any.

    ``CIN``, ``CIN1``, ``CIN2`` and a pair's parts (``CIN1A``) all belong to ``CIN``.
    """
    for coupler in END_COUPLERS.values():
        rest = circuit_name.removeprefix(coupler)
        if rest != circuit_name and (rest == "" or rest[0] in "12" or rest.isalpha()):
            return coupler
    return None


def is_tapped(result: Mapping) -> bool:
    """Whether either end of the result is tapped."""
    return has_end_coupling(result) and any(end_kind(result, end) == END_TAPPED for end in ENDS)
