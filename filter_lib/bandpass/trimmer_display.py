"""The Tank Trimmers section, JSON record and CSV columns of a band-pass design.

Every surface shows the same sizing (``ResolvedParts.tanks``, sized once by ``design()``):
the table section here, the JSON ``tank_trimmers`` object and the CSV trimmer columns.
"""

from __future__ import annotations

from typing import Any

from ..shared.circuit_display_names import display_component_name, format_name_list
from ..shared.coupling_tuning import ALIGNMENT_GUIDE
from ..shared.display_helpers import SECTION_RULE, PartUse, fine_step_note, wrap_keeping_units
from ..shared.formatting import (
    format_capacitance,
    format_fixed,
    format_inductance,
    format_tank_frequency,
)
from ..shared.inductor_suggestion import AUTO, KIND_LABELS
from ..shared.resolved_parts import ResolvedParts
from ..shared.tank_trimmers import ASSUMED_TRIMMER_SERIES_INDUCTANCE_H, TankParts, TankSplit
from ..shared.trimmer_data import TrimmerPart

TANK_TRIMMERS_HEADING = "Tank Trimmers"
ADJUSTABLE_COUPLING_HEADING = "Adjustable Coupling"
COUPLING_ADVICE_HEADING = "Coupling Advice"
_WRAP_WIDTH = 88
_INDENT = "  "


def tank_trimmer_intro(tuning_frequency_hz: float, stray_f: float, ports: str) -> str:
    """What the section's fits mean, for one design."""
    return (
        "Each tank is a fixed standard part plus a trimmer, set at the tank frequency "
        f"({format_tank_frequency(tuning_frequency_hz)}) so that the tank's susceptance matches "
        "the calculated design's. A trimmer fits when its guaranteed range contains what it "
        "must supply there: the other parts at the tank at either end of their tolerance, the "
        f"assumed {stray_f * 1e12:g} pF stray across each extra part, and the end "
        f"capacitors through {ports}. A trimmer's range is guaranteed at 200 kHz or 1 MHz, or "
        "at a frequency the maker does not state; at the tank frequency its series inductance "
        "raises it, so every fit assumes the series inductance given and is not guaranteed."
    )


def _ports_text(source_ohm: float, load_ohm: float) -> str:
    if source_ohm == load_ohm:
        return f"the {source_ohm:g} Ω source and load"
    return f"the {source_ohm:g} Ω source and the {load_ohm:g} Ω load"


def _pf(value: float) -> str:
    return format_fixed(value * 1e12, 2)


def _range(low: float, high: float) -> str:
    return f"{_pf(low)}–{_pf(high)} pF"


def _parallel_text(values_f: tuple[float, ...]) -> str:
    """Parts in parallel, joined by ``||``; empty for no part."""
    return " || ".join(format_capacitance(value) for value in values_f)


def _need_basis(tank: TankParts) -> str:
    if not tank.need.demonstrated:
        return "not_demonstrated"
    return "conditional" if tank.need.conditional else "sourced"


def held_fixed_text(tank: TankParts) -> str:
    """Why a tank's fit is not demonstrated: the parts its need holds at their values."""
    groups: dict[str, list[str]] = {}
    for part, reason in tank.need.held_fixed:
        groups.setdefault(reason, []).append(part)
    reasons = "; ".join(f"{format_name_list(parts)} ({reason})" for reason, parts in groups.items())
    return f"Not a demonstrated fit: the need holds at its calculated value {reasons}."


def series_inductance_text(split: TankSplit) -> str:
    """The series inductance a fit assumes, and where it comes from."""
    inductance = format_inductance(split.series_inductance_h)
    if split.series_inductance_assumed:
        return f"at most {inductance} series inductance (an assumption; the maker states no bound)"
    srf = format_tank_frequency(split.trimmer.srf_min_at_cmax_hz)
    return (
        f"at most {inductance} series inductance (the bound from its minimum SRF of {srf} at "
        "its maximum)"
    )


