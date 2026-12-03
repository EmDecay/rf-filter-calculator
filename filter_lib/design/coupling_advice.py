"""Tank-inductance advice for a band-pass design whose coupling capacitors are too small.

A Top-C coupling capacitor scales about as ``1/L`` with the tank inductance and an end
capacitor about as ``1/sqrt(L)``, so a lower inductance raises them all. When some coupling
capacitor (``Cs12`` ..., ``Ce_in``, ``Ce_out``) has no part of 1 pF or more available (part
availability: a coupler between resonators built as a capacitor T that keeps its tanks fitted
counts as available; a T that does not, or a direct part below 1 pF, does not), the advice
looks for the tank inductance closest to the design's that gives every one of them such parts.

It tries only inductances that a built-in inductor suggestion can supply: the catalog values of
the chip inductors and catalog air-core coils, and the whole-turn windings of the verified
toroid cores, below the design's inductance. It starts at the inverse-``L`` estimate and walks up while a value works, or
down until one does, recalculating at most ``MAX_COUPLING_ADVICE_TRIALS`` designs. Each
trial is the rerun a user makes: the value is written as the text the advice prints
(``21nH``), read back with the CLI's parser, and recalculated through ``synthesize`` and
``resolve_parts`` with every other setting of the request (no advice, so no recursion).
A trial works when every coupling capacitor gets catalogued parts of 1 pF or more (a part
the sourced table does not list, such as an E96 value that is not made, does not count) and
the rerun's tank inductor has a qualifying suggestion (plan decision PD19); the advice keeps
that rerun's parts and names the part its build uses. The trials spend the
design's calibration budget (``shared/calibration_budget.py``): when it runs out the search
stops there and the advice says so.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field, replace

from ..bandpass.coupling_math import TankTooLowError
from ..bandpass.response_verification import NOT_CONFIRMED, OUTSIDE_TESTED_RANGE
from ..bandpass.tapped_end import TAPPED_LIMIT_REASON
from ..shared.band_presets import NOT_CHECKED
from ..shared.calibration_budget import (
    CALIBRATION_CEILING,
    CalibrationBudget,
    CalibrationLimitReached,
)
from ..shared.cancellation import CancellationCheck, raise_if_cancelled
from ..shared.chip_inductor_data import catalog_parts
from ..shared.circuit_display_names import display_component_name, format_name_list
from ..shared.cli_argument_parsers import RESONATOR_IMPEDANCE_FLAGS, RESONATOR_INDUCTANCE_FLAGS
from ..shared.coupler_tee import (
    COUPLER_ADJUSTABLE_TEE,
    adjustable_end_parts_text,
    adjustable_tee_parts_text,
    tee_parts_text,
)
from ..shared.end_coupling import END_ADJUSTABLE_TAPPED, END_TAPPED
from ..shared.eseries import ESeriesMatch
from ..shared.formatting import format_capacitance, format_inductance
from ..shared.inductor_suggestion import KIND_LABELS, InductorSuggestion
from ..shared.parsing import parse_inductance
from ..shared.resolved_parts import ResolvedParts
from ..shared.toroid_core_data import iter_auto_selectable_cores_for_frequency
from ..shared.toroid_inductance import inductance_from_turns
from .buildability_text import RESONATOR_IMPEDANCE_LABEL
from .design_request import DesignRequest

# The most designs one advice recalculates (each is a full calibration).
MAX_COUPLING_ADVICE_TRIALS = 8
# The end coupling capacitors of a band-pass design (the inter-resonator ones are CK1, CK2 ...).
_END_COUPLERS = ("CIN", "COUT")

CLI_FLAG = RESONATOR_INDUCTANCE_FLAGS[-1]
# Every spelling of the tank impedance option, which a rerun with a tank inductance must
# leave out (whichever spelling the command used).
IMPEDANCE_CLI_FLAGS = RESONATOR_IMPEDANCE_FLAGS
FIELD_LABEL = "Resonator inductance"
IMPEDANCE_FIELD_LABEL = RESONATOR_IMPEDANCE_LABEL


def advice_stopped_at_limit(ceiling: int = CALIBRATION_CEILING) -> str:
    """The advice's line when the design's calibration budget ended its search."""
    return (
        f"The search stopped at the calculation limit ({ceiling} calibrations per design), "
        "so it did not try every value it would have."
    )


ADVICE_STOPPED_AT_LIMIT = advice_stopped_at_limit()


@dataclass(frozen=True)
class AdviceTrial:
    """One recalculated design: the value tried and whether it works.

    ``couplers_ok``: every coupling capacitor got parts of 1 pF or more (part availability);
    ``unsourced`` names those whose parts the sourced table does not list, so the trial does
    not work although its couplers have parts; ``supplied``: the rerun's tank inductor has a
    qualifying suggestion. ``reason`` says why the recalculation failed when it did.
    """

    inductance_h: float
    setting: str
    couplers_ok: bool
    supplied: bool
    reason: str | None = None
    # The inductance a failed recalculation says the tank must exceed, when it names one.
    minimum_h: float | None = None
    unsourced: tuple[str, ...] = ()
    # The rerun's couplers between resonators and their worst case (``None``: no parts), and
    # its response check; empty and ``None`` when the recalculation failed.
    worst_cases: tuple[tuple[str, float | None], ...] = ()
    response_validation_status: str | None = None

    @property
    def works(self) -> bool:
        return self.couplers_ok and not self.unsourced and self.supplied


@dataclass(frozen=True)
class AdvisedCoupler:
    """One coupling capacitor of the advised rerun: how it is built and its worst case."""

    name: str
    kind: str
    parts_f: tuple[float, ...]
    worst_case_pct: float | None


@dataclass(frozen=True)
class CouplingAdvice:
    """The advice for one design (``None`` on ``DesignResult`` when it does not apply).

    ``short_couplers`` are the coupling capacitors (circuit names) with no part of 1 pF
    or more available. ``setting`` is the advised value as written for a rerun,
    ``inductance_h`` the value it reads as, ``part`` the inductor part the rerun's build uses
    for its tanks (``None`` when it builds the calculated inductance), and ``couplers`` the
    rerun's coupling capacitors; all ``None`` (and
    ``couplers`` empty) when no value works, with ``reason_none`` saying why.
    """

    short_couplers: tuple[str, ...]
    floor_f: float
    original_inductance_h: float
    estimate_h: float
    trials: tuple[AdviceTrial, ...]
    max_trials: int
    clears_impedance: bool
    # Whether the run shows inductor suggestions, so the advice may name the part.
    names_part: bool = True
    inductance_h: float | None = None
    setting: str | None = None
    part: InductorSuggestion | None = None
    couplers: dict[str, AdvisedCoupler] = field(default_factory=dict)
    response_validation_status: str | None = None
    reason_none: str | None = None
    # The design's calibration budget ran out before the search finished, at this ceiling.
    stopped_at_limit: bool = False
    calibration_ceiling: int = CALIBRATION_CEILING

    @property
    def advised(self) -> bool:
        return self.setting is not None


def inductance_setting(value_h: float, separator: str = "") -> str:
    """``value_h`` as the text a rerun types (``21nH``, ``1.2544uH``).

    ``separator`` goes between the number and the unit (a space for prose).
    """
    if value_h < 1e-6:
        return f"{value_h * 1e9:.12g}{separator}nH"
    return f"{value_h * 1e6:.12g}{separator}µH" if separator else f"{value_h * 1e6:.12g}uH"


def _floor_text(floor_f: float) -> str:
    return f"{floor_f * 1e12:g} pF"


def _coupler_names(parts: ResolvedParts) -> list[str]:
    """The coupling capacitors in table order: Ce_in, Cs12 ..., Ce_out (a tapped end by its
    logical name, ``CIN``)."""
    inner = sorted(
        (name for name in parts.capacitors if name.startswith("CK")),
        key=lambda name: int(name[2:]),
    )
    first, last = _END_COUPLERS
    return [
        name
        for name in (first, *inner, last)
        if name in parts.capacitors or parts.tapped_end(name) is not None
    ]


def _has_part_at_floor(match: ESeriesMatch, floor_f: float) -> bool:
    selected = match.selected_components
    return selected is not None and min(selected) >= floor_f


def _available(parts: ResolvedParts, name: str) -> bool:
    """Whether coupler ``name`` has parts of 1 pF or more: a capacitor T that keeps its tanks
    fitted, or a direct part of at least the floor."""
    coupler = parts.coupler_parts(name)
    if coupler.kind in ("tee", COUPLER_ADJUSTABLE_TEE, END_TAPPED, END_ADJUSTABLE_TAPPED):
        # A capacitor T or a tapped end: catalogued parts of 1 pF or more when it has any.
        return coupler.has_parts and coupler.fits
    return _has_part_at_floor(parts.capacitor(name), parts.match_policy.minimum_capacitance_f)


def short_couplers(parts: ResolvedParts) -> tuple[str, ...]:
    """The coupling capacitors with no part of 1 pF or more available (part availability)."""
    return tuple(name for name in _coupler_names(parts) if not _available(parts, name))


def unsourced_couplers(parts: ResolvedParts) -> tuple[str, ...]:
    """The coupling capacitors whose parts the sourced table does not list."""
    return tuple(
        name
        for name in _coupler_names(parts)
        if parts.coupler_parts(name).has_parts and not parts.coupler_parts(name).catalogued
    )


def _estimate(result: dict, parts: ResolvedParts, names: tuple[str, ...]) -> float:
    """The inverse-``L`` estimate: Cs scales as 1/L and an end capacitor as 1/sqrt(L)."""
    floor = parts.match_policy.minimum_capacitance_f
    inductance = result["L_resonant"]
    estimates = []
    for name in names:
        tapped = parts.tapped_end(name)
        if tapped is not None:
            # A tapped end's parts take a share of the end tank, which scales as 1/L.
            estimates.append(inductance * tapped.target_f / floor)
            continue
        ratio = parts.target(name) / floor
        estimates.append(inductance * (ratio**2 if name in _END_COUPLERS else ratio))
    return min(estimates)


def _candidates(result: dict, below_h: float) -> list[float]:
    """Inductances a built-in suggestion can supply, below ``below_h``, ascending."""
    values = {part.inductance_h for part in catalog_parts()}
    for core in iter_auto_selectable_cores_for_frequency(result["f0"]):
        # Every whole-turn winding the core's published winding table can hold.
        capacity = max((row.full_winding_turns for row in core.winding_table), default=0)
        for turns in range(1, capacity + 1):
            values.add(inductance_from_turns(turns, core.al_nh_per_turn2))
    return sorted(value for value in values if value < below_h)


def _build_part(parts: ResolvedParts) -> InductorSuggestion | None:
    """The part the rerun's build uses for its tanks (``None`` when it builds the calculated
    inductance, whether or not a suggestion qualifies)."""
    return parts.inductor("LT1").build_pick


def _qualifies(parts: ResolvedParts) -> bool:
    """Whether some built-in inductor suggestion qualifies for the rerun's tanks."""
    return bool(parts.inductor("LT1").suggestions)


