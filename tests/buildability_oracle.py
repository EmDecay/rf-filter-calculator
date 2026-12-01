"""The buildability truth table of spec section 13, applied to a matrix cell's fixed outcomes.

It reads only the outcomes the expectations fixture already holds for the cell (capacitors,
inductors, response check, preset design and build), never the product's verdict code, and
gives the verdict value the fixture records for the cell: the headline code (``H1``–``H5``)
and the codes of its lines with the parts they name. One fact the fixture holds nowhere else is
passed in: the band-pass tanks for which no trimmer fits (the verdict value's
``tanks_without_fit``, which the matrix test checks against the tank sizing itself).

Line codes (the product's JSON ``lines[].code``):

- ``because`` (headline 1), per part: ``below_smallest_sourced``, ``below_one_pf``,
  ``part_not_catalogued``, ``tolerance_unavailable``, ``no_trimmer_fit``,
  ``fit_not_demonstrated``, ``no_inductor``, ``forced_kind_fallback``;
- ``missed`` (headline 3): ``end_error`` and ``coupler_error`` (with the parts each names, as
  ``["coupler_error", [parts]]``: one entry per worst case as printed, with one decimal or more
  where one would print the limit), each failed response check, ``mask_missed``,
  ``loss_limit``, then the build's ``split_passband``, ``trimmer_out_of_range``,
  ``passband_moved`` and ``built_mask_missed``;
- ``not_checked`` (headline 4): ``shape_outside_tested_range``, ``mask_not_checked``,
  ``loss_not_stated`` or ``loss_no_part``, then the build's ``split_outside_qualified_range``,
  ``unresolved_cases``, ``landmark_not_measured`` and ``built_mask_not_checked``, or
  ``build_not_run`` without a build;
- ``assumes`` (never the headline), with the parts each names: ``toroid_winding``,
  ``trimmer_series_inductance``, ``trimmer_assumed_tolerances``, ``coupler_fallback``.

A band-pass cell's ``couplers`` outcome (phase 7) says how each inter-resonator coupler is
built: a capacitor T has catalogued parts, so its plain choice gives no cause and it enters no
tank need at an assumed tolerance; a T asked but not used is a ``coupler_fallback``; every
coupler with parts whose worst case is above X_CK (10 %) is a ``coupler_error`` (plan decision
PD23).

Its ``end_coupling`` outcome (phase 8) says how each end is built: a tapped end's pair is
catalogued, so its parts' plain choices give no cause and enter no tank need at an assumed
tolerance; a tapped end with no pair is ``no_tapped_pair`` on both its parts (``because``);
every end with parts whose worst case is above X_end (20 %) is an ``end_error`` naming its
parts (``["end_error", [parts]]``, before the coupler errors; plan decision PD24).

Its ``loss`` outcome (phase 10, spec section 11) decides the loss limit Y (1.5 dB): no build in
the matrix gives its resonators a Q, so the worst stated-Q scenario row decides; a pick whose
maker states no Q is ``loss_not_stated``. Its ``build`` record (phase 10) counts each case once,
as a failure or as not checked (``tests/build_limits_oracle.py``); each count above zero gives
its line.
"""

from __future__ import annotations

# A capacitor's no-part reason in the fixture (the warning text it is matched in).
BELOW_SMALLEST_SOURCED = "below the smallest sourced value (0.5 pF)"
BELOW_ONE_PF = ("below 1 pF", "Below 1 pF no part is chosen automatically")


def _capacitor_because(name: str, want: dict) -> list[str]:
    """The causes a capacitor's plain choice gives: no part (and no tolerance), or an unsourced part."""
    if "part" not in want:
        # A chosen part: catalogued when its tolerance comes from the sourced table.
        return [] if want["basis"] == "sourced" else ["part_not_catalogued"]
    if want["reason"] == BELOW_SMALLEST_SOURCED:
        codes = ["below_smallest_sourced"]
    elif want["reason"] in BELOW_ONE_PF:
        codes = ["below_one_pf"]
    else:
        raise ValueError(f"{name}: unknown no-part reason {want['reason']!r}")
    if want.get("fallback_tolerance_pf", "absent") is None:
        codes.append("tolerance_unavailable")
    return codes


