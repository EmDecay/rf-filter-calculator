"""Every headline, line and hint of the buildability verdict (spec section 13).

Each line reads clearly on its own: it names the parts or the check it is about, says what was
found (with the value and the limit, or the count of cases), and a "Not checked" line says in
a second sentence how to run the check or why it cannot run. A hint names both the wizard and
web control and the CLI flag. ``tests/test_buildability_wording.py`` checks these rules over
every text here.
"""

from __future__ import annotations

import math

from ..bandpass.response_check_text import SHAPE_NOT_CHECKED_TEXT
from ..shared.band_presets import mask_check_text
from ..shared.build_limits import Z_FRACTION
from ..shared.build_output_formatting import PARASITIC_PREDICTION
from ..shared.capacitor_grades import BELOW_SMALLEST_SOURCED_REASON
from ..shared.circuit_display_names import display_component_name, format_name_list
from ..shared.cli_argument_parsers import (
    FORMAT_FLAG,
    NO_MATCH_FLAG,
    RAW_FLAG,
    RESONATOR_IMPEDANCE_FLAGS,
)
from ..shared.cli_build_options import INDUCTOR_Q_FLAG, SIM_BUILD_FLAG
from ..shared.eseries import SUB_PF_CLI_FLAG, SUB_PF_OPTION_LABEL
from ..shared.formatting import format_frequency
from ..shared.inductor_suggestion import (
    AUTO,
    BUILD_INDUCTORS_FLAG,
    CALCULATED,
    INDUCTOR_SUGGESTIONS_FLAG,
    KIND_LABELS,
)
from ..shared.physical_input_limits import MAX_COMPONENT_Q, MIN_COMPONENT_Q
from .coupler_option_inputs import (
    COUPLER_PARTS_FLAG,
    COUPLER_PARTS_LABEL,
    COUPLER_PARTS_OPTION_CHOICES,
)
from .end_coupling_option_inputs import (
    END_COUPLING_FLAG,
    END_COUPLING_LABEL,
    END_COUPLING_OPTION_CHOICES,
)
from .inductor_option_inputs import (
    BUILD_INDUCTORS_CHOICES,
    BUILD_INDUCTORS_LABEL,
    INDUCTOR_DETAIL_CHOICES,
    INDUCTOR_DETAIL_LABEL,
)
from .render_options import (
    BUILD_INDUCTOR_Q_LABEL,
    BUILD_OPTION_LABEL,
    ESERIES_OPTION_LABEL,
    FORMAT_OPTION_LABEL,
    RAW_UNITS_LABEL,
)

# The headlines, first matching row first (PD4).
CANNOT_BE_BUILT = "cannot_be_built"
SELECTION_OFF = "not_checked_selection_off"
MISSES_A_LIMIT = "misses_a_limit"
SOME_CHECKS_NOT_RUN = "some_checks_not_run"
EVERY_CHECK_PASSED = "every_check_passed"
HEADLINES = {
    CANNOT_BE_BUILT: "Cannot be built with catalogued parts",
    SELECTION_OFF: "Buildability was not checked: part selection is turned off",
    MISSES_A_LIMIT: "Can be built with catalogued parts, but misses a limit",
    SOME_CHECKS_NOT_RUN: "Can be built with catalogued parts; some checks did not run",
    EVERY_CHECK_PASSED: (
        "Can be built with catalogued parts; every check the calculator runs passed"
    ),
}

# Line kinds, in the order the block lists them, and the label each line starts with.
BECAUSE = "because"
MISSED_LIMIT = "missed_limit"
NOT_CHECKED = "not_checked"
ASSUMES = "assumes"
LINE_KINDS = (BECAUSE, MISSED_LIMIT, NOT_CHECKED, ASSUMES)
LINE_LABELS = {
    BECAUSE: "Because",
    MISSED_LIMIT: "Missed limit",
    NOT_CHECKED: "Not checked",
    ASSUMES: "Assumes",
}