def _trimmer_title(trimmer: TrimmerPart) -> str:
    alternatives = trimmer.part_numbers[1:]
    others = f" (or {', '.join(alternatives)})" if alternatives else ""
    return (
        f"{trimmer.maker} {trimmer.part_name}{others}, "
        f"{_range(trimmer.cmin_max_f, trimmer.cmax_min_f)} guaranteed"
    )


def _trimmer_details(trimmer: TrimmerPart) -> str:
    measured = (
        f"range guaranteed at {format_tank_frequency(trimmer.range_measured_at_hz)}"
        if trimmer.range_measured_at_hz is not None
        else "range measurement frequency not stated"
    )
    srf = f"; SRF {trimmer.srf_as_stated}" if trimmer.srf_as_stated else ""
    return (
        f"{trimmer.family}; {trimmer.mounting}; {trimmer.dielectric}, "
        f"{trimmer.working_voltage_v:g} V; Q as stated: {trimmer.q_as_stated}{srf}; {measured}."
    )


def _source_text(trimmer: TrimmerPart) -> str:
    source = trimmer.source
    return f"Source: {source.publisher}, {source.title}, {source.revision}, {trimmer.page}"


def _wrap(text: str, indent: str) -> list[str]:
    return wrap_keeping_units(
        text, _WRAP_WIDTH, initial_indent=indent, subsequent_indent=indent + "  "
    )


def assumptions_text(tank: TankParts) -> str:
    """Why a tank's need is conditional: each unsourced input, grouped by assumption."""
    groups: dict[str, list[str]] = {}
    for part, assumption in tank.need.assumptions:
        groups.setdefault(assumption, []).append(part)
    reasons = "; ".join(f"{format_name_list(parts)} ({text})" for text, parts in groups.items())
    return f"Conditional on assumed tolerances: {reasons}."


def _fixed_text(split: TankSplit) -> str:
    if not split.fixed_parts_f:
        return "no fixed part,"
    return _parallel_text(split.fixed_parts_f) + " +"


# The standard-value line of a tank built with a trimmer, and of the plain choice beside it.
TANK_USE_LABEL = "  Use:            "
NO_TRIMMER_LABEL = "  No trimmer:     "


def trimmer_range_text(trimmer: TrimmerPart) -> str:
    """``2.00–180.00 pF``: a trimmer's guaranteed range, as its Tank Trimmers title gives it."""
    return _range(trimmer.cmin_max_f, trimmer.cmax_min_f)


def tank_split_use(tank: TankParts | None) -> PartUse | None:
    """A tank built as its fixed part plus a trimmer (or the trimmer alone); ``None`` without a
    fitting split. The summary gives the trimmer's range, the full report points to its
    section."""
    split = None if tank is None else tank.split
    if split is None:
        return None
    fixed = _parallel_text(split.fixed_parts_f)
    trimmer = f"trimmer {split.trimmer.part_name}"
    use = f"{fixed} + {trimmer}" if fixed else f"{trimmer} alone"
    return PartUse(
        f"{use} ({trimmer_range_text(split.trimmer)})", f"{use} (see {TANK_TRIMMERS_HEADING})"
    )


def tank_use_lines(tank: TankParts | None, choice_lines: list[str]) -> list[str]:
    """A tank's standard-value lines: the split to fit when one fits, then the plain choice.

    ``choice_lines`` are the tank's own standard-value lines (``Use:`` first). With a split
    the ``Use:`` line names the fixed part and trimmer, and the plain choice follows as the
    alternative without a trimmer, so the section gives one instruction.
    """
    use = tank_split_use(tank)
    if use is None or not choice_lines or not choice_lines[0].startswith(TANK_USE_LABEL):
        return choice_lines
    split = tank.split
    plain = choice_lines[0].removeprefix(TANK_USE_LABEL)
    note = fine_step_note(split.fixed_parts_f, format_capacitance)
    return [
        f"{TANK_USE_LABEL}{use.full_text}",
        *([] if note is None else wrap_keeping_units(note, _WRAP_WIDTH, subsequent_indent="    ")),
        f"{NO_TRIMMER_LABEL}{plain}",
        *choice_lines[1:],
    ]