# The coupler limit X_CK, in percent (spec section 13).
X_CK_PCT = 10.0


def _coupler_errors(couplers: dict) -> list:
    """One ``coupler_error`` entry per worst case as printed (one decimal), in chain order."""
    groups: dict[str, list[str]] = {}
    for name, want in couplers.items():
        pct = want.get("worst_case_pct")
        if pct is not None and pct > X_CK_PCT:
            # One decimal, or more where one would print the limit itself.
            digits = next(d for d in range(1, 8) if round(pct, d) > X_CK_PCT)
            groups.setdefault(f"{pct:.{digits}f}", []).append(name)
    return [["coupler_error", names] for names in groups.values()]


# The build's failure and not-checked lines, in the verdict's order, and the build record's count
# of cases each states.
BUILD_FAILURES = (
    ("split_passband", "split_passband_cases"),
    ("trimmer_out_of_range", "trimmer_out_of_range_cases"),
    ("passband_moved", "passband_moved_cases"),
    ("built_mask_missed", "mask_missed_cases"),
)
BUILD_NOT_CHECKED = (
    ("split_outside_qualified_range", "split_outside_qualified_range_cases"),
    ("unresolved_cases", "unresolved_cases"),
    ("landmark_not_measured", "landmark_not_measured_cases"),
    ("built_mask_not_checked", "mask_not_checked_cases"),
)


# The end limit X_end, in percent (spec section 13).
X_END_PCT = 20.0


def _end_errors(end_coupling: dict) -> list:
    """One ``end_error`` entry per worst case as printed, input end first, naming its parts."""
    groups: dict[str, list[str]] = {}
    for side, table in (("input", "Ce_in"), ("output", "Ce_out")):
        pct = end_coupling["worst_case_pct"][side]
        if pct is None or pct <= X_END_PCT:
            continue
        digits = next(d for d in range(1, 8) if round(pct, d) > X_END_PCT)
        names = [name for name in end_coupling["parts"] if name.startswith(table)]
        groups.setdefault(f"{pct:.{digits}f}", []).extend(names)
    return [["end_error", names] for names in groups.values()]


def _assumed(want: dict) -> bool:
    """Whether a capacitor beside a tank enters its need at an assumed tolerance.

    A capacitor with no part varies by its fallback tolerance (an assumption) unless that is
    unavailable (then it is held at its value, which is a cause, not an assumption); a chosen
    part not in the sourced table has an assumed tolerance too.
    """
    if "part" in want:
        return want.get("fallback_tolerance_pf") is not None
    return want["basis"] != "sourced"


def _beside(tank: str, count: int, tapped: set[str]) -> list[str]:
    """The couplers and series end capacitors at a band-pass tank ``Cp<i>`` (a tapped end's
    pair is catalogued, never an assumed input)."""
    index = int(tank.removeprefix("Cp"))
    names = []
    if index == 1 and "Ce_in" not in tapped:
        names.append("Ce_in")
    if index > 1:
        names.append(f"Cs{index - 1}{index}")
    if index < count:
        names.append(f"Cs{index}{index + 1}")
    if index == count and "Ce_out" not in tapped:
        names.append("Ce_out")
    return names


