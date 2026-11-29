"""Generate and compare the HF baseline corpus.

The corpus (``tests/fixtures/hf_baseline.json``) records, for a fixed set of HF designs
(1.8-30 MHz; low-pass, high-pass and band-pass; every response type; orders 3, 5 and 9;
E12, E24 and E96; toroid suggestions on), the physical facts each output states: the
calculated values, each capacitor's chosen parts and status, the toroid picks, the
band-pass response check, both SPICE decks, and the build simulation's measurements and
tolerance cases. It was generated once from the release before the worst-case capacitor
rule and is never regenerated to absorb a change.

A later change may alter these facts only in the ways the VHF/UHF work permits:

(a) a capacitor choice that the worst-case rule changes;
(b) a new inductor kind that qualifies;
(c) build-simulation numbers that shift because stray and self-capacitance are modelled;
(d) the band-pass trimmer split;
(e) tolerance cases that use each part's own tolerance;
(f) band-pass build measurements taken from the true peak nearest the center (the
    refinement once took a two-point "plateau" at f0, the sweep's middle point and the
    exact center one rounding step apart, or a noise bump, as the peak; a peak now needs a
    prominence of at least the gain tolerance; user decision 2026-11-22);
(g) tolerance cases in which a value without a sourced part (a part the sourced table does
    not list, or a calculated value used without a part) varies by the larger of its grade
    floor and 5%, not by 5% alone (the small-capacitor rules). It explains a build item only
    where the design recorded under the old 5% rule (``record_without_floor``) shows that
    the floor moved it, and only when that record is exactly the item's reviewed value from
    before the floor (``floor_explains``): the floor must explain the whole change. The
    allow-list keeps that value as ``after_without_floor``, which the test re-checks.

Each changed item is listed in ``tests/fixtures/hf_baseline_allowed_changes.json`` with
its kind and reason; ``tests/test_hf_baseline.py`` fails on any change that is not listed,
and on any listed change that no longer happens.

The corpus predates the 3.0.0 names. The recorder reads the toroid picks from the
generic ``inductor_suggestions`` record (toroid kind) and maps the renamed build method
``suggested_inductor`` (kind ``toroid``) back to the recorded
``verified_toroid_integer_turns``, so a rename is never a recorded change and only the
physical facts are compared.

Usage (from the repository root)::

    uv run python -m tests.hf_baseline_tool --write-corpus     # only from the old release
    uv run python -m tests.hf_baseline_tool --write-allowed    # after reviewing every diff
    uv run python -m tests.hf_baseline_tool --report           # print the current diffs
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import re
import shlex
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"
CORPUS_PATH = FIXTURES / "hf_baseline.json"
ALLOWED_PATH = FIXTURES / "hf_baseline_allowed_changes.json"

SERIES = ("E12", "E24", "E96")
# The deck with chosen parts is recorded for this series; the JSON records every series.
SPICE_SERIES = "E24"

# Which permitted kinds may explain a change to each item type. Items whose type is not
# listed, or lists no kind (the calculated values, the exact deck, the response check), may
# never change.
ITEM_KINDS: dict[str, frozenset[str]] = {
    "capacitor": frozenset("a"),
    "toroid": frozenset("b"),
    "response_check": frozenset(),
    "values": frozenset(),
    "spice_exact": frozenset(),
    "spice_nominal": frozenset("abcd"),
    # The ideal circuit's build measurement changes only by the reference-peak fix (f).
    "build_calculated": frozenset("f"),
    "build_parts": frozenset("abd"),
    "build_nominal": frozenset("abcdf"),
    "build_summaries": frozenset("abcdefg"),
    "build_cases": frozenset("abcdefg"),
}

# Relative tolerance for measured numbers: refinement is deterministic, but the last bits
# of libm results can differ between platforms.
MEASUREMENT_REL_TOL = 1e-7
VALUE_REL_TOL = 1e-12


@dataclass(frozen=True)
class Design:
    """One HF design in the corpus."""

    case_id: str
    argv: tuple[str, ...]
    category: str
    build_series: str | None


_LADDER_FREQUENCIES = (
    "1.8MHz",
    "3.5MHz",
    "7.1MHz",
    "10.1MHz",
    "14.2MHz",
    "18.1MHz",
    "21MHz",
    "24.9MHz",
    "28MHz",
    "30MHz",
)
_BANDS = (
    ("1.9MHz", "50kHz"),
    ("3.6MHz", "100kHz"),
    ("7.1MHz", "200kHz"),
    ("10.12MHz", "300kHz"),
    ("14.2MHz", "350kHz"),
    ("18.1MHz", "500kHz"),
    ("21.2MHz", "500kHz"),
    ("24.9MHz", "800kHz"),
    ("28.5MHz", "1MHz"),
)
_TYPES = ("bw", "ch", "bs")
_ORDERS = (3, 5, 9)


def designs() -> tuple[Design, ...]:
    """The corpus designs, in a fixed order.

    Every ladder (type, order, topology) appears once, at a frequency that rotates
    through the HF bands; one topology of each (type, order) also runs the build
    simulation, with the series rotating. Every band-pass (type, order) appears once;
    orders 3 and 5 run the build (order 9 costs several seconds per run).
    """
    items: list[Design] = []
    index = 0
    for alias in ("lp", "hp"):
        for type_index, kind in enumerate(_TYPES):
            for order_index, order in enumerate(_ORDERS):
                for topology_index, topology in enumerate(("pi", "t")):
                    frequency = _LADDER_FREQUENCIES[index % len(_LADDER_FREQUENCIES)]
                    index += 1
                    ripple = ("-r", "0.5") if kind == "ch" else ()
                    builds = topology_index == (type_index + order_index) % 2
                    series = SERIES[(type_index * 3 + order_index) % 3] if builds else None
                    items.append(
                        Design(
                            case_id=f"{alias}-{kind}-{topology}-{frequency}-n{order}",
                            argv=(alias, kind, topology, frequency, "-n", str(order), *ripple),
                            category={"lp": "lowpass", "hp": "highpass"}[alias],
                            build_series=series,
                        )
                    )
    for type_index, kind in enumerate(_TYPES):
        for order_index, order in enumerate(_ORDERS):
            center, bandwidth = _BANDS[(type_index * 3 + order_index) % len(_BANDS)]
            ripple = ("-r", "0.5") if kind == "ch" else ()
            series = SERIES[(type_index + order_index) % 3] if order != 9 else None
            items.append(
                Design(
                    case_id=f"bp-{kind}-top-{center}-{bandwidth}-n{order}",
                    argv=("bp", kind, "top", "-f", center, "-b", bandwidth, "-n", str(order))
                    + ripple,
                    category="bandpass",
                    build_series=series,
                )
            )
    return tuple(items)


def _run_cli(*argv: str) -> str:
    """Run ``filter-calc *argv`` in-process and return its standard output."""
    from filter_lib import cli

    saved = sys.argv
    sys.argv = ["filter-calc", *argv]
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            cli.main()
    except SystemExit as exit_:
        if exit_.code not in (0, None):
            message = f"filter-calc {shlex.join(argv)} failed: {err.getvalue()}"
            raise RuntimeError(message) from exit_
    finally:
        sys.argv = saved
    return out.getvalue()


# -- Normalizing the JSON into recorded facts ----------------------------------------


def _part_values(selected: dict | None) -> list[float] | None:
    if selected is None:
        return None
    return [part["value_farads"] for part in selected["components"]]


def _capacitor_rows(document: dict, category: str) -> list[dict]:
    components = document["components"]
    if category == "bandpass":
        groups = ("tank_capacitors", "coupling_capacitors", "end_coupling_capacitors")
        return [row for group in groups for row in components[group]]
    return components["capacitors"]


def _value_rows(document: dict) -> list[list]:
    components = document["components"]
    rows = []
    for group in components.values():
        for row in group:
            value = row.get("value_farads", row.get("value_henries"))
            rows.append([row["name"], value])
    return rows


def _toroid_rows(document: dict, category: str) -> dict[str, list]:
    inductors = document["components"]["inductors"]
    if category == "bandpass":
        # Every resonator has the same inductance, so one candidate list serves them all.
        return {"resonators": _toroid_pick(inductors[0])}
    return {row["name"]: _toroid_pick(row) for row in inductors}


def _toroid_pick(inductor: dict) -> list:
    """The toroid kind's suggestions of one inductor, as the corpus recorded them."""
    kinds = inductor["inductor_suggestions"]["kinds"]
    [toroids] = [group for group in kinds if group["kind"] == "toroid"]
    return [
        [
            item["part_name"],
            item["build"]["winding"]["turns"],
            item["build"]["winding"]["l_actual_henries"],
            item["status"],
        ]
        for item in toroids["suggestions"]
    ]


