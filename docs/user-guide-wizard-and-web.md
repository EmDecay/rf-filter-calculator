# User Guide: Interactive Wizard and Web UI

Part of the [User Guide](user-guide.md), which lists every page.

## Interactive Wizard (Textual TUI)

Running `uv run filter-calc` with no arguments starts the wizard for guided filter design.

### Design Flow

The wizard has four screens; a selected text plot is rendered in Results. The wizard and the
web UI offer the same options with the same labels, defaults, and order. Fields start at the
CLI defaults; a blank frequency field uses the value its label names (for example
`blank = 10MHz`). Invalid values are reported on the field to fix.

#### 1. Welcome

Under *Choose a filter*, pick **Low-Pass**, **High-Pass**, or **Band-Pass** and press Enter.

#### 2. Filter design (one screen per category)

- **Low-pass and high-pass:** *Response and topology*: Response (Butterworth, Chebyshev,
  Bessel), Topology (Pi (shunt first) or T (series first); low-pass defaults to Pi, high-pass
  to T), and passband ripple in dB, shown only for Chebyshev. *Frequency and size*: cutoff
  frequency (the label says −3 dB point or ripple-band edge to match the response), order
  (the number of inductors and capacitors, 2-9), and impedance, equal source and load (`50`).
- **Band-pass:** *Response and coupling*: Response, Coupling (top-coupled, the only option), and
  ripple for Chebyshev. *Passband*: *Specify the band by* **Center and width** (`14.175MHz`,
  `350kHz`) or **Band edges** (lower and upper −3 dB edges, `14MHz` and `14.35MHz`, the same as
  `--fl`/`--fh`), with a fractional bandwidth note shown as you type; number of resonators
  (2-9), impedance, and **End coupling**: Auto (default), Series capacitor, Tapped capacitors, or
  Adjustable tapped capacitors (`--end-coupling auto|series|tapped|adjustable-tapped`; see
  [End coupling](user-guide-bandpass.md#end-coupling)), which every format uses. *Resonators and losses (optional)*: resonator impedance `sqrt(L/C)` or
  resonator inductance, not both; and **Resonator Qu**, or **Resonator inductor Q** and
  **Resonator capacitor Q** (`--qu`, `--ql`, `--qc`). These are disabled, with the reason,
  when the format chosen on the next screen cannot show them (Values only and CSV).
- **Band preset** (`--band`) opens *Frequency and size* and *Passband*: Custom (default) or a
  [band preset](user-guide-presets-and-verdict.md#band-presets), which hides the frequency fields.

#### 3. Output options

- *Format*: Table (default), Values only (`-q`), JSON, or CSV.
- *Standard capacitor values*: E12, E24 (default), E96, or None (`--no-match`), plus **Allow
  capacitors below 1 pF** (`--allow-sub-pf`; needs E12, E24, or E96). For a band-pass design,
  **Coupler parts** follows the capacitor choices: Auto (default), Direct part, Capacitor T, or
  Adjustable capacitor T (`--coupler-parts auto|direct|tee|adjustable-tee`; see
  [Couplers between resonators](user-guide-bandpass.md#couplers-between-resonators)).
- *Inductor suggestions (table detail)*: Best, detailed (default), Up to 3 per kind, detailed,
  Best, one line, or None (`--inductor-suggestions best|full|compact|none`); see
  [Inductor Suggestions](user-guide-parts.md#inductor-suggestions).
- **Text plot in the table** (`--plot`, off by default) and **Raw units (F, H)** (`--raw`).

*Response data file*: None, or a JSON or CSV response file (`--plot-data`), saved when you export
the results. It is the ideal response, so it leaves out the resonator Q.

*Build simulation (optional)*: tick **Simulate the built filter** (`--sim-build`) to show its
fields, pre-filled with the CLI defaults (a blank field takes that default): capacitor and
inductor tolerance (±%), inductor Q with **Inductor Q from** beside it (the field, or each
part's stated minimum Q: `--inductor-q stated`, see [Stated inductor Q](user-guide.md#stated-inductor-q)),
capacitor Q, **Frequency at which the Q values apply**
(`--loss-reference-frequency`; blank = the cutoff or center frequency), simulation source and
load resistance, extra random tolerance cases, random seed, frequency points, and **Inductors
in the build** (`--build-inductors`): Auto (default), Toroid windings, Air-core coils, Chip
inductors, or Calculated values.

Extra random cases default to 0 and frequency points default to 601. The wizard retains the
command line's offline ranges: 0–10,000 extra random cases and 51–5,001 frequency points. The
web page uses the smaller limits in [Long calculations](#long-calculations).

An option that cannot apply is disabled, with a one-line reason under it, and treated as not
set, like leaving out the CLI flag (the rule is the one the CLI enforces): Values only disables
the standard capacitor values, the text plot, the two table-only inductor suggestion choices,
and the build simulation; Inductor suggestions None disables the three forced kinds of
**Inductors in the build** (Auto and Calculated values stay usable and build the calculated
values).
Select **Show results** to calculate.

#### 4. Results

Shows the same output the CLI prints for these settings. A table opens on its
[summary](user-guide.md#summary-and-full-report); `F` or the **Full report** button shows the
full report of the same result (`--detail full`), and `F` or **Summary** goes back. Each new
result opens on the summary. With a build simulation, the wizard adds one line before it at
both levels: `Above: the ideal design. Below: a simulation of building it with the chosen
parts.` **Design another** starts over, and **Export** offers *Save as* Text (as shown), JSON
(full design), or CSV (components) plus **Save**, which also writes the selected response-data
file, in the folder shown on the screen. Text (as shown) saves the level on screen when you
press **Save**. If a file cannot be written, or the starting folder no longer exists, the
wizard says so and keeps running.

Saved JSON and CSV files use each disabled option's visible value where that file can show it,
like the web UI's downloads: with Values only and None, the JSON file is `--format json
--no-match`; with Values only and the build ticked, the JSON file includes the build, simulated
when you save it ("Preparing the files…"; a problem with the build fields is reported then).
CSV is disabled, with the reason shown, when the result includes the build or resonator Q.

**Keys:** ↑↓ and Tab/Shift+Tab move between fields, Enter selects or continues, Space ticks a
box, Escape goes back (quits from Welcome), F switches a table result between its summary and
its full report, Q quits from Results, and Ctrl+C exits. Frequency
and impedance fields accept the CLI's [input formats](user-guide.md#input-formats).

## Web UI

The web UI is a third way to use the same calculator. It needs the optional extra:

```bash
uv sync --extra web
uv run filter-calc web [--host <address>] [--port <port>]
```

The server listens on `127.0.0.1:8765` unless told otherwise and prints its address. It has no
authentication and is meant for one computer; binding to any other address prints a warning.
Only the calculator's own page can submit designs: a browser request from another site is
refused with HTTP 403 (scripts such as `curl` are not affected). Requests must be addressed to
`127.0.0.1`, `localhost`, `[::1]`, or the `--host` address; binding to every interface
(`--host 0.0.0.0` or `::`) skips that check, so only do that on a network you trust.

### What the page shows

- The result panel shows exactly the text `filter-calc` prints for the same settings, including
  the inductor suggestions, the text plot when ticked, and the build-simulation block. A table
  shows its [summary](user-guide.md#summary-and-full-report) there; under it (and under the
  response graph) a closed **Full report** section holds exactly what `--detail full` prints for
  the same result, with its own **Copy** button. It opens without JavaScript and needs no new
  calculation, and every new result arrives with it closed. Other formats have one level and no
  section. Band-pass design warnings appear once in each text: in the table for Table format,
  otherwise in a notice above the output.
- **Response graph** adds an SVG chart of the `--plot-data` frequency and magnitude data (ideal
  transfer function for LP/HP, simulated circuit for BP), with a dashed −3 dB guide.
- Invalid input shows the CLI's message (web-only fields have their own plain messages), and
  the form keeps what you typed. Without JavaScript, submissions reload the whole page.

### Downloads

Each button returns a file whose contents are byte-identical to the CLI command shown:

| Button | CLI equivalent |
|---|---|
| Design (JSON) | `--format json` (includes the build simulation when **Simulate the built filter** is ticked) |
| Components (CSV) | `--format csv` |
| SPICE – calculated values | `--format spice --spice-realization exact` |
| SPICE – chosen parts | `--format spice` (uses the build section's part Q, **Inductor Q from**, Q frequency, simulation source/load and **Inductors in the build** values whether or not the build is ticked, as `--format spice` takes those flags; needs an E-series) |
| Response data (JSON) / (CSV) | `--plot-data json` / `--plot-data csv` |

Downloads use the inputs of the result shown; after an edit the page says "Inputs changed —
select Design filter to update the result and downloads." until you select **Design filter** or
undo the edit. A disabled option's visible value is used by each download that can show it,
judged by the same rule as the page. With Values only and None, Design (JSON) is `--format json --no-match`; with
Values only or CSV and the build ticked, Design (JSON) and SPICE – chosen parts include it; with
CSV and Qu, Design (JSON) and SPICE – chosen parts use `--qu`. Raw units, the text plot, and the
table-only inductor suggestion choices never reach a download; Inductor suggestions None does.
**Allow capacitors below 1 pF** and **Coupler parts** are used by the Design, Components, and
SPICE – chosen parts downloads; SPICE – calculated values and the response data ignore them.
**End coupling** changes the calculated design, so every download uses it.

Components (CSV) and SPICE – calculated values refuse resonator Q (Qu, or the inductor and
capacitor Q) that the result shown used, as the CLI does. The response data downloads leave the
resonator Q out, so they equal `--plot-data` without them (the wizard's response data file does
the same). `POST /api/design/<category>` with the same form fields returns the `--format json`
document directly, for scripts: the same bytes as the Design JSON download. As for that
download, display-only fields (Format, Raw units, Text plot, the table-only inductor detail)
are ignored, and a `visible.<name>` value is used where it applies to the JSON.

### Form fields and CLI flags

Field names mirror the CLI flags, so a design can move between the two.

| Form field (name) | CLI flag | Notes |
|---|---|---|
| Response (`filter_type`) | positional type or `--type` | Aliases such as `bw`, `ch`, `bs` are accepted |
| Topology (`topology`) | positional or `-T` | Lowpass and highpass |
| Coupling (`coupling`) | positional `top` | Bandpass; top coupling is the only coupling |
| Band preset (`band`: `custom` or a preset name) | `--band` | Custom (default) reads the frequency fields; a preset reads none of them, also for `POST /api/design/<category>` |
| Cutoff / Center frequency (`frequency`) | positional or `-f` | Same unit suffixes as the CLI |
| Bandwidth (−3 dB) (`bandwidth`) | `-b` | Bandpass, when the band is given by center and width |
| Lower / Upper edge (−3 dB) (`f_low`, `f_high`) | `--fl`, `--fh` | Bandpass, when `band_spec` is `edges` |
| Order / Number of resonators (`components`, `resonators`) | `-n` | |
| Impedance (`impedance`) | `-z` | |
| End coupling (`end_coupling`: auto, series, tapped, adjustable-tapped) | `--end-coupling` | Bandpass form only; a lowpass or highpass request that sends it is refused, Auto included. Auto (default) / Series capacitor / Tapped capacitors / Adjustable tapped capacitors; never disabled, since every output shows the calculated design |
| Passband ripple (`ripple`) | `-r` | Shown and used for Chebyshev only |
| Resonator impedance / inductance (`resonator_impedance`, `resonator_inductance`) | `--resonator-impedance`, `--resonator-inductance` | Bandpass |
| Resonator Qu, Resonator inductor Q, Resonator capacitor Q (`qu`, `ql`, `qc`) | `--qu`, `--ql`, `--qc` | Bandpass; disabled with Values only and CSV |
| Format (`output_format`: table, quiet, json, csv) | `--format`; Values only is `-q` | |
| Standard capacitor values (`eseries`) | `-e`; **None** is `--no-match` | |
| Allow capacitors below 1 pF (`allow_sub_pf`) | `--allow-sub-pf` | Needs E12, E24, or E96 |
| Capacitor grade (`capacitor_grade`: standard, tight) | `--capacitor-grade` | Needs E12, E24, or E96 |
| Capacitor tolerance (±%) (`capacitor_tolerance_pct`) | `--capacitor-tolerance` | Blank by default (the grade's tolerance); needs E12, E24, or E96 |
| Stray capacitance per extra part (`stray_capacitance`) | `--stray-capacitance` | Blank by default (0.2 pF); needs E12, E24, or E96 |
| Coupler parts (`coupler_parts`: auto, direct, tee, adjustable-tee) | `--coupler-parts` | Bandpass form only; a lowpass or highpass request that sends it is refused. Auto (default) / Direct part / Capacitor T / Adjustable capacitor T; every choice but Auto needs E12, E24, or E96 |
| Inductor suggestions (table detail) (`inductor_suggestions`: best, full, compact, none) | `--inductor-suggestions` | Best, detailed (default) / Up to 3 per kind, detailed / Best, one line / None; full and compact need Table |
| Text plot in the table (`plot`) | `--plot` | Table only |
| Raw units (F, H) (`raw`) | `--raw` | Table or Values only |
| Response graph (`svg_plot`) | none | Web only |
| Simulate the built filter (`sim_build`) | `--sim-build` | Needs table or JSON output and an E-series |
| Build fields (`build_inductor_tolerance_pct`, `build_inductor_q`, `build_capacitor_q`, `build_reference_frequency`, `build_source_resistance`, `build_load_resistance`, `build_sample_count`, `build_seed`, `build_grid_points`) | `--inductor-tolerance`, `--inductor-q`, `--capacitor-q`, `--loss-reference-frequency`, `--source-resistance`, `--load-resistance`, `--sample-count`, `--seed`, `--analysis-points` | Labeled Inductor tolerance (±%), Inductor/Capacitor Q, Frequency at which the Q values apply, Simulation source/load resistance (Ω), Extra random tolerance cases, Random seed, Frequency points. Pre-filled with the CLI defaults (the inductor tolerance is blank: each chip inductor's or air-core coil's own tolerance, and 10% for toroid windings and calculated values; extra random cases are 0, and frequency points are 601); a blank takes the default. The page reads them only when the build box is ticked; the SPICE – chosen parts download reads the part Q, Q frequency and source/load fields (and **Inductors in the build**) whether or not it is, so those stay shown; the inductor tolerance, extra random cases, seed and frequency points show and apply only with the build. A nonzero seed needs extra random cases. Web builds allow 0–1,000 extra random cases, 51–2,001 frequency points, and at most 500,000 cases × points; the CLI and wizard retain their larger offline ranges |
| Inductor Q from (`build_inductor_q_mode`: entered, stated) | `--inductor-q stated` | The "Inductor Q" field (`entered`, default) / Each part's stated minimum Q (`stated`, which needs the Inductor Q field blank and no resonator Q). A build field, like the other inductor Q; a hand-made request that sends `stated` with a number is refused |
| Inductors in the build (`build_inductors`: auto, toroid, air-coil, chip, calculated) | `--build-inductors` | Auto (default) / Toroid windings / Air-core coils / Chip inductors / Calculated values. A build field: read only when the build box is ticked. With Inductor suggestions None, the three forced kinds are disabled; the SPICE – calculated values and response-data downloads leave it out |

An option that cannot apply is disabled, with the reason under it, by the wizard's rule, and is
not submitted (like leaving out the CLI flag). A hand-made request that sets one anyway is
refused with that reason, except two that are ignored: the standard capacitor values with
Values only or Raw units (a radio choice is always submitted), and **Inductors in the build**
set to Auto or Calculated values with Inductor suggestions None (the build then uses the
calculated inductances, as the CLI does); a kind with None is refused, as on the CLI. The
deprecated `--q-safety` has no web field. The **SPICE – calculated values** and **Response
data** downloads leave out every standard-capacitor field, as if disabled.

### Long calculations

Before a calculation enters the execution pool, a web build is accepted only with 0–1,000
extra random tolerance cases, 51–2,001 frequency points (default 601), and a cases × points
product no greater than 500,000. Thus 1,000 × 500 is accepted and 1,000 × 501 is refused even
though each value is individually in range. Reduce the cases, the points, or both; for a
larger offline calculation, use the command line or wizard, whose limits remain 10,000 cases
and 5,001 points.

An accepted request waits up to 180 seconds. When that runs out, the page reports
"Calculation stopped after 180 s. Try fewer resonators, or with the build simulation, fewer
extra random tolerance cases or frequency points." and the calculation stops at its next
check: a band-pass calibration or response check before its next circuit evaluation, part
resolution before its next part, and the build simulation before its next case. A low-pass or
high-pass synthesis is one closed-form step and is checked before it starts. At most two outer
calculations run at once; further requests wait their turn, and their build simulations share
one process-wide child-worker budget.