def control_hint(label: str, flag: str) -> str:
    """A control as every surface names it: its wizard and web label, then its CLI flag."""
    return f'"{label}" ({flag})'


def _choice_label(choices: tuple[tuple[str, str], ...], value: str) -> str:
    return dict(choices)[value]


def _line(kind: str, body: str) -> str:
    return f"{LINE_LABELS[kind]}: {body}"


def _names(parts: tuple[str, ...]) -> str:
    return format_name_list(parts)


def _plural(parts: tuple[str, ...], one: str, many: str) -> str:
    return one if len(parts) == 1 else many


SUB_PF_HINT = control_hint(SUB_PF_OPTION_LABEL, SUB_PF_CLI_FLAG)
COUPLER_PARTS_HINT = control_hint(COUPLER_PARTS_LABEL, f"{COUPLER_PARTS_FLAG} tee")
ADJUSTABLE_TEE = "adjustable-tee"
ADJUSTABLE_TAPPED = "adjustable-tapped"


def _set_choice(label: str, choices, flag: str, value: str) -> str:
    """``"Coupler parts" is Adjustable capacitor T (--coupler-parts adjustable-tee)``."""
    return f'"{label}" is {_choice_label(choices, value)} ({flag} {value})'


ADJUSTABLE_TEE_SETTING = _set_choice(
    COUPLER_PARTS_LABEL, COUPLER_PARTS_OPTION_CHOICES, COUPLER_PARTS_FLAG, ADJUSTABLE_TEE
)
ADJUSTABLE_END_SETTING = _set_choice(
    END_COUPLING_LABEL, END_COUPLING_OPTION_CHOICES, END_COUPLING_FLAG, ADJUSTABLE_TAPPED
)


def adjustable_tee_offer(trimmers: int) -> str:
    """The verdict's offer of adjustable Ts (spec section 6), after the coupler limit's line:
    shown only when part resolution found an adjustable fit for every coupler."""
    more = "one more trimmer" if trimmers == 1 else f"{trimmers} more trimmers"
    return (
        f" An adjustable capacitor T would let alignment set the coupling, with {more}, when "
        f"{ADJUSTABLE_TEE_SETTING}."
    )


# The verdict's offer of adjustable tapped ends (spec section 8), after the end limit's line or
# a tapped end with no catalogued pair: shown only when part resolution found a fit for both.
ADJUSTABLE_END_OFFER = (
    " An adjustable tapped end would let alignment set the input and output loading, with two "
    f"more trimmers, when {ADJUSTABLE_END_SETTING}."
)
BUILD_HINT = control_hint(BUILD_OPTION_LABEL, SIM_BUILD_FLAG)
INDUCTOR_Q_HINT = control_hint(BUILD_INDUCTOR_Q_LABEL, INDUCTOR_Q_FLAG)
# The tank impedance control (its wizard and web label is the coupling advice's too).
RESONATOR_IMPEDANCE_LABEL = "Resonator impedance"
RESONATOR_IMPEDANCE_HINT = control_hint(RESONATOR_IMPEDANCE_LABEL, RESONATOR_IMPEDANCE_FLAGS[0])


# Headline 1: one "because" line per cause, the parts it applies to named first.
def below_smallest_sourced_line(parts: tuple[str, ...]) -> str:
    """Capacitors below the smallest sourced value: no part, ever."""
    value = _plural(parts, "its calculated value is", "their calculated values are")
    return _line(
        BECAUSE,
        f"no catalogued part for {_names(parts)}: {value} {BELOW_SMALLEST_SOURCED_REASON}.",
    )


def below_floor_line(parts: tuple[str, ...], floor_pf: float) -> str:
    """Capacitors below the automatic-selection floor (1 pF) while sub-pF parts are off."""
    return _line(
        BECAUSE,
        f"no catalogued part for {_names(parts)}: no part is chosen below {floor_pf:g} pF. "
        f"Turn on {SUB_PF_HINT} to choose from the sourced 0.5–0.9 pF steps.",
    )