def tank_lines(tank: TankParts) -> list[str]:
    """One tank's split (or why none fits), its need and its trimmer's details."""
    name = display_component_name(tank.name)
    frequency = format_tank_frequency(tank.tuning_frequency_hz)
    need = _range(tank.need.low_f, tank.need.high_f)
    split = tank.split
    if split is None and tank.reason_none is not None:
        lines = _wrap(f"{name}: no part is chosen: the tank is {tank.reason_none}.", "")
    elif split is None:
        lines = _wrap(
            f"{name}: no packaged trimmer fits. The fixed part and trimmer together must supply "
            f"{need} at {frequency}.",
            "",
        )
    else:
        lines = _wrap(f"{name}: {_fixed_text(split)} trimmer {_trimmer_title(split.trimmer)}", "")
        lines += _wrap(
            f"Together they must supply {need} at {frequency}; the trimmer must supply "
            f"{_range(*split.required_f)}, and its range there is "
            f"{_range(*split.trimmer_range_f)}, assuming {series_inductance_text(split)}.",
            _INDENT,
        )
        lines += _wrap(_trimmer_details(split.trimmer), _INDENT)
        lines += _wrap(_source_text(split.trimmer), _INDENT)
    if tank.need.conditional:
        lines += _wrap(assumptions_text(tank), _INDENT)
    if not tank.need.demonstrated:
        lines += _wrap(held_fixed_text(tank), _INDENT)
    return lines


def _inductor_text(suggestion) -> str:
    if suggestion is None:
        return "the calculated inductance"
    return f"{KIND_LABELS[suggestion.kind].lower()} {suggestion.part_name}"


def sized_for_note(parts: ResolvedParts) -> str | None:
    """Says which inductor the tanks are sized for when the build uses another.

    The sizing rests on the design alone, with each resonator's first suggestion; a build
    (or chosen-parts deck) made with another inductor choice simulates that split with its
    own inductor, so its tuning may run out of range.
    """
    from .formatters import RESONATOR_INDUCTOR

    resonator = parts.inductor(RESONATOR_INDUCTOR)
    sized, built = resonator.default_pick, resonator.build_pick
    if parts.build_inductors == AUTO or sized == built:
        return None
    return (
        f"The tanks are sized for {_inductor_text(sized)}, the first inductor suggestion; the "
        f"build uses {_inductor_text(built)}, so its trimmers may not reach every setting."
    )


def tank_trimmer_lines(parts: ResolvedParts) -> list[str]:
    """The table's Tank Trimmers section; empty when no tank was sized."""
    tanks = list(parts.tanks.values())
    if not tanks:
        return []
    lines = [f"\n{TANK_TRIMMERS_HEADING}", SECTION_RULE]
    lines += _wrap(
        tank_trimmer_intro(
            tanks[0].tuning_frequency_hz,
            parts.match_policy.stray_capacitance_f,
            _ports_text(*tanks[0].ports_ohm),
        ),
        "",
    )
    note = sized_for_note(parts)
    if note is not None:
        lines += _wrap(note, "")
    for tank in tanks:
        lines.append("")
        lines.extend(tank_lines(tank))
    return lines


