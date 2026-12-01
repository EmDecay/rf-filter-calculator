"""Every headline, line and hint of the buildability verdict (spec section 13).

Each line reads clearly on its own: it names the parts or the check it is about, says what was
found (with the value and the limit, or the count of cases), and a "Not checked" line says in
a second sentence how to run the check or why it cannot run. A hint names both the wizard and
web control and the CLI flag. ``tests/test_buildability_wording.py`` checks these rules over
every text here.
"""

from __future__ import annotations

from ..bandpass.response_check_text import SHAPE_NOT_CHECKED_TEXT
from ..shared.band_presets import mask_check_text
from ..shared.build_output_formatting import PARASITIC_PREDICTION
from ..shared.capacitor_grades import BELOW_SMALLEST_SOURCED_REASON
from ..shared.circuit_display_names import format_name_list
from ..shared.cli_argument_parsers import (
    FORMAT_FLAG,
    NO_MATCH_FLAG,
    RAW_FLAG,
    RESONATOR_IMPEDANCE_FLAGS,
)
from ..shared.cli_build_options import SIM_BUILD_FLAG
from ..shared.eseries import SUB_PF_CLI_FLAG, SUB_PF_OPTION_LABEL
from ..shared.inductor_suggestion import (
    AUTO,
    BUILD_INDUCTORS_FLAG,
    CALCULATED,
    INDUCTOR_SUGGESTIONS_FLAG,
    KIND_LABELS,
)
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
    """Build cases whose measurement did not converge."""
    return _line(
        NOT_CHECKED,
        f"a single passband in {_of_cases(count, total)}. Their measurement did not converge, "
        "so it does not settle whether the passband is single.",
    )


def build_limits_line(category: str, band: str | None) -> str:
    """The build limits a build simulation does not assess yet (spec section 13)."""
    limits = [f"whether part tolerances move {_landmark(category)} by more than a limit"]
    if band is not None:
        limits.append(f"whether every tolerance case keeps the {band} band inside the passband")
    if category == "bandpass":
        limits.append("the loss with the chosen parts")
    listed = limits[0] if len(limits) == 1 else ", ".join(limits[:-1]) + f" and {limits[-1]}"
    these = "this limit" if len(limits) == 1 else "these limits"
    return _line(
        NOT_CHECKED,
        f"{listed}. The build simulation does not assess {these} yet.",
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