def part_not_catalogued_line(parts: tuple[str, ...], values: str) -> str:
    """Capacitors whose chosen part is not in the sourced part data."""
    return _line(
        BECAUSE,
        f"the part chosen for {_names(parts)} ({values}) is not in the sourced part data, so "
        "its tolerance is only assumed.",
    )


def tolerance_unavailable_line(parts: tuple[str, ...], floor: str) -> str:
    """Capacitors without a part whose grade floor is not smaller than their value."""
    them = _plural(parts, "it", "each")
    return _line(
        BECAUSE,
        f"no tolerance can be given for {_names(parts)}: the grade floor ({floor}) is not "
        f"smaller than the calculated value, so a build holds {them} at that value.",
    )


def no_trimmer_fit_line(parts: tuple[str, ...]) -> str:
    """Tanks for which no catalogued trimmer, with any fixed part, covers the need."""
    tank = _plural(parts, "the tank needs", "each tank needs")
    return _line(
        BECAUSE,
        f"no trimmer fits {_names(parts)}: no catalogued trimmer, with or without a fixed part, "
        f"covers what {tank} across the other parts' tolerances.",
    )


def fit_not_demonstrated_line(parts: tuple[str, ...]) -> str:
    """Tanks whose need holds a part with no tolerance at its calculated value."""
    fit = _plural(parts, "fit", "fits")
    return _line(
        BECAUSE,
        f"the trimmer {fit} of {_names(parts)} {_plural(parts, 'is', 'are')} not demonstrated: "
        "the need holds a part with no tolerance at its calculated value.",
    )


def no_tapped_pair_line(parts: tuple[str, ...], offer: str = "") -> str:
    """A tapped end with no catalogued pair: a series part would change the design.

    ``offer`` is ``ADJUSTABLE_END_OFFER`` when an adjustable tapped end fits.
    """
    return _line(
        BECAUSE,
        f"no catalogued pair of parts fits the tapped end {_names(parts)} at its calculated "
        "values, and a series part would change the design. A lower "
        f"{RESONATOR_IMPEDANCE_HINT} gives the tap larger values.{offer}",
    )


def no_inductor_line(parts: tuple[str, ...]) -> str:
    """Inductors for which no kind has a qualifying part."""
    value = _plural(parts, "its value", "their values")
    return _line(
        BECAUSE,
        f"no catalogued inductor for {_names(parts)}: no toroid winding, air-core coil or chip "
        f"inductor qualifies for {value}.",
    )


def forced_kind_line(parts: tuple[str, ...], kind: str, other_kind: bool) -> str:
    """Inductors built at their calculated value because the forced kind has no part.

    ``other_kind``: another kind has a part for them, which Auto would build with.
    """
    choice = _choice_label(BUILD_INDUCTORS_CHOICES, kind)
    hint = control_hint(BUILD_INDUCTORS_LABEL, f"{BUILD_INDUCTORS_FLAG} {kind}")
    if other_kind:
        auto = f"{_choice_label(BUILD_INDUCTORS_CHOICES, AUTO)} ({BUILD_INDUCTORS_FLAG} {AUTO})"
        remedy = f"Choose {auto} to build with another kind's part."
    else:
        remedy = "No other kind qualifies either."
    return _line(
        BECAUSE,
        f"no {KIND_LABELS[kind].lower()} qualifies for {_names(parts)}, and {hint} is "
        f"{choice}, so the build uses the calculated value. {remedy}",
    )


