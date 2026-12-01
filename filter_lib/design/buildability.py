"""The buildability verdict: findings stored by ``design()``, the headline chosen per document.

``design()`` calls ``collect_findings`` after the build step and stores the ordered findings on
``DesignResult.findings`` (plan decision PD14). ``buildability_verdict`` turns them, with the
``RenderOptions`` of one document, into the verdict that document shows: it adds the lines that
depend on the document (a raw table without a build, the CSV hint) and picks the headline by
precedence (spec section 13). So one stored result gives the right verdict as a table, a raw
table and CSV. Nothing here selects a part: it reads the parts ``design()`` resolved, the
calculated design's checks and the build's results.

The subject is the physical parts list: the capacitors chosen under the active policy (a band-
pass tank as its fixed part plus trimmer), and the part each inductor is built as. Modelled
parasitics (``CSTRAY_``, ``CSELF_``, ``LTRIM_``) are not parts. A part state the rules do not
know raises ``ValueError`` instead of passing.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..bandpass.response_check_text import failed_check_text
from ..bandpass.response_verification import (
    NOT_CONFIRMED,
    OUTER_EDGES,
    OUTSIDE_TESTED_RANGE,
    SINGLE_PASSBAND,
    VALIDATED,
)
from ..shared.band_presets import CONTAINMENT_STATUSES, MASK_MISSED
from ..shared.band_presets import NOT_CHECKED as MASK_NOT_CHECKED
from ..shared.build_types import DEFAULT_INDUCTOR_TOLERANCE_PCT
from ..shared.capacitor_choice import part_pf
from ..shared.capacitor_grades import grade_floor_pf, is_made
from ..shared.chip_selection import CATALOG_STATUS
from ..shared.circuit_display_names import display_component_name, format_name_list
from ..shared.coupler_tee import COUPLER_ADJUSTABLE_TEE, COUPLER_ERROR_LIMIT
from ..shared.end_coupling import (
    END_ADJUSTABLE_TAPPED,
    INPUT,
    OUTPUT,
    end_coupler_of,
    end_parts,
    tapped_shunt_name,
)
from ..shared.eseries import (
    BELOW_FLOOR_STATUS,
    BELOW_SMALLEST_SOURCED_STATUS,
    TOLERANCE_NOT_SOURCED,
)
from ..shared.formatting import format_capacitance
from ..shared.inductor_suggestion import (
    AUTO,
    CALCULATED,
    NO_QUALIFYING_SUGGESTION,
    SUGGESTIONS_NOT_USED,
)
from ..shared.tapped_end_parts import END_ERROR_LIMIT
from ..shared.toroid_selection import SCREENED_CANDIDATE_STATUS
from . import buildability_text as text
from .buildability_text import ASSUMES, BECAUSE, LINE_KINDS, MISSED_LIMIT, NOT_CHECKED

if TYPE_CHECKING:
    from ..shared.build_types import BuildAnalysisResult, CircuitMeasurement
    from ..shared.resolved_parts import ResolvedParts
    from ..shared.tank_trimmers import TankParts
    from .design_request import DesignRequest
    from .design_result import DesignResult
    from .render_options import RenderOptions

# Where a finding comes from: a raw table without a build leaves out the capacitor findings,
# because it does not show the capacitor parts.
CAPACITOR = "capacitor"
INDUCTOR = "inductor"
DESIGN = "design"

# The codes of the lines that say part selection is turned off (headline 2).
NO_STANDARD_VALUES = "no_standard_values"
RAW_UNITS = "raw_units"
NO_INDUCTOR_SUGGESTIONS = "no_inductor_suggestions"
CALCULATED_INDUCTORS = "calculated_inductors"
SELECTION_OFF_CODES = frozenset(
    {NO_STANDARD_VALUES, RAW_UNITS, NO_INDUCTOR_SUGGESTIONS, CALCULATED_INDUCTORS}
)
BUILD_NOT_RUN = "build_not_run"
CSV_NO_BUILD = "csv_no_build"
# Capacitor match statuses with a chosen part, and without one.
_CHOSEN_STATUSES = frozenset({"recommended", TOLERANCE_NOT_SOURCED})
_NO_PART_STATUSES = frozenset({BELOW_SMALLEST_SOURCED_STATUS, BELOW_FLOOR_STATUS})
# The status of a part an inductor is built as (a toroid winding, or a catalog part), and the
# response check's statuses.
_PICK_STATUSES = {
    "toroid": SCREENED_CANDIDATE_STATUS,
    "air-coil": CATALOG_STATUS,
    "chip": CATALOG_STATUS,
}
_RESPONSE_STATUSES = frozenset({VALIDATED, NOT_CONFIRMED, OUTSIDE_TESTED_RANGE})
# The checks still judged above the tested range: they observe the circuit itself.
_CIRCUIT_CHECKS = frozenset({SINGLE_PASSBAND, OUTER_EDGES})


@dataclass(frozen=True)
class Finding:
    """One line of the verdict.

    ``kind`` is ``because``, ``missed_limit``, ``not_checked`` or ``assumes``; ``code`` names
    the rule (JSON ``code``); ``parts`` the table names it applies to (empty for the whole
    design); ``text`` the whole line, label first; ``source`` where it comes from.
    """

    kind: str
    code: str
    text: str
    parts: tuple[str, ...] = ()
    source: str = DESIGN


@dataclass(frozen=True)
class Verdict:
    """The verdict one document shows: its headline code and its lines, in order."""

    headline: str
    lines: tuple[Finding, ...]

    @property
    def headline_text(self) -> str:
        return text.HEADLINES[self.headline]


class _Grouped:
    """Findings of one kind and rule with the same wording, their parts merged in order."""

    def __init__(self) -> None:
        self._parts: dict[tuple, list[str]] = {}

    def add(
        self,
        kind: str,
        code: str,
        part: str,
        source: str,
        make: Callable[..., str],
        *params: object,
    ) -> None:
        self._parts.setdefault((kind, code, source, make, params), []).append(part)

    def findings(self) -> list[Finding]:
        return [
            Finding(kind, code, make(tuple(parts), *params), tuple(parts), source)
            for (kind, code, source, make, params), parts in self._parts.items()
        ]


def _capacitor_order(result: dict, category: str) -> list[str]:
    """Capacitor circuit names in the table's order (band-pass: tanks, couplers, ends)."""
    if category == "bandpass":
        from ..bandpass.formatters import capacitor_parts

        return [circuit_name for _name, circuit_name, _value in capacitor_parts(result)]
    return [f"C{index + 1}" for index in range(len(result["capacitors"]))]


