# Filter Theory

Background on filter types, response characteristics, and topologies.

---

## Response Types

The ARRL Handbook calls these filter *families*; this calculator calls them response types.

### Butterworth (Maximally Flat Magnitude)

- Flattest possible passband response
- No ripple in the passband
- Moderate rolloff steepness
- -20n dB/decade rolloff (n = order)

**Best for**: General-purpose filtering, audio applications, situations where flat passband is critical.

**Tradeoff**: Requires higher order than Chebyshev for equivalent stopband attenuation.

### Chebyshev (Equiripple)

- Steeper rolloff than Butterworth for same order
- Controlled ripple in passband (user-specified in dB)
- Better stopband attenuation
- Ripple trades flatness for steepness

**Best for**: RF applications requiring sharp cutoff, situations where some passband ripple is acceptable.

**Tradeoff**: Passband ripple may affect signal quality. Higher ripple = steeper rolloff.

**Cutoff convention**: For Chebyshev LP/HP, the specified cutoff is the ripple-band
edge (attenuation equals the ripple value at fc), matching ARRL Handbook / Elsie /
Zverev tables — not the −3 dB point. The −3 dB frequency lies beyond fc for lowpass
and below fc for highpass; the table of −3/−10/−20 dB frequencies printed with `--plot` reports it. Bandpass
`bw` is different: it is the true −3 dB bandwidth (what a VNA measures).

**Note**: For bandpass Chebyshev filters, an odd number of resonators is required.

### Bessel (Maximally Flat Delay)

- Best pulse response (minimal overshoot/ringing)
- Nearly linear phase in the passband (maximally flat group delay)
- Gentlest rolloff of the three types
- Preserves waveform shape

**Note**: The flat-group-delay property holds for the lowpass prototype. The LP→BP transformation warps phase, so a Bessel *bandpass* is not maximally flat in group delay — verify externally (e.g. SPICE) for phase-critical work.

**Best for**: Data/pulse applications, digital communications, timing-critical signals.

**Tradeoff**: Poorest stopband attenuation for given order.

---

## Filter Categories

### Lowpass (Pi/T Topology)

**Pi topology** (default): shunt C - series L - shunt C pattern
```
     ┌────[L1]────┬────[L2]────┐
IN ──┤            │            ├── OUT
    C1           C2           C3
     │            │            │
    GND          GND          GND
```

**T topology**: series L - shunt C - series L pattern
```
IN ───┤L1├───┬───┤L2├───┬───┤L3├─── OUT
             │          │
            C1         C2
             │          │
            GND        GND
```

- Passes frequencies below cutoff
- Pi: capacitors at odd (shunt) positions, inductors at even (series)
- T: inductors at odd (series) positions, capacitors at even (shunt)
- ARRL Handbook names: Pi is *capacitor-input* and T is *inductor-input*

### Highpass (Pi/T Topology)

**T topology** (default): series C - shunt L - series C pattern
```
IN ───┤C1├───┬───┤C2├───┬───┤C3├─── OUT
             │          │
            L1         L2
             │          │
            GND        GND
```

**Pi topology**: shunt L - series C - shunt L pattern
```
     ┌────[C1]────┬────[C2]────┐
IN ──┤            │            ├── OUT
    L1           L2           L3
     │            │            │
    GND          GND          GND
```

- Passes frequencies above cutoff
- T: capacitors at odd (series) positions, inductors at even (shunt)
- Pi: inductors at odd (shunt) positions, capacitors at even (series)
- ARRL Handbook names: T is *capacitor-input* and Pi is *inductor-input*. The Handbook names
  a ladder by the part at its input, so the same shape has the opposite name in low-pass and
  high-pass (ARRL Handbook, 102nd edition, §10.3.1 and Figs. 10.17, 10.18, and 10.23)

### Bandpass (Coupled Resonator, Top-Coupled Through Series Capacitors)

```
       Ce_in     Cs12           Cs23      Ce_out
IN ──┤├──┬──────┤├──────┬──────┤├──────┬──┤├── OUT
        │              │              │
     ┌──┴──┐        ┌──┴──┐        ┌──┴──┐
     Cp1  L1        Cp2  L2        Cp3  L3
     └──┬──┘        └──┬──┘        └──┬──┘
        │              │              │
       GND            GND            GND
```

