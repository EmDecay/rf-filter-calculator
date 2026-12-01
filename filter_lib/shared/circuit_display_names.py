"""Readable part names that match the component tables.

The bandpass named circuit (``circuit_builders``) uses SPICE-style element names:
``CT{i}`` (resonator capacitor), ``LT{i}`` (resonator inductor), ``CK{i}`` (coupling
capacitor between resonators i and i+1), ``CIN`` and ``COUT`` (series end capacitors), and
``CIN1``/``CIN2`` and ``COUT1``/``COUT2`` (a tapped end's part to the end tank and part to
ground). The bandpass component table calls the same parts ``Cp{i}``, ``L{i}``,
``Cs{i}{i+1}``, ``Ce_in`` and ``Ce_out`` (``Ce_in1``, ``Ce_in2``, ``Ce_out1``, ``Ce_out2``). Readable text (build simulation block, warnings, limitation
prose) uses the table names. SPICE element names and JSON ``logical_name`` values keep
the circuit names; the SPICE deck carries a ``* names:`` comment that maps them.

Low-pass and high-pass names (``C1``, ``L1``) are the same in both places and pass
through unchanged. A physical part of a parallel pair has a one-letter suffix
(``CK1A``, ``CK1B``); it reads as ``Cs12 (part A)``. The assumed stray across a pair is
``CSTRAY_`` plus the pair's name (``CSTRAY_CK1``); it reads as ``Cs12 stray``. A chip
inductor's self-capacitance is ``CSELF_`` plus the inductor's name (``CSELF_LT1``); it
reads as ``L1 self-capacitance``. A tank's trimmer is ``CTRIM_`` plus the tank's name
(``CTRIM_CT1``, read as ``Cp1 trimmer``) and its assumed series inductance ``LTRIM_``
(``Cp1 trimmer inductance``); an adjustable T's trimmer is ``CTRIM_CK1`` (``Cs12 trimmer``) and an
adjustable tapped end's ``CTRIM_CIN`` (``Ce_in trimmer``). A coupler built as a capacitor T has arms ``CK1A`` and ``CK1B``
(``Cs12 (part A)``, ``Cs12 (part B)``), a shunt ``CK1G`` (``Cs12 shunt``) and the junction
stray ``CSTRAY_CK1G`` (``Cs12 junction stray``).
"""

import re
from collections.abc import Iterable

from .circuit_model import NamedCircuit

_INDEXED = re.compile(r"^(CT|LT|CK)(\d+)([A-Z]?)$")
_END = re.compile(r"^(CIN|COUT)([12]?)([A-Z]?)$")
_END_NAMES = {"CIN": "Ce_in", "COUT": "Ce_out"}
_NUMBERED = re.compile(r"^([A-Za-z_]+?)(\d+)$")
# Name prefix of the assumed stray capacitor across a parallel pair.
STRAY_PREFIX = "CSTRAY_"
# Name prefix of an inductor's self-capacitance across it.
SELF_CAPACITANCE_PREFIX = "CSELF_"
# Name prefixes of a tank's trimmer (its capacitance at the knob setting) and of the
# series inductance its fit assumes.
TRIMMER_PREFIX = "CTRIM_"
TRIMMER_INDUCTANCE_PREFIX = "LTRIM_"


def series_inductance_name(element_name: str) -> str:
    """The SPICE name of a capacitor's series inductance (``LTRIM_CT1`` for a trimmer)."""
    if element_name.startswith(TRIMMER_PREFIX):
        return TRIMMER_INDUCTANCE_PREFIX + element_name.removeprefix(TRIMMER_PREFIX)
    return f"LSERIES{element_name}"


def _with_part_suffix(name: str, suffix: str) -> str:
    return f"{name} (part {suffix})" if suffix else name


# The suffix of a capacitor T's shunt to ground (``CK1G``); a pair's parts are A and B.
TEE_SHUNT_SUFFIX = "G"