# Headline 2: part selection is turned off ("Not checked" lines with the control that did it).
NO_STANDARD_VALUES_LINE = _line(
    NOT_CHECKED,
    f'the capacitor parts, because "{ESERIES_OPTION_LABEL}" is None ({NO_MATCH_FLAG}). Choose '
    "E12, E24 or E96 to have parts chosen.",
)
RAW_UNITS_LINE = _line(
    NOT_CHECKED,
    f"the capacitor parts, because {control_hint(RAW_UNITS_LABEL, RAW_FLAG)} leaves the standard "
    f"values out of the table. Turn it off, or turn on {BUILD_HINT}, with E12, E24 or E96 "
    f'chosen for "{ESERIES_OPTION_LABEL}" (not {NO_MATCH_FLAG}), to check them.',
)
NO_INDUCTOR_SUGGESTIONS_LINE = _line(
    NOT_CHECKED,
    "the inductor parts, because "
    f"{control_hint(INDUCTOR_DETAIL_LABEL, f'{INDUCTOR_SUGGESTIONS_FLAG} none')} is "
    f"{_choice_label(INDUCTOR_DETAIL_CHOICES, 'none')}. Choose another detail to have them "
    "chosen.",
)
CALCULATED_INDUCTORS_LINE = _line(
    NOT_CHECKED,
    "the inductor parts in the build, because "
    f"{control_hint(BUILD_INDUCTORS_LABEL, f'{BUILD_INDUCTORS_FLAG} {CALCULATED}')} is "
    f"{_choice_label(BUILD_INDUCTORS_CHOICES, CALCULATED)}. Choose "
    f"{_choice_label(BUILD_INDUCTORS_CHOICES, AUTO)} ({BUILD_INDUCTORS_FLAG} {AUTO}) to build "
    "with the suggested inductors.",
)


# Headline 3: each missed limit, with its value and limit or its count of cases.
def over_limit_pct(pct, limit_pct: float) -> str:
    """``14.5%``: a worst case above its limit, with as many decimals as it takes to show it
    above (``10.0%`` against a 10 % limit would read as a pass). ``pct`` may be an exact
    ``Fraction``, so a worst case a float would round to the limit still prints above it."""
    from fractions import Fraction

    exact = Fraction(pct)
    limit = Fraction(repr(float(limit_pct)))
    for digits in range(1, 16):
        rounded = round(exact, digits)
        if rounded > limit:
            return f"{float(rounded):.{digits}f}%"
    return f"{float(exact):.15f}%"


def over_limit_db(value_db: float, limit_db: float) -> str:
    """``1.503 dB``: a figure above its limit, with as many decimals as it takes to show it
    above (``1.50 dB`` against a 1.5 dB limit would read as a pass)."""
    for digits in range(2, 16):
        if round(value_db, digits) > limit_db:
            return f"{value_db:.{digits}f} dB"
    return f"{value_db!r} dB"


def case_text(case_id: str) -> str:
    """A tolerance case in words: ``with every part at the low end of its tolerance``."""
    kind, _, rest = case_id.partition(":")
    if case_id == "nominal":
        return "with every part at its nominal value"
    if kind == "coherent" and rest in ("low", "high"):
        return f"with every part at the {rest} end of its tolerance"
    if kind == "one":
        name, _, direction = rest.rpartition(":")
        if name and direction in ("low", "high"):
            return (
                f"with {display_component_name(name)} alone at the {direction} end of its tolerance"
            )
    if kind == "sample" and rest.isdigit():
        return f"in random tolerance case {int(rest)}"
    raise ValueError(f"unknown tolerance case {case_id!r}")


def coupler_error_line(
    parts: tuple[str, ...], worst_case: str, limit_pct: float, offer: str = ""
) -> str:
    """Couplers between resonators whose worst case is above the coupler limit (X_CK).

    ``offer`` is ``adjustable_tee_offer`` when an adjustable T fits every coupler.
    """
    subject = _plural(parts, f"coupler {_names(parts)} may", f"couplers {_names(parts)} may each")
    return _line(
        MISSED_LIMIT,
        f"{subject} be off by up to {worst_case} (limit {limit_pct:g}%), with every part at "
        f"either end of its tolerance; the bandwidth follows the coupling.{offer}",
    )


