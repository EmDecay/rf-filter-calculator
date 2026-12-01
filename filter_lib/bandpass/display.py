"""Main display function for bandpass filter results.

Orchestrates output formatting, topology diagrams, and E-series matching.
``format_table_lines`` is the single bandpass table renderer; the CLI prints
it and the wizard shows it, so the two cannot drift apart.
"""

import textwrap
from typing import Any

from ..shared.band_presets import (
    SHAPE_CONFIRMED_TEXT,
    header_line,
    mask_check_text,
    preset_header_lines,
    preset_remedy_lines,
)
from ..shared.buildability_display import verdict_table_lines
from ..shared.cli_aliases import DEFAULT_RIPPLE_DB
from ..shared.display_helpers import (
    eseries_section_lines,
    format_eseries_match,
    wrap_keeping_units,
)
from ..shared.end_coupling import END_TAPPED, INPUT, OUTPUT, end_kind, has_end_coupling, is_tapped
from ..shared.formatting import (
    band_edge_digits,
    format_capacitance,
    format_fixed,
    format_frequency,
    format_inductance,
    format_restated_frequency,
    format_restated_value,
)
from ..shared.inductor_display import (
    has_suggestion,
    inductor_note_line,
    suggestion_section_lines,
)
from ..shared.plotting import (
    find_db_thresholds,
    format_threshold_table,
    render_bandpass_plot_pair,
)
from ..shared.resolved_parts import ResolvedParts
from .coupler_display import (
    ADJUSTABLE_SECTION_NOTE,
    TEE_SECTION_NOTE,
    coupler_note_lines,
    coupler_use_lines,
    tank_plain_note,
)
from .diagrams import format_top_c_diagram
from .end_display import TAPPED_SECTION_NOTE, end_use_lines, external_q_source
from .formatters import RESONATOR_INDUCTOR, capacitor_parts, coupling_capacitor_rows
from .loss_display import loss_block_lines
from .response_check_text import response_check_findings
from .response_verification import OUTSIDE_TESTED_RANGE, VALIDATED
from .transfer import netlist_frequency_sweep
from .trimmer_display import (
    TANK_USE_LABEL,
    adjustable_coupling_lines,
    coupling_advice_lines,
    tank_trimmer_lines,
    tank_use_lines,
)

# Type alias for filter result dict
BandpassResult = dict[str, Any]

# A 1% FBW design spans only a small part of the minimum 0.1-decade plot
# window. 601 points keeps both skirts represented while the renderer still
# compresses the samples to terminal width.
PLOT_POINTS = 601

# Warning lines wrap at the width the build-simulation bullets use.
WARNING_WRAP_WIDTH = 96

# A validated design (response_verification.validate_netlist_shape): both -3 dB edges, one
# -3 dB region, the passband shape, Chebyshev ripple and the points just outside the passband
# are within the tool's limits, within the tested range.
RESPONSE_CHECK_PASSED_TEXT = "Passed (simulated circuit matches the requested response)"


def response_check_lines(label: str, result: BandpassResult, passed_text: str) -> list[str]:
    """The header row of a response check, explained in place.

    A validated design gets ``passed_text``; otherwise each finding (the "Not checked" line
    above the tested range, then each failed check) starts its own line under the value
    column, so a failure and a "Not checked" never share a line.
    """
    status = result.get("response_validation_status")
    if status is None:
        return []
    if status == VALIDATED:
        return header_line(label, passed_text)
    lines = []
    for index, finding in enumerate(response_check_findings(result)):
        lines.extend(header_line(label if index == 0 else "", finding))
    return lines


