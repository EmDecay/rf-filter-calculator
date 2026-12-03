"""The summary (``--detail summary``): what it shows of each design, checked case by case.

Every table command of ``tests/summary_output_cases.py`` runs with ``--detail summary`` through
the CLI; the test keeps the outcome the CLI rendered and compares the summary with that outcome
(its verdict, warnings and parts) and with the full report of the same outcome, which must still
show the states the command is there for. The part states and build rows are checked against
literal texts, one case each.
"""

from __future__ import annotations

import dataclasses
import re
from dataclasses import dataclass

import pytest

from filter_lib.bandpass import preset_containment
from filter_lib.bandpass.coupler_display import coupler_use
from filter_lib.bandpass.display import (
    NOTHING_LEFT_TEXT,
    capacitor_use,
    check_rows,
    design_warning_lines,
    format_suggestion_block_lines,
    frequency_response_lines,
)
from filter_lib.bandpass.end_display import NO_TAPPED_PAIR_TEXT
from filter_lib.bandpass.formatters import capacitor_parts
from filter_lib.bandpass.response_verification import NOT_CONFIRMED
from filter_lib.cli import bandpass_cmd, ladder_command
from filter_lib.design import (
    DesignRequest,
    RenderOptions,
    design,
    design_service,
    part_resolution,
    render_lines,
)
from filter_lib.design.buildability import buildability_verdict
from filter_lib.design.buildability_text import LINE_KINDS
from filter_lib.design.design_result import DesignResult
from filter_lib.design.render import MORE_DETAIL_LINE
from filter_lib.shared.band_presets import mask_check_line
from filter_lib.shared.build_output_formatting import tolerance_spread_text
from filter_lib.shared.build_types import BuildConfig
from filter_lib.shared.buildability_display import SUMMARY_COUNTED_KINDS, SUMMARY_SHOWN_KINDS
from filter_lib.shared.calibration_budget import CalibrationBudget
from filter_lib.shared.display_helpers import eseries_use
from filter_lib.shared.formatting import format_capacitance, format_inductance
from filter_lib.shared.inductor_display import suggestion_section_lines
from filter_lib.shared.summary_display import BUILT_AS_CALCULATED_TEXT, NO_SUGGESTION_TEXT
from filter_lib.shared.tolerance_screening import summarize_cases
from tests.cli_parity_helpers import cli_stdout
from tests.summary_output_cases import CASES

# Lines the summary adds (not taken from the full report) stay within this width.
NEW_LINE_WIDTH = 96
# The verdict findings the summary prints word for word, and those it only counts (singular
# and plural), as the phase's rule states them; the renderer's own lists must match.
SHOWN_KINDS = ("because", "missed_limit")
COUNTED_KINDS = {
    "not_checked": ("not checked", "not checked"),
    "assumes": ("assumption", "assumptions"),
}


@dataclass(frozen=True)
class Rendered:
    """One CLI run with ``--detail summary``: the outcome and options it rendered, what it
    printed, and the full report of the same outcome."""

    outcome: DesignResult
    options: RenderOptions
    stdout: str
    full: list[str]

    @property
    def lines(self) -> list[str]:
        return self.stdout.splitlines()


_RENDERED: dict[tuple[str, ...], Rendered] = {}


def _summary(monkeypatch, capsys, *argv: str) -> Rendered:
    """Run ``filter-calc *argv --detail summary`` once per process and keep what it rendered."""
    key = tuple(argv)
    if key not in _RENDERED:
        seen = []

        def recording(outcome, options):
            seen.append((outcome, options))
            return render_lines(outcome, options)

        with monkeypatch.context() as patch:
            patch.setattr(bandpass_cmd, "render_lines", recording)
            patch.setattr(ladder_command, "render_lines", recording)
            stdout = cli_stdout(patch, capsys, *argv, "--detail", "summary")
        [(outcome, options)] = seen
        assert options.detail == "summary"
        full = _document_lines(render_lines(outcome, dataclasses.replace(options, detail="full")))
        _RENDERED[key] = Rendered(outcome, options, stdout, full)
    return _RENDERED[key]


def _document_lines(elements: list[str]) -> list[str]:
    """The printed lines of a rendered document (an element can hold several lines)."""
    return "\n".join(elements).splitlines()