def end_error_line(
    parts: tuple[str, ...], ends: int, worst_case: str, limit_pct: float, offer: str = ""
) -> str:
    """Ends whose parts may set the external Q further off than the end limit (X_end).

    ``parts`` are the end capacitors (a tapped end's two parts) of ``ends`` ends; ``offer`` is
    ``ADJUSTABLE_END_OFFER`` when an adjustable tapped end fits.
    """
    each = " each" if ends > 1 else ""
    return _line(
        MISSED_LIMIT,
        f"the external Q set by {_names(parts)} may{each} be off by up to {worst_case} (limit "
        f"{limit_pct:g}%), with every part at either end of its tolerance; the passband's "
        f"shape and its match to the source and load follow it.{offer}",
    )


def missed_check_line(check_text: str) -> str:
    """A failed response check, in the response check's own words (``failed_check_text``)."""
    return _line(MISSED_LIMIT, f"{check_text}.")


def mask_missed_line(record: dict, limit_db: float) -> str:
    """A preset whose calculated design does not keep the mask inside the passband."""
    text = mask_check_text(record)
    return _line(
        MISSED_LIMIT,
        f"{text[:1].lower()}{text[1:]}: the loss over the mask exceeds the passband limit of "
        f"{limit_db:g} dB.",
    )


def _of_cases(count: int, total: int) -> str:
    return f"{count} of the {total} simulated cases"


def split_passband_line(count: int, total: int, nominal: bool) -> str:
    """Build cases whose response rises above its half-power level in separate ranges."""
    among = ", the nominal case among them" if nominal else ""
    return _line(
        MISSED_LIMIT,
        f"a single passband in the build simulation: in {_of_cases(count, total)}{among}, the "
        "response rises above its half-power level (3 dB below the case's reference peak) in "
        "separate frequency ranges.",
    )


def trimmer_out_of_range_line(count: int, total: int) -> str:
    """Build cases in which a trimmer cannot reach its setting."""
    return _line(
        MISSED_LIMIT,
        f"the trimmer ranges in the build simulation: in {_of_cases(count, total)} a trimmer "
        "cannot reach its setting and stays at the end of its range.",
    )


# Headline 4: each check that did not run, and how to run it or why it cannot run.
def _landmark(category: str) -> str:
    return "the band edges" if category == "bandpass" else "the cutoff"


def build_not_run_line(category: str, standard_values: bool = True) -> str:
    """No build simulation ran (table or JSON); without standard values it cannot run."""
    if standard_values:
        how = f"Turn on {BUILD_HINT} to check it."
    else:
        how = (
            "The build simulation needs standard capacitor values: choose E12, E24 or E96 for "
            f'"{ESERIES_OPTION_LABEL}" (not {NO_MATCH_FLAG}) and turn on {BUILD_HINT}.'
        )
    return _line(NOT_CHECKED, f"how much part tolerances move {_landmark(category)}. {how}")


def csv_no_build_line(category: str) -> str:
    """CSV output, which cannot carry the build simulation (the CSV hint)."""
    return _line(
        NOT_CHECKED,
        f"how much part tolerances move {_landmark(category)}. CSV cannot carry the build "
        f'simulation: choose Table or JSON for "{FORMAT_OPTION_LABEL}" ({FORMAT_FLAG} table or '
        f"json) and turn on {BUILD_HINT}.",
    )


SHAPE_OUTSIDE_TESTED_RANGE_LINE = SHAPE_NOT_CHECKED_TEXT


def mask_not_checked_line(reason: str) -> str:
    """A preset whose mask check did not finish; ``reason`` is the check's own record."""
    why = reason.removeprefix(f"{LINE_LABELS[NOT_CHECKED]}: ")
    return _line(
        NOT_CHECKED,
        f"whether the mask is inside the passband. {why[:1].upper()}{why[1:]}.",
    )


def split_outside_range_line(count: int, total: int) -> str:
    """Split build cases whose separate ranges reach beyond the qualified frequencies."""
    return _line(
        NOT_CHECKED,
        f"a single passband in {_of_cases(count, total)}. Their separate ranges are shown only "
        f"with frequencies where the chosen parts are {PARASITIC_PREDICTION}.",
    )