def _advised_couplers(parts: ResolvedParts) -> dict[str, AdvisedCoupler]:
    """The rerun's coupling capacitors: how each is built, and its worst case."""
    advised = {}
    for name in _coupler_names(parts):
        coupler = parts.coupler_parts(name)
        realization = parts.coupler(name) or parts.end(name)
        worst = realization.worst_case_pct if realization is not None else None
        advised[name] = AdvisedCoupler(name, coupler.kind, coupler.parts_f, worst)
    return advised


@dataclass
class _Search:
    request: DesignRequest
    should_cancel: CancellationCheck | None
    budget: CalibrationBudget | None = None
    trials: list[AdviceTrial] = field(default_factory=list)
    stopped_at_limit: bool = False
    # Each working value's trial and rerun, by its index in the candidate list.
    reruns: dict[int, tuple[AdviceTrial, dict, ResolvedParts, InductorSuggestion | None]] = field(
        default_factory=dict
    )

    def run(self, index: int, value_h: float) -> AdviceTrial | None:
        """Recalculate one value; ``None`` when the calibration budget ran out first."""
        from .design_service import synthesize
        from .part_resolution import resolve_parts, tank_inductor_qualifies

        raise_if_cancelled(self.should_cancel)
        setting = inductance_setting(value_h)
        read = parse_inductance(setting, label=FIELD_LABEL)
        trial_request = replace(self.request, resonator_inductance=read, resonator_impedance=None)
        try:
            result = synthesize(trial_request, self.should_cancel, budget=self.budget)
            if _cut_by_the_limit(result):
                # The budget ran out inside this rerun's band-preset remedies, or before its
                # tapped ends were calibrated, so its design is not the one a standalone rerun
                # gives: it is discarded before its parts are chosen, and the search stops
                # with what the completed reruns found.
                raise CalibrationLimitReached(advice_stopped_at_limit())
            # The rerun's parts (its couplers and the part its build uses) are a standalone
            # rerun's, with every option as given.
            parts = resolve_parts(trial_request, result, self.should_cancel)
            # Which parts qualify does not depend on how much of them a run shows, so a run
            # with suggestions off still checks, on the same design, that one supplies the
            # value.
            if self.request.inductor_suggestions == "none":
                qualifies = tank_inductor_qualifies(result)
            else:
                qualifies = _qualifies(parts)
        except CalibrationLimitReached:
            self.stopped_at_limit = True
            return None
        except TankTooLowError as error:
            trial = AdviceTrial(read, setting, False, False, str(error), error.minimum_inductance_h)
        except ValueError as error:
            trial = AdviceTrial(read, setting, False, False, str(error))
        else:
            couplers_ok = not short_couplers(parts)
            trial = AdviceTrial(
                read,
                setting,
                couplers_ok,
                qualifies,
                unsourced=unsourced_couplers(parts) if couplers_ok else (),
                worst_cases=tuple(
                    (name, coupler.worst_case_pct) for name, coupler in parts.couplers.items()
                ),
                response_validation_status=result.get("response_validation_status"),
            )
            if trial.works:
                self.reruns[index] = (trial, result, parts, _build_part(parts))
        self.trials.append(trial)
        return trial