def _floor_text(value_f: float, grade: str) -> str:
    return f"±{float(grade_floor_pf(part_pf(value_f), grade)):g} pF"


def _trimmer_assumption(split, name: str, found: _Grouped) -> None:
    """A trimmer's fit holds only up to the series inductance it assumes ("Assumes")."""
    from ..bandpass.trimmer_display import series_inductance_text

    found.add(
        ASSUMES,
        "trimmer_series_inductance",
        name,
        CAPACITOR,
        text.trimmer_series_inductance_line,
        series_inductance_text(split),
    )


def _tank_findings(tank: TankParts, name: str, found: _Grouped, conditions: dict) -> None:
    """A tank built as its fixed part plus a trimmer: its fit and what the fit assumes.

    ``conditions`` collects each assumed input tolerance the fits rest on (its text, then the
    inputs), for one "Assumes" line about every such tank.
    """
    if not tank.need.demonstrated:
        found.add(BECAUSE, "fit_not_demonstrated", name, CAPACITOR, text.fit_not_demonstrated_line)
    _trimmer_assumption(tank.split, name, found)
    if tank.need.conditional:
        conditions.setdefault("tanks", {})[name] = [part for part, _ in tank.need.assumptions]
        for part, assumption in tank.need.assumptions:
            inputs = conditions.setdefault("inputs", {}).setdefault(assumption, [])
            if part not in inputs:
                inputs.append(part)


