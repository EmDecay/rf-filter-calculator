"""The mechanical parts of the verdict wording checklist, over every text the verdict prints.

The checklist is in ``docs/code-standards.md`` ("Buildability verdict wording"). Every
``*_LINE`` constant and every ``*_line`` builder of ``design/buildability_text.py`` is checked
here; a new one fails until it is given sample arguments below.
"""

from __future__ import annotations

import inspect
import json
import re
from pathlib import Path

import pytest

from filter_lib.design import buildability_text as text
from filter_lib.design.coupler_option_inputs import COUPLER_PARTS_LABEL
from filter_lib.design.end_coupling_option_inputs import END_COUPLING_LABEL
from filter_lib.design.inductor_option_inputs import BUILD_INDUCTORS_LABEL, INDUCTOR_DETAIL_LABEL
from filter_lib.design.render_options import (
    BUILD_INDUCTOR_Q_LABEL,
    BUILD_OPTION_LABEL,
    ESERIES_OPTION_LABEL,
    FORMAT_OPTION_LABEL,
    RAW_UNITS_LABEL,
)
from filter_lib.shared.band_presets import MASK_MISSED
from filter_lib.shared.eseries import SUB_PF_OPTION_LABEL

FIXTURE = Path(__file__).parent / "fixtures" / "buildable_matrix_expectations.json"
ONE = ("Cs12",)
MANY = ("Cs12", "Cs23")
MASK = {
    "status": MASK_MISSED,
    "min_gain_db": -0.112,
    "min_gain_frequency_hz": 143.6e6,
    "deficit_db": 0.012,
    "reason": None,
}
# Every builder with sample arguments: a single part and several, each category, each case.
BUILDERS = {
    "below_smallest_sourced_line": [(ONE,), (MANY,)],
    "below_floor_line": [(ONE, 1.0), (MANY, 1.0)],
    "part_not_catalogued_line": [(("C2",), "500.00 fF || 1.02 pF")],
    "tolerance_unavailable_line": [(ONE, "±0.1 pF"), (MANY, "±0.1 pF")],
    "no_trimmer_fit_line": [(("Cp2",),), (("Cp1", "Cp2", "Cp3"),)],
    "fit_not_demonstrated_line": [(("Cp1",),), (("Cp1", "Cp2", "Cp3"),)],
    "no_inductor_line": [(("L1",),), (("L1", "L2"),)],
    "forced_kind_line": [
        (("L1",), "toroid", True),
        (("L1", "L2"), "air-coil", True),
        (("L1",), "chip", False),
    ],
    "coupler_error_line": [
        (ONE, "16.3%", 10.0),
        (MANY, "14.5%", 10.0),
        (ONE, "10.04%", 10.0),
        (MANY, "14.5%", 10.0, text.adjustable_tee_offer(2)),
        (ONE, "14.5%", 10.0, text.adjustable_tee_offer(1)),
    ],
    "end_error_line": [
        (("Ce_in",), 1, "34.0%", 20.0),
        (("Ce_in1", "Ce_in2"), 1, "27.0%", 20.0),
        (("Ce_in", "Ce_out"), 2, "20.4%", 20.0),
        (("Ce_in", "Ce_out"), 2, "46.0%", 20.0, text.ADJUSTABLE_END_OFFER),
    ],
    "no_tapped_pair_line": [
        (("Ce_in1", "Ce_in2"),),
        (("Ce_in1", "Ce_in2", "Ce_out1", "Ce_out2"),),
        (("Ce_in1", "Ce_in2"), text.ADJUSTABLE_END_OFFER),
    ],
    "adjustable_tee_fallback_line": [(ONE, True), (MANY, False)],
    "adjustable_end_fallback_line": [(("Ce_in1", "Ce_in2"),), (("Ce_in1", "Ce_out2"),)],
    "coupler_fallback_line": [(ONE, "Cp2", False), (MANY, "Cp1, Cp2", True), (ONE, None, True)],
    "missed_check_line": [("passband shape not confirmed: shape error 0.51 dB (limit 0.30 dB)",)],
    "mask_missed_line": [(MASK, 0.1)],
    "split_passband_line": [(18, 21, True), (2, 21, False)],
    "trimmer_out_of_range_line": [(1, 23), (3, 23)],
    "build_not_run_line": [("lowpass",), ("highpass",), ("bandpass",), ("lowpass", False)],
    "csv_no_build_line": [("lowpass",), ("bandpass",)],
    "mask_not_checked_line": [
        ("Not checked: the calculation limit (40 calibrations per design) was reached first",),
    ],
    "split_outside_range_line": [(1, 25), (3, 25)],
    "unresolved_cases_line": [(1, 25)],
    "passband_moved_line": [
        ("bandpass", 4, 33, 2.4e5, 20.3061, 4.87e5, "coherent:low"),
        ("lowpass", 1, 21, 45e6, 11.89, -53.5e6, "one:L2:high"),
        ("highpass", 2, 13, 3e6, 10.04, 3.012e6, "sample:0002"),
        ("highpass", 1, 13, 3e6, 12.5, 3.75e6, "one:CK1A:low"),
    ],
    "landmark_not_measured_line": [
        ("bandpass", 2, 25, text.LANDMARK_NOT_QUALIFIED),
        ("lowpass", 1, 25, text.LANDMARK_AT_SWEEP_END),
        ("highpass", 3, 25, f"{text.LANDMARK_NOT_FOUND}, or {text.LANDMARK_NOT_QUALIFIED}"),
        ("lowpass", 25, 25, text.LANDMARK_NO_REFERENCE),
    ],
    "built_mask_missed_line": [
        ("2m", (144e6, 148e6), 28, 31, 0.1, 0.2249, 144.73e6, "coherent:low"),
        ("70cm", (420e6, 450e6), 1, 25, 0.5, 0.5004, 449.9e6, "nominal"),
    ],
    "built_mask_not_checked_line": [("2m", 1, 31), ("160m", 3, 37)],
    "loss_limit_line": [
        ("1812SMS-56NGLC", ("L1", "L2", "L3"), 100, 150e6, 144e6, 5.4465, 1.5, 369.2),
        ("2508-18NGLC", ("L1",), 110, 250e6, 250e6, 1.5034, 1.5, None),
    ],
    "build_loss_limit_line": [(2.31, 1.5, "coherent:low"), (1.5002, 1.5, "nominal")],
    "loss_not_stated_line": [("T68-2", ("L1", "L2", "L3")), ("T50-2", ("L1",))],
    "loss_no_part_line": [(("L1",),), (("L1", "L2", "L3"),)],
    "loss_unavailable_line": [
        ("LQW15AN10NG80D", ("L1", "L2"), text.LOSS_OUTSIDE_NUMERIC_RANGE),
        ("LQW15AN10NG80D", ("L1",), text.unusable_rating_reason(1e10)),
    ],
    "build_loss_not_checked_line": [(23,)],
    "toroid_line": [(("L1",), 10.0), (("L1", "L2", "L3"), 5.0)],
    "trimmer_series_inductance_line": [
        (("Cp1",), "at most 10.00 nH series inductance (an assumption; the maker states no bound)"),
        (("Cp1", "Cp2"), "at most 15.83 nH series inductance (the bound from its minimum SRF)"),
    ],
    "trimmer_assumed_tolerances_line": [
        (
            ("Cp1",),
            "Cp1: Cs12",
            "Cs12 (no standard part chosen; its calculated value at ±0.1 pF assumed)",
        ),
        (
            ("Cp1", "Cp2", "Cp3"),
            "Cp1: L1; Cp2: L2; Cp3: L3",
            "L1–L3 (toroid winding; ±10% assumed)",
        ),
    ],
}
LABELS = {
    text.BECAUSE: "Because: ",
    text.MISSED_LIMIT: "Missed limit: ",
    text.NOT_CHECKED: "Not checked: ",
    text.ASSUMES: "Assumes: ",
}
CONTROLS = (
    FORMAT_OPTION_LABEL,
    BUILD_OPTION_LABEL,
    BUILD_INDUCTOR_Q_LABEL,
    RAW_UNITS_LABEL,
    ESERIES_OPTION_LABEL,
    SUB_PF_OPTION_LABEL,
    INDUCTOR_DETAIL_LABEL,
    BUILD_INDUCTORS_LABEL,
    COUPLER_PARTS_LABEL,
    END_COUPLING_LABEL,
    text.RESONATOR_IMPEDANCE_LABEL,
)
BANNED = ("realized", "nominal build", "screened", "expert override", "tolerance corners")
SNAKE_CASE = re.compile(r"\b[a-z]+_[a-z_]+\b")


