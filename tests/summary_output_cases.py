"""The table commands the summary tests run, each with the state it is there for.

Every case is a ``filter-calc`` table command (``argv``, without ``--detail``), the states it
covers, and the text its full report (``--detail full``) prints for them (``shows``): each the
line or value that shows a state, so a command that stops reaching its state is noticed.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    """One table command, what it covers and what its full report shows."""

    argv: tuple[str, ...]
    covers: str
    shows: tuple[str, ...]

    @property
    def id(self) -> str:
        return " ".join(self.argv)


def _case(command: str, covers: str, *shows: str) -> Case:
    return Case(tuple(command.split()), covers, shows)


_BUILD_HEADING = "Build Simulation (chosen parts; simulated, not measured)"

CASES: tuple[Case, ...] = (
    # Ladders: low-pass and high-pass, Pi and T, every response type.
    _case(
        "lowpass butterworth pi 10MHz -n 5",
        "Butterworth low-pass Pi; parallel pairs; toroid suggestions",
        "Butterworth Pi Low-Pass Filter",
        "  Use:            47.00 pF || 150.00 pF",
        "  1. Toroid winding T68-2",
    ),
    _case(
        "lp bw t 10MHz",
        "low-pass T, default order",
        "Butterworth T Low-Pass Filter",
        "Order:               3",
    ),
    _case(
        "hp bw t 10MHz -n 5",
        "high-pass T",
        "Butterworth T High-Pass Filter",
    ),
    _case(
        "hp ch -T pi -f 10MHz -r 0.5",
        "Chebyshev ladder; high-pass Pi",
        "Chebyshev Pi High-Pass Filter",
        "Ripple:              0.5 dB",
    ),
    _case(
        "lp bs t 10MHz -n 5",
        "Bessel ladder",
        "Bessel T Low-Pass Filter",
    ),
    _case(
        "lp ch pi 146MHz -n 5 -r 0.1",
        "Chebyshev low-pass Pi; a single part; chip inductor suggestions",
        "Chebyshev Pi Low-Pass Filter",
        "  Use:            43.00 pF (-0.1%)",
        "  1. Chip inductor LQW15AN75NG80D  Murata LQW15AN_80, 0402 (1005) package",
    ),
    # Band presets.
    _case(
        "lp bw pi --band 60m",
        "ladder band preset with an Allocation row",
        "Allocation:          transmitting is allowed only in 5.3515 MHz to 5.3665 MHz",
        "Mask Check:",
    ),
    _case(
        "hp bw t --band 40m",
        "high-pass band preset",
        "Butterworth T High-Pass Filter",
        "Band Preset:         40m, 7 MHz to 7.3 MHz",
    ),
    _case(
        "bp bw top --band 40m",
        "band-pass band preset; tank trimmers (a fixed part plus a trimmer); parallel pairs",
        "Band Preset:         40m, 7 MHz to 7.3 MHz",
        "Shape Check:         Shape confirmed",
        "  Use:            220.00 pF + trimmer TM180 (see Tank Trimmers)",
        "  Use:            62.00 pF || 62.00 pF (+0.3%)",
        "Tank Trimmers",
    ),
    # Capacitor states.
    _case(
        "lp bw pi 1kHz -e E96",
        "a selected value whose tolerance is not sourced; an inductor with no suggestion",
        "  Tolerance not sourced (a part is not in the sourced table): chosen by nominal",
        "  No inductor suggestion qualifies:",
    ),
    _case(
        "lp bw pi 5GHz -n 3",
        "no part below 1 pF",
        "  Use:            none (below 1 pF; see warning)",
    ),
    _case(
        "lp bw pi 5GHz -n 3 --allow-sub-pf",
        "a selected fine-step part",
        "  600.00 fF is a fine-step value",
    ),
    _case(
        "lp bw pi 10GHz -n 3 --allow-sub-pf",
        "no part below 0.5 pF with --allow-sub-pf",
        "  Use:            none (below 0.5 pF; see warning)",
    ),
    _case(
        "lp bw pi 10MHz -n 5 --no-match",
        "--no-match",
        "Verdict: Buildability was not checked: part selection is turned off",
        '  Not checked: the capacitor parts, because "Standard capacitor values" is None',
    ),
    _case(
        "lp bw pi 10MHz -n 5 --raw",
        "--raw",
        "│ C1: 1.967263e-10 F     │ L1: 1.287591e-06 H     │",
    ),
    _case(
        "bp bw top -f 14.175MHz -b 350kHz --raw --sim-build",
        "--raw --sim-build",
        "│ Cp1: 1.858357e-10 F    │ L1: 5.614516e-07 H     │",
        _BUILD_HEADING,
    ),
    # Text plots.
    _case(
        "lp bw pi 7.1MHz -n 5 --plot",
        "--plot on a ladder",
        "Ideal Frequency Response (dB)",
        "Ideal Response Detail (0 to -6 dB)",
    ),
    _case(
        "bp bw top -f 14.175MHz -b 350kHz --plot",
        "--plot on a band-pass",
        "Simulated Response, ideal parts (dB): Butterworth, 3 resonators",
        "Simulated Response Detail (0 to -6 dB)",
    ),
    # Inductor suggestions.
    _case(
        "lp bw pi 10MHz -n 5 --inductor-suggestions full",
        "--inductor-suggestions full",
        "  2. Toroid winding T50-2  (mix 2, red/clear, 95 ppm/°C)",
        "  2. Chip inductor 1008CS-132XJRC  Coilcraft 1008CS, 1008 (2520) package",
    ),
    _case(
        "bp ch top --band 2m -n 3 -r 0.1 --inductor-suggestions compact",
        "--inductor-suggestions compact",
        "  1. Air coil 1812SMS-56NGLC (Coilcraft)   56.00 nH at 149.4 MHz   ±2%",
    ),
    _case(
        "lp bw pi 10MHz --inductor-suggestions none",
        "--inductor-suggestions none",
        '  Not checked: the inductor parts, because "Inductor suggestions (table detail)"',
        "Inductors: no standard values; use the calculated value.",
    ),
    # Band-pass part realizations.
    _case(
        "bp ch top --band 2m -n 3 -r 0.1",
        "air-coil suggestions; capacitor Ts; tanks beside Ts with a net-positive plain part",
        "  1. Air-core coil 1812SMS-56NGLC  Coilcraft Midi Spring",
        "  Use:            capacitor T,",
        "  No trimmer:     4.70 pF || 9.10 pF (-0.8%)",
        "  Note: Beside a capacitor T, a part without a trimmer is for",
    ),
    _case(
        "bp bw top -f 500MHz -b 10MHz",
        "tapped ends (auto); capacitor Ts; trimmer alone; a net-positive plain part",
        "End Coupling:        Tapped capacitors at both ends",
        "  Use:            2.70 pF (the tapped pair: Ce_in1 2.70 pF and Ce_in2 15.00 pF;",
        "  Use:            trimmer AT 2320G-0 alone (see Tank Trimmers)",
        "  Note: Beside a capacitor T, a part without a trimmer is for 1.44 pF: the",
        "  No trimmer:     1.50 pF (+3.9%)",
    ),
    _case(
        "bp ch top --band 2m -n 3 -r 0.1 --coupler-parts adjustable-tee",
        "adjustable capacitor T",
        "  Use:            adjustable capacitor T, 2.00 pF arms, trimmer alone to ground",
        "Adjustable Coupling",
    ),
    _case(
        "bp ch top --band 70cm -n 3 -r 0.1 --end-coupling adjustable-tapped",
        "adjustable tapped ends",
        "  Use:            2.70 pF (the adjustable tapped end: Ce_in2 is trimmer",
        "  Use:            trimmer BFC280820508 alone (the adjustable tapped end with",
    ),
    _case(
        "bp ch top -f 4.35GHz -b 100MHz -r 0.1 --end-coupling tapped",
        "a tapped end with no pair; a tank beside a T with nothing left; "
        "a part below 0.5 pF; coupling advice with no value advised",
        "  Use:            none: no catalogued pair of parts fits the calculated tapped",
        "  Use:            none (nothing is left beside the capacitor T)",
        "  Use:            none (below 0.5 pF; see warning)",
        "  catalogued parts of 1 pF or more with a built-in inductor suggestion, so no tank",
    ),
    _case(
        "bp bw top -f 20kHz -b 1kHz -n 2 --coupler-parts tee",
        "a capacitor T asked for that fell back to the direct part",
        '  Note: The capacitor T asked for ("Coupler parts" Capacitor T) is not possible:',
    ),
    _case(
        "bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5 --coupler-parts direct",
        "coupling advice with an advised value",
        'Rerun with "Resonator inductance" set to 21 nH (--tank-inductance 21nH). Recalculated',
    ),
    # Band-pass checks and the resonator Q.
    _case(
        "bp bw top -f 14MHz -b 4MHz",
        "above the tested range (a design warning in the table)",
        "Response Check:      Not checked: passband shape.",
        "  ⚠ Fractional bandwidth 28.6% is above the 25% this design method was tested up to.",
    ),
    _case(
        "bp ch top -f 10MHz -b 1.5MHz -n 5 -r 0.5",
        "a response check not confirmed",
        "Response Check:      Passband shape not confirmed: shape error 0.34 dB (limit 0.30 dB)",
    ),
    _case(
        "bp bw top -f 14.175MHz -b 350kHz --qu 200",
        "resonator Q given",
        "Your Qu: 200",
        "  Qu=200:  Cohn estimate 3.52 dB, circuit simulation 3.50 dB",
    ),
    # Build simulations.
    _case(
        "lp bw pi 10MHz -n 5 --sim-build",
        "a ladder build where every check passed",
        "Verdict: Can be built with catalogued parts; every check the calculator runs passed",
        _BUILD_HEADING,
        "  -3 dB cutoff:            9.298 / 9.698 / 10.04 / 10.4 / 10.92 MHz",
    ),
    _case(
        "hp ch t 450MHz -n 9 -r 3 --sim-build",
        "a high-pass build with chip inductors' parasitic model; missed limits",
        "  Missed limit: a single passband in the build simulation: in 18 of the 21",
        "  L1: 22.00 nH, chip inductor LQW15AN22NG80D, plus 56.89 fF self-capacitance",
        "  allowances; results outside it are predicted with the parasitic model, not qualified.",
    ),
    _case(
        "bp bw top --band 40m --sim-build --analysis-points 51",
        "a band-pass build with retuned trimmers; a missed limit",
        "  Missed limit: how far the passband moves in the build simulation: in 2 of the",
        "  retuned for that case; every trimmer reached its setting in every case.",
        "Spread after retuning the trimmers in each case:",
    ),
    _case(
        "bp bw top --band 40m --sim-build --build-inductors calculated --analysis-points 51",
        "--build-inductors calculated",
        "The tanks are sized for toroid winding T68-2, the first inductor suggestion; the build\n"
        "  uses the calculated inductance, so its trimmers may not reach every setting.",
        "  L1:     1.11 µH, calculated value used (inductor suggestions not used)",
    ),
    _case(
        "bp bw top --band 40m --sim-build --build-inductors chip --analysis-points 51",
        "a forced inductor kind that differs from the one the tanks are sized for",
        "The tanks are sized for toroid winding T68-2, the first inductor suggestion; the build\n"
        "  uses chip inductor 1008CS-122XGRC, so its trimmers may not reach every setting.",
        "  L1:     1.20 µH, chip inductor 1008CS-122XGRC, plus 338.07 fF self-capacitance",
    ),
)
