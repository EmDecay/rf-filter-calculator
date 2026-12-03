# User Guide: Band Presets and Buildability Verdict

Part of the [User Guide](user-guide.md), which lists every page.

## Band Presets

`--band <name>` (lowpass, highpass and bandpass) designs for a U.S. amateur band (FCC Part 97)
instead of frequencies you enter:

```bash
uv run filter-calc lp ch pi --band 2m -n 5 -r 0.1
uv run filter-calc hp bw t --band 40m
uv run filter-calc bp ch top --band 80m -n 3 -r 0.1
```

A preset sets the **mask**, the band plus 10% of its width on each side, and the **passband
limit**: the ripple for Chebyshev, 0.5 dB for Butterworth and Bessel. The design keeps the mask
**inside the passband**: no frequency of the mask loses more than the passband limit (with a
0.001 dB allowance) in the calculated design, with exact lossless values between equal source
and load. Chosen parts, losses and tolerances are not part of that check; `--sim-build`
simulates them, and the verdict then judges every tolerance case over the band itself
([Build simulation lines](#build-simulation-lines)).
The edges come from 47 CFR 97.301 and, for 60 m, 97.303(h)
([Band Edges](component-data-sources-band-edges.md#band-edges) gives each rule and source):

| Preset | Band | Mask |
|---|---|---|
| `160m` | 1.8–2.0 MHz | 1.78–2.02 MHz |
| `80m` | 3.5–4.0 MHz (the 80 m and 75 m rows combined) | 3.45–4.05 MHz |
| `60m` | 5330.5–5406.4 kHz | 5322.91–5413.99 kHz |
| `40m` | 7.0–7.3 MHz | 6.97–7.33 MHz |
| `30m` | 10.1–10.15 MHz | 10.095–10.155 MHz |
| `20m` | 14.0–14.35 MHz | 13.965–14.385 MHz |
| `17m` | 18.068–18.168 MHz | 18.058–18.178 MHz |
| `15m` | 21.0–21.45 MHz | 20.955–21.495 MHz |
| `12m` | 24.89–24.99 MHz | 24.88–25.00 MHz |
| `10m` | 28.0–29.7 MHz | 27.83–29.87 MHz |
| `6m` | 50–54 MHz | 49.6–54.4 MHz |
| `2m` | 144–148 MHz | 143.6–148.4 MHz |
| `1.25m` | 222–225 MHz | 221.7–225.3 MHz |
| `70cm` | 420–450 MHz | 417–453 MHz |

`60m` is the FCC's 60 m band. Transmitting is allowed only in its 5351.5–5366.5 kHz segment and
on four channels, which the header's **Allocation** line lists; the filter passes the whole band.

**Low-pass and high-pass.** The preset sets the cutoff. Chebyshev puts its ripple edge on the mask
edge; Butterworth and Bessel put the −3 dB cutoff beyond it, where the mask edge loses exactly
the passband limit (`lp bw pi --band 70cm -n 5`: cutoff 559.056 MHz). The `-n` range and
Chebyshev's odd orders still apply. The header names the band, mask and passband limit and adds
a **Mask Check** line.

**Band-pass.** The crossings of the passband limit are calibrated onto the mask edges, and then
the whole mask is checked, since a Chebyshev ripple trough can dip below the limit inside it.
When the mask is missed, two bounded remedies run in order, and the first trial that meets the
mask is the design:

1. **Edge headroom**: the target span is widened about the mask's center, 5% at a time, up to
   40% (header line `Edge Headroom`).
2. **Internal ripple**, Chebyshev only: the design uses a smaller ripple than requested, 2.5% of
   it at a time, down to 75% (header line `Internal Ripple`; `bp ch top --band 2m -n 3 -r 0.1`
   is designed at 0.095 dB).

The header then gives two separate results in place of the Response Check line:

- **Mask Check**: `Mask met`; `Mask missed (by X dB at F)` when the remedies run out (the
  closest trial is kept); or `Not checked: the calculation limit (40 calibrations per design)
  was reached first`.
- **Shape Check**: `Shape confirmed`, or one line per failed check, from the
  [response check](user-guide-bandpass.md#bandpass-command) with its usual limits (or `Not checked: passband shape`
  above 25% fractional bandwidth). With 3 resonators at 0.1 dB, `80m` and `160m` (about 24%
  fractional bandwidth) show `Mask met` with `Passband shape not confirmed` and `Passband ripple
  not confirmed`. The outcome depends on the design: the same bands with 9 resonators at 0.1 dB
  report `Mask missed`.

**Mask met, shape not confirmed** means the calculated circuit keeps the whole mask within the
passband limit, but its response differs from the ideal shape by more than the check allows
(the numbers are on the Shape Check lines). The band is passed; the response differs from the
ideal in the ways those lines name. Before building, look at the response plot
(`--plot`) to see whether the difference matters for your use, or try more resonators. Above
40% fractional bandwidth a coupled-resonator design becomes impractical; use a high-pass filter
followed by a low-pass filter instead.

The −3 dB edges, center and bandwidth printed for a preset are the calculated design's
half-power points. A starting estimate that the input checks refuse gets a plain message: `80m`
at 0.000001 dB ripple with 3 resonators estimates a −3 dB bandwidth of 129.66% of the center, so
the message suggests a larger ripple or more resonators. A band-pass design runs at most 40
calibrations, shared by the remedies and the [coupling advice](user-guide-bandpass.md#coupling-advice) reruns (each
rerun of a preset runs its remedies again); when the advice reaches that limit it says `The
search stopped at the calculation limit`.

**One frequency method.** A preset is refused beside the ladder `FREQUENCY` argument,
`-f/--frequency/--freq`, `-b/--bandwidth`, `--fl` or `--fh` (`Give either a band preset or
frequencies, not both: the preset sets the frequencies itself`), and with `--explain`. `--band`
no longer abbreviates `--bandwidth`: `-f 144MHz --band 5MHz` used to mean `--bandwidth 5MHz` and
is now refused; write `-b` or `--bandwidth`.

JSON adds a `band_preset` object (the preset, its source, the mask check and, for band-pass, the
remedy used); band-pass `requested_parameters.frequency_specification` is `band_preset`. CSV and
SPICE gain no fields. In the wizard and web UI, **Band preset** lists **Custom** first (the
default: enter the frequencies), then each preset as `2m (144 MHz to 148 MHz)`; choosing one
hides the frequency fields.

## Buildability Verdict

Every table, JSON and CSV result says whether the filter can be built from the parts the
calculator knows about. The table shows it right after the header; the wizard and the web show
the same block at the top of the result. Values-only output, the SPICE decks and the response
data have none. The table's [summary](user-guide.md#summary-and-full-report) prints the headline
and every cause and missed limit, and counts the checks that did not run and the assumptions
(`(1 not checked, 1 assumption: see the full report)`); the full report (`--detail full`) and
JSON and CSV give every line, as quoted below.

```bash
uv run filter-calc lp ch pi 30MHz -n 5 -r 0.1 --detail full
```

```text
Verdict: Can be built with catalogued parts; some checks did not run
  Not checked: how much part tolerances move the cutoff. Turn on "Simulate the
    built filter" (--sim-build) to check it.
  Assumes: L1, L2 are toroid windings within ±10% of each winding's inductance;
    RF Q, core loss and self-resonance are not checked for toroids.
```

The headline is the first of these that applies:

| Headline | When |
|---|---|
| Cannot be built with catalogued parts | A part has no catalogued choice: a capacitor below 1 pF (without "Allow capacitors below 1 pF") or below 0.5 pF, a chosen part that is not in the sourced data, a capacitor whose tolerance cannot be given, a band-pass [tapped end](user-guide-bandpass.md#end-coupling) with no catalogued pair, a band-pass tank that no trimmer fits or whose fit is not demonstrated, an inductor with no qualifying part, or a forced inductor kind with no part |
| Buildability was not checked: part selection is turned off | "Standard capacitor values" is None (`--no-match`), "Raw units (F, H)" (`--raw`) hides the capacitor parts of a table without a build, "Inductor suggestions (table detail)" is None, or "Inductors in the build" is Calculated values |
| Can be built with catalogued parts, but misses a limit | Every part is catalogued, and a check that ran failed: a band-pass response check, a band preset's mask, a band-pass [coupler between resonators](user-guide-bandpass.md#couplers-between-resonators) whose worst case is above 10%, a band-pass [end](user-guide-bandpass.md#end-coupling) whose external Q worst case is above 20%, a band-pass [loss](user-guide-bandpass.md#loss-and-resonator-q) above 1.5 dB, or a tolerance case in the build simulation that [fails a build limit](#build-simulation-lines) |
| Can be built with catalogued parts; some checks did not run | Every part is catalogued, nothing failed, and something was not checked |
| Can be built with catalogued parts; every check the calculator runs passed | Every check ran and passed; only a result with the build simulation can get it, since without one the tolerance spread is not checked |

The lines under it list every cause (`Because:`), every missed limit with its value and limit
or its count of cases (`Missed limit:`), every check that did not run with how to run it or why
it cannot (`Not checked:`), and every assumption (`Assumes:`). Assumptions never set the
headline. A measurement that is missing, or did not converge without showing a miss, is "Not
checked", never a pass.

- **Catalogued** means in the calculator's sourced part data
  ([Component Data Sources](component-data-sources.md)): the Murata capacitors from 0.5 pF to
  10 nF, the packaged trimmers, the toroid cores and the catalog air-core coils and chip
  inductors. It does not mean a part is in stock, still made, or sold in the package you need;
  the sources do not record availability, lifecycle or packaging.
- **The limits are advisory.** They are the calculator's own limits (the response check's, a
  preset's passband limit, the 10% coupler limit, the 20% end limit, the 1.5 dB band-pass loss
  limit, and in the build simulation one passband, every trimmer within its range, a passband
  that moves by at most 10% and a preset's band inside the passband in every simulated case),
  not a yield promise: a built filter can miss them, and a design that misses one can still
  serve.
- **Without a build** the verdict judges the parts, the calculated design's own checks (the
  band-pass response check, a preset's mask), the band-pass loss from the
  [stated-Q rows](user-guide-bandpass.md#loss-and-resonator-q), and says the tolerance spread was not checked
  (without standard values, that the build needs them). **With "Simulate the built filter"**
  (`--sim-build`) it also judges every tolerance case against the
  [build limits](#build-simulation-lines).
- **Adjustable offers.** When a coupler between resonators misses the 10% limit and an
  [adjustable capacitor T](user-guide-bandpass.md#adjustable-coupling) fits every coupler (every tank keeping a fit),
  the coupler line ends `An adjustable capacitor T would let alignment set the coupling, with 2
  more trimmers, when "Coupler parts" is Adjustable capacitor T (--coupler-parts
  adjustable-tee).` (n − 1 trimmers). When an end misses the 20% limit, or a tapped end has no
  catalogued pair, and an adjustable tapped end fits both ends, that line ends `An adjustable
  tapped end would let alignment set the input and output loading, with two more trimmers,
  when "End coupling" is Adjustable tapped capacitors (--end-coupling adjustable-tapped).` For a
  design with series ends the offer's tapped values are estimated by the divider rule at that
  design's tank frequency and external Q; choosing the option then calculates the tapped
  design itself. The offers are judged from the parts, never the build, and searched once per
  design (not inside a [coupling advice](user-guide-bandpass.md#coupling-advice) trial). An adjustable choice that
  falls back to a fixed T, the direct part or a fixed tapped pair adds an `Assumes:` line (an
  adjustable end with no catalogued pair at all gives only the no-pair cause), and
  every trimmer (a tank's, a T's or an end's) is named in the `Assumes:` line for the series
  inductance its fit assumes.
- **A band-pass tank** is judged as its fixed part plus trimmer when one fits; when none
  does, the plain standard-value choice the build uses is judged as well. Each trimmer fit
  assumes the trimmer's series inductance and, where the parts beside the tank have assumed
  tolerances (a toroid winding, a capacitor with no part), those tolerances; both are listed.
- **CSV** cannot carry the build simulation, so its "Not checked" line says to choose Table or
  JSON for "Format" (`--format`) with `--sim-build`. A raw table without a build does not
  show the capacitor parts, so it reports part selection as turned off for them, whatever the
  standard capacitor values were set to, and names everything needed to check them.
- **JSON** has a `buildability` object, the last key: `headline` (`cannot_be_built`,
  `not_checked_selection_off`, `misses_a_limit`, `some_checks_not_run`,
  `every_check_passed`), `headline_text`, and `lines`, each with `kind` (`because`,
  `missed_limit`, `not_checked`, `assumes`), `code`, `parts` (the table names it is about,
  empty for the whole design) and `text`. **CSV** ends every row with `Buildability` (the
  headline), `BuildabilityDesignLines` (the lines about the whole design) and
  `BuildabilityPartLines` (the lines about that row's part), lines joined by ` | `.

```bash
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1
uv run filter-calc lp ch pi --band 40m -n 5 -r 0.1 --no-match
```

### Build simulation lines

```bash
uv run filter-calc lp ch pi 30MHz -n 5 -r 0.1 -e E24 --sim-build
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1 -e E24 --sim-build --inductor-q stated
```

With `--sim-build` the verdict judges every tolerance case (the nominal case among them) on the
case's response after retuning its trimmers, or as built when it has none, and classifies each
case exactly once:

- **Failed**, a `Missed limit:` line: a trimmer cannot reach its setting and stays at the end
  of its range; the response is above its half-power level (3 dB below the case's reference
  peak) in separate ranges within the qualified frequencies (a split counts when the case's
  measurement converged, or when its last two refinement passes both found it); the passband
  moves by more than Z (below); or, with a band preset, the response somewhere in the band falls
  more than the passband limit below the case's own reference peak.
- **Not checked**, a `Not checked:` line, when nothing failed: the measurement did not converge;
  a split is shown only with frequencies where a chosen part is not qualified; the landmark Z
  is measured at lies at the end of the simulated frequencies, was not found, or lies where the
  chosen parts are predicted with the parasitic model, not qualified, or (ladders) the
  calculated design's own −3 dB cutoff was not measured; or a preset's band was not measured or
  could not be judged (its reference peak or the band is not qualified, or the search for the
  band's lowest gain did not converge).
- **Met** otherwise.

Every limit here is judged in every simulated case; none is left as a blanket "not assessed"
line, so a build that meets them all can reach the last headline (the 30 MHz low-pass above).
A failed case is never also counted as not checked, a case that could not be judged never
counts as met, and a case that fails two limits is counted on both lines. Each line counts its
cases among the simulated ones, and the lines on how far the passband moves and on the preset's
band name the limiting case in words: `with every part at the low end of its tolerance`, `with
L2 alone at the high end of its tolerance`, or `in random tolerance case 3`. The 2 m preset
above, with its coils at their stated Q, misses both (and the
[loss limit](user-guide-bandpass.md#loss-and-resonator-q)):

```text
  Missed limit: how far the passband moves in the build simulation: in 1 of the
    31 simulated cases a -3 dB edge or the -3 dB bandwidth moves by more than
    10% of the bandwidth (670.7 kHz); the most, 13.9% (931.7 kHz), with every
    part at the low end of its tolerance.
  Missed limit: the 2m band (144 MHz to 148 MHz) inside the passband in the
    build simulation: in 31 of the 31 simulated cases the response somewhere in
    the band falls more than 0.1 dB below the case's own reference peak; the
    most, 1.23 dB at 144 MHz, with every part at the low end of its tolerance.
```

**Z, how far the passband may move,** is 10% of a reference, judged like for like:

- **Band-pass:** either −3 dB edge moves by more than 10% of the reference −3 dB bandwidth, or
  the bandwidth is off by more than that. The reference is the design's own edges: the
  requested ones, or a preset's calculated half-power points.
- **Low-pass and high-pass, every response type, entered cutoff or preset:** the case's −3 dB
  cutoff moves by more than 10% of the calculated design's own −3 dB cutoff, which the build
  simulates in the same frequency window (JSON `simulated.measurement.cutoff_hz`). The entered
  cutoff is not the reference: for Chebyshev it is the ripple-band edge, but with part
  tolerances most cases dip below the ripple level inside the passband, and coil losses move
  that edge far, so it is no stable landmark. When the calculated design's cutoff was not measured,
  the cases are not checked (`… cannot be compared: the calculated design's own -3 dB cutoff
  was not measured`).

**A preset's band in each built case** is judged over the sourced band itself, not the mask
around it: the mask's margin is the allowance for tolerance, so there is no further allowance.
The case's lowest gain there must be at least its own reference peak less the passband limit.
The reference peak is, for band-pass, the qualified peak nearest the center, and for low-pass
and high-pass the highest eligible peak. A case whose band was not measured is not checked,
never met. The calculated design's mask check (the header's **Mask Check**) is separate,
covers the whole mask and keeps its 0.001 dB allowance.

Build JSON gives each tolerance case a `limits` record: its `status` (`met`, `missed`,
`not_checked`), its `failures` and `not_checked` codes, `z` (status, reasons, the limit and the
shifts; for a ladder `landmark_hz`, the case's −3 dB cutoff) and, with a preset, `mask` (both
band-edge gains, the lowest gain over the band and where it is, the lowest refined interior
minimum as `interior_minimum_gain_db` and `interior_minimum_frequency_hz` (`null` when the
band has none), the reference peak,
and the highest peak when that is another, the passband limit and margin, the trimmer settings
the case was judged with, and convergence).
`tolerance_analysis.build_limits` counts the cases of each failure and each check not run, the
cases that met every limit, and names the limiting case of Z and of the band
([sample](sample-output-presets-loss-and-verdict.md#buildability-verdict)). The limits apply to the cases simulated:
the fixed tolerance cases and any extra random ones, not every possible combination.