def adjustable_coupling_intro(tuning_frequency_hz: float) -> str:
    """What the Adjustable Coupling section's fits mean, for one design."""
    return (
        "Each adjustable capacitor T's part to ground, and each adjustable tapped end's, is a "
        "fixed part plus a trimmer (or the trimmer alone). Alignment sets the trimmer so the T "
        "couples its tanks as the calculated coupler does, or so the port takes the calculated "
        f"design's loading from the end tank, at the tank frequency "
        f"({format_tank_frequency(tuning_frequency_hz)}); then the tanks are tuned. A trimmer "
        "fits when its guaranteed range there holds what it must supply with every other part "
        "of its T or tapped end at either end of its tolerance. Every fit assumes the trimmer's "
        f"series inductance, so it is not guaranteed. See {ALIGNMENT_GUIDE}."
    )


def _adjustable_lines(
    name: str, split: TankSplit, need: tuple[float, float], over: str, frequency_hz: float
) -> list[str]:
    frequency = format_tank_frequency(frequency_hz)
    lines = _wrap(f"{name}: {_fixed_text(split)} trimmer {_trimmer_title(split.trimmer)}", "")
    lines += _wrap(
        f"Together they must reach {_range(*need)} at {frequency} over {over}; the trimmer must "
        f"supply {_range(*split.required_f)}, and its range there is "
        f"{_range(*split.trimmer_range_f)}, assuming {series_inductance_text(split)}.",
        _INDENT,
    )
    lines += _wrap(_trimmer_details(split.trimmer), _INDENT)
    lines += _wrap(_source_text(split.trimmer), _INDENT)
    return lines


def _adjustable_frequency_hz(parts: ResolvedParts) -> float | None:
    """The frequency the adjustable parts are aligned at (the Adjustable Coupling section's
    first entry's); ``None`` without an adjustable T or end."""
    for name in parts.couplers:
        tee = parts.adjustable_tee(name)
        if tee is not None:
            return tee.frequency_hz
    for name in ("CIN", "COUT"):
        end = parts.adjustable_end(name)
        if end is not None:
            return end.frequency_hz
    return None


def alignment_summary_text(parts: ResolvedParts) -> str | None:
    """The summary's one line on aligning adjustable parts: the order (couplers, then ends,
    then tanks) and the frequency; ``None`` without an adjustable T or end."""
    frequency = _adjustable_frequency_hz(parts)
    if frequency is None:
        return None
    stages = [
        stage
        for present, stage in (
            (
                any(parts.adjustable_tee(name) for name in parts.couplers),
                "the adjustable capacitor Ts",
            ),
            (
                any(parts.adjustable_end(name) for name in ("CIN", "COUT")),
                "the adjustable tapped ends",
            ),
            (any(tank.split for tank in parts.tanks.values()), "the tank trimmers"),
        )
        if present
    ]
    return (
        f"Alignment: set {', then '.join(stages)}, at {format_tank_frequency(frequency)} (see "
        f"{ADJUSTABLE_COUPLING_HEADING} in the full report)."
    )


def adjustable_coupling_lines(parts: ResolvedParts) -> list[str]:
    """The table's Adjustable Coupling section; empty without an adjustable T or end."""
    entries = []
    for name, coupler in parts.couplers.items():
        tee = parts.adjustable_tee(name)
        if tee is not None:
            arm = format_capacitance(tee.arm_f)
            over = (
                f"both arms ({arm} ±{_pf(tee.arm_tolerance_f)} pF each) and the junction "
                f"stray (0 to {_pf(coupler.junction_stray_f)} pF)"
            )
            label = f"{display_component_name(name)} ({arm} arms)"
            entries.append(
                (
                    tee.frequency_hz,
                    _adjustable_lines(label, tee.split, tee.need_f, over, tee.frequency_hz),
                )
            )
    for name in ("CIN", "COUT"):
        end = parts.adjustable_end(name)
        if end is None:
            continue
        table = "Ce_in" if name == "CIN" else "Ce_out"
        series = format_capacitance(end.series_f)
        over = f"both ends of {table}1 ({series} ±{_pf(end.series_tolerance_f)} pF)"
        label = f"{table}2 (beside {table}1, {series})"
        entries.append(
            (
                end.frequency_hz,
                _adjustable_lines(label, end.split, end.need_f, over, end.frequency_hz),
            )
        )
    if not entries:
        return []
    lines = [f"\n{ADJUSTABLE_COUPLING_HEADING}", SECTION_RULE]
    lines += _wrap(adjustable_coupling_intro(entries[0][0]), "")
    for _frequency, entry in entries:
        lines.append("")
        lines.extend(entry)
    return lines