def format_table_lines(
    result: BandpassResult,
    parts: ResolvedParts,
    *,
    raw: bool = False,
    show_plot: bool = False,
    coupling_advice=None,
    verdict=None,
    loss=None,
) -> list[str]:
    """Render the bandpass table output as lines, for the CLI, the wizard, and the web.

    Args:
        result: Dict from calculate_bandpass_filter()
        parts: The parts ``design()`` resolved: the standard-value section shows their
            capacitor choices (when the design has an E-series), the suggestion
            section the shared resonator inductance's suggestions at their detail
        raw: Print SI values in scientific notation and skip preferred values
        show_plot: Append the simulated response plot and threshold table
        coupling_advice: The design's tank-inductance advice, shown after the standard
            capacitor values (``design/coupling_advice.py``)
        verdict: The buildability verdict, shown right after the header
            (``design/buildability.py``)
        loss: The design's loss figures with its parts (``model_diagnostics.loss_figures``),
            shown after the insertion-loss comparison with the Qu needed
    """
    lines = format_header_lines(result)
    lines.extend(verdict_table_lines(verdict))

    if result["warnings"]:
        lines.append("\nWarnings:")
        for warning in result["warnings"]:
            lines.extend(
                textwrap.wrap(
                    warning,
                    width=WARNING_WRAP_WIDTH,
                    initial_indent="  ⚠ ",
                    subsequent_indent="    ",
                    break_on_hyphens=False,
                )
            )

    lines.extend(format_q_model_lines(result))
    il_text = format_insertion_loss_line(result)
    if il_text:
        lines.append(il_text)
    lines.extend(loss_block_lines(result, loss))
    lines.extend(format_validation_scope_lines(result))

    # The Ts are drawn where the table shows the chosen parts (raw units show the calculated
    # circuit, with each coupler as its calculated value).
    tees = frozenset(
        int(name[2:])
        for name in parts.couplers
        if (parts.tee(name) is not None or parts.adjustable_tee(name) is not None)
        and parts.eseries
        and not raw
    )
    tapped = tuple(
        has_end_coupling(result) and end_kind(result, end) == END_TAPPED for end in (INPUT, OUTPUT)
    )
    lines.extend(["\nTopology:", format_top_c_diagram(result["n_resonators"], tees, tapped)])
    resonator = parts.inductor(RESONATOR_INDUCTOR) if parts.shows_suggestions else None
    lines.extend(
        _component_table_lines(
            result, raw, mention_suggestions=resonator is not None and has_suggestion([resonator])
        )
    )
    lines.extend(_external_q_lines(result))

    if parts.eseries and not raw:
        lines.extend(format_eseries_lines(result, parts))
        if coupling_advice is not None:
            lines.extend(coupling_advice_lines(coupling_advice))
        lines.extend(tank_trimmer_lines(parts))
        lines.extend(adjustable_coupling_lines(parts))

    if resonator is not None:
        lines.extend(format_suggestion_block_lines(result, parts))

    if show_plot:
        lines.extend(_frequency_response_lines(result))
    return lines


def format_header_lines(result: BandpassResult) -> list[str]:
    """Design header restating the request; band edges resolve the printed bandwidth.

    Center, bandwidth, and impedance repeat the typed values exactly. The edges are
    computed, so they carry enough significant digits that their difference restates
    the bandwidth to four figures even for a 0.1% band (not 99.95 / 100.1 MHz beside
    100 kHz).
    """
    edge_digits = band_edge_digits(result["f_high"], result["bw"])
    preset = result.get("band_preset")
    # A band preset's centre and bandwidth are calculated, so they print like its edges.
    center_digits = 4 if preset is None else edge_digits
    lines = [
        f"\n{result['filter_type'].title()} Coupled-Resonator Band-Pass Filter",
        "=" * 50,
        *([] if preset is None else preset_header_lines(preset)),
        f"Center Frequency f₀: {format_restated_frequency(result['f0'], center_digits)}",
        f"Lower -3 dB Edge fₗ: {format_restated_frequency(result['f_low'], edge_digits)}",
        f"Upper -3 dB Edge fₕ: {format_restated_frequency(result['f_high'], edge_digits)}",
        f"-3 dB Bandwidth:     {format_restated_frequency(result['bw'])}",
        f"Fractional BW:       {result['fbw'] * 100:.2f}%",
        f"Impedance Z₀:        {format_restated_value(result['z0'])} Ω",
    ]
    if result["ripple_db"] is not None:
        lines.append(f"Ripple:              {result['ripple_db']} dB")
    if preset is not None:
        lines.extend(preset_remedy_lines(preset))
    lines.append(f"Resonators:          {result['n_resonators']}")
    lines.append("Coupling:            Top-coupled (series capacitors)")
    if is_tapped(result):
        lines.append(f"End Coupling:        {_end_coupling_text(result)}")
    if preset is not None:
        # Two independent results: the mask and the response shape.
        lines.append(f"Mask Check:          {mask_check_text(preset['containment'])}")
        lines.extend(response_check_lines("Shape Check", result, SHAPE_CONFIRMED_TEXT))
    else:
        lines.extend(response_check_lines("Response Check", result, RESPONSE_CHECK_PASSED_TEXT))
    lines.append("=" * 50)
    return lines


def _end_coupling_text(result: BandpassResult) -> str:
    """The header's end-coupling line of a design with a tapped end."""
    kinds = {end_kind(result, end) for end in (INPUT, OUTPUT)}
    if kinds == {END_TAPPED}:
        return "Tapped capacitors at both ends"
    tapped = "input" if end_kind(result, INPUT) == END_TAPPED else "output"
    return f"Tapped capacitors at the {tapped}, a series capacitor at the other end"