def _assumed_tolerances(conditions: dict) -> list[Finding]:
    """One line for every tank whose fit rests on an assumed tolerance: the inputs of each
    tank, then each input's assumption."""
    if not conditions:
        return []
    tanks = tuple(conditions["tanks"])
    beside = "; ".join(
        f"{tank}: {format_name_list(inputs)}" for tank, inputs in conditions["tanks"].items()
    )
    assumed = "; ".join(
        f"{format_name_list(inputs)} ({assumption})"
        for assumption, inputs in conditions["inputs"].items()
    )
    line = text.trimmer_assumed_tolerances_line(tanks, beside, assumed)
    return [Finding(ASSUMES, "trimmer_assumed_tolerances", line, tanks, CAPACITOR)]


def _capacitor_findings(
    result: dict, category: str, parts: ResolvedParts, found: _Grouped
) -> list[Finding]:
    """Each capacitor's part, or why it has none; the line about assumed tank inputs."""
    policy = parts.match_policy
    conditions: dict = {}
    for circuit_name in _capacitor_order(result, category):
        name = display_component_name(circuit_name)
        match = parts.capacitor(circuit_name)
        tank = parts.tank(circuit_name)
        coupler = parts.coupler(circuit_name)
        end_name = end_coupler_of(circuit_name)
        tapped = parts.tapped_end(end_name) if end_name is not None else None
        if tapped is not None:
            # A tapped end's pair: catalogued parts judged by the end limit; with no pair, a
            # cause (spec section 7: never a series part in its place).
            if tapped.no_pair:
                offer = text.ADJUSTABLE_END_OFFER if END_ADJUSTABLE_TAPPED in parts.offers else ""
                found.add(
                    BECAUSE, "no_tapped_pair", name, CAPACITOR, text.no_tapped_pair_line, offer
                )
            if tapped.substituted and tapped.tapped is not None:
                # Asked as adjustable, built as a fixed pair (with no pair either, the end holds
                # its calculated values and the cause above says so).
                found.add(
                    ASSUMES,
                    "adjustable_end_fallback",
                    name,
                    CAPACITOR,
                    text.adjustable_end_fallback_line,
                )
            if tapped.adjustable is not None and circuit_name == tapped_shunt_name(end_name):
                # Its part to ground holds the trimmer: the fit rests on its series inductance.
                _trimmer_assumption(tapped.adjustable.split, name, found)
            continue
        if coupler is not None and coupler.kind == COUPLER_ADJUSTABLE_TEE:
            # An adjustable T: catalogued parts and a trimmer that sets the coupling.
            _trimmer_assumption(coupler.adjustable.split, name, found)
            continue
        if coupler is not None and coupler.tee is not None and coupler.kind == "tee":
            # A capacitor T: catalogued parts; its worst case is judged by the coupler limit.
            if coupler.asked == COUPLER_ADJUSTABLE_TEE:
                found.add(
                    ASSUMES,
                    "adjustable_tee_fallback",
                    name,
                    CAPACITOR,
                    text.adjustable_tee_fallback_line,
                    True,
                )
            continue
        if coupler is not None and coupler.asked == COUPLER_ADJUSTABLE_TEE:
            found.add(
                ASSUMES,
                "adjustable_tee_fallback",
                name,
                CAPACITOR,
                text.adjustable_tee_fallback_line,
                False,
            )
        elif coupler is not None and coupler.substituted:
            tanks = (
                None
                if coupler.no_tee_possible
                else format_name_list(
                    display_component_name(tank_name) for tank_name in coupler.fallback_tanks
                )
            )
            found.add(
                ASSUMES,
                "coupler_fallback",
                name,
                CAPACITOR,
                text.coupler_fallback_line,
                tanks,
                coupler.forced,
            )
        if tank is not None and tank.split is not None:
            # A tank that fits is built as its fixed part plus a trimmer, not its plain choice.
            _tank_findings(tank, name, found, conditions)
            continue
        if tank is not None:
            # No trimmer fits: the build uses the plain choice, judged below as well.
            if tank.reason_none is None:
                found.add(BECAUSE, "no_trimmer_fit", name, CAPACITOR, text.no_trimmer_fit_line)
            elif match.status != BELOW_SMALLEST_SOURCED_STATUS:
                raise ValueError(f"{name}: unclassified tank reason {tank.reason_none!r}")
            plain = parts.tank_plain_choice(circuit_name)
            if plain is not None:
                # Beside a capacitor T the plain part is the one for the net value.
                if plain.match is None:
                    continue
                match = plain.match
        selected = match.selected_components
        if selected is None:
            if match.status not in _NO_PART_STATUSES:
                raise ValueError(f"{name}: unclassified capacitor status {match.status!r}")
            if match.status == BELOW_SMALLEST_SOURCED_STATUS:
                found.add(
                    BECAUSE,
                    "below_smallest_sourced",
                    name,
                    CAPACITOR,
                    text.below_smallest_sourced_line,
                )
            else:
                floor_pf = policy.minimum_capacitance_f * 1e12
                found.add(BECAUSE, "below_one_pf", name, CAPACITOR, text.below_floor_line, floor_pf)
            if match.tolerance_unavailable:
                found.add(
                    BECAUSE,
                    "tolerance_unavailable",
                    name,
                    CAPACITOR,
                    text.tolerance_unavailable_line,
                    _floor_text(match.target, policy.grade),
                )
            continue
        if match.status not in _CHOSEN_STATUSES:
            raise ValueError(f"{name}: unclassified capacitor status {match.status!r}")
        if not all(is_made(part_pf(value)) for value in selected):
            values = " || ".join(format_capacitance(value) for value in selected)
            found.add(
                BECAUSE,
                "part_not_catalogued",
                name,
                CAPACITOR,
                text.part_not_catalogued_line,
                values,
            )
    return _assumed_tolerances(conditions)