def adjustable_payload(
    split: TankSplit, need: tuple[float, float], frequency_hz: float
) -> dict[str, Any]:
    """The JSON record of an adjustable T's or tapped end's part to ground."""
    return {
        "fixed_part_f": split.fixed_parts_f[0] if split.fixed_parts_f else None,
        "fixed_tolerance_f": split.fixed_tolerances_f[0] if split.fixed_tolerances_f else None,
        "need_f": list(need),
        "trimmer": _trimmer_payload(split.trimmer),
        "series_inductance_h": split.series_inductance_h,
        "series_inductance_basis": _inductance_basis(split),
        "trimmer_range_f": list(split.trimmer_range_f),
        "required_trimmer_f": list(split.required_f),
        "tuning_frequency_hz": frequency_hz,
        # Every fit rests on the stated series inductance; none is guaranteed.
        "fit": "conditional_on_series_inductance",
    }


def adjustable_split(parts: ResolvedParts, circuit_name: str) -> TankSplit | None:
    """The trimmer split of an adjustable T (``CK1``) or of an adjustable end's part to ground
    (``CIN2``); ``None`` for any other row."""
    from ..shared.end_coupling import end_coupler_of, tapped_shunt_name

    tee = parts.adjustable_tee(circuit_name)
    if tee is not None:
        return tee.split
    coupler = end_coupler_of(circuit_name)
    end = parts.adjustable_end(coupler) if coupler is not None else None
    if end is not None and circuit_name == tapped_shunt_name(coupler):
        return end.split
    return None


def adjustable_csv_columns(split: TankSplit) -> list[str]:
    """An adjustable T's or tapped end's trimmer columns (its tank-need columns blank)."""
    return [
        _parallel_text(split.fixed_parts_f) or "none",
        split.trimmer.part_name,
        _pf(split.required_f[0]),
        _pf(split.required_f[1]),
        _pf(split.trimmer_range_f[0]),
        _pf(split.trimmer_range_f[1]),
        format_fixed(split.series_inductance_h * 1e9, 3),
        _inductance_basis(split),
        "conditional_on_series_inductance",
        "",
        "",
        "",
        "",
    ]


def _trimmer_payload(trimmer: TrimmerPart) -> dict[str, Any]:
    source = trimmer.source
    return {
        "maker": trimmer.maker,
        "family": trimmer.family,
        "part_numbers": list(trimmer.part_numbers),
        "cmin_maximum_f": trimmer.cmin_max_f,
        "cmax_minimum_f": trimmer.cmax_min_f,
        "range_measured_at_hz": trimmer.range_measured_at_hz,
        "srf_minimum_at_cmax_hz": trimmer.srf_min_at_cmax_hz,
        "srf_as_stated": trimmer.srf_as_stated,
        "q_as_stated": trimmer.q_as_stated,
        "dielectric": trimmer.dielectric,
        "working_voltage_v": trimmer.working_voltage_v,
        "mounting": trimmer.mounting,
        "source": {
            "id": source.source_id,
            "publisher": source.publisher,
            "title": source.title,
            "revision": source.revision,
            "url": source.url,
            "sha256": source.sha256,
            "page": trimmer.page,
        },
    }


def _inductance_basis(split: TankSplit) -> str:
    """Where the series inductance a fit assumes comes from (JSON and CSV)."""
    return "assumed" if split.series_inductance_assumed else "bound_from_minimum_srf"