def is_tee_shunt(name: str) -> bool:
    """Whether ``name`` is a capacitor T's shunt (``CK1G``)."""
    match = _INDEXED.match(name)
    return bool(match) and match.group(1) == "CK" and match.group(3) == TEE_SHUNT_SUFFIX


def display_component_name(name: str) -> str:
    """Return the component-table name for a circuit element name."""
    if name.startswith(STRAY_PREFIX):
        inner = name.removeprefix(STRAY_PREFIX)
        if is_tee_shunt(inner):
            return f"{display_component_name(inner[:-1])} junction stray"
        return f"{display_component_name(inner)} stray"
    if name.startswith(SELF_CAPACITANCE_PREFIX):
        inductor = name.removeprefix(SELF_CAPACITANCE_PREFIX)
        return f"{display_component_name(inductor)} self-capacitance"
    if name.startswith(TRIMMER_PREFIX):
        return f"{display_component_name(name.removeprefix(TRIMMER_PREFIX))} trimmer"
    if name.startswith(TRIMMER_INDUCTANCE_PREFIX):
        tank = name.removeprefix(TRIMMER_INDUCTANCE_PREFIX)
        return f"{display_component_name(tank)} trimmer inductance"
    match = _INDEXED.match(name)
    if match:
        prefix, index_text, suffix = match.groups()
        index = int(index_text)
        if prefix == "CT":
            return _with_part_suffix(f"Cp{index}", suffix)
        if prefix == "LT":
            return _with_part_suffix(f"L{index}", suffix)
        if suffix == TEE_SHUNT_SUFFIX:
            return f"Cs{index}{index + 1} shunt"
        return _with_part_suffix(f"Cs{index}{index + 1}", suffix)
    match = _END.match(name)
    if match:
        base, tap, suffix = match.groups()
        return _with_part_suffix(f"{_END_NAMES[base]}{tap}", suffix)
    return name


def format_name_list(names: Iterable[str]) -> str:
    """Join part names, writing three or more consecutive ones as a range (``L1–L3``)."""
    ordered = list(dict.fromkeys(names))
    pieces: list[str] = []
    index = 0
    while index < len(ordered):
        match = _NUMBERED.match(ordered[index])
        end = index
        if match:
            prefix, number = match.group(1), int(match.group(2))
            while end + 1 < len(ordered):
                following = _NUMBERED.match(ordered[end + 1])
                if not following or following.group(1) != prefix:
                    break
                if int(following.group(2)) != number + (end + 1 - index):
                    break
                end += 1
        if end - index >= 2:
            pieces.append(f"{ordered[index]}–{ordered[end]}")
        else:
            pieces.extend(ordered[index : end + 1])
        index = end + 1
    return ", ".join(pieces)


def spice_names_comment(circuit: NamedCircuit) -> str | None:
    """Return a ``* names:`` SPICE comment mapping element names to table names.

    Parallel parts are joined with ``+`` (``CT2A+CT2B=Cp2``) and a capacitor T's arms and
    shunt with ``,`` (``CK1A,CK1B,CK1G=Cs12``). Returns ``None`` when every element already
    uses its table name (low-pass and high-pass decks).
    """
    groups: dict[str, list[str]] = {}
    for element in circuit.elements:
        if element.fixed and not element.name.startswith(TRIMMER_PREFIX):
            # Assumed parasitics are named in their own comment, not as a part; a trimmer
            # is a part, set by tuning rather than varied.
            continue
        logical = element.logical_name or element.name
        groups.setdefault(logical, []).append(element.name)
    if all(display_component_name(logical) == logical for logical in groups):
        return None

    def joined(logical: str, names: list[str]) -> str:
        # A T's parts (arms, shunt, an adjustable T's trimmer) are listed, not added.
        tee = any(map(is_tee_shunt, names)) or (
            logical.startswith("CK") and f"{TRIMMER_PREFIX}{logical}" in names
        )
        return ("," if tee else "+").join(names)

    pairs = (
        f"{joined(logical, names)}={display_component_name(logical)}"
        for logical, names in groups.items()
    )
    return "* names: " + " ".join(pairs)