def _coupler_findings(parts: ResolvedParts) -> list[Finding]:
    """Couplers between resonators whose worst case is above the coupler limit (PD23).

    Every coupler with parts is judged, a capacitor T or a direct part; one with no part has
    its own cause. Couplers whose worst case prints the same share a line.
    """
    groups: dict[str, list[str]] = {}
    limit = float(COUPLER_ERROR_LIMIT * 100)
    for circuit_name, coupler in parts.couplers.items():
        if coupler.worst_case is None or coupler.worst_case <= COUPLER_ERROR_LIMIT:
            continue
        worst = text.over_limit_pct(coupler.worst_case * 100, limit)
        groups.setdefault(worst, []).append(display_component_name(circuit_name))
    offer = (
        text.adjustable_tee_offer(len(parts.couplers))
        if COUPLER_ADJUSTABLE_TEE in parts.offers
        else ""
    )
    return [
        Finding(
            MISSED_LIMIT,
            "coupler_error",
            text.coupler_error_line(tuple(names), worst_case, limit, offer),
            tuple(names),
            CAPACITOR,
        )
        for worst_case, names in groups.items()
    ]


def _end_findings(result: dict, parts: ResolvedParts) -> list[Finding]:
    """Ends whose worst-case external-Q error is above the end limit X_end (PD24).

    Every end with parts is judged, series or tapped (named by its parts, a tapped end by
    both); one with no part has its own cause. Ends whose worst case prints the same share a
    line.
    """
    groups: dict[str, list[tuple[str, ...]]] = {}
    limit = float(END_ERROR_LIMIT * 100)
    for side in (INPUT, OUTPUT):
        end = parts.end("CIN" if side == INPUT else "COUT")
        if end is None or end.worst_case is None or end.worst_case <= END_ERROR_LIMIT:
            continue
        names = tuple(table for table, _circuit, _value in end_parts(result, side))
        worst = text.over_limit_pct(end.worst_case * 100, limit)
        groups.setdefault(worst, []).append(names)
    return [
        Finding(
            MISSED_LIMIT,
            "end_error",
            text.end_error_line(
                tuple(name for names in ends for name in names),
                len(ends),
                worst_case,
                limit,
                text.ADJUSTABLE_END_OFFER if END_ADJUSTABLE_TAPPED in parts.offers else "",
            ),
            tuple(name for names in ends for name in names),
            CAPACITOR,
        )
        for worst_case, ends in groups.items()
    ]