def _constants() -> dict[str, str]:
    return {name: value for name, value in vars(text).items() if name.endswith("_LINE")}


def _builders() -> dict[str, object]:
    return {
        name: value
        for name, value in vars(text).items()
        if name.endswith("_line") and inspect.isfunction(value) and not name.startswith("_")
    }


def _every_line() -> list[tuple[str, str]]:
    lines = list(_constants().items())
    for name, samples in BUILDERS.items():
        builder = getattr(text, name)
        lines.extend((f"{name}{args!r}", builder(*args)) for args in samples)
    return lines


def test_every_text_of_the_module_is_checked():
    assert set(BUILDERS) == set(_builders())
    assert _constants()


@pytest.mark.parametrize(("name", "line"), _every_line())
def test_each_line_starts_with_its_label_and_ends_with_a_full_stop(name, line):
    assert line.startswith(tuple(LABELS.values())), name
    assert line.endswith("."), name
    body = line.split(": ", 1)[1]
    assert body and not body.startswith(" "), name


@pytest.mark.parametrize(("name", "line"), _every_line())
def test_a_not_checked_line_says_how_to_run_it_or_why_it_cannot(name, line):
    if not line.startswith(LABELS[text.NOT_CHECKED]):
        return
    body = line.removeprefix(LABELS[text.NOT_CHECKED])
    # What was not checked, then a second sentence.
    sentences = [part for part in re.split(r"(?<=\.) (?=[A-Z])", body) if part]
    assert len(sentences) >= 2, name