def _fit_status(tank: TankParts) -> str:
    """A fit always rests on the series inductance; one whose need holds a part at its
    calculated value (its tolerance unavailable) is not demonstrated at all."""
    if not tank.need.demonstrated:
        return "not_demonstrated"
    return "conditional_on_series_inductance"


def _split_payload(split: TankSplit, tank: TankParts) -> dict[str, Any]:
    return {
        "fixed_parts_f": list(split.fixed_parts_f),
        "fixed_tolerances_f": list(split.fixed_tolerances_f),
        "stray_f": split.stray_f,
        "trimmer": _trimmer_payload(split.trimmer),
        "series_inductance_h": split.series_inductance_h,
        "series_inductance_basis": _inductance_basis(split),
        "trimmer_range_f": list(split.trimmer_range_f),
        "required_trimmer_f": list(split.required_f),
        # Every fit rests on the stated series inductance; none is guaranteed.
        "fit": _fit_status(tank),
    }


def _plain_payload(plain) -> dict[str, Any] | None:
    if plain is None:
        return None
    selected = None if plain.match is None else plain.match.selected_components
    return {"net_farads": plain.net_f, "parts_f": None if selected is None else list(selected)}


def tank_trimmers_payload(parts: ResolvedParts) -> dict[str, Any] | None:
    """The JSON ``tank_trimmers`` object; ``None`` when no tank was sized."""
    tanks = list(parts.tanks.values())
    if not tanks:
        return None
    from .formatters import RESONATOR_INDUCTOR

    sized = parts.inductor(RESONATOR_INDUCTOR).default_pick
    return {
        "tuning_frequency_hz": tanks[0].tuning_frequency_hz,
        # The resonator inductor the tanks are sized for (null: the calculated value).
        "sized_for_inductor": None
        if sized is None
        else {"kind": sized.kind, "part": sized.part_name},
        "source_resistance_ohm": tanks[0].ports_ohm[0],
        "load_resistance_ohm": tanks[0].ports_ohm[1],
        "stray_capacitance_f": parts.match_policy.stray_capacitance_f,
        "assumed_series_inductance_h": ASSUMED_TRIMMER_SERIES_INDUCTANCE_H,
        "tanks": [
            {
                "name": display_component_name(tank.name),
                "circuit_name": tank.name,
                "target_susceptance_s": tank.target_susceptance_s,
                "need_f": [tank.need.low_f, tank.need.high_f],
                "need_basis": _need_basis(tank),
                "assumptions": [
                    {"part": part, "assumption": assumption}
                    for part, assumption in tank.need.assumptions
                ],
                # Parts the need holds at their calculated values (tolerance unavailable);
                # any fit of such a need is not demonstrated.
                "held_fixed": [
                    {"part": part, "reason": reason} for part, reason in tank.need.held_fixed
                ],
                # A split fits only when its need is demonstrated (no part held fixed).
                "fits": tank.split is not None and tank.need.demonstrated,
                "reason_none": tank.reason_none,
                "splits": [_split_payload(split, tank) for split in tank.splits],
                # Beside a capacitor T: the plain part (without a trimmer) for the tank's value
                # net of what the T adds; null for a tank with no T beside it.
                "plain_part_beside_tees": _plain_payload(parts.tank_plain_choice(tank.name)),
            }
            for tank in tanks
        ],
    }


CSV_TRIMMER_HEADER = [
    "TankFixedParts",
    "TrimmerPart",
    "TrimmerRequiredMinPF",
    "TrimmerRequiredMaxPF",
    "TrimmerRangeMinPF",
    "TrimmerRangeMaxPF",
    "TrimmerSeriesInductanceNH",
    "TrimmerSeriesInductanceBasis",
    "TrimmerFit",
    "TankNeedMinPF",
    "TankNeedMaxPF",
    "TankNeedBasis",
    "TankNeedAssumptions",
]