def _inductor_findings(
    parts: ResolvedParts, toroid_tolerance_pct: float, found: _Grouped
) -> list[Finding]:
    """Each inductor's part, or why it has none; the selection-off line, if any."""
    selection_off = []
    for circuit_name, inductor in parts.inductors.items():
        name = display_component_name(circuit_name)
        pick = inductor.build_pick
        if pick is not None:
            if _PICK_STATUSES.get(pick.kind) != pick.status or inductor.build_status != pick.status:
                raise ValueError(f"{name}: unclassified inductor status {inductor.build_status!r}")
            if pick.kind == "toroid":
                found.add(
                    ASSUMES,
                    "toroid_winding",
                    name,
                    INDUCTOR,
                    text.toroid_line,
                    toroid_tolerance_pct,
                )
            continue
        if inductor.build_status == SUGGESTIONS_NOT_USED:
            # Either switch alone keeps the calculated values, so each one in use is named.
            lines = []
            if parts.inductor_detail == "none":
                lines.append(
                    Finding(NOT_CHECKED, NO_INDUCTOR_SUGGESTIONS, text.NO_INDUCTOR_SUGGESTIONS_LINE)
                )
            if parts.build_inductors == CALCULATED:
                lines.append(
                    Finding(NOT_CHECKED, CALCULATED_INDUCTORS, text.CALCULATED_INDUCTORS_LINE)
                )
            if not lines:
                raise ValueError(f"{name}: suggestions are not used, yet no switch turned them off")
            selection_off.extend(line for line in lines if line not in selection_off)
        elif inductor.build_status != NO_QUALIFYING_SUGGESTION:
            raise ValueError(f"{name}: unclassified inductor status {inductor.build_status!r}")
        elif parts.build_inductors == AUTO:
            found.add(BECAUSE, "no_inductor", name, INDUCTOR, text.no_inductor_line)
        else:
            found.add(
                BECAUSE,
                "forced_kind_fallback",
                name,
                INDUCTOR,
                text.forced_kind_line,
                parts.build_inductors,
                bool(inductor.suggestions),
            )
    return selection_off


def _design_findings(result: dict) -> tuple[list[Finding], list[Finding]]:
    """The calculated design's own checks: (missed limits, not checked)."""
    missed: list[Finding] = []
    not_checked: list[Finding] = []
    status = result.get("response_validation_status")
    if status is not None:
        validation = result["synthesis_validation"]
        failed = validation["failed_checks"]
        if (
            status not in _RESPONSE_STATUSES
            or (status == VALIDATED and failed)
            or (status == NOT_CONFIRMED and not failed)
            or (status == OUTSIDE_TESTED_RANGE and not set(failed) <= _CIRCUIT_CHECKS)
        ):
            raise ValueError(f"unclassified response check {status!r} with {failed!r}")
        if status == OUTSIDE_TESTED_RANGE:
            not_checked.append(
                Finding(
                    NOT_CHECKED, "shape_outside_tested_range", text.SHAPE_OUTSIDE_TESTED_RANGE_LINE
                )
            )
        for check in failed:
            check_text = failed_check_text(check, validation, result.get("ripple_db"))
            missed.append(Finding(MISSED_LIMIT, check, text.missed_check_line(check_text)))
    preset = result.get("band_preset")
    if preset is not None:
        record = preset["containment"]
        if record["status"] not in CONTAINMENT_STATUSES:
            raise ValueError(f"unclassified mask check {record['status']!r}")
        if record["status"] == MASK_MISSED:
            line = text.mask_missed_line(record, preset["passband_limit_db"])
            missed.append(Finding(MISSED_LIMIT, "mask_missed", line))
        elif record["status"] == MASK_NOT_CHECKED:
            line = text.mask_not_checked_line(record["reason"])
            not_checked.append(Finding(NOT_CHECKED, "mask_not_checked", line))
    return missed, not_checked