def _normalized(text: str) -> str:
    return " ".join(text.split())


def _contains_block(lines: list[str], block: list[str]) -> bool:
    """``block`` appears in ``lines`` as consecutive lines."""
    size = len(block)
    return any(lines[start : start + size] == block for start in range(len(lines) - size + 1))


def _section(lines: list[str], heading: str) -> list[str]:
    """The lines from ``heading`` up to the next blank line."""
    start = lines.index(heading)
    end = next((i for i in range(start, len(lines)) if not lines[i]), len(lines))
    return lines[start:end]


def _part_names(outcome, raw: bool = False) -> list[tuple[str, str]]:
    """Each circuit part's row name and calculated value as the summary prints it, in table
    order (``raw``: SI values in scientific notation)."""
    result = outcome.result

    def capacitance(value: float) -> str:
        return f"{value:.6e} F" if raw else format_capacitance(value)

    def inductance(value: float) -> str:
        return f"{value:.6e} H" if raw else format_inductance(value)

    if outcome.category == "bandpass":
        names = [(label, capacitance(value)) for label, _c, value in capacitor_parts(result)]
        n = result["n_resonators"]
        return [*names, (f"L1–L{n}", inductance(result["L_resonant"]))]
    return [
        *((f"C{i + 1}", capacitance(v)) for i, v in enumerate(result["capacitors"])),
        *((f"L{i + 1}", inductance(v)) for i, v in enumerate(result["inductors"])),
    ]


def _plot_block(lines: list[str]) -> list[str]:
    """A ladder's plot pair and threshold table: from the plot's title to the table's end."""
    start = next(i for i, line in enumerate(lines) if line.startswith("Ideal Frequency Response"))
    table = lines.index("Frequencies at -3 / -10 / -20 dB", start)
    end = next(i for i in range(table, len(lines)) if lines[i].startswith("└"))
    return lines[start : end + 1]


def _part_rows(rendered: Rendered) -> dict[str, list[str]]:
    """Each parts-list row by name, with its continuation lines."""
    lines = rendered.lines
    start = next(i for i, line in enumerate(lines) if line.startswith("Parts ("))
    rows: dict[str, list[str]] = {}
    current = None
    for line in lines[start + 1 :]:
        if not line or not line.startswith("  "):
            break
        if line.startswith("   ") and current is not None:
            rows[current].append(line)
            continue
        current = line.split()[0]
        assert current not in rows, f"two rows for {current}"
        rows[current] = [line]
    return rows


def _use_text(rendered: Rendered, name: str) -> str:
    """A row's use text, its wrapped lines joined (the text after the value column)."""
    value = dict(_part_names(rendered.outcome, rendered.options.raw))[name]
    row = " ".join(line.strip() for line in _part_rows(rendered)[name])
    head = f"{name} {value}"
    normalized = _normalized(row)
    assert normalized.startswith(head), row
    return normalized[len(head) :].strip()


# Every table command of the cases.