def expected_verdict(expected: dict, build: bool, tanks_without_fit: list[str] | None) -> dict:
    """The verdict value of a cell whose fixed outcomes are ``expected`` (field -> value).

    ``build``: the cell runs the build simulation. ``tanks_without_fit``: its band-pass tanks
    for which no trimmer fits (``None`` for a ladder). Every capacitor of the cell must be
    listed (``every_capacitor``).
    """
    because: dict[str, list[str]] = {}
    assumes: dict[str, list[str]] = {}
    [(scope, capacitors)] = expected["capacitors"].items()
    if scope != "every_capacitor":
        raise ValueError("the oracle needs every capacitor of the cell")
    inductors = expected["inductors"]
    tanks = [name for name, want in capacitors.items() if "tank_need_held_fixed" in want]
    couplers = expected.get("couplers") or {}
    tees = {name for name, want in couplers.items() if want["realization"] == "tee"}
    end_coupling = expected.get("end_coupling")
    # Each tapped end's parts (``Ce_in1``, ``Ce_in2``) and whether it has a catalogued pair.
    tapped_parts: dict[str, bool] = {}
    tapped: set[str] = set()
    if end_coupling is not None and end_coupling["realization"] == "tapped":
        for name, want in end_coupling["parts"].items():
            tapped_parts[name] = "part_pf" in want
            tapped.add(name[:-1])
    for name, want in couplers.items():
        if want["realization"] == "direct" and want["asked"] == "tee":
            assumes.setdefault("coupler_fallback", []).append(name)
    for name, want in capacitors.items():
        codes = []
        if name in tanks:
            fits = name not in tanks_without_fit and not (
                "part" in want and want["reason"] == BELOW_SMALLEST_SOURCED
            )
            if fits:
                # Built as a fixed part plus a trimmer: the fit decides, not the plain choice.
                if want["tank_need_held_fixed"]:
                    codes.append("fit_not_demonstrated")
                assumes.setdefault("trimmer_series_inductance", []).append(name)
                inductor = inductors[name.replace("Cp", "L")]
                default = inductor["default"]
                if (
                    default is None
                    or default["kind"] == "toroid"
                    or any(
                        other not in tees and _assumed(capacitors[other])
                        for other in _beside(name, len(tanks), tapped)
                    )
                ):
                    assumes.setdefault("trimmer_assumed_tolerances", []).append(name)
            else:
                # No trimmer fits: the build uses the plain choice, judged as well.
                if name in tanks_without_fit:
                    codes.append("no_trimmer_fit")
                codes += _capacitor_because(name, want)
        elif name in tees:
            codes = []
        elif name in tapped_parts:
            # A tapped end's part: its pair decides, never its plain choice.
            codes = [] if tapped_parts[name] else ["no_tapped_pair"]
        else:
            codes = _capacitor_because(name, want)
        if codes:
            because[name] = codes
    for name, want in inductors.items():
        if want["default"] is None:
            because[name] = ["no_inductor"]
        elif want["default"]["kind"] == "toroid":
            assumes.setdefault("toroid_winding", []).append(name)

    missed: list = (_end_errors(end_coupling) if end_coupling else []) + _coupler_errors(couplers)
    not_checked: list[str] = []
    response = expected.get("response_check")
    if response is not None:
        if response["status"] == "outside_tested_range":
            not_checked.append("shape_outside_tested_range")
        missed.extend(response["failed_checks"])
    design = expected.get("design")
    if design is not None:
        if design["containment"] == "mask_missed":
            missed.append("mask_missed")
        elif design["containment"] == "not_checked":
            not_checked.append("mask_not_checked")
    loss = expected.get("loss")
    if loss is not None:
        scenario = loss["scenario"]
        if scenario.get("part") is None:
            not_checked.append("loss_no_part")
        elif "not_checked" in scenario:
            not_checked.append("loss_not_stated")
        elif not scenario["meets_loss_limit_1_5_db"]:
            missed.append("loss_limit")
    if build:
        record = expected["build"]
        for code, key in BUILD_FAILURES:
            if record.get(key):
                missed.append(code)
        for code, key in BUILD_NOT_CHECKED:
            if record.get(key):
                not_checked.append(code)
    else:
        not_checked.append("build_not_run")

    if because:
        headline = "H1"
    elif missed:
        headline = "H3"
    elif not_checked:
        headline = "H4"
    else:
        headline = "H5"
    verdict = {
        "headline": headline,
        "because": because,
        "missed": missed,
        "not_checked": not_checked,
        "assumes": {code: sorted(parts) for code, parts in sorted(assumes.items())},
    }
    if tanks_without_fit is not None:
        verdict["tanks_without_fit"] = list(tanks_without_fit)
    return verdict