def _cut_by_the_limit(result: dict) -> bool:
    """Whether the design's calibration budget cut this rerun short: a preset's remedies were
    not all tried, or ``auto`` kept series ends because the limit came before the tap."""
    preset = result.get("band_preset") or {}
    ends = result.get("end_coupling") or {}
    return (
        preset.get("containment", {}).get("status") == NOT_CHECKED
        or ends.get("series_kept_reason") == TAPPED_LIMIT_REASON
    )


def _walk(search: _Search, values: list[float], start: int) -> int | None:
    """The largest working index near ``start`` within the trial budget, or ``None``.

    Couplers grow as the value falls, and a recalculation that fails outright means the
    value is too low to couple the ports (every lower one fails too). So from ``start`` the
    walk goes up past values too low to recalculate, jumping past the limit a failure
    names, and through values whose couplers still get parts, keeping the largest that
    works. When ``start`` recalculated with couplers too small it first tries the value
    above, since near 1 pF the chosen parts need not follow the value (a pair below 1 pF can
    give way to a 1 pF part as the value rises), and only then goes down. The walk ends
    where the design's calibration budget runs out.
    """
    first = search.run(start, values[start])
    if first is None:
        return None
    if first.reason is not None:
        return _walk_up(search, values, _above(values, start, first), None)
    if first.couplers_ok:
        return _walk_up(search, values, start + 1, start if first.works else None)
    if start + 1 < len(values) and _has_budget(search):
        above = search.run(start + 1, values[start + 1])
        if above is None:
            return None
        if above.couplers_ok:
            return _walk_up(search, values, start + 2, start + 1 if above.works else None)
    index = start - 1
    while index >= 0 and _has_budget(search):
        trial = search.run(index, values[index])
        if trial is None:
            return None
        if trial.works:
            return index
        if trial.reason is not None:
            return None
        index -= 1
    return None