# The far stopband of a tapped design (spec section 7: the topology note says it differs).
TAPPED_STOPBAND_NOTE = (
    "Tapped ends change the response far from the passband: each tap's part to ground "
    "shunts high frequencies, so far above the band the rejection differs from series end "
    "capacitors."
)


def format_insertion_loss_line(result: BandpassResult) -> str:
    """Insertion loss at f₀ from resonator losses, Cohn estimate beside the circuit result, e.g.

    ``Insertion loss at f₀ for resonator Qu (inductor and capacitor losses together):``
    ``  Qu=100:  Cohn estimate 3.46 dB, circuit simulation 3.46 dB``

    The circuit value is the center-frequency gain of the exact circuit, lossless minus
    with one series loss per resonator inductor for that Qu. Returns an empty string
    when the result carries no il_estimates (older result dicts).
    """
    il_estimates = result.get("il_estimates")
    if not il_estimates:
        return ""
    labels = _qu_labels(il_estimates)
    width = max(len(label) for label in labels.values()) + len("Qu=:")
    validation = result.get("loss_estimate_validation") or {}
    comparisons = validation.get("comparisons", {})
    tolerance = validation.get("comparison_tolerance_db")
    lines = ["Insertion loss at f₀ for resonator Qu (inductor and capacitor losses together):"]
    for key, estimate in il_estimates.items():
        row = f"  {f'Qu={labels[key]}:':<{width}}  Cohn estimate {format_fixed(estimate, 2)} dB"
        check = comparisons.get(key)
        if check is not None:
            loss = check.get("circuit_added_center_loss_db")
            if loss is None:
                row += ", circuit simulation not available (outside numeric range)"
            else:
                row += f", circuit simulation {format_fixed(loss, 2)} dB"
                if check.get("status") == "poor_approximation_at_center":
                    row += (
                        f"\n  {'':<{width}}  (estimate off by more than {tolerance:g} dB; "
                        "use the simulated value)"
                    )
        lines.append(row)
    return "\n".join(lines)


def _qu_label(value: float, extra_digits: int = 0) -> str:
    """Display text for one Q value without printing a precise value at full precision.

    A compact value that ``:g`` reproduces (``100``, ``12345``, ``1e+06``) prints as is.
    A precise value such as 132.3529411764706 keeps four significant digits, or all of
    its integer digits, plus ``extra_digits`` (``132.4``, ``123457``).
    """
    compact = f"{value:g}"
    if float(compact) == value:
        return compact
    digits = max(4, len(f"{abs(value):.0f}")) + extra_digits
    return f"{value:.{min(17, digits)}g}"


def _qu_labels(qu_keys) -> dict[str, str]:
    """Map Qu keys to :func:`_qu_label` text, widened only as far as needed to stay distinct.

    A user Qu of 100.00001 therefore still prints apart from the standard ``100``.
    """
    keys = list(qu_keys)
    # 17 significant digits always separate distinct binary64 values.
    for extra_digits in range(14):
        labels = {key: _qu_label(float(key), extra_digits) for key in keys}
        if len(set(labels.values())) == len(labels):
            break
    return labels


def format_validation_scope_lines(result: BandpassResult) -> list[str]:
    """Say what the response check covers, then the attenuation at 2×f₀ and 3×f₀.

    The harmonic samples are the transducer gain of the exact lossless circuit between
    equal source and load impedance, so the attenuation is exactly minus that gain.
    """
    if "harmonic_response" not in result:
        return []
    edges = "mask edges" if result.get("band_preset") else "-3 dB edges"
    if result.get("response_validation_status") == OUTSIDE_TESTED_RANGE:
        lines = [
            f"Response check covers the {edges} and whether the response is above -3 dB in one "
            "range.",
            "The passband shape and points just outside the passband are not checked at this "
            "bandwidth.",
        ]
    else:
        lines = [
            f"Response check covers the {edges}, passband shape, and points just outside the "
            "passband.",
        ]
    lines.append(
        f"Farther out, top-coupled rejection can differ from the ideal "
        f"{result['filter_type'].title()} response and is not checked."
    )
    if is_tapped(result):
        lines.extend(wrap_keeping_units(TAPPED_STOPBAND_NOTE, WARNING_WRAP_WIDTH))
    parts = []
    for sample in result["harmonic_response"]["samples"]:
        gain = sample["transducer_gain_db"]
        value = f"{format_fixed(-gain, 2)} dB" if gain is not None else "too large to compute"
        parts.append(f"{sample['multiple']}×f₀: {value}")
    if parts:
        lines.append(f"  Attenuation at {'; at '.join(parts)} (ideal lossless parts)")
    return lines