# The build method's 3.0.0 name, mapped back to the name the corpus recorded.
_RECORDED_METHODS = {("suggested_inductor", "toroid"): "verified_toroid_integer_turns"}


def _recorded_method(part: dict) -> str:
    return _RECORDED_METHODS.get((part["method"], part.get("inductor_kind")), part["method"])


def _measurement(measurement: dict) -> dict:
    keys = (
        "f_low_hz",
        "f_high_hz",
        "worst_design_passband_gain_db",
        "peak_transducer_gain_db",
        "edge_at_simulation_grid_boundary",
        "measurement_converged",
    )
    return {key: measurement.get(key) for key in keys}


def _spice_elements(deck: str) -> list[list]:
    """The deck's element lines (name, nodes, value), without comments or controls."""
    rows = []
    for line in deck.splitlines():
        if not line or line.startswith(("*", ".")):
            continue
        fields = line.split()
        if fields[0].upper().startswith("V"):
            rows.append(fields)
            continue
        rows.append([fields[0], fields[1], fields[2], float(fields[3])])
    return rows


def record(design: Design) -> dict[str, object]:
    """Return ``{item: facts}`` for one corpus design, from the CLI's own output."""
    items: dict[str, object] = {}
    for series in SERIES:
        document = json.loads(_run_cli(*design.argv, "--format", "json", "--eseries", series))
        if series == SERIES[0]:
            items["values"] = _value_rows(document)
            for name, picks in _toroid_rows(document, design.category).items():
                items[f"toroid:{name}"] = picks
            if design.category == "bandpass":
                items["response_check"] = document["response_validation_status"]
        for row in _capacitor_rows(document, design.category):
            match = row["standard_match"]
            items[f"capacitor:{series}:{row['name']}"] = {
                "status": match["status"],
                "kind": None if match["selected"] is None else match["selected"]["kind"],
                "parts": _part_values(match["selected"]),
            }
    items["spice_exact"] = _spice_elements(
        _run_cli(*design.argv, "--format", "spice", "--spice-realization", "exact")
    )
    items["spice_nominal"] = _spice_elements(
        _run_cli(*design.argv, "--format", "spice", "--eseries", SPICE_SERIES)
    )
    if design.build_series is not None:
        build = json.loads(
            _run_cli(
                *design.argv, "--format", "json", "--sim-build", "--eseries", design.build_series
            )
        )
        items["build_calculated"] = _measurement(build["simulated"]["measurement"])
        items["build_nominal"] = _measurement(build["nominal_build"]["measurement"])
        items["build_parts"] = [
            [
                part["logical_name"],
                part["kind"],
                part["physical_parts_si"],
                part["core_name"],
                part["turns"],
                _recorded_method(part),
                part["status"],
            ]
            for part in build["nominal_build"]["substitutions"]
        ]
        analysis = build["tolerance_analysis"]
        items["build_summaries"] = [
            [
                summary["metric"],
                summary["minimum"],
                summary["p50"],
                summary["maximum"],
                summary["included_cases"],
                summary["omitted_cases"],
            ]
            for summary in analysis["metric_summaries"]
        ]
        items["build_cases"] = [
            [
                case["case_id"],
                [[f["physical_element_name"], f["factor"]] for f in case["component_factors"]],
                _measurement(case["measurement"]),
            ]
            for case in analysis["cases"]
        ]
    return items