@pytest.mark.parametrize(("name", "line"), _every_line())
def test_a_missed_limit_gives_its_value_and_limit_or_its_count(name, line):
    if line.startswith(LABELS[text.MISSED_LIMIT]):
        assert re.search(r"\d", line), name


@pytest.mark.parametrize(("name", "line"), _every_line())
def test_a_hint_names_the_control_and_the_flag(name, line):
    named = [control for control in CONTROLS if f'"{control}"' in line]
    for control in named:
        # The flag follows the control's label in parentheses, after at most a few words
        # ("is None (--no-match)"), or names the flag to leave out ("(not --no-match)").
        after = line.split(f'"{control}"', 1)[1]
        assert re.match(r"(?: is [A-Za-z ]+)? \((?:not )?-", after), (name, control)
    if '"' in line:
        assert named, name


@pytest.mark.parametrize(("name", "line"), _every_line())
def test_lines_use_plain_terms(name, line):
    lowered = line.lower()
    assert not any(term in lowered for term in BANNED), name
    assert not SNAKE_CASE.search(line), name


def test_the_headlines_are_the_specs():
    """The five headlines, in precedence order, as the spec words them (PD4)."""
    codes = json.loads(FIXTURE.read_text(encoding="utf-8"))["verdict_codes"]
    assert list(text.HEADLINES.values()) == [codes[f"H{index}"] for index in range(1, 6)]


def test_a_single_part_and_several_are_worded_for_their_number():
    assert "its calculated value is" in text.below_smallest_sourced_line(ONE)
    assert "their calculated values are" in text.below_smallest_sourced_line(MANY)
    assert "Cs12, Cs23" in text.below_smallest_sourced_line(MANY)
    assert "Cp1–Cp3" in text.no_trimmer_fit_line(("Cp1", "Cp2", "Cp3"))
    assert "is a toroid winding" in text.toroid_line(("L1",), 10.0)
    assert "the nominal case among them" in text.split_passband_line(18, 21, True)
    assert "among them" not in text.split_passband_line(2, 21, False)


def test_a_worst_case_just_over_its_limit_never_prints_as_the_limit():
    assert text.over_limit_pct(14.517, 10.0) == "14.5%"
    assert text.over_limit_pct(10.0372, 10.0) == "10.04%"
    assert float(text.over_limit_pct(10.0000004, 10.0).rstrip("%")) > 10.0


def test_an_exact_worst_case_a_float_rounds_to_the_limit_still_prints_above_it():
    from fractions import Fraction

    assert text.over_limit_pct(Fraction(10) + Fraction(1, 10**14), 10.0).startswith("10.0000")
    assert float(text.over_limit_pct(Fraction(10) + Fraction(1, 10**14), 10.0)[:-1]) >= 10.0
    assert text.over_limit_pct(Fraction(10) + Fraction(1, 10**14), 10.0) != "10.0%"