def _walk_up(search: _Search, values: list[float], index: int, best: int | None) -> int | None:
    """From ``index`` up: past values too low to recalculate, then through values whose
    couplers get parts, until one's couplers are too small; the largest that works."""
    while index < len(values) and _has_budget(search):
        trial = search.run(index, values[index])
        if trial is None:
            break
        if trial.reason is not None:
            index = _above(values, index, trial)
            continue
        if not trial.couplers_ok:
            break
        if trial.works:
            best = index
        index += 1
    return best


def _above(values: list[float], index: int, failed: AdviceTrial) -> int:
    """The next index to try after a failed recalculation at ``index``: the first value
    above the limit it names, or simply the next value."""
    if failed.minimum_h is None:
        return index + 1
    return max(index + 1, bisect_right(values, failed.minimum_h))


def _has_budget(search: _Search) -> bool:
    return not search.stopped_at_limit and len(search.trials) < MAX_COUPLING_ADVICE_TRIALS


def advise_coupling(
    request: DesignRequest,
    result: dict,
    parts: ResolvedParts,
    should_cancel: CancellationCheck | None = None,
    *,
    budget: CalibrationBudget | None = None,
) -> CouplingAdvice | None:
    """The coupling advice for a band-pass design, or ``None`` when it does not apply.

    It applies to a band-pass design with standard capacitor values in which some
    coupling capacitor has no part of 1 pF or more. ``should_cancel`` is polled before
    each recalculated design (and by it). ``budget`` is the design's calibration budget,
    which every recalculation spends; without one the trials are limited only by
    ``MAX_COUPLING_ADVICE_TRIALS``.
    """
    if request.category != "bandpass" or parts.eseries is None:
        return None
    names = short_couplers(parts)
    if not names:
        return None
    original = result["L_resonant"]
    estimate = _estimate(result, parts, names)
    common = {
        "short_couplers": names,
        "floor_f": parts.match_policy.minimum_capacitance_f,
        "original_inductance_h": original,
        "estimate_h": estimate,
        "max_trials": MAX_COUPLING_ADVICE_TRIALS,
        "clears_impedance": request.resonator_impedance is not None,
        "names_part": request.inductor_suggestions != "none",
    }
    values = _candidates(result, original)
    if not values:
        return CouplingAdvice(trials=(), reason_none=no_candidate_reason(original), **common)
    start = max(bisect_right(values, estimate) - 1, 0)
    search = _Search(request, should_cancel, budget)
    best = _walk(search, values, start)
    trials = tuple(search.trials)
    common["stopped_at_limit"] = search.stopped_at_limit
    if budget is not None:
        common["calibration_ceiling"] = budget.ceiling
    if best is None:
        return CouplingAdvice(trials=trials, reason_none=no_value_works_reason(trials), **common)
    chosen, rerun_result, rerun_parts, supplier = search.reruns[best]
    return CouplingAdvice(
        trials=trials,
        inductance_h=chosen.inductance_h,
        setting=chosen.setting,
        part=supplier,
        couplers=_advised_couplers(rerun_parts),
        response_validation_status=rerun_result.get("response_validation_status"),
        **common,
    )