def test_every_case_is_well_formed():
    ids = [case.id for case in CASES]
    assert len(ids) == len(set(ids)), "two cases run the same command"
    for case in CASES:
        assert "--detail" not in case.argv, case.id
        assert case.covers and case.shows, f"{case.id}: say what it covers and shows"


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_each_case_still_reaches_its_state(monkeypatch, capsys, case):
    full = "\n".join(_summary(monkeypatch, capsys, *case.argv).full)
    missing = [text for text in case.shows if text not in full]
    assert not missing, f"filter-calc {case.id} no longer reaches {case.covers}: {missing}"


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_every_table_command_has_its_summary(monkeypatch, capsys, case):
    rendered = _summary(monkeypatch, capsys, *case.argv)
    outcome, lines = rendered.outcome, rendered.lines
    verdict = buildability_verdict(outcome, rendered.options)
    headline = f"Verdict: {verdict.headline_text}"
    block = _normalized("\n".join(_section(lines, headline)))

    for finding in verdict.lines:
        shown = _normalized(finding.text) in block
        assert shown == (finding.kind in SHOWN_KINDS), finding.text
    counted = {
        kind: sum(finding.kind == kind for finding in verdict.lines) for kind in COUNTED_KINDS
    }
    count_lines = [
        line for line in _section(lines, headline) if line.endswith("see the full report)")
    ]
    if any(counted.values()):
        expected = ", ".join(
            f"{count} {COUNTED_KINDS[kind][count != 1]}" for kind, count in counted.items() if count
        )
        assert count_lines == [f"  ({expected}: see the full report)"]
    else:
        assert count_lines == []

    if outcome.category == "bandpass":
        warnings = _document_lines(design_warning_lines(outcome.result))
        assert _contains_block(lines, warnings) and _contains_block(rendered.full, warnings)

    rows = _part_rows(rendered)
    names = _part_names(outcome, rendered.options.raw)
    # One row per circuit part in table order (``_part_rows`` refuses a second row with the
    # same name), each with its calculated value. A ladder lists the first element's kind
    # first, as the full report's component table does.
    expected = [name for name, _value in names]
    if outcome.category != "bandpass":
        first = re.search(r"│ ([CL])1: ", "\n".join(rendered.full))[1]
        expected.sort(key=lambda name: name[0] != first)
    assert list(rows) == expected
    for name, value in names:
        assert _normalized(rows[name][0]).startswith(f"{name} {value}"), rows[name]

    assert rendered.stdout.endswith(f"\n\n{MORE_DETAIL_LINE}\n")
    full = set(rendered.full)
    for line in lines:
        if line not in full:
            assert len(line) <= NEW_LINE_WIDTH, line
            assert line == line.rstrip(), repr(line)


@pytest.mark.parametrize("case", CASES, ids=[case.id for case in CASES])
def test_the_summary_reuses_the_full_reports_blocks_unchanged(monkeypatch, capsys, case):
    rendered = _summary(monkeypatch, capsys, *case.argv)
    outcome, lines, full = rendered.outcome, rendered.lines, rendered.full

    assert _section(lines, "Topology:") == _section(full, "Topology:")
    assert lines[1:3] == full[1:3]  # the title and its rule
    preset = outcome.result.get("band_preset")
    if preset is not None:
        assert mask_check_line(preset) in lines and mask_check_line(preset) in full
    if outcome.category == "bandpass":
        rows = _document_lines(check_rows(outcome.result))
        assert _contains_block(lines, rows) and _contains_block(full, rows)
        if rendered.options.show_plot:
            plot = _document_lines(frequency_response_lines(outcome.result))
            assert _contains_block(lines, plot) and _contains_block(full, plot)
        if outcome.parts.inductor_detail in ("full", "compact"):
            section = _document_lines(format_suggestion_block_lines(outcome.result, outcome.parts))
            while section and not section[-1]:
                section.pop()
            assert _contains_block(lines, section) and _contains_block(full, section)
    elif rendered.options.show_plot:
        assert _plot_block(lines) == _plot_block(full)
    if outcome.category != "bandpass" and outcome.parts.inductor_detail in ("full", "compact"):
        targets = [
            (f"L{i + 1}", outcome.parts.inductor(f"L{i + 1}"))
            for i in range(len(outcome.result["inductors"]))
        ]
        section = _document_lines(
            suggestion_section_lines(
                targets, outcome.result["freq_hz"], outcome.parts.inductor_detail
            )
        )
        while section and not section[-1]:
            section.pop()
        while section and not section[0]:
            section.pop(0)
        assert section[0] == "Inductor Suggestions"
        assert _contains_block(lines, section) and _contains_block(full, section)


# Part states: each row's text, unwrapped, and the decision it comes from.