def generate() -> dict:
    """Return the whole corpus as a JSON-ready dict."""
    return {
        "description": (
            "HF baseline corpus; see tests/hf_baseline_tool.py. Never regenerate it to "
            "absorb a change: list the change in hf_baseline_allowed_changes.json."
        ),
        "designs": {design.case_id: record(design) for design in designs()},
    }


def _corpus_text(corpus: dict) -> str:
    """The corpus as JSON with one line per item, so it stays small and easy to read."""
    lines = ["{", f' "description": {json.dumps(corpus["description"])},', ' "designs": {']
    design_blocks = []
    for case_id, items in corpus["designs"].items():
        item_lines = ",\n".join(
            f"   {json.dumps(item)}: {json.dumps(facts)}" for item, facts in items.items()
        )
        design_blocks.append(f"  {json.dumps(case_id)}: {{\n{item_lines}\n  }}")
    lines.append(",\n".join(design_blocks))
    lines.extend((" }", "}"))
    return "\n".join(lines) + "\n"


# -- Comparing -------------------------------------------------------------------------


def item_type(item: str) -> str:
    """The type of an item key (``capacitor:E24:C1`` -> ``capacitor``)."""
    return item.split(":", 1)[0]


def _close(expected: object, actual: object, rel_tol: float, abs_tol: float = 0.0) -> bool:
    if isinstance(expected, bool) or isinstance(actual, bool):
        return expected is actual
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)):
        if expected == actual:
            return True
        if not (math.isfinite(expected) and math.isfinite(actual)):
            return False
        return math.isclose(expected, actual, rel_tol=rel_tol, abs_tol=abs_tol)
    if isinstance(expected, dict) and isinstance(actual, dict):
        return expected.keys() == actual.keys() and all(
            _close(expected[key], actual[key], rel_tol, abs_tol) for key in expected
        )
    if isinstance(expected, list) and isinstance(actual, list):
        return len(expected) == len(actual) and all(
            _close(left, right, rel_tol, abs_tol) for left, right in zip(expected, actual)
        )
    return expected == actual


# Items holding only measurements (Hz, dB, case factors near 1, counts): a tiny absolute
# floor keeps a gain of 0 dB from differing with -1e-15 dB. Every other item holds
# capacitances or inductances, which must keep a purely relative comparison.
_MEASUREMENT_ITEMS = frozenset(
    {"build_calculated", "build_nominal", "build_summaries", "build_cases"}
)


def _same(item: str, expected: object, actual: object) -> bool:
    kind = item_type(item)
    if kind in _MEASUREMENT_ITEMS:
        return _close(expected, actual, MEASUREMENT_REL_TOL, 1e-9)
    if kind in {"values", "spice_exact"}:
        return _close(expected, actual, VALUE_REL_TOL)
    return _close(expected, actual, MEASUREMENT_REL_TOL)