def unresolved_cases_line(count: int, total: int) -> str:
    """Build cases whose measurement did not converge (judged against no build limit)."""
    return _line(
        NOT_CHECKED,
        f"{_of_cases(count, total)}. Their measurement did not converge, so it settles neither "
        "whether the passband is single nor how far it moves.",
    )


# Z, as a percentage of the reference bandwidth or cutoff.
Z_PERCENT = Z_FRACTION * 100


def _moving_landmark(category: str) -> tuple[str, str]:
    """What moves (a band-pass edge or bandwidth, a ladder's cutoff) and what Z is of."""
    if category == "bandpass":
        return "a -3 dB edge or the -3 dB bandwidth", "the bandwidth"
    return "the -3 dB cutoff", "the calculated design's -3 dB cutoff"


def passband_moved_line(
    category: str,
    count: int,
    total: int,
    limit_hz: float,
    worst_pct: float,
    worst_shift_hz: float,
    worst_case: str,
) -> str:
    """Build cases whose passband landmark moves by more than Z (spec section 13)."""
    moves, of = _moving_landmark(category)
    return _line(
        MISSED_LIMIT,
        f"how far the passband moves in the build simulation: in {_of_cases(count, total)} "
        f"{moves} moves by more than {Z_PERCENT:g}% of {of} ({format_frequency(limit_hz)}); "
        f"the most, {over_limit_pct(worst_pct, Z_PERCENT)} "
        f"({format_frequency(abs(worst_shift_hz))}), {case_text(worst_case)}.",
    )


# Why a landmark could not be measured, as ``landmark_not_measured_line`` says it.
LANDMARK_AT_SWEEP_END = "lies at the end of the simulated frequencies"
LANDMARK_NOT_FOUND = "was not found in the simulated frequencies"
LANDMARK_NOT_QUALIFIED = f"lies where the chosen parts are {PARASITIC_PREDICTION}"
LANDMARK_NO_REFERENCE = (
    "cannot be compared: the calculated design's own -3 dB cutoff was not measured"
)


def landmark_not_measured_line(category: str, count: int, total: int, why: str) -> str:
    """Build cases whose landmark could not be measured against Z; ``why`` says where it lies
    (``LANDMARK_*``, joined with "or")."""
    moves, _of = _moving_landmark(category)
    return _line(
        NOT_CHECKED,
        f"how far the passband moves in {_of_cases(count, total)}. In them {moves} {why}.",
    )


def _band_text(band: str, band_hz: tuple[float, float]) -> str:
    return f"the {band} band ({format_frequency(band_hz[0])} to {format_frequency(band_hz[1])})"


def built_mask_missed_line(
    band: str,
    band_hz: tuple[float, float],
    count: int,
    total: int,
    limit_db: float,
    worst_drop_db: float,
    worst_hz: float,
    worst_case: str,
) -> str:
    """Build cases in which the response over a preset's sourced band falls below the case's
    reference peak by more than the passband limit (spec section 13)."""
    return _line(
        MISSED_LIMIT,
        f"{_band_text(band, band_hz)} inside the passband in the build simulation: in "
        f"{_of_cases(count, total)} the response somewhere in the band falls more than "
        f"{limit_db:g} dB below the case's own reference peak; the most, "
        f"{over_limit_db(worst_drop_db, limit_db)} at {format_frequency(worst_hz)}, "
        f"{case_text(worst_case)}.",
    )


def built_mask_not_checked_line(band: str, count: int, total: int) -> str:
    """Build cases whose response over a preset's sourced band could not be judged."""
    return _line(
        NOT_CHECKED,
        f"whether the {band} band stays inside the passband in {_of_cases(count, total)}. Their "
        f"reference peak or the band lies where the chosen parts are {PARASITIC_PREDICTION}, "
        "or the search for the band's lowest gain did not converge.",
    )


# Beside a missed loss limit: what lies beyond the calculator (spec section 13).
DISTRIBUTED_RESONATORS = (
    "Distributed resonators (helical, cavity) are a possibility outside this calculator."
)