def trimmer_csv_columns(tank: TankParts | None) -> list[str]:
    """One tank row's trimmer columns; blank for every other row.

    A fit is always conditional on the series inductance it assumes, and a need names
    each assumed tolerance it rests on, as in the table and JSON.
    """
    if tank is None:
        return [""] * len(CSV_TRIMMER_HEADER)
    need = [_pf(tank.need.low_f), _pf(tank.need.high_f), _need_basis(tank)]
    assumptions = "; ".join(
        f"{part}: {text}" for part, text in (*tank.need.assumptions, *tank.need.held_fixed)
    )
    split = tank.split
    if split is None:
        fit = "no_fit" if tank.need.demonstrated else "not_demonstrated"
        return ["", "", "", "", "", "", "", "", fit, *need, assumptions]
    return [
        _parallel_text(split.fixed_parts_f) or "none",
        split.trimmer.part_name,
        _pf(split.required_f[0]),
        _pf(split.required_f[1]),
        _pf(split.trimmer_range_f[0]),
        _pf(split.trimmer_range_f[1]),
        format_fixed(split.series_inductance_h * 1e9, 3),
        _inductance_basis(split),
        _fit_status(tank),
        *need,
        assumptions,
    ]


def coupling_advice_lines(advice) -> list[str]:
    """The table's Coupling Advice section (``design/coupling_advice.py``)."""
    from ..design.coupling_advice import advice_lines_text

    lines = [f"\n{COUPLING_ADVICE_HEADING}", SECTION_RULE]
    for paragraph in advice_lines_text(advice):
        lines.extend(_wrap(paragraph, ""))
    return lines


def coupling_advice_payload(advice) -> dict[str, Any] | None:
    """The JSON ``coupling_advice`` object; ``None`` when the advice does not apply."""
    if advice is None:
        return None
    from ..design.coupling_advice import CLI_FLAG, IMPEDANCE_CLI_FLAGS

    advised = None
    if advice.advised:
        part = advice.part
        advised = {
            "tank_inductance_h": advice.inductance_h,
            "setting": advice.setting,
            "cli": f"{CLI_FLAG} {advice.setting}",
            # Options the rerun must drop, in every spelling (the tank impedance, which
            # conflicts with it): drop whichever the command used, with its value.
            "remove_options": list(IMPEDANCE_CLI_FLAGS) if advice.clears_impedance else [],
            # Left out when the run hides inductor suggestions.
            "inductor_kind": part.kind if advice.names_part and part is not None else None,
            "inductor_part": part.part_name if advice.names_part and part is not None else None,
            "coupling_capacitors": [
                {
                    "name": display_component_name(name),
                    "circuit_name": name,
                    "built_as": coupler.kind,
                    "parts_f": list(coupler.parts_f),
                    "worst_case_pct": coupler.worst_case_pct,
                }
                for name, coupler in advice.couplers.items()
            ],
            "response_validation_status": advice.response_validation_status,
        }
    return {
        "short_coupling_capacitors": [
            display_component_name(name) for name in advice.short_couplers
        ],
        "minimum_part_f": advice.floor_f,
        "tank_inductance_h": advice.original_inductance_h,
        "inverse_l_estimate_h": advice.estimate_h,
        "max_trials": advice.max_trials,
        "trials": [
            {
                "tank_inductance_h": trial.inductance_h,
                "setting": trial.setting,
                "every_coupling_capacitor_has_part": trial.couplers_ok,
                "parts_not_in_sourced_data": [
                    display_component_name(name) for name in trial.unsourced
                ],
                "inductor_suggestion_qualifies": trial.supplied,
                "coupler_worst_case_pct": {
                    display_component_name(name): pct for name, pct in trial.worst_cases
                },
                "response_validation_status": trial.response_validation_status,
                "failure": trial.reason,
            }
            for trial in advice.trials
        ],
        "advised": advised,
        "reason_none": advice.reason_none,
        # Present only when the design's calibration budget ended the search.
        **({"stopped_at_calculation_limit": True} if advice.stopped_at_limit else {}),
    }