_PART_STATES = [
    pytest.param(
        ("lp", "bw", "pi", "10MHz", "-n", "5"), "C1", "47.00 pF || 150.00 pF (+0.1%)", id="pair"
    ),
    pytest.param(
        ("lp", "ch", "pi", "146MHz", "-n", "5", "-r", "0.1"),
        "C2",
        "43.00 pF (-0.1%)",
        id="single",
    ),
    pytest.param(
        ("lp", "bw", "pi", "1kHz", "-e", "E96"), "C1", "3.16 µF (-0.7%)", id="not-sourced"
    ),
    pytest.param(("lp", "bw", "pi", "5GHz", "-n", "3"), "C1", "none (below 1 pF)", id="below-1pF"),
    pytest.param(
        ("lp", "bw", "pi", "5GHz", "-n", "3", "--allow-sub-pf"),
        "C1",
        "600.00 fF (-5.8%)",
        id="fine-step",
    ),
    pytest.param(
        ("lp", "bw", "pi", "10GHz", "-n", "3", "--allow-sub-pf"),
        "C1",
        "none (below 0.5 pF)",
        id="below-0.5pF",
    ),
    pytest.param(
        ("bp", "bw", "top", "--band", "40m"),
        "Cp1",
        "220.00 pF + trimmer TM180 (2.00–180.00 pF)",
        id="fixed-plus-trimmer",
    ),
    pytest.param(
        ("bp", "bw", "top", "-f", "500MHz", "-b", "10MHz"),
        "Cp1",
        "trimmer AT 2320G-0 alone (0.60–2.50 pF)",
        id="trimmer-alone",
    ),
    pytest.param(
        ("bp", "bw", "top", "-f", "500MHz", "-b", "10MHz"),
        "Ce_in1",
        "2.70 pF (the tapped pair: Ce_in1 2.70 pF and Ce_in2 15.00 pF; external Q worst case "
        "±23.7%)",
        id="tapped-to-tank",
    ),
    pytest.param(
        ("bp", "bw", "top", "-f", "500MHz", "-b", "10MHz"),
        "Ce_out2",
        "15.00 pF (the tapped pair with Ce_out1)",
        id="tapped-to-ground",
    ),
    pytest.param(
        ("bp", "bw", "top", "-f", "500MHz", "-b", "10MHz"),
        "Cs12",
        "capacitor T, 2.40 pF arms, 62.00 pF to ground; 86.23 fF before stray (-4.1%), 85.97 fF "
        "with the 0.2 pF junction stray (-4.4%); worst case ±26.1%",
        id="capacitor-T",
    ),
    pytest.param(
        (
            "bp",
            "ch",
            "top",
            "--band",
            "2m",
            "-n",
            "3",
            "-r",
            "0.1",
            "--coupler-parts",
            "adjustable-tee",
        ),
        "Cs12",
        "adjustable capacitor T, 2.00 pF arms, trimmer alone to ground (trimmer KP4HV)",
        id="adjustable-T",
    ),
    pytest.param(
        (
            "bp",
            "ch",
            "top",
            "--band",
            "70cm",
            "-n",
            "3",
            "-r",
            "0.1",
            "--end-coupling",
            "adjustable-tapped",
        ),
        "Ce_in1",
        "2.70 pF (the adjustable tapped end: Ce_in2 is trimmer BFC280820508 alone)",
        id="adjustable-tapped-to-tank",
    ),
    pytest.param(
        (
            "bp",
            "ch",
            "top",
            "--band",
            "70cm",
            "-n",
            "3",
            "-r",
            "0.1",
            "--end-coupling",
            "adjustable-tapped",
        ),
        "Ce_in2",
        "trimmer BFC280820508 alone (the adjustable tapped end with Ce_in1; alignment sets its "
        "loading)",
        id="adjustable-tapped-to-ground",
    ),
    pytest.param(
        (
            "bp",
            "ch",
            "top",
            "-f",
            "4.35GHz",
            "-b",
            "100MHz",
            "-r",
            "0.1",
            "--end-coupling",
            "tapped",
        ),
        "Ce_in1",
        NO_TAPPED_PAIR_TEXT,
        id="no-tapped-pair",
    ),
    pytest.param(
        (
            "bp",
            "ch",
            "top",
            "-f",
            "4.35GHz",
            "-b",
            "100MHz",
            "-r",
            "0.1",
            "--end-coupling",
            "tapped",
        ),
        "Ce_in2",
        "none (see Ce_in1)",
        id="no-tapped-pair-to-ground",
    ),
    pytest.param(
        (
            "bp",
            "ch",
            "top",
            "-f",
            "4.35GHz",
            "-b",
            "100MHz",
            "-r",
            "0.1",
            "--end-coupling",
            "tapped",
        ),
        "Cp2",
        NOTHING_LEFT_TEXT,
        id="nothing-left-beside-T",
    ),
    pytest.param(
        ("bp", "bw", "top", "-f", "20kHz", "-b", "1kHz", "-n", "2", "--coupler-parts", "tee"),
        "Cs12",
        "5.60 nF (+0.2%)",
        id="T-fell-back-to-direct",
    ),
]