def loss_limit_line(
    part: str,
    inductors: tuple[str, ...],
    stated_q: float,
    test_hz: float,
    model_hz: float,
    loss_db: float,
    limit_db: float,
    qu_for_limit: float | None,
) -> str:
    """The loss with a coil at its stated minimum Q above the loss limit: the scenario row
    that decides it when the build did not give every resonator a Q (spec section 11)."""
    if test_hz == model_hz:
        where = f"Its maker states that Q at {format_frequency(test_hz)}."
    else:
        where = (
            f"Its maker states that Q at {format_frequency(test_hz)}; its Q at "
            f"{format_frequency(model_hz)} is not stated."
        )
    needed = (
        ""
        if qu_for_limit is None
        else f" The model needs a resonator Q of {math.ceil(qu_for_limit)} to stay within the "
        "limit."
    )
    return _line(
        MISSED_LIMIT,
        f"the loss with the chosen coils: with {part} ({_names(inductors)}) at its stated "
        f"minimum Q of {stated_q:g}, the added loss at f₀ is {over_limit_db(loss_db, limit_db)} "
        f"(limit {limit_db:g} dB). {where}{needed} {DISTRIBUTED_RESONATORS}",
    )


def build_loss_limit_line(loss_db: float, limit_db: float, worst_case: str) -> str:
    """The build's loss above the loss limit, when the build gave every resonator a Q."""
    return _line(
        MISSED_LIMIT,
        f"the loss in the build simulation: {case_text(worst_case)}, the loss at the "
        f"passband's reference peak is {over_limit_db(loss_db, limit_db)} (limit "
        f"{limit_db:g} dB), with the Q the build simulation gives each resonator. "
        f"{DISTRIBUTED_RESONATORS}",
    )


def loss_not_stated_line(part: str, inductors: tuple[str, ...]) -> str:
    """A coil whose maker states no Q, so its loss is not known (the other rows still count)."""
    return _line(
        NOT_CHECKED,
        f"the loss with {part} ({_names(inductors)}). Its maker states no Q; give "
        f"{INDUCTOR_Q_HINT} with {BUILD_HINT} to check the loss with a Q you choose.",
    )


def loss_no_part_line(inductors: tuple[str, ...]) -> str:
    """Inductors with no chosen part, so no stated Q gives their loss."""
    return _line(
        NOT_CHECKED,
        f"the loss with the coils of {_names(inductors)}. No part is chosen for "
        f"{_plural(inductors, 'it', 'them')}, so no stated Q gives the loss.",
    )


# Why a coil's stated Q gives no loss figure (``loss_unavailable_line``).
LOSS_OUTSIDE_NUMERIC_RANGE = (
    "At its stated Q the gain at f₀ is outside the numeric range the calculator can evaluate"
)


def unusable_rating_reason(stated_q: float) -> str:
    """A stated Q outside the range every Q input must lie in."""
    return (
        f"Its stated Q ({stated_q:g}) is outside the {MIN_COMPONENT_Q:g} to "
        f"{MAX_COMPONENT_Q:g} the calculator accepts"
    )


def loss_unavailable_line(part: str, inductors: tuple[str, ...], why: str) -> str:
    """A coil whose stated Q gives no loss figure; ``why`` says why (a sentence, no stop)."""
    return _line(NOT_CHECKED, f"the loss with {part} ({_names(inductors)}). {why}.")


def build_loss_not_checked_line(count: int) -> str:
    """A build with Q for every resonator whose cases give no usable loss figure."""
    return _line(
        NOT_CHECKED,
        f"the loss in the build simulation. None of the {count} simulated cases has a "
        "converged reference peak where the chosen parts are qualified, so the loss with the "
        "Q the build gives each resonator is not settled.",
    )


