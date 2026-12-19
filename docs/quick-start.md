# Quick Start Guide

There are three ways to design a filter. They share one engine, so the same settings give the same values everywhere:

- **Command line** — `uv run filter-calc <category> …`, best for scripts and repeatable designs.
- **Interactive wizard** — `uv run filter-calc` with no arguments, a guided terminal form.
- **Web UI** — `uv run filter-calc web`, a page in your browser on this computer (needs the optional web dependencies: `uv sync --extra web` once).

## Command Line

A table command (the default format) prints a short summary: the design, its buildability
verdict, the circuit, and a parts list with each part's calculated value and the part to use.
Add `--detail full` for the full report, with every check, assumption, selection rule and part
detail. See
[Summary and Full Report](user-guide.md#summary-and-full-report), and
[Sample Output](sample-output.md#low-pass-table) for both.

### Low-Pass Filter (Pi/T Topology)

```bash
# 5th-order Butterworth Pi at 10 MHz
uv run filter-calc lowpass butterworth pi 10MHz -n 5

# Short form
uv run filter-calc lp bw pi 10MHz -n 5
```

### High-Pass Filter (Pi/T Topology)

```bash
# 5th-order Chebyshev T at 14 MHz with 0.5 dB ripple
uv run filter-calc highpass chebyshev t 14MHz -n 5 -r 0.5

# Short form
uv run filter-calc hp ch t 14MHz -r 0.5

# Pi topology
uv run filter-calc hp ch pi 14MHz -r 0.5
```

### Band-Pass Filter (Coupled Resonators)

```bash
# 20m amateur band (14.0-14.35 MHz)
uv run filter-calc bandpass butterworth top -f 14.175MHz -b 350kHz

# Alternative: give the lower and upper -3 dB edges directly
uv run filter-calc bp bw top --fl 14MHz --fh 14.35MHz
```

With `--fl` / `--fh`, the calculator uses the geometric center internally. Reported
edges are reconstructed from that center and bandwidth and agree with the requested
values to floating-point precision.

Every band-pass result includes a **Response Check** line (`response_validation_status` in
JSON). Read it and any warnings before treating a design as ready to build.

### U.S. Amateur Band Presets

```bash
# Low-pass that keeps the 2 m band plus a 10% margin each side within its 0.1 dB ripple
uv run filter-calc lp ch pi --band 2m -n 5 -r 0.1

# High-pass for 40 m: the band plus margin loses at most 0.5 dB
uv run filter-calc hp bw t --band 40m

# Band-pass for 80 m
uv run filter-calc bp ch top --band 80m -n 3 -r 0.1

# Band-pass for 2 m: its couplers between resonators are below 1 pF
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1
```

`--band` replaces the frequency options and sets the frequencies itself. A band-pass preset
prints a **Mask Check** line and a **Shape Check** line instead of the Response Check line.
The `80m` band-pass above prints `Mask met`, and its Shape Check names the checks it misses at
about 24% fractional bandwidth, each with its figure and limit:

```text
Mask Check:          Mask met
Shape Check:         Passband shape not confirmed: shape error 0.51 dB (limit 0.30 dB)
                     Passband ripple not confirmed: ripple 0.46 dB (limit 0.30 dB, the requested
                     0.1 dB plus 0.2 dB)
```

See [Band Presets](user-guide-presets-and-verdict.md#band-presets) for the presets, the rules, and what "mask met,
shape not confirmed" means for a design.

The `2m` band-pass needs 0.661 pF couplers between resonators, so by default each is built as a
capacitor T: two equal 4.7 pF arms and 24 pF to ground, all catalogued parts. Its verdict reports
their worst case, 13.3%, against the 10% coupler limit. `--coupler-parts direct` (**Coupler
parts** in the wizard and web UI) builds each as one capacitor or a parallel pair instead, below
1 pF only with `--allow-sub-pf`; see
[Couplers between resonators](user-guide-bandpass.md#couplers-between-resonators).

### A Narrow 70 cm Band-Pass

```bash
# 430-440 MHz: a series end capacitor would be below 1 pF, so both ends are tapped
uv run filter-calc bp ch top --fl 430MHz --fh 440MHz -n 3 -r 0.1

# The same filter with a series capacitor at each end, for comparison
uv run filter-calc bp ch top --fl 430MHz --fh 440MHz -n 3 -r 0.1 --end-coupling series
```

With series ends this filter needs 934.13 fF end capacitors, which get no part, so its verdict
is "Cannot be built with catalogued parts". By default (`--end-coupling auto`, **End coupling**
Auto in the wizard and web UI) each end is tapped instead: the full report's header line
`End Coupling:` says `Tapped capacitors at both ends`, and each port connects to a tap between Ce_in1
(4.17 pF, to the end resonator) and Ce_in2 (27.99 pF, to ground). The chosen pair, 3.30 pF and 22.00 pF, sets the
external Q to within 27.0%, which the verdict reports against the 20% end limit. Tapping changes
the calculated design, so every output shows it, values only and the calculated-values SPICE
deck included; see [End coupling](user-guide-bandpass.md#end-coupling).

### Adjustable Couplers and Ends

```bash
# 2 m: each coupler between resonators is a capacitor T with a trimmer to ground
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1 --coupler-parts adjustable-tee

# 70 cm: tapped ends, each part to ground with a trimmer
uv run filter-calc bp ch top --band 70cm -n 3 -r 0.1 --end-coupling adjustable-tapped
```

A fixed coupler or end spreads with its parts' tolerances: the default 2 m band-pass reports its
capacitor-T couplers at up to 13.3% against the 10% coupler limit, and its verdict offers the
adjustable T. With `--coupler-parts adjustable-tee` (**Coupler parts**: Adjustable capacitor T)
each coupler is two 2.00 pF arms and a trimmer to ground that alignment sets, at the cost of one
more trimmer per coupler. `--end-coupling adjustable-tapped` (**End coupling**: Adjustable
tapped capacitors) uses the tapped design and puts a trimmer in each end's part to ground, two
more trimmers. The full report's (`--detail full`) **Adjustable Coupling** section lists each
trimmer; see
[Adjustable coupling](user-guide-bandpass.md#adjustable-coupling) and
[aligning adjustable couplers and ends](tips-and-best-practices.md#aligning-adjustable-couplers-and-ends).

### Simulate the Built Filter

```bash
# Simulate the chosen parts (standard capacitor values and inductor
# suggestions) with part losses (Q), across the tolerance cases plus two extra
# random tolerance cases. Each capacitor varies by its own tolerance; the
# inductors by 10% here.
uv run filter-calc lp bw pi 10MHz --sim-build \
  --inductor-q 100 --capacitor-q 500 \
  --ind-tolerance 10 \
  --samples 2 --seed 73 --format json

# Export the same chosen parts as a generic SPICE deck.
uv run filter-calc lp bw pi 10MHz --format spice \
  --spice-realization nominal-build

# A 2 m band-pass whose suggested coils take their maker's stated minimum Q.
uv run filter-calc bp ch top --band 2m -n 3 -r 0.1 -e E24 --sim-build --inductor-q stated

# A low-pass whose build meets every check the calculator runs.
uv run filter-calc lp ch pi 30MHz -n 5 -r 0.1 -e E24 --sim-build
```

`--inductor-q` takes a number, or `stated` (**Inductor Q from** in the wizard and web UI):
each chip inductor or air-core coil the build uses then gets its maker's stated minimum Q, here
the 1812SMS-56NGLC air coil's 100 at 150 MHz, applied at the 146 MHz center. A toroid winding,
whose maker states no Q, stays lossless.

Every band-pass full report (`--detail full`) also gives the **Resonator Qu needed** for 1, 2
and 3 dB of added loss at f₀ (420, 209 and 139 for this design) and the loss with each
suggested coil at its stated Q (4.14 dB here), and the verdict holds the loss against a 1.5 dB
limit. With `stated` the
build's own loss decides: its verdict reports 4.52 dB in the case with every part at the low end
of its tolerance, and also that the 2 m band falls more than 0.1 dB below the peak in every
built case. With the build simulation the verdict judges every tolerance case: how far the
passband moves (at most 10% of the bandwidth, or of a ladder's calculated −3 dB cutoff), a
single passband, trimmers within their range and a preset's band. The 30 MHz low-pass meets
every check, so its verdict reads `Can be built with catalogued parts; every check the
calculator runs passed`. See
[Loss and resonator Q](user-guide-bandpass.md#loss-and-resonator-q) and
[Build simulation lines](user-guide-presets-and-verdict.md#build-simulation-lines).

The build simulation is a circuit simulation, not a measurement, a guaranteed worst case,
a yield prediction, or a substitute for a VNA check, and the verdict's limits are advisory,
not a yield promise.

## Interactive Wizard

```bash
uv run filter-calc
```

Running with no arguments starts the interactive wizard: choose a filter, fill in its form,
choose the output, and read the result. It offers the same options, labels, and defaults as the
web UI. An option that cannot apply to the chosen output is disabled, with the reason under it.

## Web UI

```bash
uv sync --extra web
uv run filter-calc web [--port <port>]
```

Open the printed address (default `http://127.0.0.1:8765/`), pick a tab, and select
**Design filter**. The result is the CLI's own text for the same settings, with an optional
response graph and download buttons; downloads use the inputs of the result shown. See the
[user guide](user-guide-wizard-and-web.md#web-ui) for how each field maps to a CLI flag.

For a web build simulation, use 0–1,000 extra random tolerance cases and 51–2,001 frequency
points (default 601), with cases × points no greater than 500,000. The server validates those
limits before starting the calculation. Reduce either value when a web build is refused, or
use the command line or wizard for the larger offline limits.

## Common Options

| Option | Description |
|--------|-------------|
| `-f`, `--frequency`, `--freq` | Cutoff or center frequency, as a flag instead of the positional argument |
| `--band` | U.S. amateur band preset (`160m` … `70cm`) instead of the frequency options |
| `-n` | Order (LP/HP) or number of resonators (band-pass), 2-9 |
| `-z` | Source and load impedance (default: 50 Ω) |
| `-r` | Chebyshev ripple in dB |
| `--plot` | Add a text plot of the frequency response to the table |
| `--format json` | Output as JSON |
| `--detail full` | The table's full report instead of its summary: every check, assumption, rule and part detail |
| `-e E96` | Choose capacitors from the E96 standard values (96 per decade) |
| `--no-match` | Show only calculated capacitor values; do not choose standard values |
| `--allow-sub-pf` | Also choose capacitors below 1 pF, from the sourced 0.5–0.9 pF fine steps (none below 0.5 pF) |
| `--inductor-suggestions` | Inductor suggestions in the table: `best` (default), `full`, `compact`, or `none` (left out of every output) |
| `--sim-build` | Build simulation: the ideal values compared with the chosen parts, across tolerance cases |
| `--format spice` | Export a generic SPICE deck (chosen parts by default, or `--spice-realization exact`, also spelled `calculated`) |

E12/E24/E96 set how many standard values there are per decade, not the part tolerance.
Enter capacitor and inductor tolerances separately for the build simulation. In the wizard
and web UI, **Allow capacitors below 1 pF** is the same as `--allow-sub-pf`.

## Response Type Aliases

| Alias | Full Name |
|-------|-----------|
| `bw`, `b` | Butterworth |
| `ch`, `c` | Chebyshev |
| `bs` | Bessel |

## Frequency Formats

All equivalent:
```
10MHz  10M  10000000  10e6  10000k  10000kHz
```