@pytest.mark.parametrize(("argv", "name", "expected"), _PART_STATES)
def test_each_part_state_has_its_use_text(monkeypatch, capsys, argv, name, expected):
    rendered = _summary(monkeypatch, capsys, *argv)
    parts = rendered.outcome.parts

    assert _use_text(rendered, name) == _normalized(expected)
    if rendered.outcome.category == "bandpass":
        circuit = next(
            c for label, c, _v in capacitor_parts(rendered.outcome.result) if label == name
        )
        use = capacitor_use(parts, circuit)
        tank = parts.tank(circuit)
        if tank is not None and tank.split is not None:
            assert tank.split.trimmer.part_name in use.text
    else:
        use = eseries_use(parts.capacitor(name), format_capacitance)
    assert use.text == expected
    # The full report's "Use:" line is the same decision with its own pointer.
    assert _normalized(f"Use: {use.full_text}") in _normalized("\n".join(rendered.full))


def test_a_tank_beside_a_T_without_a_trimmer_names_the_part_for_what_is_left(monkeypatch, capsys):
    """No catalogued trimmer fits: the plain part for the tank's value net of the T, its error
    against that net value (the full report's "No trimmer:" line gives the same part)."""
    rendered = _summary(
        monkeypatch, capsys, "bp", "ch", "top", "--band", "2m", "-n", "3", "-r", "0.1"
    )
    parts = rendered.outcome.parts
    bare = dataclasses.replace(
        parts,
        tanks={name: dataclasses.replace(tank, splits=()) for name, tank in parts.tanks.items()},
    )

    use = capacitor_use(bare, "CT1")
    plain = parts.tank_plain_choice("CT1")

    assert use.text == (
        "4.70 pF || 9.10 pF (-0.8% against the 13.92 pF left beside the capacitor T)"
    )
    assert format_capacitance(plain.net_f) == "13.92 pF"
    assert f"  No trimmer:     {use.full_text}" in rendered.full


# The inductor row with a build simulation names what the build used.

_BUILD_ROWS = [
    pytest.param(
        ("bp", "bw", "top", "--band", "40m", "--sim-build", "--analysis-points", "51"),
        "L1–L3",
        "Toroid T68-2, 14 turns of AWG 16 (1.12 µH, +0.34%)",
        id="auto",
    ),
    pytest.param(
        (
            "bp",
            "bw",
            "top",
            "--band",
            "40m",
            "--sim-build",
            "--build-inductors",
            "calculated",
            "--analysis-points",
            "51",
        ),
        "L1–L3",
        BUILT_AS_CALCULATED_TEXT,
        id="calculated",
    ),
    pytest.param(
        (
            "bp",
            "bw",
            "top",
            "--band",
            "40m",
            "--sim-build",
            "--build-inductors",
            "chip",
            "--analysis-points",
            "51",
        ),
        "L1–L3",
        "Chip 1008CS-122XGRC (Coilcraft), 1.20 µH at 7.416 MHz, ±2%",
        id="forced-kind-with-a-part",
    ),
    pytest.param(
        ("lp", "bw", "pi", "--band", "40m", "--sim-build", "--build-inductors", "air-coil"),
        "L1",
        BUILT_AS_CALCULATED_TEXT,
        id="forced-kind-without-a-part",
    ),
    pytest.param(
        ("lp", "bw", "pi", "1kHz", "-e", "E96", "--sim-build"),
        "L1",
        BUILT_AS_CALCULATED_TEXT,
        id="no-kind-qualifies",
    ),
    pytest.param(
        ("lp", "bw", "pi", "10MHz", "--inductor-suggestions", "none", "--sim-build"),
        "L1",
        "",
        id="suggestions-none",
    ),
]


@pytest.mark.parametrize(("argv", "name", "expected"), _BUILD_ROWS)
def test_a_builds_inductor_row_names_what_the_build_used(monkeypatch, capsys, argv, name, expected):
    rendered = _summary(monkeypatch, capsys, *argv)

    assert _use_text(rendered, name) == expected
    assert "Build Simulation (chosen parts; simulated, not measured)" in rendered.lines