# Assumptions: listed, never used to set the headline.
def coupler_fallback_line(parts: tuple[str, ...], tanks: str | None, forced: bool) -> str:
    """Couplers built as their direct part because a capacitor T would leave a tank unfitted,
    or (``tanks`` is ``None``) because no catalogued part can make one."""
    built = _plural(parts, "is built as its direct part", "are built as their direct parts")
    asked = (
        f" although {COUPLER_PARTS_HINT} asked for a capacitor T"
        if forced
        else ", not as a capacitor T"
    )
    reason = (
        "no catalogued arm is more than twice the coupler's value"
        if tanks is None
        else f"the T that scores best would leave {tanks} without a trimmer fit"
    )
    return _line(ASSUMES, f"{_names(parts)} {built}{asked}: {reason}.")


ADJUSTABLE_TEE_HINT = control_hint(COUPLER_PARTS_LABEL, f"{COUPLER_PARTS_FLAG} {ADJUSTABLE_TEE}")
ADJUSTABLE_END_HINT = control_hint(END_COUPLING_LABEL, f"{END_COUPLING_FLAG} {ADJUSTABLE_TAPPED}")


def adjustable_tee_fallback_line(parts: tuple[str, ...], as_tee: bool) -> str:
    """Couplers asked as adjustable Ts but built as fixed capacitor Ts (``as_tee``) or as their
    direct parts: no adjustable T's trimmer covers what its part to ground must reach while
    the tanks keep a fit."""
    if as_tee:
        built = _plural(parts, "is built as a capacitor T", "are built as capacitor Ts")
    else:
        built = _plural(parts, "is built as its direct part", "are built as their direct parts")
    return _line(
        ASSUMES,
        f"{_names(parts)} {built} although {ADJUSTABLE_TEE_HINT} asked for an adjustable "
        "capacitor T: no packaged trimmer covers what its part to ground must reach while every "
        "tank beside it keeps a fit.",
    )


def adjustable_end_fallback_line(parts: tuple[str, ...]) -> str:
    """Tapped ends asked as adjustable but built as a fixed pair."""
    built = _plural(parts, "is built as a fixed tapped pair", "are built as fixed tapped pairs")
    return _line(
        ASSUMES,
        f"{_names(parts)} {built} although {ADJUSTABLE_END_HINT} asked for an adjustable "
        "tapped end: no packaged trimmer covers what its part to ground must reach while the end "
        "tank keeps a fit.",
    )


def toroid_line(parts: tuple[str, ...], tolerance_pct: float) -> str:
    """Toroid windings: an assumed tolerance, and no RF Q or self-resonance check."""
    are = _plural(parts, "is a toroid winding", "are toroid windings")
    its = _plural(parts, "its winding's", "each winding's")
    return _line(
        ASSUMES,
        f"{_names(parts)} {are} within ±{tolerance_pct:g}% of {its} inductance; RF Q, core loss "
        "and self-resonance are not checked for toroids.",
    )


def trimmer_series_inductance_line(parts: tuple[str, ...], inductance_text: str) -> str:
    """Trimmers (of tanks, adjustable Ts and adjustable tapped ends): every fit holds only up
    to the series inductance it assumes."""
    trimmer = _plural(parts, "the trimmer of", "the trimmers of")
    has = _plural(parts, "has", "have")
    return _line(ASSUMES, f"{trimmer} {_names(parts)} {has} {inductance_text}.")


def trimmer_assumed_tolerances_line(parts: tuple[str, ...], beside: str, assumed: str) -> str:
    """Tank trimmers whose fit rests on parts beside them at an assumed tolerance.

    ``beside`` names each tank's inputs (``Cp1: Cs12; Cp2: Cs12, Cs23``) and ``assumed`` each
    input's assumption.
    """
    fits = _plural(parts, "fit of", "fits of")
    hold = _plural(parts, "holds", "hold")
    them = _plural(parts, "it", "them")
    return _line(
        ASSUMES,
        f"the trimmer {fits} {_names(parts)} {hold} only while the parts beside {them} stay "
        f"within their assumed tolerances ({beside}). Assumed: {assumed}.",
    )