def changed_items(expected: dict[str, object], actual: dict[str, object]) -> dict[str, tuple]:
    """``{item: (expected, actual)}`` for every item that differs (or appears/disappears)."""
    changes = {}
    for item in sorted(set(expected) | set(actual)):
        before, after = expected.get(item), actual.get(item)
        if item not in expected or item not in actual or not _same(item, before, after):
            changes[item] = (before, after)
    return changes


def load_corpus() -> dict:
    return json.loads(CORPUS_PATH.read_text(encoding="utf-8"))


def load_allowed() -> dict[tuple[str, str], dict]:
    """``{(case_id, item): entry}`` from the allow-list (empty when there is none)."""
    if not ALLOWED_PATH.exists():
        return {}
    entries = json.loads(ALLOWED_PATH.read_text(encoding="utf-8"))["changes"]
    return {(entry["case"], entry["item"]): entry for entry in entries}


# -- Describing a change for the allow-list -------------------------------------------


def _format_pf(value: float) -> str:
    return f"{value * 1e12:.4g} pF"


def _describe_parts(facts: dict | None) -> str:
    if facts is None:
        return "absent"
    parts = facts.get("parts")
    if not parts:
        return f"no part ({facts.get('status')})"
    return " || ".join(_format_pf(value) for value in parts) + f" [{facts.get('status')}]"


_STRAY_NAME = re.compile(r"^CSTRAY_")
# A chip inductor's self-capacitance branch, named for the inductor it is across.
_SELF_CAPACITANCE_NAME = re.compile(r"^CSELF_(?P<inductor>\S+)$")


# The assumed stray across each pair in the corpus decks (the default policy).
_DEFAULT_STRAY_F = 0.2e-12


def _part_rows(rows: list | None, table_name: str) -> list:
    """The deck rows of a capacitor's parts (not its stray)."""
    return [
        row
        for row in rows or []
        if not _STRAY_NAME.match(str(row[0])) and _table_name(str(row[0])) == table_name
    ]


def _stray_across_a_pair(name: str, rows: list | None) -> bool:
    """Whether stray ``name`` is the default stray across a pair on the same terminals."""
    stray = next(row for row in rows or [] if row[0] == name)
    parts = _part_rows(rows, _table_name(name.removeprefix("CSTRAY_")))
    return (
        len(parts) >= 2
        and all(tuple(part[1:3]) == tuple(stray[1:3]) for part in parts)
        and math.isclose(stray[3], _DEFAULT_STRAY_F, rel_tol=1e-9)
    )


def _rows_are_the_recorded_parts(item_name: str, before: list, after: list, changes) -> bool:
    """Whether a changed capacitor's deck rows are its recorded parts on its old terminals."""
    table_name = item_name.split(":", 2)[2]
    old_rows = _part_rows(before, table_name)
    new_rows = _part_rows(after, table_name)
    recorded = (changes[item_name][1] or {}).get("parts") or []
    terminals = {tuple(row[1:3]) for row in old_rows}
    return (
        len(new_rows) == len(recorded)
        and len(terminals) == 1
        and all(tuple(row[1:3]) in terminals for row in new_rows)
        and _close(sorted(row[3] for row in new_rows), sorted(recorded), MEASUREMENT_REL_TOL)
    )


def _table_name(element: str) -> str:
    """The component-table name a deck element belongs to (``CT1A`` is Cp1, ``C1B`` is C1)."""
    from filter_lib.shared.circuit_display_names import display_component_name

    name = display_component_name(element).split(" (part ")[0]
    ladder_part = re.match(r"^([CL]\d+)[A-Z]$", name)
    return ladder_part[1] if ladder_part else name


def _changed_capacitors(changes: dict[str, tuple], series: str | None) -> list[str]:
    """Capacitors of ``series`` whose chosen parts changed (a status change alone does not)."""
    return [
        item
        for item, (before, after) in changes.items()
        if item.startswith(f"capacitor:{series}:")
        and (before or {}).get("parts") != (after or {}).get("parts")
    ]


def _build_pairs(parts: list) -> list[str]:
    """Names of the capacitors the build realized as a parallel pair."""
    return [row[0] for row in parts or [] if row[1] == "C" and len(row[2]) > 1]


def _parts_not_at_five_percent(parts: list) -> list[str]:
    """Capacitors with a part whose own tolerance differs from the old uniform 5%."""
    from fractions import Fraction

    from filter_lib.shared.capacitor_choice import part_pf, part_tolerance_pf
    from filter_lib.shared.eseries import DEFAULT_MATCH_POLICY

    names = []
    for name, kind, values, *_rest in parts or []:
        if kind != "C":
            continue
        for value in values:
            tolerance = part_tolerance_pf(part_pf(value), DEFAULT_MATCH_POLICY)
            if tolerance is not None and tolerance != part_pf(value) * Fraction(5, 100):
                names.append(name)
                break
    return names