def test_without_a_build_the_row_names_the_first_suggestion_or_none(monkeypatch, capsys):
    forced = _summary(monkeypatch, capsys, "lp", "bw", "pi", "--band", "40m")
    nothing = _summary(monkeypatch, capsys, "lp", "bw", "pi", "1kHz", "-e", "E96")

    assert _use_text(forced, "L1") == "Toroid T68-2, 16 turns of AWG 18 (1.46 µH, -4.58%)"
    assert _use_text(nothing, "L1") == NO_SUGGESTION_TEXT


def test_the_build_summary_gives_the_spread_over_the_tolerance_cases(monkeypatch, capsys):
    ladder = _summary(monkeypatch, capsys, "lp", "bw", "pi", "10MHz", "-n", "5", "--sim-build")
    bandpass = _summary(
        monkeypatch,
        capsys,
        "bp",
        "bw",
        "top",
        "--band",
        "40m",
        "--sim-build",
        "--analysis-points",
        "51",
    )

    assert "Tolerance cases (19): -3 dB cutoff 9.298 MHz to 10.92 MHz." in ladder.lines
    assert (
        "Tolerance cases (33, trimmers retuned in each): -3 dB bandwidth 444.6 kHz to 587.2 kHz."
        in bandpass.lines
    )
    calculated = _summary(
        monkeypatch,
        capsys,
        "bp",
        "bw",
        "top",
        "--band",
        "40m",
        "--sim-build",
        "--build-inductors",
        "calculated",
        "--analysis-points",
        "51",
    )
    assert (
        "               calculated value used for 3 of 10 parts (see the parts list above)"
        in calculated.lines
    )


# A band preset's mask: missed and not checked keep their own row beside the shape row.


def _preset_summary(**request) -> tuple[list[str], list[str], DesignResult]:
    outcome = design(
        DesignRequest("bandpass", "chebyshev", "top", None, 50.0, 3, ripple_db=0.1, **request)
    )
    summary = _document_lines(render_lines(outcome, RenderOptions(detail="summary")))
    full = _document_lines(render_lines(outcome, RenderOptions(detail="full")))
    return summary, full, outcome


def test_a_missed_mask_keeps_its_row_and_the_shape_row(monkeypatch):
    real = preset_containment.remedy_trials
    monkeypatch.setattr(preset_containment, "remedy_trials", lambda *args: real(*args)[:2])

    summary, full, outcome = _preset_summary(band="160m")
    preset = outcome.result["band_preset"]

    assert preset["containment"]["status"] == "mask_missed"
    assert mask_check_line(preset).startswith("Mask Check:          Mask missed")
    rows = _document_lines(check_rows(outcome.result))
    assert rows[0] == mask_check_line(preset) and rows[1].startswith("Shape Check:")
    assert _contains_block(summary, rows) and _contains_block(full, rows)


def test_an_unchecked_mask_keeps_its_row_and_the_shape_row(monkeypatch):
    monkeypatch.setattr(design_service, "CalibrationBudget", lambda: CalibrationBudget(3))

    summary, full, outcome = _preset_summary(band="2m")
    preset = outcome.result["band_preset"]

    assert preset["containment"]["status"] == "not_checked"
    rows = _document_lines(check_rows(outcome.result))
    assert rows[0] == mask_check_line(preset) and rows[1].startswith("Shape Check:")
    assert _contains_block(summary, rows) and _contains_block(full, rows)


# Size (PD8): counted on the printed lines, the leading blank line included.


def test_the_40m_band_pass_summary_fits_its_size(monkeypatch, capsys):
    lines = _summary(monkeypatch, capsys, "bp", "bw", "top", "--band", "40m").lines

    assert len(lines) <= 40
    assert _first_part_row(lines) <= 30


def test_the_40m_low_pass_summary_fits_its_size(monkeypatch, capsys):
    lines = _summary(monkeypatch, capsys, "lp", "bw", "pi", "--band", "40m").lines

    assert len(lines) <= 25
    assert _first_part_row(lines) <= 30