def _judged(case) -> CircuitMeasurement:
    """A build case's response as the verdict judges it: after retuning, when it has trimmers."""
    return case.measurement if case.tuning is None else case.tuning.measurement


def _is_split(measurement: CircuitMeasurement) -> bool:
    """Separate ranges above the half-power level, seen in the circuit's evaluated points.

    A converged measurement settles it. One that did not converge counts only when its last
    two refinement passes both found separate ranges, each at its own threshold, so a
    reference peak still moving cannot have made or erased the split.
    """
    if len(measurement.threshold_regions) < 2:
        return False
    return measurement.measurement_converged or measurement.split_held


def _split_shown_inside(
    measurement: CircuitMeasurement, qualified: tuple[float, float] | None
) -> bool:
    """Whether a split is shown within the qualified frequencies alone.

    The ranges are measured from the case's reference peak, so that peak must be qualified;
    then two ranges that reach into the qualified frequencies are separate there. An open end
    continues past the sweep.
    """
    if qualified is None:
        return True
    low, high = qualified
    peak = measurement.reference_peak_frequency_hz
    if peak is None or not low <= peak <= high:
        return False
    inside = sum(
        (start is None or start <= high) and (end is None or end >= low)
        for start, end in measurement.threshold_regions
    )
    return inside > 1


def _build_findings(
    analysis: BuildAnalysisResult, band: str | None
) -> tuple[list[Finding], list[Finding]]:
    """What the build simulation found: (missed limits, not checked).

    Each case is judged after retuning its trimmers (the nominal case at its nominal settings).
    A split is a miss when the measurement converged, or when the last two refinement passes
    both found it; any other case that did not converge is not checked, never counted as
    passing, and so is a split that is shown only with frequencies beyond the qualified range.
    """
    measurements = [_judged(case) for case in analysis.cases]
    total = len(measurements)
    missed: list[Finding] = []
    not_checked: list[Finding] = []
    splits = [_is_split(measurement) for measurement in measurements]
    qualified = [
        split and _split_shown_inside(measurement, analysis.qualified_range_hz)
        for split, measurement in zip(splits, measurements)
    ]
    outside = [split and not shown for split, shown in zip(splits, qualified)]
    if any(qualified):
        line = text.split_passband_line(sum(qualified), total, qualified[0])
        missed.append(Finding(MISSED_LIMIT, "split_passband", line))
    out_of_range = analysis.out_of_range_cases()
    if out_of_range:
        line = text.trimmer_out_of_range_line(out_of_range, total)
        missed.append(Finding(MISSED_LIMIT, "trimmer_out_of_range", line))
    if any(outside):
        line = text.split_outside_range_line(sum(outside), total)
        not_checked.append(Finding(NOT_CHECKED, "split_outside_qualified_range", line))
    # A case that did not converge and has no split that held could still hide one, or show one
    # that further refinement would erase.
    unresolved = sum(
        not measurement.measurement_converged and not split
        for measurement, split in zip(measurements, splits)
    )
    if unresolved:
        line = text.unresolved_cases_line(unresolved, total)
        not_checked.append(Finding(NOT_CHECKED, "unresolved_cases", line))
    line = text.build_limits_line(analysis.category, band)
    not_checked.append(Finding(NOT_CHECKED, "build_limits_not_assessed", line))
    return missed, not_checked