def _parts_at_their_floor(parts: list) -> list[str]:
    """Capacitors with a part the sourced table does not list whose floor beats 5%."""
    from fractions import Fraction

    from filter_lib.shared.capacitor_choice import (
        part_pf,
        part_tolerance_pf,
        unsourced_tolerance_pf,
    )
    from filter_lib.shared.eseries import DEFAULT_MATCH_POLICY

    names = []
    for name, kind, values, *_rest in parts or []:
        if kind != "C":
            continue
        for value in values:
            exact = part_pf(value)
            if part_tolerance_pf(exact, DEFAULT_MATCH_POLICY) is None and unsourced_tolerance_pf(
                exact, DEFAULT_MATCH_POLICY
            ) != exact * Fraction(5, 100):
                names.append(name)
                break
    return names


def classify(
    design: Design,
    item: str,
    before: Any,
    after: Any,
    changes: dict[str, tuple],
    actual: dict,
    old_peaks: dict | None = None,
    unfloored: dict | None = None,
) -> tuple[list[str], str]:
    """Return the permitted kinds that explain a change, and a reason, by item type.

    A build change is explained by the causes present in that build: capacitor choices
    of its series that changed (a), a stray capacitor added across a pair (c), parts
    whose own tolerance is not the old uniform 5% (e), the reference-peak correction (f)
    when ``old_peaks`` (the design recorded under the old peak rule) shows that it moved this
    item, and the grade floor (g) when ``unfloored`` (the design recorded under the old 5%
    rule) shows that it moved this item. The ideal circuit's build measurement may change by
    (f) alone. A deck change is also explained by inductors now built as chip inductors (b),
    each with its self-capacitance across it (c).
    """
    kind = item_type(item)
    if kind == "capacitor":
        name = item.split(":", 1)[1]
        if before and after and before["parts"] == after["parts"]:
            return ["a"], (
                f"{name}: parts unchanged ({_describe_parts(after)}); at least one is not "
                "in the sourced table, so the nominal rule is kept and labelled"
            )
        return ["a"], (
            f"{name}: {_describe_parts(before)} -> {_describe_parts(after)} "
            "(worst-case interval rule)"
        )
    if kind == "spice_nominal":
        kinds, reasons = [], []
        names_before = {row[0] for row in before or []}
        names_after = {row[0] for row in after or []}
        added = sorted(name for name in names_after - names_before if _STRAY_NAME.match(name))
        # A stray is the assumed 0.2 pF across a parallel pair: two or more parts of the
        # same capacitor on the stray's own terminals.
        if any(not _stray_across_a_pair(name, after) for name in added):
            return [], "not a permitted change"
        if added:
            kinds.append("c")
            reasons.append(f"stray capacitor across each pair ({', '.join(added)})")
        # An inductor with a self-capacitance branch is a chip inductor: its value is the
        # part model's L0, which the new kind (b) and the branch (c) explain together. It
        # counts only when the inductor is still on its original terminals and the branch
        # is across those same terminals.
        terminals_before = {row[0]: tuple(row[1:3]) for row in before or []}
        terminals_after = {row[0]: tuple(row[1:3]) for row in after or []}
        chips = sorted(
            inductor
            for name in names_after - names_before
            if (match := _SELF_CAPACITANCE_NAME.match(name))
            and (inductor := match["inductor"]).startswith("L")
            and inductor in terminals_before
            and terminals_before[inductor] == terminals_after.get(inductor) == terminals_after[name]
        )
        self_capacitance = {f"CSELF_{inductor}" for inductor in chips}
        if chips:
            kinds.extend(code for code in ("b", "c") if code not in kinds)
            reasons.append(
                f"inductors built as chip inductors with their self-capacitance "
                f"({', '.join(chips)})"
            )

        changed = _changed_capacitors(changes, SPICE_SERIES)
        # The table name of each changed capacitor (``capacitor:E24:Cp1`` is Cp1).
        changed_names = {item_name.split(":", 2)[2] for item_name in changed}

        def unexplained(rows, explained=frozenset()):
            return [
                row
                for row in rows or []
                if not _STRAY_NAME.match(str(row[0]))
                and row[0] not in self_capacitance
                and row[0] not in chips
                and _table_name(str(row[0])) not in explained
            ]

        if _close(unexplained(before), unexplained(after), MEASUREMENT_REL_TOL):
            return kinds, "; ".join(reasons)
        # Every remaining difference must be in a changed capacitor's own rows, and those
        # rows must be its recorded new parts on its original terminals.
        if (
            not changed
            or not _close(
                unexplained(before, changed_names),
                unexplained(after, changed_names),
                MEASUREMENT_REL_TOL,
            )
            or not all(
                _rows_are_the_recorded_parts(item_name, before, after, changes)
                for item_name in changed
            )
        ):
            return [], "not a permitted change"
        kinds.append("a")
        reasons.append(f"chosen parts changed ({', '.join(changed)})")
        return kinds, "; ".join(reasons)
    if kind == "build_parts":
        changed = _changed_capacitors(changes, design.build_series)
        if changed:
            return ["a"], f"chosen parts changed ({', '.join(changed)})"
        # Each row ends with the substitution's status.
        relabelled = sorted(
            {row[0] for row in after or [] if row[-1] == "tolerance_not_sourced"}
            - {row[0] for row in before or [] if row[-1] == "tolerance_not_sourced"}
        )
        if relabelled and [row[:-1] for row in before] == [row[:-1] for row in after]:
            return [
                "a"
            ], f"parts unchanged, labelled tolerance not sourced ({', '.join(relabelled)})"
        return [], "not a permitted change"
    peak_fix = old_peaks is not None and not _same(item, old_peaks.get(item), after)
    floor_fix = unfloored is not None and not _same(item, unfloored.get(item), after)
    if kind == "build_calculated":
        # Only the fix may move it: under the old rule it must equal the corpus.
        if peak_fix and _same(item, before, old_peaks.get(item)):
            return ["f"], "-3 dB points measured from the true peak (nearest the center)"
        return [], "not a permitted change"
    if kind in {"build_nominal", "build_summaries", "build_cases"}:
        parts = actual.get("build_parts")
        causes = (
            ("a", _changed_capacitors(changes, design.build_series), "new capacitor choices"),
            ("c", _build_pairs(parts), "a fixed stray across each pair"),
            ("e", _parts_not_at_five_percent(parts), "parts at their own tolerance"),
            (
                "f",
                ["nearest the center"] if peak_fix else [],
                "-3 dB points measured from the true peak",
            ),
            (
                "g",
                _parts_at_their_floor(parts) if floor_fix else [],
                "values without a sourced part at their grade floor",
            ),
        )
        if kind == "build_nominal":
            # The nominal build has no tolerance cases.
            causes = (*causes[:2], causes[3])
        kinds = [code for code, names, _text in causes if names]
        reason = "; ".join(f"{text} ({', '.join(names)})" for _code, names, text in causes if names)
        return kinds, reason
    return [], "not a permitted change"