def _first_part_row(lines: list[str]) -> int:
    """The line number (from 1) of the first row naming a part with its value."""
    row = re.compile(r"^  [CL]\S*\s+\d+(\.\d+)? [fpnµm]?[FH]\b")
    return next(i + 1 for i, line in enumerate(lines) if row.match(line))


def test_every_verdict_kind_is_shown_or_counted():
    assert SUMMARY_SHOWN_KINDS == SHOWN_KINDS
    assert SUMMARY_COUNTED_KINDS == COUNTED_KINDS
    assert set(SHOWN_KINDS) | set(COUNTED_KINDS) == set(LINE_KINDS)
    assert not set(SHOWN_KINDS) & set(COUNTED_KINDS)


def test_a_missed_limit_is_printed_in_full(monkeypatch, capsys):
    rendered = _summary(
        monkeypatch,
        capsys,
        "bp",
        "bw",
        "top",
        "--band",
        "40m",
        "--sim-build",
        "--analysis-points",
        "51",
    )
    verdict = buildability_verdict(rendered.outcome, rendered.options)
    missed = [finding for finding in verdict.lines if finding.kind == "missed_limit"]
    block = _normalized("\n".join(_section(rendered.lines, f"Verdict: {verdict.headline_text}")))

    assert missed
    for finding in missed:
        assert _normalized(finding.text) in block


# The figures after the parts list: loss, rejection and coupling advice, then the pointer.

_DIRECT = ("--coupler-parts", "direct")
_FIGURES = [
    pytest.param(
        ("bp", "bw", "top", "--band", "40m"),
        [
            "Loss at f₀ by resonator Qu: 2.42 dB at Qu 100, 0.97 dB at Qu 250",
            "Rejection (ideal parts): 55.97 dB at 2×f₀, 58.29 dB at 3×f₀",
        ],
        id="loss-and-rejection",
    ),
    pytest.param(
        ("bp", "ch", "top", "-f", "146MHz", "-b", "4MHz", "-n", "3", "-r", "0.5", *_DIRECT),
        [
            "Loss at f₀ by resonator Qu: 7.39 dB at Qu 100, 3.07 dB at Qu 250",
            "Rejection (ideal parts): 87.45 dB at 2×f₀, 88.82 dB at 3×f₀",
            'Coupling advice: rerun with "Resonator inductance" set to 21 nH',
            "  (--tank-inductance 21nH) to get every coupling capacitor catalogued parts of",
            "  1 pF or more; every capacitor changes (see the full report).",
        ],
        id="advised",
    ),
    pytest.param(
        ("bp", "bw", "top", "-f", "600MHz", "-b", "18MHz", "--coupler-parts", "direct"),
        [
            "Loss at f₀ by resonator Qu: 5.71 dB at Qu 100, 2.32 dB at Qu 250",
            "Rejection (ideal parts): 89.26 dB at 2×f₀, 97.10 dB at 3×f₀; tapped ends change",
            "  the rejection far from the passband (see the full report)",
            "Coupling advice: None of the 2 tank inductances tried (1.30 nH, 1.50 nH) gives",
            "  every coupling capacitor catalogued parts of 1 pF or more with a built-in",
            "  inductor suggestion, so no tank inductance is advised (see the full report).",
        ],
        id="nothing-advised",
    ),
]


@pytest.mark.parametrize(("argv", "expected"), _FIGURES)
def test_the_figures_follow_the_parts_list(monkeypatch, capsys, argv, expected):
    lines = _summary(monkeypatch, capsys, *argv).lines
    start = lines.index(expected[0])
    heading = next(i for i, line in enumerate(lines) if line.startswith("Parts ("))

    assert lines[start : start + len(expected)] == expected
    assert heading < start and lines[start - 1] == "" and lines[start - 2].startswith("  ")
    assert lines[start + len(expected) :] == ["", MORE_DETAIL_LINE]