- LC tank circuits tuned to center frequency
- **Top-coupled series capacitors only**: Cs12, Cs23 couple adjacent resonators; Ce_in/Ce_out couple to ports
- Both requested −3 dB edges are placed numerically; a separate circuit sweep, the response check, reports per design on the edges, separate −3 dB ranges, the outer edges, ripple, passband shape, and points just outside the passband
- External Q set by series end-coupling capacitors (Ce), or by a
  [tapped capacitor divider](#tapped-capacitor-end-coupling-bandpass) at an end where the series
  capacitor would be below 1 pF

---

## Key Formulas

### Normalized g-values

All filter designs start with normalized lowpass prototype g-values, then transform to desired frequency and impedance.

### Lowpass Frequency Scaling

```
C = g / (2π × f_c × Z₀)
L = g × Z₀ / (2π × f_c)
```

### Highpass Transformation

Derived from the lowpass prototype via the 1/g transformation:

```
C = 1 / (g × 2π × f_c × Z₀)
L = Z₀ / (g × 2π × f_c)
```

### Bandpass Transformation

For bandpass filters, the geometric center frequency:
```
f₀ = √(f_low × f_high)
```

Fractional bandwidth:
```
FBW = (f_high - f_low) / f₀
```

Normalized bandpass deviation:
```
δ = (f² - f₀²) / (BW × f)
```

Butterworth, Chebyshev, and Bessel bandpass responses are evaluated from their
respective lowpass prototypes using `|δ|`.

---

## Component Q Requirements

### Definition

Q (quality factor) describes component losses. Higher Q = lower losses.

```
Q_inductor = ωL / R_series
Q_capacitor = 1 / (ωC × R_series)
```

### Historical Q heuristic

For compatibility, the result still includes the heuristic:
```
Q_min = f₀ / BW × Q_safety
```

The default safety factor is 2.0. This number is not a stability boundary, a component specification, or the loss model used by the build simulation. `q_safety` is explicitly marked compatibility-only in JSON.

### Resonator Qu

`Qu` is the unloaded Q of each resonator, with inductor and capacitor losses together. If inductor and capacitor Q are known separately, the calculator combines their loss channels as:

```text
1 / Qu = 1 / (inductor Q) + 1 / (capacitor Q)
```

If one of them is omitted, that part is modeled as lossless. In the build simulation, each Q is turned into a fixed series resistance at the frequency where the Q values apply. The resistance is held constant during the sweep, so the modeled Q varies with frequency.

**Cohn Insertion Loss Estimate**:

For circuits with low-loss (high-Q) components, insertion loss can be estimated using the Cohn formula:
```
IL (dB) ≈ 4.343 × Σgᵢ / (FBW_synth × Qu)
```

Where:
- **Σgᵢ** = sum of normalized g-values for all resonators
- **FBW_synth** = synthesized fractional bandwidth (may differ slightly from requested BW for Chebyshev)
- **Qu** = unloaded Q of each resonator (inductor and capacitor losses together)
- **4.343** ≈ `10 / ln(10)`, the coefficient in this small-loss power-gain approximation (not a general voltage-neper conversion)

The calculator shows estimates at Qu = 100 and Qu = 250 and adds the resonator Qu you give (`--qu`, or `--ql`/`--qc` combined). This is a low-loss approximation, not a substitute for the named-circuit loss simulation or a measurement.

The full report's **Insertion loss at f₀** block prints each Cohn estimate next to a circuit simulation of the calculated values, which makes the approximation's breakdown visible. For
a 3-resonator Butterworth design at 10 MHz with 10 kHz bandwidth and Qu=100, Cohn gives about
174 dB while the equivalent-loss circuit gives about 62 dB of center loss. A finite answer
does not establish an approximation's applicability. See the [reporting policy](user-guide.md#interpreting-response-measurements)
and [independent circuit regressions](../tests/test_response_accuracy.py).

**Uniform-Qu model and the Qu needed.** The circuit simulation, the **Resonator Qu needed** line
and the stated-Q rows share one model. Every resonator gets the same Qu, as one series
resistance in its tank inductor, `R = ω₀L / Qu` at f₀; the capacitors are lossless, so this Qu
stands for inductor and capacitor losses together. The added loss is the calculated circuit's
lossless gain at f₀ less its lossy gain there, between the design's equal source and load
(exact nodal analysis, not the Cohn approximation). The Qu needed for 1, 2 and 3 dB solves
`added loss(Qu) = target`:

1. The loss is evaluated at ten points per decade over Qu = 1 to 10⁹ and must fall at every
   step as Qu rises. The bisection relies on that, so a design where the loss does not fall
   steadily gets no answer.
2. The target must lie between the loss at Qu = 1 and at Qu = 10⁹.
3. Bisection in log Qu then narrows the bracket, and the answer must reproduce the target
   within 0.001 dB.

When a step fails, or the gain is outside the numeric range the solver can evaluate, the line
says `unavailable` with the reason for that loss (or once, for all three). The answer is
rounded up to a whole number, since a coil needs at least that Q. As loss in dB is roughly
proportional to 1/Qu at low loss, the three figures fall roughly as 1 : 1/2 : 1/3 (556, 277,
184 for a 3-resonator 0.1 dB Chebyshev at 144 MHz with 5 MHz bandwidth).

A stated-Q row sets Qu to a suggested coil's stated minimum Q and reads the added loss from
the same model. The maker states that minimum at its own test frequency, so unless that is f₀
the row says the part's Q at f₀ is not stated; the row is a scenario, not a prediction of the
built filter. The build simulation instead applies each part's own losses to the chosen parts,
as fixed series resistances at the frequency where the Q values apply.

### Top-coupled rejection away from the passband

Capacitive couplers are frequency dependent; their near-passband equivalence to prototype
inverters does not extend to arbitrary remote frequencies. At 20 MHz, a 3-resonator
top-coupled Butterworth design that passes the response check, centered at 10 MHz with 1 MHz bandwidth, gives about −47.66 dB circuit
gain, versus about −70.57 dB for the ideal prototype. Both calculations can be correct for
their respective models. The response check's four points just outside the passband use normalized
deviations −2, −1.5, +1.5 and +2. The attenuation printed at 2× and 3× the center is for
information only and is not part of the response check; specific blocker/harmonic requirements need their own
frequency and rejection mask, including physical parasitics when relevant.

---

## Order vs. Steepness

Higher order filters provide:
- Steeper rolloff (-20n dB/decade for Butterworth)
- Better stopband attenuation
- Sharper transition band

But require:
- More components
- Tighter tolerances
- Higher-Q components for bandpass

### Practical Order Selection

| Application | Typical Order |
|-------------|---------------|
| Basic filtering | 3-5 |
| Amateur radio | 5-7 |
| Commercial RF | 7-9 |

---

## External Q & End-Coupling Capacitors (Bandpass)

For coupled-resonator bandpass filters, external Q determines coupling to source/load:

```
Q_ext = f₀ / BW × g_value
```

**Realization by Series End-Coupling**: The end resonators see a series capacitor (Ce_in or Ce_out) at their port. This capacitor acts as an impedance transformer, stepping up the termination resistance seen by the tank from Z₀ to a parallel equivalent Rp = Qe·ω₀·L. The transformation is governed by:

```
Rp = Z₀·(1 + q²)   where  q = 1/(ω₀·Z₀·Ce)
```

The designer solves for Ce such that the tank sees the target Rp. A series-equivalent capacitance correction is included in the tank. Because finite coupling reactance perturbs the complete multi-resonator network, the implementation subsequently calibrates tank frequency and prototype fractional bandwidth against both requested −3 dB skirts.

The full report (`--detail full`) displays the external Q set by the end-coupling capacitors, e.g. `External Q (input):  40.55 (set by Ce_in)`.

**Effective shunt of an end capacitor.** Seen from its tank, Ce in series with the port
resistance R is a shunt of admittance `jωCe/(1 + jωRCe)`, whose susceptance is that of a
capacitance

```
Ce_eff = Ce / (1 + (ωRCe)²)
```

For the 2 m example (Ce = 2.662 pF, R = 50 Ω, at the 145.974 MHz tank frequency) that is
2.623 pF. Ce_eff is not monotone in Ce: it is largest at `Ce = 1/(ωR)`, where it is `1/(2ωR)`
(2.7257 pF and 1.3629 pF for a 400 Ω port), so the range of Ce_eff over an interval of Ce
uses both ends and that point when it lies inside.

## Tapped-Capacitor End Coupling (Bandpass)

A series end capacitor shrinks with the bandwidth: the 430–440 MHz example below (Chebyshev
0.1 dB, three resonators, 50 Ω) needs 0.934 pF at each end, below the smallest part chosen
automatically. A tapped end connects the port (resistance R) to a tap node instead: `a`
(Ce_in1) runs from the tap to the end tank and `b` (Ce_in2) from the tap to ground.

```
       Ce_in1
IN ──┬──┤├──┬── Cp1 ∥ L1
     │
   ─┴─ Ce_in2
   ─┬─
     │
    GND
```

It is the capacitive impedance transformation
[QEX-CRAWFORD-2018](component-data-sources-band-edges.md#design-citations) with the port at the
junction of the two capacitors, the loaded tapped-capacitor network of
[UCSB-ECE145B-RESONATORS](component-data-sources-band-edges.md#design-citations). Those notes use
the high-Q approximation; the calculator uses the exact admittance, which follows from the
series and parallel combination of the three branches (no published source for that exact form
was found). With `h = 1/(ωR)` and `S = a + b`, the end network loads the tank with

```
Re Y     = (1/R) · a² / (h² + S²)
Im Y / ω = a − a²·S / (h² + S²)
```

**The divider rule.** At the tank frequency the end node's capacitance is `C_node = 1/(ω²L)`.
The tapped end supplies a fixed fraction φ = ½ of it (`Im Y/ω = φ·C_node`) and the external Q
(`Re Y = 1/Rp`, `Rp = Qe·ω·L`, as for a series end). With `ρ = R/Rp` and `t = φ·C_node` the
positive root is

```
b = √(t²/ρ − (1 − ρ)·h²)
a = (ρ·b + t) / (1 − ρ)
```

and the end tank's own capacitor is the rest, `(1 − φ)·C_node` less its coupler. The rule is
solved at every calibration step, so the calibrated design places both −3 dB edges with its
tapped ends ([tapped_end.py](../filter_lib/bandpass/tapped_end.py)).

**Existence.** A tapped design exists only when all three hold:

1. `0 < ρ < 1`: the tap must step the port resistance up;
2. `t > h·√(ρ(1 − ρ))`; at equality `b = 0`, a plain series end;
3. the end tank's remainder, `(1 − φ)·C_node` less its couplers, is positive.

With `t = 1/(2ω²L)`, condition 2 is `ωL < R·Qe / (4(1 − ρ))`: a tap needs a tank impedance
below about `R·Qe/4`.

**Worked check.** At the example's tank frequency, 434.907 MHz, with L = 18.298 nH and
Qe = 62.43: `C_node` = 7.319 pF, `h` = 7.319 pF, ρ = 0.0160 and `t` = 3.660 pF, so
b = 27.989 pF, a = 4.1747 pF, and 3.548 pF is left in each end tank after its 0.111 pF
coupler. `R·Qe/4` = 780 Ω, far above the 50 Ω tank.

**The end's worst case.** With lossless parts the external Q is proportional to `1/G`, `G` the
conductance the port delivers to the tank, so a part set's error is `|G_target/G − 1|`. For a
series end `G ∝ C²/(1 + (ωRC)²)`, which rises with C; for a tapped end `G ∝ a²/(h² + S²)`:

```
∂G/∂a ∝ 2a·(h² + S·b) > 0          ∂G/∂b ∝ −2a²·S < 0
```

So either end's worst case lies at two corners (for a tap: `a` low with `b` high, and the
opposite), where the calculator scores it in exact arithmetic. The verdict holds it against the
20% end limit (its basis is in the
[policy references](component-data-sources-band-edges.md#policy-references)). The example's
chosen pair, 3.30 pF ± 0.25 pF and 22.00 pF ± 1.10 pF, is off by up to 27.0%, at its low
corner.

**Tank loading.** Seen from the end tank, the pair and the port are one branch, `Im Y/ω`.
Along a line of fixed `a` it is lowest at `S = h`, where `S/(h² + S²)` peaks, so tank sizing
takes its range over both parts' tolerances including that point when it lies inside. A pair
chosen for the external Q need not keep the calculated loading (3.30 and 22.00 pF add about
2.90 pF to the tank, against 3.66 pF calculated); the tank's trimmer absorbs the difference.

**Far from the band** each tap's part to ground shunts the port, so the rejection differs from a
series end's. The example gives 100.76 dB at 2×f₀ tapped and 89.37 dB with series ends (ideal
lossless parts); neither is part of the response check
([rejection away from the passband](#top-coupled-rejection-away-from-the-passband)).

## Tank Tuning from the Diagonal Susceptance (Bandpass)

Synthesis subtracts from each tank capacitor the coupling capacitors attached to its node and
the end capacitor's effective shunt, so at the calibrated tank frequency `f_tank` every tank
node's *diagonal susceptance* is zero: the imaginary part of the admittance seen at the node
with every other tank node shorted and each port at its resistance,

```
B_i(f_tank) = ω·Cp_i + Σ ω·Cs (couplers at i) + ω·Ce_eff (end tanks) − 1/(ω·L) = 0
```

(at a tapped end, `Im Y` of the tap in place of `ω·Ce_eff`).

A built tank must restore that susceptance whatever the other parts at its node turn out to be.
So the calculator sizes a fixed part plus a trimmer: the pair must cover the capacitance the
target needs less every other branch at its extreme corners (the inductor at both tolerance ends,
at its minimum SRF and with no drift; each coupler at both ends; the end capacitor through its
port at both ends and its stationary point), with the loss of the design's resonator Q. The
branches are independent, so the extremes add. A trimmer's effective capacitance at the tank
frequency is raised by its series inductance, `C/(1 − ω²LsC)`; the range relied on runs from
the raised minimum to the unraised maximum, on the rising part of the knob's travel only. With
`u = 1/(ωC)`, `a = ωLs` and a capacitor Q giving `R = αu` (`α = ω/(ω_ref·Q)`), the branch
susceptance `(u − a)/((αu)² + (u − a)²)` rises with C until `u = a(1 + α/√(1 + α²))`: the
series resonance when lossless, a loss peak before it otherwise. In the build, each trimmer is set by solving its
branch admittance so the node's susceptance, with every built branch (its series resistance from
Q, the chip inductors' self-capacitance, the strays and the ports), equals the calculated design's
again. That restores each tank's resonance; it does not restore the coupling between tanks or
the external Q, so a retuned build with off-nominal couplers still differs from the design.

## Capacitor-T Couplers (Bandpass)

At VHF a coupler between resonators is often far below 1 pF (0.386 pF for the 2 m example),
where a single part is either not sourced or carries a large relative tolerance. A capacitor T
builds it from larger parts: arm `Ca₁` from tank i to a junction, arm `Ca₂` from the junction
to tank i+1, and a shunt `Cb` from the junction to ground (the junction stray is part of `Cb`).
The Y–Δ (star–triangle) transformation [KENNELLY-1899](component-data-sources-band-edges.md#design-citations)
turns that star into a Π. With `S = Ca₁ + Ca₂ + Cb`:

```
Cy  = Ca₁·Ca₂ / S     coupler between the tanks
Cg₁ = Ca₁·Cb  / S     shunt at tank i
Cg₂ = Ca₂·Cb  / S     shunt at tank i+1
```

Every branch is a capacitance, so the equivalence holds at every frequency and is exact for
ideal parts: the calculated design, with its coupler `Cy = Cs`, does not change, and only the
chosen parts carry an error. With equal arms `Cy = Ca²/(2Ca + Cb)`; the 2 m example's T, 10 pF
arms and 240 pF to ground, gives 0.3846 pF.

**Sensitivity.** `Cy` rises with each arm and falls with the shunt:

```
∂ln Cy / ∂ln Ca₁ = 1 − Ca₁/S          ∂ln Cy / ∂ln Cb = −Cb/S
```

For that T (`S` = 260 pF) each arm passes on 0.96 of its own relative error and the shunt 0.92
of its, so the coupler's error follows the parts' relative tolerances (±5% from 10 pF), not an
absolute tolerance on a tiny part (±0.1 pF is ±20% of 0.5 pF). Because `Cy` is monotone in every
part, its worst case lies at two corners: both arms high with the shunt low and no stray, and
the opposite. The calculator scores each T there, in exact arithmetic.

**Tank loading.** Seen from tank i with tank i+1 shorted, as the diagonal susceptance above
defines it, the T is `Ca₁` in series with `Ca₂ + Cb`:

```
Ca₁(Ca₂ + Cb) / S = Cy + Cg₁
```

Synthesis already subtracts `Cy` from the tank; `Cg₁` is extra, and with equal arms the whole
term lies between `Ca/2` and `Ca` (9.62 pF for the example). So a T takes most of an arm from
each tank beside it, and an interior tank carries two. Tank sizing counts that whole term over
the T's tolerance corners, and the Ts of a design are chosen together so that every tank keeps
a trimmer fit ([user guide](user-guide-bandpass.md#couplers-between-resonators)).

## Iron-Powder Toroid Winding Math

For a core with published inductance factor A_L in nH/turn², the nominal turns are:

```text
Nideal = sqrt(1000 * L[uH] / A_L[nH/turn^2])
```

Turns must be whole, so the wound inductance is nominally `A_L * N²`. The calculator compares adjacent turn counts and suggests a core only when the chosen turn count's nominal error is within that exact core's published A_L tolerance.

Frequency guidance, A_L, and physical dimensions do not establish RF suitability. Automatic suggestions are deliberately limited to exact primary-sourced parts and check only the rated frequency range, whole-turn inductance within the A_L tolerance, and wire fit. The `ωL/DCR` value uses only the wire's DC resistance, so it is an upper limit, not RF Q. Core loss, AC copper loss, SRF, saturation, heating, and power handling require separate data and measurement.

See [the user guide](user-guide-parts.md#toroid-winding-suggestions) for the output contract and
[caveats](caveats-and-known-issues.md#toroid-winding-suggestions) for the trust boundary.