@contextlib.contextmanager
def _without_trimmers():
    """Resolve parts with no tank sizing, so every tank is its standard-value choice."""
    from filter_lib.design import part_resolution

    saved = part_resolution.size_tanks
    part_resolution.size_tanks = lambda *_args, **_kwargs: {}
    try:
        yield
    finally:
        part_resolution.size_tanks = saved


def record_without_trimmers(design: Design) -> dict[str, object]:
    """``record(design)`` with every tank built as its standard-value choice, no trimmer.

    Only the difference between this and ``record`` is the trimmer split's effect (kind d).
    """
    with _without_trimmers():
        return record(design)


@contextlib.contextmanager
def _without_floor():
    """Vary every value without a sourced part by 5% (or the override) alone, no floor."""
    from filter_lib.shared import capacitor_choice

    saved = capacitor_choice.unsourced_tolerance_pf

    def five_percent(value_pf, policy):
        return (
            value_pf
            * capacitor_choice._exact(capacitor_choice.policy_not_sourced_pct(policy))
            / 100
        )

    capacitor_choice.unsourced_tolerance_pf = five_percent
    try:
        yield
    finally:
        capacitor_choice.unsourced_tolerance_pf = saved


def record_without_floor(design: Design, *, trimmers: bool = True) -> dict[str, object]:
    """``record(design)`` under the old rule: a value without a sourced part varies by 5%.

    Only the difference between this and ``record`` is the grade floor's effect (kind g).
    ``trimmers`` false records it without the trimmer split as well.
    """
    with _without_floor():
        if trimmers:
            return record(design)
        with _without_trimmers():
            return record(design)


def _has_unsourced_build_part(record_: dict) -> bool:
    """Whether the design's build uses a capacitor part the sourced table does not list."""
    return any(
        row[1] == "C" and row[-1] == "tolerance_not_sourced"
        for row in record_.get("build_parts") or []
    )


def record_with_old_peak_rule(design: Design, *, trimmers: bool = True) -> dict[str, object]:
    """``record(design)`` with response refinement as before the reference-peak fix.

    Every local maximum counts as a peak (no prominence), and no evaluated dip splits a
    region, so a rounding-step pair or a noise bump near the center can be taken as the
    peak. Only the difference between this and ``record`` is the fix's effect (kind f).
    ``trimmers`` false records it without the trimmer split as well.
    """
    from filter_lib.shared import response_refinement

    saved = (response_refinement.PEAK_PROMINENCE_DB, response_refinement._hidden_dips)
    response_refinement.PEAK_PROMINENCE_DB = 0.0
    response_refinement._hidden_dips = lambda *_args: []
    try:
        if trimmers:
            return record(design)
        with _without_trimmers():
            return record(design)
    finally:
        response_refinement.PEAK_PROMINENCE_DB, response_refinement._hidden_dips = saved


# A deck row of a tank: its fixed part(s), the stray across them, its trimmer and the
# trimmer's series inductance (``CT1``, ``CT1A``, ``CSTRAY_CT1``, ``CTRIM_CT1``, ``LTRIM_CT1``).
_TANK_ROW = re.compile(r"^(?:CT(\d+)[A-Z]?|CSTRAY_CT(\d+)|CTRIM_CT(\d+)|LTRIM_CT(\d+))$")
_SPLIT_METHOD = "fixed_plus_trimmer"