def test_the_figures_say_what_could_not_be_simulated_or_checked(monkeypatch, capsys):
    plain = _summary(monkeypatch, capsys, "bp", "bw", "top", "--band", "40m")
    advised = _summary(
        monkeypatch,
        capsys,
        *("bp", "ch", "top", "-f", "146MHz", "-b", "4MHz", "-n", "3", "-r", "0.5", *_DIRECT),
    )

    def text(rendered: Rendered, **changes) -> str:
        outcome = dataclasses.replace(rendered.outcome, **changes)
        return _normalized("\n".join(render_lines(outcome, rendered.options)))

    result = plain.outcome.result
    harmonics = result["harmonic_response"]
    samples = [
        dict(sample, transducer_gain_db=None) if sample["multiple"] == 2 else sample
        for sample in harmonics["samples"]
    ]
    unchecked = dataclasses.replace(
        advised.outcome.coupling_advice, response_validation_status=NOT_CONFIRMED
    )

    assert (
        "Loss at f₀ by resonator Qu: Cohn estimate 2.43 dB at Qu 100, Cohn estimate 0.97 dB at "
        "Qu 250"
    ) in text(plain, result={**result, "loss_estimate_validation": None})
    assert "Rejection (ideal parts): too large to compute at 2×f₀, 58.29 dB at 3×f₀" in text(
        plain, result={**result, "harmonic_response": {**harmonics, "samples": samples}}
    )
    assert (
        "every capacitor changes (see the full report). Its response check is not confirmed; "
        "see that run's warnings."
    ) in text(advised, coupling_advice=unchecked)


def test_an_adjustable_T_that_fell_back_names_the_fixed_T(monkeypatch):
    monkeypatch.setattr(part_resolution, "adjustable_tee_options", lambda *args, **kw: [])
    outcome = design(
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            144e6,
            50.0,
            3,
            ripple_db=0.1,
            bandwidth_hz=5e6,
            coupler_parts="adjustable-tee",
        )
    )
    options = RenderOptions(detail="summary")
    rendered = Rendered(
        outcome,
        options,
        "\n".join(render_lines(outcome, options)) + "\n",
        _document_lines(render_lines(outcome, dataclasses.replace(options, detail="full"))),
    )
    coupler = outcome.parts.couplers["CK1"]
    use = coupler_use(outcome.parts, "CK1")

    assert (coupler.asked, coupler.kind) == ("adjustable-tee", "tee")
    assert (
        _use_text(rendered, "Cs12")
        == use.text
        == (
            "capacitor T, 10.00 pF arms, 180.00 pF to ground; 500.00 fF before stray (-1.4%), "
            "499.50 fF with the 0.2 pF junction stray (-1.5%); worst case ±14.5%"
        )
    )
    assert _normalized(f"Use: {use.full_text}") in _normalized("\n".join(rendered.full))


def test_the_spread_keeps_the_qualified_range_caveat(monkeypatch, capsys):
    rendered = _summary(
        monkeypatch,
        capsys,
        "lp",
        "ch",
        "pi",
        "400MHz",
        "-z",
        "200",
        "-n",
        "5",
        "-r",
        "0.5",
        "--sim-build",
        "--analysis-points",
        "51",
    )

    assert (
        "Tolerance cases (13): -3 dB cutoff 408.7 MHz to 452.6 MHz (some cases outside the "
        "qualified range: predicted with the parasitic model, not qualified)."
    ) in _normalized(rendered.stdout)


def test_a_spread_without_any_measurement_says_why():
    analysis = design(
        DesignRequest(
            "lowpass",
            "chebyshev",
            "pi",
            400e6,
            200.0,
            5,
            ripple_db=0.5,
            realization=BuildConfig(grid_points=51),
            run_build_analysis=True,
        )
    ).build_analysis
    cases = tuple(
        dataclasses.replace(
            case, measurement=dataclasses.replace(case.measurement, measurement_converged=False)
        )
        for case in analysis.cases
    )
    unresolved = dataclasses.replace(
        analysis, cases=cases, metric_summaries=summarize_cases(cases, analysis.category)
    )

    assert tolerance_spread_text(unresolved) == (
        "Tolerance cases (13): no case gave a usable -3 dB cutoff measurement (13 did not "
        "converge); see the full report."
    )


def test_an_unknown_capacitor_choice_raises():
    match = design(DesignRequest("lowpass", "butterworth", "pi", 10e6, 50.0, 3)).parts.capacitor(
        "C1"
    )

    with pytest.raises(ValueError, match="Unknown capacitor choice: new_kind"):
        eseries_use(dataclasses.replace(match, recommended_kind="new_kind"), format_capacitance)