def no_candidate_reason(inductance_h: float) -> str:
    """No built-in suggestion supplies any lower tank inductance."""
    return (
        "No built-in inductor suggestion supplies a tank inductance below "
        f"{format_inductance(inductance_h)}, so no tank inductance is advised."
    )


def no_value_works_reason(trials: tuple[AdviceTrial, ...]) -> str:
    """None of the tried values works within the search budget."""
    if not trials:
        # Only the calculation limit leaves no trial: the first rerun did not complete.
        return (
            "The calculation limit was reached before any recalculated design completed, so "
            "no tank inductance is advised."
        )
    tried = ", ".join(format_inductance(trial.inductance_h) for trial in trials)
    unsourced = [trial for trial in trials if trial.couplers_ok and trial.unsourced]
    note = ""
    if unsourced:
        values = ", ".join(format_inductance(trial.inductance_h) for trial in unsourced)
        note = (
            f" With {values} every coupling capacitor has parts of 1 pF or more, but some are "
            "not in the sourced part data (an E96 value that is not made), so those do not count."
        )
    return (
        f"None of the {len(trials)} tank inductances tried ({tried}) gives every coupling "
        "capacitor catalogued parts of 1 pF or more with a built-in inductor suggestion, so no "
        f"tank inductance is advised.{note}"
    )


# What the advice says about the rerun's response check when it did not pass.
RERUN_STATUS_TEXT = {
    NOT_CONFIRMED: " Its response check is not confirmed; see that run's warnings.",
    OUTSIDE_TESTED_RANGE: (
        " Its passband shape is not checked (wider than the tested range); see that run's warnings."
    ),
}