def format_q_model_lines(result: BandpassResult) -> list[str]:
    """A blank separator, plus the resonator Qu the user gave and what it came from."""
    q_model = result.get("q_model", {})
    resonator_qu = q_model.get("resonator_qu")
    if resonator_qu is None:
        return [""]

    # Reuse the insertion-loss label so a widened Qu reads the same on both lines.
    il_labels = _qu_labels(result.get("il_estimates") or {})
    qu_text = next(
        (label for key, label in il_labels.items() if float(key) == resonator_qu),
        _qu_label(resonator_qu),
    )
    component_parts = []
    if q_model.get("inductor_ql") is not None:
        component_parts.append(f"inductor Q {_qu_label(q_model['inductor_ql'])}")
    if q_model.get("capacitor_qc") is not None:
        component_parts.append(f"capacitor Q {_qu_label(q_model['capacitor_qc'])}")
    source = f" (from {' and '.join(component_parts)} at f₀)" if component_parts else ""
    return ["", f"Your Qu: {qu_text}{source}"]


def format_suggestion_block_lines(result: BandpassResult, parts: ResolvedParts) -> list[str]:
    """Shared-L_resonant suggestion section as lines for every surface.

    Every resonator uses the same inductance, so one block labelled for
    L1…Ln replaces per-inductor repetition.
    """
    label = f"L1–L{result['n_resonators']} (all equal)"
    return suggestion_section_lines(
        [(label, parts.inductor(RESONATOR_INDUCTOR))], result["f0"], parts.inductor_detail
    )


def _component_table_lines(
    result: BandpassResult, raw: bool, mention_suggestions: bool
) -> list[str]:
    """Tank capacitor / inductor table followed by the coupling capacitor table.

    Rules are 24 box-drawing characters; each cell is padded to 22 characters plus
    one space on each side, so changing one width without the other breaks borders.
    """
    rule = "─" * 24
    lines = [
        f"\n{'Component Values':^50}",
        f"┌{rule}┬{rule}┐",
        f"│{'Tank Capacitors':^24}│{'Inductors':^24}│",
        f"├{rule}┼{rule}┤",
    ]
    for i, c_tank in enumerate(result["c_tank"]):
        if raw:
            cap_str = f"Cp{i + 1}: {c_tank:.6e} F"
            ind_str = f"L{i + 1}: {result['L_resonant']:.6e} H"
        else:
            cap_str = f"Cp{i + 1}: {format_capacitance(c_tank)}"
            ind_str = f"L{i + 1}: {format_inductance(result['L_resonant'])}"
        lines.append(f"│ {cap_str:<22} │ {ind_str:<22} │")
    lines.append(f"└{rule}┴{rule}┘")
    lines.append(inductor_note_line(mention_suggestions))

    lines += [f"\n┌{rule}┐", f"│{'Coupling Capacitors':^24}│", f"├{rule}┤"]
    for label, value in coupling_capacitor_rows(result):
        cs_str = f"{label}: {value:.6e} F" if raw else f"{label}: {format_capacitance(value)}"
        lines.append(f"│ {cs_str:<22} │")
    lines.append(f"└{rule}┘")
    return lines


def _external_q_lines(result: BandpassResult) -> list[str]:
    """External Q at each port, naming the end capacitor that sets it."""
    realized_in = external_q_source(result, INPUT)
    realized_out = external_q_source(result, OUTPUT)
    return [
        f"\nExternal Q (input):  {result['qe_in']:.2f}{realized_in}",
        f"External Q (output): {result['qe_out']:.2f}{realized_out}",
    ]