def _tank_of_row(name: str) -> str | None:
    """The tank (``CT1``) a deck row belongs to, or ``None`` for any other row."""
    match = _TANK_ROW.match(name)
    return None if match is None else f"CT{next(group for group in match.groups() if group)}"


def _deck_tanks(rows: Any) -> set[str]:
    return {
        str(row[0]).removeprefix("CTRIM_") for row in rows or [] if str(row[0]).startswith("CTRIM_")
    }


def _parts_tanks(parts: Any) -> set[str]:
    return {row[0] for row in parts or [] if row[5] == _SPLIT_METHOD}


def _deck_differs_only_in_tanks(
    before: Any, after: Any, tanks: set[str], split_rows: dict[str, list]
) -> bool:
    """Whether a deck matches the one recorded without trimmers but for those tanks' rows.

    Every other row must be the same, the trimmed tanks must be exactly the tanks the build
    splits, and each one's rows must be the split's own rows (``split_rows``): names,
    terminals and values.
    """

    def other(rows):
        return [row for row in rows or [] if _tank_of_row(str(row[0])) not in tanks]

    if tanks != set(split_rows):
        return False
    if not _close(other(before), other(after), MEASUREMENT_REL_TOL):
        return False
    return all(
        _close(
            sorted(row for row in after or [] if _tank_of_row(str(row[0])) == tank),
            sorted(split_rows[tank]),
            MEASUREMENT_REL_TOL,
        )
        for tank in tanks
    )


_SPLIT_ROWS: dict[str, dict[str, list]] = {}


def split_rows(design: Design) -> dict[str, list]:
    """Each trimmed tank's rows as the chosen-parts deck must give them, from the build's
    own record of its split (the deck's series, default build settings): the fixed parts
    and their stray across the tank (node ``i`` to ground), the trimmer at its nominal
    setting from the tank's node to its series node, and the trimmer's series inductance
    from there to ground."""
    if design.case_id not in _SPLIT_ROWS:
        build = json.loads(
            _run_cli(*design.argv, "--format", "json", "--sim-build", "--eseries", SPICE_SERIES)
        )
        rows: dict[str, list] = {}
        for part in build["nominal_build"]["substitutions"]:
            if part["method"] != _SPLIT_METHOD:
                continue
            tank, trimmer = part["logical_name"], part["trimmer"]
            node, series = tank.removeprefix("CT"), f"NSERIESCTRIM_{tank}"
            values = part["physical_parts_si"]
            suffixes = [""] if len(values) == 1 else [chr(ord("A") + i) for i in range(len(values))]
            tank_rows = [
                [f"{tank}{suffix}", node, "0", value] for suffix, value in zip(suffixes, values)
            ]
            if part["stray_capacitance_f"]:
                tank_rows.append([f"CSTRAY_{tank}", node, "0", part["stray_capacitance_f"]])
            setting = trimmer["nominal_setting"]["setting_f"]
            tank_rows.append([f"CTRIM_{tank}", node, series, setting])
            tank_rows.append([f"LTRIM_{tank}", series, "0", trimmer["series_inductance_h"]])
            rows[tank] = tank_rows
        _SPLIT_ROWS[design.case_id] = rows
    return _SPLIT_ROWS[design.case_id]


def _parts_differ_only_in_tanks(before: Any, after: Any, tanks: set[str]) -> bool:
    """Whether a build's parts match those recorded without trimmers but for those tanks."""

    def other(rows):
        return [row for row in rows or [] if row[0] not in tanks]

    return _close(other(before), other(after), MEASUREMENT_REL_TOL) and all(
        row[5] == _SPLIT_METHOD for row in after or [] if row[0] in tanks
    )


def _trimmer_explains(item: str, actual: dict, untrimmed: dict, design: Design) -> list[str]:
    """The tanks whose trimmer split alone explains the item's change from the untrimmed
    record; empty when anything else differs."""
    if item_type(item) == "spice_nominal":
        tanks = _deck_tanks(actual.get(item))
        ok = _deck_differs_only_in_tanks(
            untrimmed.get(item), actual.get(item), tanks, split_rows(design)
        )
    else:
        # Build items: the build's parts must differ only in the trimmed tanks; every
        # measurement then follows from them.
        tanks = _parts_tanks(actual.get("build_parts"))
        ok = _parts_differ_only_in_tanks(
            untrimmed.get("build_parts"), actual.get("build_parts"), tanks
        )
    return sorted(tanks) if tanks and ok else []


def _classify_with_trimmers(
    design: Design,
    item: str,
    corpus: dict,
    actual: dict,
    untrimmed: dict,
    untrimmed_changes: dict[str, tuple],
    old_peaks: dict | None,
    unfloored: dict | None = None,
) -> tuple[list[str], str]:
    """Explain an item the trimmer split moved (kind d).

    The item must differ from the design recorded without trimmers only in the trimmed
    tanks (``_trimmer_explains``), and what separates the corpus from that record must
    itself be a permitted change.
    """
    tanks = _trimmer_explains(item, actual, untrimmed, design)
    if not tanks:
        return [], "not a permitted change"
    kinds, reasons = ["d"], [f"tanks built as a fixed part plus a trimmer ({', '.join(tanks)})"]
    if item in untrimmed_changes:
        before, after = untrimmed_changes[item]
        inner, reason = classify(
            design, item, before, after, untrimmed_changes, untrimmed, old_peaks, unfloored
        )
        if not inner:
            return [], "not a permitted change"
        kinds = sorted({*inner, *kinds})
        reasons.insert(0, reason)
    return kinds, "; ".join(reasons)