def _advised_text(coupler: AdvisedCoupler) -> str:
    """``4.70 pF`` or ``capacitor T, 4.70 pF arms, 24.00 pF to ground``, with its worst case."""
    if coupler.kind == "tee":
        arm, _arm, shunt = coupler.parts_f
        text = tee_parts_text(arm, shunt)
    elif coupler.kind == COUPLER_ADJUSTABLE_TEE:
        text = adjustable_tee_parts_text(coupler.parts_f[0], coupler.parts_f[2:])
    elif coupler.kind == END_ADJUSTABLE_TAPPED:
        text = adjustable_end_parts_text(coupler.parts_f[0], coupler.parts_f[1:])
    elif coupler.kind == END_TAPPED:
        series, shunt = coupler.parts_f
        text = (
            f"tapped, {format_capacitance(series)} to the tank and "
            f"{format_capacitance(shunt)} to ground"
        )
    else:
        text = " || ".join(format_capacitance(value) for value in coupler.parts_f)
    if coupler.worst_case_pct is not None:
        text += f", worst case ±{coupler.worst_case_pct:.1f}%"
    return text


def advice_summary_text(advice: CouplingAdvice) -> str:
    """The summary's coupling advice: the value to rerun with, or the full report's reason
    that none is advised; the full report gives the search and the rerun's parts."""
    floor = _floor_text(advice.floor_f)
    if not advice.advised:
        reason = advice.reason_none
        assert reason is not None and reason.endswith(".")
        return f"Coupling advice: {reason.removesuffix('.')} (see the full report)."
    inductance = advice.inductance_h
    assert inductance is not None
    clear = f' and clear "{IMPEDANCE_FIELD_LABEL}"' if advice.clears_impedance else ""
    status = RERUN_STATUS_TEXT.get(advice.response_validation_status, "")
    return (
        f'Coupling advice: rerun with "{FIELD_LABEL}" set to {inductance_setting(inductance, " ")}'
        f"{clear} ({CLI_FLAG} {advice.setting}) to get every coupling capacitor catalogued "
        f"parts of {floor} or more; every capacitor changes (see the full report).{status}"
    )


def advice_lines_text(advice: CouplingAdvice) -> list[str]:
    """The advice as paragraphs (the table wraps them)."""
    short = format_name_list(display_component_name(name) for name in advice.short_couplers)
    one = len(advice.short_couplers) == 1
    verb, own = ("gets", "its") if one else ("get", "their")
    opening = (
        f"Part availability: {short} {verb} no catalogued part of {_floor_text(advice.floor_f)} "
        f"or more that fits beside {own} tanks, with "
        f"{format_inductance(advice.original_inductance_h)} tanks. A lower tank inductance "
        "raises every coupling capacitor."
    )
    stopped = (
        [advice_stopped_at_limit(advice.calibration_ceiling)] if advice.stopped_at_limit else []
    )
    if not advice.advised:
        return [opening, advice.reason_none or "", *stopped]
    clear = f' and clear "{IMPEDANCE_FIELD_LABEL}"' if advice.clears_impedance else ""
    groups: dict[str, list[str]] = {}
    for name, coupler in advice.couplers.items():
        groups.setdefault(_advised_text(coupler), []).append(display_component_name(name))
    values = "; ".join(f"{format_name_list(names)}: {text}" for text, names in groups.items())
    part, inductance = advice.part, advice.inductance_h
    assert inductance is not None
    builder = (
        f"its tanks are built with {KIND_LABELS[part.kind].lower()} {part.part_name}"
        if advice.names_part and part is not None
        else "a built-in inductor suggestion qualifies for its tanks"
    )
    status = RERUN_STATUS_TEXT.get(advice.response_validation_status, "")
    return [
        opening,
        f'Rerun with "{FIELD_LABEL}" set to {inductance_setting(inductance, " ")}{clear} '
        f"({CLI_FLAG} {advice.setting}). Recalculated with that value, every coupling "
        f"capacitor gets catalogued parts of {_floor_text(advice.floor_f)} or more ({values}), "
        f"and {builder}.{status} Every capacitor of the design changes; use the rerun's own "
        "output.",
        *stopped,
    ]
