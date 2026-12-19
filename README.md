# RF Filter Calculator

Calculates LC filter component values for RF engineers and amateur radio operators. There are three ways to use it, all backed by the same engine and producing the same results:

| Interface | Start it with | Best for |
|---|---|---|
| Command line | `uv run filter-calc lowpass …` | Scripting, repeatable designs, machine-readable output |
| Interactive wizard (terminal) | `uv run filter-calc` | Guided design without remembering flags |
| Web UI (browser, this computer only) | `uv run filter-calc web` | Point-and-click design with a response graph and downloads; needs the optional `web` dependencies |

## Features

- **Filter Types**: Low-pass (Pi/T topology), High-pass (Pi/T topology), Band-pass (coupled resonators, top-coupled through series capacitors, checked by circuit simulation)
- **Response Types**: Butterworth, Chebyshev (any ripple in (0, 3] dB), Bessel. Chebyshev LP/HP cutoff is the ripple-band edge (ARRL/Elsie/Zverev convention), not the −3 dB point; band-pass `bw` is the true −3 dB bandwidth
- **U.S. Amateur Band Presets**: `--band 160m` … `--band 70cm` (FCC Part 97 band edges) sets the frequencies so the band plus 10% of its width on each side (the mask) loses at most the ripple (Chebyshev) or 0.5 dB (Butterworth, Bessel) in the calculated design; band-pass results report a mask check and a shape check separately ([Band Presets](docs/user-guide-presets-and-verdict.md#band-presets))
- **Standard Capacitor Values**: E12/E24/E96 sets how many standard values there are per decade, not the part tolerance. Each capacitor gets the single part or parallel pair whose worst case is closest to the calculated value: each part at either end of its tolerance, plus an assumed stray (default 0.2 pF) across a pair; a pair only if it is at least 0.5 percentage points closer. Tolerances come from a sourced C0G series (Murata GRM1885C1H…A01, standard or tight grade, see [docs/component-data-sources.md](docs/component-data-sources.md)); a value that series does not make keeps the nominal rule and is labelled "tolerance not sourced". Below 1 pF no part is chosen automatically (a band-pass coupler between resonators is built as a capacitor T instead, and a band-pass end is tapped) unless you turn on `--allow-sub-pf` (**Allow capacitors below 1 pF** in the wizard and web UI), which chooses from the sourced 0.5–0.9 pF fine steps; below 0.5 pF no part is ever chosen, and a value without a sourced part varies by at least its grade's floor (±0.1 pF below 1 pF on the standard grade)
- **End Coupling**: Band-pass external Q is set by a series capacitor at each end (Ce_in/Ce_out) or, by default where that capacitor would be below 1 pF, by a tapped capacitor divider: the port connects to a tap between a part to the end resonator (Ce_in1) and a part to ground (Ce_in2), which changes the calculated design (`--end-coupling auto|series|tapped|adjustable-tapped`, **End coupling** in the wizard and web UI). A tapped end is built from a catalogued pair chosen for its external Q, and the verdict reports any end whose external Q worst case is above the 20% end limit ([End coupling](docs/user-guide-bandpass.md#end-coupling))
- **Capacitor-T Couplers**: a band-pass coupler between resonators below 1 pF is built by default as a capacitor T, two equal arms and a part to ground, each a catalogued part of 1 pF or more (`--coupler-parts auto|direct|tee|adjustable-tee`, **Coupler parts** in the wizard and web UI). The couplers of a design are chosen together so that every tank keeps a trimmer fit, and the verdict reports any coupler whose worst case is above the 10% coupler limit ([Couplers between resonators](docs/user-guide-bandpass.md#couplers-between-resonators))
- **Adjustable Coupling**: `--coupler-parts adjustable-tee` puts a trimmer in each capacitor T's part to ground, and `--end-coupling adjustable-tapped` one in each tapped end's part to ground, so alignment sets the coupling and the input and output loading instead of the parts' tolerances; the verdict offers either one when its limit is missed and a trimmer fits. The build simulation sets these trimmers, then tunes the tanks, in one ideal pass ([Adjustable coupling](docs/user-guide-bandpass.md#adjustable-coupling), [alignment guide](docs/tips-and-best-practices.md#aligning-adjustable-couplers-and-ends))
- **Band-Pass Coupling Advice and Tank Trimmers**: when a coupling capacitor has no catalogued part of 1 pF or more that fits beside its tanks, the output advises a tank inductance whose rerun gives every coupling capacitor such parts and has a qualifying inductor suggestion (for example `--tank-inductance 21nH` for a 2 m filter with `--coupler-parts direct`); the full report also names the part the rerun's build uses for its tanks. Each tank is sized as a fixed standard part plus a sourced trimmer (Vishay, Exxelia, Suntan, Knowles) whose range, under its stated series inductance, covers every part at either end of its tolerance; the build simulation and chosen-parts SPICE deck tune each trimmer, and the full report gives the tolerance cases both untuned and retuned (the summary retuned)
- **Checked Band-Pass Design**: Each top-coupled design places both −3 dB edges where requested, and a response check simulates the circuit to confirm the passband, outer edges, passband shape, ripple, and points just outside the passband. Rejection farther out is not checked; the attenuation at 2×f₀ and 3×f₀ and the Cohn loss estimates are reported separately
- **Buildability Verdict**: Every table, JSON and CSV result carries one headline saying whether the filter can be built from catalogued (sourced) parts, then each cause and missed limit, and each check that did not run (with how to run it) and assumption (the table's summary counts these two; its full report lists them): the table right after its header, JSON as its last key (`buildability`), CSV in three trailing columns. For example `Verdict: Cannot be built with catalogued parts` with `Because: no catalogued part for Cs12, Cs23: no part is chosen below 1 pF` ([Buildability Verdict](docs/user-guide-presets-and-verdict.md#buildability-verdict)). "Catalogued" is not a statement of availability, and the limits are advisory
- **Build Simulation**: `--sim-build` simulates the filter with the chosen parts (standard capacitor values and inductor suggestions), optional part losses (Q), and tolerance cases plus repeatable extra random cases. Measurements include the exact requested band edges and say when a value did not converge or the response is above −3 dB in separate ranges
- **Generic SPICE Export**: decks with the calculated values (`exact`, or `calculated`) or the chosen parts (`nominal-build`, or `chosen-parts`) use the same named circuit as the build simulation; band-pass decks map SPICE names to table names in a `* names:` comment
- **Inductor Suggestions**: Each inductor lists a buildable part of each kind, in the order toroid winding, air-core coil, chip inductor, with an error budget; a kind with no part says why (JSON lists every kind; the table shows the part the build uses, and every kind with `--inductor-suggestions full`). Toroid windings are limited to cores with primary-source data (currently T25-6, T50-2, and T68-2) that are rated for the frequency, reach the inductance within the A_L tolerance using whole turns, and fit the winding; RF Q, SRF, core loss, saturation, heating, and power handling are not checked. Chip inductors (Coilcraft 0603CS and 1008CS, Murata LQW18AN/LQW15AN, 1.3 nH to 8.2 µH) and catalog air-core coils (Coilcraft Micro, Mini, Midi and Maxi Spring, 1.65–538 nH) come from a sourced catalog: each is checked, from its guaranteed tolerance (in percent or, for the smallest chips, in nH) and minimum SRF, for SRF drift within ±5% and a worst case within ±10% of the target over the design's frequencies, and the build simulation and SPICE deck include its self-capacitance. VHF toroids and hand-wound air coils are not offered, because no published data lets their self-resonance be checked ([docs/component-data-sources.md](docs/component-data-sources.md))
- **Summary and Full Report**: The table prints a short summary by default: the design, its verdict, the circuit, and one row per part with its calculated value and the part to use. `--detail full` (a closed **Full report** section on the web page, `F` in the wizard) prints the full report, with every check, assumption, selection rule and part detail ([Summary and Full Report](docs/user-guide.md#summary-and-full-report))
- **ASCII Plots**: Visualize the frequency response (LP/HP ideal transfer function, BP simulated circuit)
- **Multiple Outputs**: Table, JSON, CSV, generic SPICE, and standalone response-data exports
- **Interactive Wizard**: Guided terminal (TUI) design mode with the same options, labels, defaults, and order as the web UI
- **Web UI**: A local browser page with the same designs, the CLI's own output text, an SVG response graph, and downloads identical to the CLI's files
- **Aligned interfaces**: In the wizard and the web UI, an option that cannot apply to the chosen output is disabled with a one-line reason, using the same rule the command line enforces
- **Root --version Support**: `filter-calc --version` prints the installed version and exits

## Installation

Requires Python 3.11+ and [uv](https://docs.astral.sh/uv/). Python 3.11 through 3.14 are supported. Each Python release stays supported until it reaches end of life, and a new release is added once the project's dependencies support it (see [Supported Python Versions](docs/code-standards.md#supported-python-versions)). If your system Python is older, uv downloads a supported one automatically.

Install uv if you don't have it:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
# or: brew install uv
```

Then set up the project:
```bash
git clone https://github.com/EmDecay/rf-filter-calculator.git
cd rf-filter-calculator
uv sync
```

For development (includes pytest and ruff):
```bash
uv sync --group dev
```

For the browser UI, add the optional `web` dependencies (FastAPI, uvicorn, Jinja2):
```bash
uv sync --extra web                  # add --group dev for development
```

For an installed package, the same extra is `pip install "rf-filter-calculator[web]"`.

To install a [release](https://github.com/EmDecay/rf-filter-calculator/releases) as the
`filter-calc` command, without a clone (leave out `[web]` if you do not need the web UI):
```bash
uv tool install "rf-filter-calculator[web] @ git+https://github.com/EmDecay/rf-filter-calculator@v3.1.0"
```

## Quick Start

### Command line

```bash
# 5th-order Butterworth lowpass Pi at 10 MHz
uv run filter-calc lowpass butterworth pi 10MHz -n 5

# Lowpass T topology
uv run filter-calc lowpass butterworth t 10MHz -n 5

# Chebyshev highpass T at 14 MHz with 0.5 dB ripple
uv run filter-calc highpass chebyshev t 14MHz -r 0.5

# Highpass Pi topology via the -T flag
uv run filter-calc highpass chebyshev -T pi -f 14MHz -r 0.5

# Bandpass for 20m amateur band (14.0-14.35 MHz)
uv run filter-calc bandpass butterworth top -f 14.175MHz -b 350kHz

# U.S. amateur band presets: the frequencies come from the band
uv run filter-calc lp ch pi --band 2m -n 5 -r 0.1
uv run filter-calc hp bw t --band 40m
uv run filter-calc bp ch top --band 80m -n 3 -r 0.1

# The full report instead of the summary
uv run filter-calc bp bw top --band 40m --detail full
```

A table command (the default format) prints a short summary: the design, its buildability
verdict, the circuit, and a parts list naming each part to use. `--detail full`, as in the last
example, prints the full report, with every check, assumption, selection rule and part detail;
see [Summary and Full Report](docs/user-guide.md#summary-and-full-report).

### Interactive wizard

```bash
uv run filter-calc
```

Running with no arguments opens the terminal wizard: pick a filter category, fill in the form, choose output options, and read the result. See [Interactive Wizard](#interactive-wizard) below.

### Web UI

```bash
uv sync --extra web        # once: installs the optional web dependencies
uv run filter-calc web     # then open http://127.0.0.1:8765/ in your browser
```

Pick a tab (Low-pass, High-pass, Band-pass), adjust the form, and select **Design filter**. Press `Ctrl+C` in the terminal to stop the server. See [Web UI](#web-ui) below.

### Running without `uv run`

The `uv sync` command creates a virtual environment in `.venv/` at the project root. If you activate that virtual environment in your shell, you can run `./filter-calc.py` directly instead of prefixing every command with `uv run`:

```bash
# Activate the virtual environment
source .venv/bin/activate    # macOS/Linux (bash/zsh)
source .venv/bin/activate.fish  # Fish shell
.venv\Scripts\activate       # Windows

# Now you can run the script directly
./filter-calc.py lowpass butterworth pi 10MHz -n 5
./filter-calc.py            # wizard
./filter-calc.py web        # web UI (needs the optional web dependencies)

# When you're done, deactivate the virtual environment
deactivate
```

## Command-Line Usage

### Low-Pass Filter

```bash
uv run filter-calc lowpass <FILTER_TYPE> <TOPOLOGY> <FREQUENCY> [options]
uv run filter-calc lp <FILTER_TYPE> -T pi|t -f <FREQUENCY> [options]
```

**Example:**
```bash
uv run filter-calc lp bw pi 7.1MHz -n 5 --plot
```

See [sample output](docs/sample-output.md) for current table, JSON, build-simulation, and SPICE examples.

### High-Pass Filter

```bash
uv run filter-calc highpass <FILTER_TYPE> <TOPOLOGY> <FREQUENCY> [options]
uv run filter-calc hp <FILTER_TYPE> -T pi|t -f <FREQUENCY> [options]
```

### Band-Pass Filter (Coupled Resonators)

```bash
uv run filter-calc bandpass <FILTER_TYPE> <COUPLING> [options]
uv run filter-calc bp <FILTER_TYPE> <COUPLING> [options]
```

**Frequency specification:**
```bash
# Method 1: Center frequency + bandwidth
uv run filter-calc bp bw top -f 14.175MHz -b 350kHz

# Method 2: Lower and upper -3 dB edges
uv run filter-calc bp bw top --fl 14MHz --fh 14.35MHz
```

When using `--fl` and `--fh`, the calculator designs around the geometric center
`f₀ = √(f_low × f_high)`. The reported edges are reconstructed from that center and
bandwidth and agree with the requested values to floating-point precision.

**Coupling:**
- `top` / `t` — series capacitors (Cs12/Cs23 between resonators; the only supported type). The external Q comes from the ends: series capacitors Ce_in/Ce_out or tapped capacitors, set by `--end-coupling`

### Options

| Option | Description |
|--------|-------------|
| `-T, --topology` | Topology: `pi` (shunt first) or `t` (series first) (required for lowpass/highpass, positionally or as a flag) |
| `--type` | Response type: butterworth, chebyshev, bessel (or bw/ch/bs aliases) |
| `-n, --components` | LP/HP order: the number of inductors and capacitors (2–9, default: 3; Chebyshev needs an odd order) |
| `-n, --resonators` | Band-pass number of resonators (2–9, default: 3; Chebyshev needs an odd number) |
| `-f, --frequency, --freq` | LP/HP cutoff frequency (the −3 dB point for Butterworth and Bessel, the ripple-band edge for Chebyshev); band-pass center frequency (or use `--fl`/`--fh`). Both spellings work on every subcommand |
| `-c, --coupling` | Band-pass coupling `top` (alias `t`), as a flag instead of the positional argument |
| `-z, --impedance` | Source and load impedance in ohms (default: 50; accepts 50, 50ohm, 1k, 1M; `m` also means mega) |
| `-r, --ripple` | Chebyshev passband ripple in dB, 0 < r ≤ 3.0 (default: 0.5; warns if used with non-Chebyshev) |
| `-b, --bandwidth` | Band-pass bandwidth between the −3 dB edges (or use `--fl`/`--fh` for the edges) |
| `--band` | U.S. amateur band preset, `160m` to `70cm` ([list](docs/user-guide-presets-and-verdict.md#band-presets)), instead of every frequency option; it no longer abbreviates `--bandwidth` |
| `-e, --eseries` | Standard capacitor values to choose from: E12, E24, E96 (default: E24) |
| `--no-match` | Show only calculated capacitor values; do not choose standard values |
| `--allow-sub-pf` | Also choose capacitors below 1 pF, from the sourced 0.5–0.9 pF fine steps; none below 0.5 pF (table, CSV, JSON, `--sim-build`, and the `nominal-build` SPICE deck); needs an E-series |
| `--capacitor-grade` | Tolerance grade of the standard capacitors: `standard` (default; the manufacturer's standard codes) or `tight` (one step tighter below 1000 pF; from 1000 pF both are ±5%); `tight` needs an E-series (`standard` is what leaving the option out means, so it is never refused) |
| `--capacitor-tolerance` (alias `--cap-tolerance`) | Capacitor tolerance override in ± percent, 0 to under 100: each part uses the larger of this and its grade's tolerance (default: the grade's); a value the sourced table does not list uses it instead of the assumed 5% |
| `--stray-capacitance` | Assumed stray across the second part of a parallel pair, and from a capacitor T's junction to ground, e.g. `0.2pF`; 0 to 10 pF (default: 0.2pF, an assumption) |
| `--coupler-parts` | Band-pass: how each coupler between resonators is built: `auto` (default; a capacitor T below 1 pF, the direct part otherwise), `direct` (one capacitor or a parallel pair), `tee` (always a capacitor T), or `adjustable-tee` (always a capacitor T whose part to ground includes a trimmer that alignment sets; one more trimmer per coupler); end couplers are not affected; like the other capacitor choices every choice but `auto` needs an E-series (`auto` is what leaving the flag out means, so it is never refused) |
| `--raw` | Unrounded values in farads and henries (scientific notation) |
| `-q, --quiet` | Print only the component values, one per line |
| `--format` | Output format: table, json, csv, spice (default: table) |
| `--detail` | How much the table shows: `summary` (default; the design, its verdict, the topology and every part to use) or `full` (the whole report: every check, assumption, rule and part detail) |
| `--plot` | Add a text plot of the frequency response to the table |
| `--plot-data` | Print only the frequency response, as json or csv |
| `--explain` | Print a short description of the response type and exit |
| `--inductor-suggestions` | Inductor suggestions in the table: `best` (default; the part the build uses), `full` (up to three per kind, and why a kind has none), `compact` (the best on one line), or `none` (left out of every output; the build and SPICE use the calculated inductances). JSON lists up to three per kind and CSV the best |
| `--sim-build` | Build simulation: simulate the filter with the chosen parts at nominal values and across tolerance cases, with optional part losses (Q) |
| `--inductor-tolerance` (alias `--ind-tolerance`) | ± percent tolerance of every inductor in `--sim-build` (default: each chip inductor's or air-core coil's own guaranteed tolerance, and 10 for toroid windings and calculated values); capacitors use their own tolerances (see `--capacitor-grade`) |
| `--inductor-q`, `--capacitor-q` | Part losses (Q) for `--sim-build` or the `nominal-build` SPICE deck; `--inductor-q stated` gives each chip inductor or air-core coil the build uses its maker's stated minimum Q (a toroid winding stays lossless) |
| `--loss-reference-frequency` | Frequency at which the Q values apply (default: cutoff or center frequency); needs a Q option |
| `--source-resistance`, `--load-resistance` | Simulation source and load resistance; component values are still designed for equal source and load impedance |
| `--sample-count` (alias `--samples`), `--seed`, `--analysis-points` | Extra random tolerance cases, their random seed, and the number of frequency points; measurements are refined automatically |
| `--build-inductors` | What `--sim-build` and the `nominal-build` SPICE deck use for each inductor: `auto` (default; the first suggestion in the order toroid, air coil, chip), `toroid`, `air-coil`, `chip`, or `calculated`. An inductor with no suggestion of the chosen kind uses its calculated value, and the output says why. `auto`, and `calculated` without a build or chosen-parts deck, are what leaving the option out gives, so they are never refused |
| `--spice-realization` | Values in the `--format spice` deck: `exact` or `calculated` (calculated values, lossless), or `nominal-build` or `chosen-parts` (chosen parts; default) |
| `--qu` | Band-pass resonator Qu (inductor and capacitor losses together), for the loss estimate and the build simulation |
| `--ql`, `--qc` | Band-pass resonator inductor Q and resonator capacitor Q; combined as `1/Qu = 1/(inductor Q) + 1/(capacitor Q)` |
| `--resonator-impedance`, `--resonator-inductance` (aliases `--tank-impedance`, `--tank-inductance`) | Resonator (L–C tank) impedance `sqrt(L/C)` or inductance, independent of the source and load impedance |
| `--end-coupling` | Band-pass: how the source and load connect to the end resonators: `auto` (default; tapped where the series capacitor would be below 1 pF), `series` (one capacitor per end), `tapped` (a capacitor to the end resonator and one to ground at a tap), or `adjustable-tapped` (the tapped design, with a trimmer that alignment sets in each part to ground; two more trimmers); changes the calculated design, so every output uses it; refused with `--explain` |
| `--version` | Root option: `filter-calc --version` |
| `--host`, `--port` | `web` subcommand only: bind address (default `127.0.0.1`) and port (default `8765`) |

## Interactive Wizard

```bash
uv run filter-calc          # default when no arguments given
uv run filter-calc wizard   # explicit subcommand (alias: w)
```

Running with no arguments starts a Textual TUI wizard with screen-based navigation:

1. **Welcome Screen** - Choose a filter (low-pass, high-pass, band-pass)
2. **Filter Configuration** - Set response, topology or coupling, frequency (or a **Band preset**), impedance, and order (low-pass, high-pass) or number of resonators (band-pass). Band-pass takes the center and width or the two −3 dB band edges, the **End coupling**, plus optional resonator size and resonator Q (Qu, or resonator inductor Q and capacitor Q)
3. **Output options** - Format (Table, Values only, JSON, CSV), standard capacitor values (and **Allow capacitors below 1 pF**), inductor suggestions (Best, detailed; Up to 3 per kind, detailed; Best, one line; None), text plot and raw units, a response data file, and the optional build simulation (including **Inductors in the build**). An option that cannot apply to the chosen format is disabled with the reason under it
4. **Results** - View the calculation (a table opens on its summary; `F` or **Full report** shows the full report) and save it; the component file and an optional response-data file are chosen separately

**Keyboard shortcuts:**
- `Tab` / `Shift+Tab` - Navigate between fields
- `Enter` - Submit / select
- `Escape` - Go back to previous screen
- `F` - On the results screen, switch a table between its summary and its full report
- `Ctrl+C` - Quit

Fields start at the CLI defaults; a blank frequency field uses the value its label names (for example `blank = 10MHz`). Enter moves to the next control and Space ticks a box.

## Web UI

The web UI needs the optional `web` dependencies (`uv sync --extra web`, or `pip install "rf-filter-calculator[web]"` for an installed package). Start it with:

```bash
uv run filter-calc web [--host <address>] [--port <port>]
```

It prints its address (by default `http://127.0.0.1:8765/`) and serves until you press `Ctrl+C`. Without the dependencies, it exits with a message saying how to install them.

**What the page offers:**
- A tab for each filter category and a form whose fields match the command-line flags (see the [field-to-flag table](docs/user-guide-wizard-and-web.md#web-ui)).
- A result panel showing exactly the text the command line prints for the same settings, with a **Copy** button, and for a table a closed **Full report** section with what `--detail full` prints.
- An optional **response graph**, drawn from the same frequency data as `--plot-data`.
- **Downloads**: Design (JSON), Components (CSV), SPICE – calculated values, SPICE – chosen parts, and response data (JSON or CSV), each identical to the matching command-line output.
- The **Allow capacitors below 1 pF** option and the optional build simulation (**Simulate the
  built filter**). Before a web build starts, its extra random cases are limited to 0–1,000,
  its frequency points to 51–2,001 (default 601), and their product to 500,000. The command
  line and wizard retain the larger offline limits. A calculation that runs longer than 180
  seconds is stopped.
- The same options, labels, defaults, and order as the wizard. An option that cannot apply to the chosen format is disabled with the reason under it, and downloads use the inputs of the result shown; a notice says when the form has changed since.

**Local by design.** The web UI is meant for use on your own computer. It listens only on the loopback address unless you pass `--host`, warns when you do, and has no login. It accepts form submissions only from its own page, so other websites you visit cannot make your browser use it. Only use `--host 0.0.0.0` on a network you trust.

## Response Type Aliases

| Alias | Response Type |
|-------|-------------|
| `bw`, `b` | Butterworth |
| `ch`, `c` | Chebyshev |
| `bs` | Bessel |

## Frequency Input Formats

These formats work on the command line, in the wizard, and in the web form. All of these are equivalent (case-insensitive):
```
10MHz  10M  10mhz  10m  10000000  10e6  10000k  10000kHz
```

Supported suffixes: `GHz`, `MHz`, `kHz`, `Hz`, `G`, `M`, `k`

**Note:** Frequency and impedance must be positive values. Zero or negative values raise a validation error.

## Output Formats

The web UI offers the same formats as download buttons; each download is identical to the command shown here.

**JSON:**
```bash
uv run filter-calc lp bw pi 10MHz --format json
```

**CSV:**
```bash
uv run filter-calc lp bw pi 10MHz --format csv > components.csv
```

**Frequency Response Data:**
```bash
uv run filter-calc lp bw pi 10MHz --plot-data json > response.json
uv run filter-calc lp bw pi 10MHz --plot-data csv > response.csv
```

**Build simulation:**
```bash
uv run filter-calc lp bw pi 10MHz --sim-build --inductor-q 100 \
  --capacitor-q 500 --sample-count 100 --seed 73 --format json > build.json
```

The tolerance cases (all parts low, all high, each part low and high alone, plus the extra random cases) show spread; they are not a guaranteed worst case, a production-yield estimate, or a measurement.

**SPICE deck:**
```bash
uv run filter-calc bp bw top -f 14.175MHz -b 350kHz \
  --format spice --spice-realization nominal-build --qu 200 > filter.cir
```

The deck prints load-node voltage. Its comment gives the transducer-gain expression; the printed voltage is not itself gain in dB. `--spice-realization nominal-build` (the default) uses the chosen parts and lists each one in a `* part used:` comment; a parallel pair also gets its assumed stray as a capacitor named `CSTRAY_<part>` across the same terminals. `exact` uses the calculated values without losses. `chosen-parts` and `calculated` are the same choices under the names the web UI uses.

## Release Notes

### Worst-case capacitor choice and inductor suggestions (v3.0.0)

Version 3.0.0 is a breaking release. It chooses each standard capacitor by its worst case within a sourced tolerance (`--capacitor-grade`, `--capacitor-tolerance`, `--stray-capacitance`), and it replaces the toroid-only options with generic inductor suggestions: `--inductor-suggestions` replaces `--no-toroids`, `--toroid-full`, and `--toroid-compact`, and `--build-inductors` replaces `--no-toroid-build`. The deprecated `--sim-matched` is removed; use `--sim-build`. Old names have no aliases. It also adds sourced chip inductor suggestions for VHF/UHF designs (to about 450 MHz), with their self-capacitance in the build simulation and SPICE. For HF designs the inductor change alters labels only, except where a chip inductor now qualifies for an inductor that had no toroid. It adds U.S. amateur band presets (`--band`, **Band preset** in the wizard and web UI); `--band` no longer abbreviates `--bandwidth`. A band-pass coupler between resonators below 1 pF is now built as a capacitor T of catalogued parts (`--coupler-parts`, **Coupler parts**; `direct` keeps the single part or pair), so many VHF band-pass designs whose couplers had no part now get catalogued ones, and the verdict judges every coupler between resonators against a 10% coupler limit. A band-pass end whose series capacitor would be below 1 pF is now tapped by default, which changes that design's calculated values (`--end-coupling series` keeps the series design), and the verdict judges every end with parts against a 20% end limit. Opt-in adjustable couplers and ends (`--coupler-parts adjustable-tee`, `--end-coupling adjustable-tapped`) add trimmers that alignment sets. A band-pass table now gives the resonator Qu needed for 1, 2 and 3 dB of added loss and the loss with each suggested coil at its stated minimum Q, and the verdict holds band-pass loss against a 1.5 dB limit; `--inductor-q stated` builds with those stated Q values. With `--sim-build` the verdict now judges every tolerance case (how far the passband moves, a single passband, trimmer range, a preset's band), so a build can reach its last headline. The extra random tolerance cases are now drawn per part, so a given `--seed` gives different cases than before. See [Migrating from 2.x](docs/user-guide.md#migrating-from-2x) and [docs/project-changelog.md](docs/project-changelog.md).

### Plain-language output and aligned interfaces (v2.3.0)

Version 2.3.0 rewrites help, error messages, table output, and the wizard and web labels in plain wording (for example "build simulation", "chosen parts", "toroid winding suggestions"). The new `--allow-sub-pf` option (**Allow capacitors below 1 pF** in the wizard and web UI) lets the calculator choose capacitors below 1 pF. The wizard and web UI now offer the same options with the same labels, defaults, and order, and disable an option that cannot apply instead of ignoring or refusing it. On the command line, `--frequency` and `--freq` work on every subcommand, `--spice-realization` also accepts `calculated` and `chosen-parts`, and every bad `-n` gets the same "Number of … must be from 2 to 9" error (exit status 1). No JSON key, CSV column, flag, or choice value was removed or renamed; numeric results are unchanged. See [docs/project-changelog-2.x.md](docs/project-changelog-2.x.md).

### Web UI and shared design service (v2.2.0)

Version 2.2.0 adds the local web UI (`filter-calc web`, optional `web` extra) and moves the command line, wizard, and web UI onto one shared design engine, so all three produce identical results. Command-line and wizard output is unchanged. It also ships the accuracy and stability fixes made after 2.1.0. See [docs/project-changelog-2.x.md](docs/project-changelog-2.x.md).

### Accuracy and build remediation (v2.1.0)

Version 2.1.0 makes calculated, nominal-build, tolerance-screening, and SPICE results explicit. It also replaces blanket bandpass support claims with per-design validation metadata, hardens finite-number handling, adds independent tank L/impedance controls and complete-resonator Q semantics, restricts automatic toroid selection to primary-sourced parts, and makes E-series selection deterministic. `--sim-matched` remains as a deprecated compatibility alias; use `--sim-build` for new workflows.

### Breaking changes (v2.0.0)

**Migration from v1.x:** `-t` short flag removed (use `--type` instead); `--verify` removed from bandpass; `-r` now warns if used with non-Chebyshev filters; ripple validation changed from hardcoded tiers to 0 < r ≤ 3.0; wizard resonator default changed to 3. See [docs/project-changelog-2.x.md](docs/project-changelog-2.x.md) for full details and migration path.

## Testing & CI

Run the test suite with pytest. Install the `web` extra too, or the web UI tests skip themselves:

```bash
uv sync --group dev --extra web

# Run all tests on every core (the wall-clock budget tests run alone)
uv run pytest tests/ -n auto -m "not runtime_budget"
uv run pytest tests/ -m runtime_budget

# Run with coverage
uv run pytest tests/ -n auto -m "not runtime_budget" --cov=filter_lib --cov-report=term-missing
```

**Test suite:** More than 7,000 collected cases, with a CI coverage floor of 90%, including an exhaustive 224-cell bandpass study up to 25% fractional bandwidth and every band-pass preset, independent response verification, build/tolerance/loss contracts, strict JSON, generic SPICE, the oldest and newest supported Python, wheel/sdist inspection, installed-wheel smoke tests, and real Textual pilot tests. See [docs/testing.md](docs/testing.md) for current details.

### Linting

[Ruff](https://docs.astral.sh/ruff/) is used for linting and formatting:

```bash
uv run ruff check .          # Lint
uv run ruff format --check .  # Check formatting
```

### Continuous Integration

GitHub Actions runs Ruff, the full suite with the `web` extra on the oldest supported Python (3.11) and on the newest (3.14, with the 90% coverage gate), and a wheel/sdist build plus an installed-wheel smoke check without the `web` extra, on every push and PR to `main`. Versions in between are not tested separately; [docs/testing.md](docs/testing.md#ci-workflow) explains why.

## Project Structure

```
rf-filter-calculator/
├── filter-calc.py          # Main CLI entry point
├── tests/                  # Test suite (pytest)
└── filter_lib/
    ├── cli/                # Subcommand handlers
    ├── design/             # Shared request → synthesis → render/export path for every surface
    ├── lowpass/            # Lowpass calculations (Pi/T)
    ├── highpass/           # Highpass calculations (Pi/T)
    ├── bandpass/           # Top-coupled band-pass design and its response check
    ├── wizard/             # Interactive design mode
    ├── web/                # Local browser UI (optional web dependencies)
    └── shared/             # Parsing, part selection, build simulation, SPICE, plotting
```

## Documentation

See [docs/](docs/README.md) for the full index. Good starting points:
- [Quick Start Guide](docs/quick-start.md) - Common commands for all three interfaces
- [User Guide](docs/user-guide.md) - Complete reference, including the [web UI field-to-flag table](docs/user-guide-wizard-and-web.md#web-ui)
- [Sample Output](docs/sample-output.md) - What each output format looks like
- [Filter Theory](docs/filter-theory.md) - Background on filter and response types
- [Caveats & Known Issues](docs/caveats-and-known-issues.md) - Limits of the models and of the web UI
- [Testing Guide](docs/testing.md) - Test suite documentation

## License

GPL-3.0. See [LICENSE](LICENSE) for details.

## Author

Matt N3AR (with AI assistance)