# No reviewed value before the floor can be found for the item.
_UNCHECKED = object()


def reviewed_without_floor(previous: dict | None, corpus_value: Any) -> Any:
    """An item's reviewed value from before the floor, or ``_UNCHECKED``.

    That value is the stored ``after_without_floor`` of an entry that already has kind (g),
    else the reviewed ``after`` of the entry before the floor, else the corpus value. An
    entry with kind (g) but no stored value has none. It is copied, never re-measured, into
    each new entry, so regenerating the allow-list cannot move it.
    """
    if previous is None:
        return corpus_value
    if "after_without_floor" in previous:
        return previous["after_without_floor"]
    if "g" not in previous["kinds"]:
        return previous["after"]
    return _UNCHECKED


def floor_explains(item: str, unfloored: Any, previous: dict | None, corpus_value: Any) -> bool:
    """Whether switching the floor off returns ``item`` to its reviewed value before the floor."""
    reviewed = reviewed_without_floor(previous, corpus_value)
    return reviewed is not _UNCHECKED and _same(item, reviewed, unfloored)


def current_changes() -> list[dict]:
    """Every change between the corpus and the current code, classified."""
    corpus = load_corpus()["designs"]
    allowed = load_allowed()
    changes = []
    for design in designs():
        expected = corpus[design.case_id]
        actual = record(design)
        changed = changed_items(expected, actual)
        is_bandpass = design.category == "bandpass"
        untrimmed = record_without_trimmers(design) if is_bandpass and changed else None
        trimmed = (
            set()
            if untrimmed is None
            else {
                item for item in changed if not _same(item, untrimmed.get(item), actual.get(item))
            }
        )
        measured = any(item_type(item) in _MEASUREMENT_ITEMS for item in changed)
        old_peaks = record_with_old_peak_rule(design) if is_bandpass and measured else None
        untrimmed_peaks = (
            record_with_old_peak_rule(design, trimmers=False) if trimmed and measured else None
        )
        untrimmed_changes = {} if untrimmed is None else changed_items(expected, untrimmed)
        # The grade floor's counterfactual, for builds with a part the table does not list.
        floored = measured and _has_unsourced_build_part(actual)
        unfloored = record_without_floor(design) if floored else None
        untrimmed_unfloored = (
            record_without_floor(design, trimmers=False) if floored and trimmed else None
        )
        for item, (before, after) in changed.items():
            if item in trimmed:
                kinds, reason = _classify_with_trimmers(
                    design,
                    item,
                    expected,
                    actual,
                    untrimmed,
                    untrimmed_changes,
                    untrimmed_peaks,
                    untrimmed_unfloored,
                )
            else:
                kinds, reason = classify(
                    design, item, before, after, changed, actual, old_peaks, unfloored
                )
            change = {
                "case": design.case_id,
                "item": item,
                "kinds": kinds,
                "reason": reason,
                # The reviewed new facts: any later change to the item fails the test.
                "after": after,
            }
            if "g" in kinds:
                previous = allowed.get((design.case_id, item))
                if floor_explains(item, unfloored[item], previous, before):
                    change["after_without_floor"] = reviewed_without_floor(previous, before)
                else:
                    change["kinds"], change["reason"] = [], "not a permitted change"
            changes.append(change)
    return changes


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Generate and compare the HF baseline corpus.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--write-corpus", action="store_true")
    group.add_argument("--write-allowed", action="store_true")
    group.add_argument("--report", action="store_true")
    args = parser.parse_args(argv)
    if args.write_corpus:
        FIXTURES.mkdir(exist_ok=True)
        CORPUS_PATH.write_text(_corpus_text(generate()), encoding="utf-8")
        return
    changes = current_changes()
    if args.report:
        for change in changes:
            print(f"{change['case']} {change['item']} {change['kinds']}: {change['reason']}")
        return
    unexplained = [change for change in changes if not change["kinds"]]
    if unexplained:
        for change in unexplained:
            print(f"NOT PERMITTED: {change['case']} {change['item']}", file=sys.stderr)
        raise SystemExit(1)
    ALLOWED_PATH.write_text(_allowed_text(changes), encoding="utf-8")


def _allowed_text(changes: list[dict]) -> str:
    """The allow-list as JSON with one line per change, so a review reads it entry by entry."""
    lines = ",\n".join(f"  {json.dumps(change, ensure_ascii=False)}" for change in changes)
    return '{\n "changes": [\n' + lines + "\n ]\n}\n"


if __name__ == "__main__":
    main()