def format_eseries_lines(result: BandpassResult, parts: ResolvedParts) -> list[str]:
    """Standard-value choice ``design()`` resolved for every tank and coupling capacitor.

    Inductors have no standard values, so they get no standard-value choice. A tank with a
    fitting trimmer says to use its split (``trimmer_display.tank_use_lines``); a coupler
    built as a capacitor T shows its T (``coupler_display``).
    """
    lines = eseries_section_lines(parts.eseries, policy=parts.match_policy)
    if any(parts.tee(name) is not None for name in parts.couplers):
        lines.extend([*wrap_keeping_units(TEE_SECTION_NOTE, 82), ""])
    if any(parts.tapped_end(name) is not None for name in parts.ends):
        lines.extend([*wrap_keeping_units(TAPPED_SECTION_NOTE, 82), ""])
    if any(parts.adjustable_tee(name) is not None for name in parts.couplers) or any(
        parts.adjustable_end(name) is not None for name in parts.ends
    ):
        lines.extend([*wrap_keeping_units(ADJUSTABLE_SECTION_NOTE, 82), ""])
    for label, circuit_name, value in capacitor_parts(result):
        lines.append(f"{label} calculated {format_capacitance(value)}")
        tee_lines = coupler_use_lines(parts, circuit_name)
        if tee_lines is None:
            tee_lines = end_use_lines(parts, circuit_name)
        if tee_lines is not None:
            # A coupler built as a capacitor T: its parts replace the plain choice.
            lines.extend(tee_lines)
            continue
        plain = parts.tank_plain_choice(circuit_name)
        if plain is None:
            choice = format_eseries_match(parts.capacitor(circuit_name), format_capacitance)
        elif plain.match is None:
            choice = [f"{TANK_USE_LABEL}none (nothing is left beside the capacitor T)"]
        else:
            # Beside a capacitor T the plain part is for the value net of what the T adds.
            choice = format_eseries_match(plain.match, format_capacitance)
        # A tank with a fitting trimmer is built as its split; the plain choice follows.
        lines.extend(tank_use_lines(parts.tank(circuit_name), choice))
        if plain is not None:
            lines.extend(
                wrap_keeping_units(
                    f"Note: {tank_plain_note(plain.net_f, value)}",
                    82,
                    initial_indent="  ",
                    subsequent_indent="    ",
                )
            )
        lines.extend(coupler_note_lines(parts, circuit_name))
    return lines


def _frequency_response_lines(result: BandpassResult) -> list[str]:
    """Frequency response plot with zoomed passband and threshold table.

    The response is an ideal-component circuit simulation of the synthesized
    values; it does not predict layout, package, parasitic, or power effects.
    """
    from ..shared.transfer_response_dispatch import make_bp_netlist_response_db

    # ripple_db is None for non-Chebyshev results; the plot annotations still
    # need a numeric ripple, so fall back to the 0.5 dB display default.
    ripple = result.get("ripple_db") or DEFAULT_RIPPLE_DB
    sweep = netlist_frequency_sweep(result, points=PLOT_POINTS)
    # "Simulated" because this is the circuit, not the ideal response shape that the
    # shape warning compares it with; "ideal parts" because the parts are lossless and exact.
    title = (
        f"Simulated Response, ideal parts (dB): {result['filter_type'].title()}, "
        f"{result['n_resonators']} resonators"
    )
    response_fn = make_bp_netlist_response_db(result)
    plot = render_bandpass_plot_pair(
        sweep,
        result["f0"],
        result["bw"],
        f_low_hz=result["f_low"],
        f_high_hz=result["f_high"],
        title=title,
        ripple_db=ripple,
        response_fn=response_fn,
        detail_title="Simulated Response Detail",
    )
    return [f"\n{plot}", format_bandpass_thresholds(result, sweep, response_fn)]


def format_bandpass_thresholds(result: BandpassResult, sweep, response_fn) -> str:
    """Render evaluated BP thresholds identically in the CLI and wizard."""
    freqs = [f for f, _ in sweep]
    from ..shared.response_refinement import refine_response

    refined = refine_response(
        response_fn,
        freqs,
        (result["f_low"], result["f_high"]),
        reference_frequency=result["f0"],
        frequency_scale=result["bw"],
        drop_db=3.0,
    )
    freqs, dbs = list(refined.frequencies), list(refined.response_db)
    lines = []
    if not refined.converged:
        lines.append("The frequencies below did not converge; treat them as approximate.")
    thresholds = find_db_thresholds(
        freqs,
        dbs,
        filter_type="bandpass",
        reference_frequency=refined.reference_frequency,
        relative_to_peak=True,
        response_fn=response_fn,
        frequency_tolerance_hz=result["bw"] * 1e-7,
    )
    lines.append(
        "Levels below are relative to the peak nearest the center "
        f"({format_fixed(refined.reference_db, 3)} dB at "
        f"{format_frequency(refined.reference_frequency)})."
    )
    if len(refined.regions) > 1:
        lines.append(f"The response is above -3 dB in {len(refined.regions)} separate ranges.")
    lines.append(format_threshold_table(thresholds, filter_type="bandpass"))
    return "\n".join(lines)