def collect_findings(
    request: DesignRequest,
    result: dict,
    parts: ResolvedParts,
    analysis: BuildAnalysisResult | None,
) -> tuple[Finding, ...]:
    """Every finding of one design, in the order the verdict lists them.

    The "because" lines first (capacitors in table order, then inductors), then each missed
    limit, each check that did not run (part selection turned off first), and each assumption.
    """
    found = _Grouped()
    selection_off: list[Finding] = []
    tank_assumptions: list[Finding] = []
    if parts.eseries is None:
        selection_off.append(Finding(NOT_CHECKED, NO_STANDARD_VALUES, text.NO_STANDARD_VALUES_LINE))
    else:
        tank_assumptions = _capacitor_findings(result, request.category, parts, found)
    entered = None if analysis is None else analysis.config.inductor_tolerance_pct
    toroid_pct = DEFAULT_INDUCTOR_TOLERANCE_PCT if entered is None else entered
    selection_off.extend(_inductor_findings(parts, toroid_pct, found))
    missed, not_checked = _design_findings(result)
    if parts.eseries is not None:
        missed = _end_findings(result, parts) + _coupler_findings(parts) + missed
    if analysis is not None:
        build_missed, build_not_checked = _build_findings(analysis, request.band)
        missed += build_missed
        not_checked += build_not_checked
    else:
        line = text.build_not_run_line(request.category, parts.eseries is not None)
        not_checked.append(Finding(NOT_CHECKED, BUILD_NOT_RUN, line))
    grouped = found.findings()
    because = [finding for finding in grouped if finding.kind == BECAUSE]
    assumes = [finding for finding in grouped if finding.kind == ASSUMES] + tank_assumptions
    return tuple(because + missed + selection_off + not_checked + assumes)


def headline(lines: tuple[Finding, ...]) -> str:
    """The first headline whose cause is present (spec section 13's precedence)."""
    kinds = {line.kind for line in lines}
    if BECAUSE in kinds:
        return text.CANNOT_BE_BUILT
    if any(line.code in SELECTION_OFF_CODES for line in lines):
        return text.SELECTION_OFF
    if MISSED_LIMIT in kinds:
        return text.MISSES_A_LIMIT
    if NOT_CHECKED in kinds:
        return text.SOME_CHECKS_NOT_RUN
    return text.EVERY_CHECK_PASSED


def _order(line: Finding) -> tuple[int, int]:
    return LINE_KINDS.index(line.kind), 0 if line.code in SELECTION_OFF_CODES else 1


def buildability_verdict(outcome: DesignResult, options: RenderOptions) -> Verdict | None:
    """The verdict of ``outcome`` as one document shows it; ``None`` for values only.

    CSV cannot carry a build, so its line about the build names that (the CSV hint). A raw
    table without a build leaves the capacitor parts out, so it says part selection is off
    for them instead of judging them, whatever the standard capacitor values were set to.
    """
    if options.output_format == "quiet":
        return None
    lines = list(outcome.findings)
    if options.output_format == "csv":
        lines = [
            Finding(NOT_CHECKED, CSV_NO_BUILD, text.csv_no_build_line(outcome.category))
            if line.code == BUILD_NOT_RUN
            else line
            for line in lines
        ]
    elif options.output_format == "table" and options.raw and outcome.build_analysis is None:
        # Raw units ignore the standard capacitor values (the CLI keeps its E-series, the
        # wizard and web drop it), so the line about them is the same either way, and its
        # hint names the build simulation.
        lines = [
            line
            for line in lines
            if line.source != CAPACITOR and line.code not in (NO_STANDARD_VALUES, BUILD_NOT_RUN)
        ]
        lines.append(Finding(NOT_CHECKED, RAW_UNITS, text.RAW_UNITS_LINE))
    ordered = tuple(sorted(lines, key=_order))
    return Verdict(headline(ordered), ordered)
