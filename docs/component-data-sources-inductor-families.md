# Inductor Family Data

This appendix to [component-data-sources.md](component-data-sources.md) records the evidence
for wider inductor coverage: wirewound chip inductors below 10 nH and above 100 nH, and catalog
air-core SMD coils. For every candidate family it gives the maker's wording that qualifies or
excludes it, the per-part rows, and the screen results over the hand-entered designs of the
buildable VHF/UHF acceptance matrix (3.741 to 523.886 nH) and the derived ladder windows of
the U.S. band presets.

**Status.** Packaged. The catalog rows below are part of
`filter_lib/shared/chip_inductor_data.json` beside the main page's recommended catalog: chips
in the chip kind, catalog air coils in the air-coil kind. The packaged data match this page row
for row and cite the same sources (`tests/test_chip_inductor_data.py`), and the product's
screen reproduces every screen result below (`tests/test_inductor_family_coverage.py`). Every
source was retrieved on 2026-11-29.

## How to read this page

- The rules of the main page apply: primary maker sources only, each value with its guarantee
  type, and only minimum or maximum figures qualify. An inductor qualifies only with a
  guaranteed tolerance, a guaranteed minimum SRF and a guaranteed minimum Q; Q is shown, never
  used for ranking. That rule is unchanged here and applies to the air-core coils too.
- **Row grammar.** One row per orderable value, in six cells:
  `| part | L nH at f MHz | tolerances | SRF MHz | Q at f MHz | [SOURCE] p. N |`.
  - The part number has `_` where the tolerance letter goes.
  - L, the test frequencies and the SRF are decimals exactly as the maker prints them; GHz
    values are written in MHz.
  - Each tolerance is a letter, a number and its unit, `%` or `nH`, joined by `, `. For
    example, `B 0.1 nH, G 2 %` means ±0.1 nH (code B) or ±2 % (code G).
  - SRF and Q are the maker's minimums.
  - Each row is one record of the packaged data. The two must match one for one, and every
    tolerance code listed is one the data offers.
- **Coilcraft 1 % codes (owner decision, 2026-11-29).** A Coilcraft row lists the 1 % (F) code
  wherever the datasheet's per-part column lists 1 % for that part. Coilcraft's web pages,
  read on 2026-11-29 through a fetch service:
  - The specification tables list the same tolerances ("1,2,5" for 1008CS-561X_RC and A05T_LC),
    and their notes say "Tolerances in bold are stocked for immediate shipment."
  - Each page also says "For high volume or non-stock items, request a quote."

  The buy options differ by part: the A05T page offers J and G, while the 1008CS-561 page
  offers J, G and F. What each page offers for other values, terminations and quantities was
  not checked. The other Coilcraft codes are kept as the datasheet prints them. The main page
  found one code that is printed but not offered (0603CS-47NXH); that part is still left out.
- **Screen.** The screen is the one on the main page
  ([Coverage](component-data-sources.md#coverage-of-the-acceptance-designs)), applied by an
  independent script in exact arithmetic. Drift at the minimum SRF must stay within ±5 % over
  the check window. At both tolerance ends, both window ends and both SRF limits, the
  inductance must stay within ±10 % of the target. A part exactly at a limit is within it.
  - An absolute code is an exact deviation in henries: ±0.1 nH on 5.0 nH covers 4.9 to
    5.1 nH.
  - Run over the packaged catalog alone, with its own tolerance codes, the script gives
    today's first part of each kind for every inductor below (60 hand-entered and 97 preset
    ladder inductors): no differences.
  - `tests/inductor_screen_oracle.py` is a second, independent copy of the rule;
    `tests/test_inductor_family_evidence.py` recomputes every result below with it.
- **Check windows.** Low-pass: DC to the cutoff. Band-pass: DC to the upper −3 dB edge.
  High-pass: the cutoff to twice the cutoff.

## Families and decisions

| Family | Kind | Wording that qualifies or excludes it | Decision | Source |
|---|---|---|---|---|
| Coilcraft 0603CS, 1.6–9.5 nH and 110–390 nH | chip | "Q min", "SRF min (GHz)", "Percent tolerance" per part; Q "measured at the same frequency as inductance" | **Go** | [CC-0603CS] |
| Murata LQW18AN_00, 2.2–9.5 nH and 110–470 nH | chip | "Q (Min.)", "Self-resonant frequency (MHz min.)"; §7 "Meet chapter 3 ratings" | **Go** | [MU-LQW18AN-00] |
| Murata LQW18AN_80, 2.2–9.9 nH and 110–390 nH | chip | as LQW18AN_00 | **Go** | [MU-LQW18AN-80] |
| Murata LQW15AN_80, 1.3–9.9 nH | chip | "Q (Min.)", "Self-resonant frequency (GHz min.)"; absolute codes B ±0.1 nH, C ±0.2 nH, D ±0.5 nH | **Go** | [MU-LQW15AN-80] |
| Coilcraft 1008CS, 120–8200 nH | chip | "Q min" with its own test frequency, "SRF min (MHz)", "Percent tolerance" | **Go** (needed only by HF preset windows) | [CC-1008CS] |
| Murata LQW15AN_00 | chip | qualifies like LQW15AN_80 | **Eligible, not added**: screened over every design below, it changes no first pick; its rows are not tabulated and are not to be packaged | [MU-LQW15AN-00] |
| Coilcraft Micro Spring 0906, 1606 (1.65–12.55 nH) | air coil | "Q min", "SRF min (GHz)", "Percent tolerance"; L and Q at 800 MHz | **Go** | [CC-MICRO-SPRING] |
| Coilcraft Mini Spring AxxT, BxxT (2.5–43 nH) | air coil | "Q min", "SRF min (GHz)", "Percent tol"; L and Q at 150 MHz | **Go** | [CC-MINI-SPRING] |
| Coilcraft Low Profile Mini Spring 1508, 2508 (5.5–27 nH) | air coil | "Q min", "SRF min (GHz)"; L and Q at 250 MHz | **Go** | [CC-MINI-SPRING-LP] |
| Coilcraft Midi Spring 1812SMS (22–150 nH) | air coil | "Q typ" and "Q min" columns (the minimum is used), "SRF min (GHz)"; L and Q at 150 MHz | **Go** | [CC-MIDI-SPRING] |
| Coilcraft Maxi Spring 132-xxSM (90–538 nH) | air coil | "Q typ" and "Q min" columns, "SRF min (GHz)"; L and Q at 50 MHz | **Go** | [CC-MAXI-SPRING] |
| Coilcraft square air core 0806SQ, 0807SQ, 0908SQ | air coil | "Q typ", "SRF typ (GHz)" | **No-go**: typical only | [CC-SQ-AIR] |
| Coilcraft square air core 1515SQ, 2222SQ, 2929SQ | air coil | "Q typ", "SRF min (GHz)" | **No-go**: no Q minimum (as for Coilcraft 0402CS) | [CC-1515SQ] |
| Coilcraft 1010VS, 1212VS, 2014VS | air coil | "±20%", "Q typ", "SRF typ (MHz)" | **No-go**: typical only | [CC-1010VS] |
| Coilcraft 1512SP, 2712SP | air coil | "Q min @ 150 MHz", but "SRF typ (GHz)" | **No-go**: SRF typical | [CC-1512SP-WEB] |
| Coilcraft GA309x, WA309x | air coil | "Q typ @ 150 MHz", "SRF typ (GHz)" | **No-go**: typical only | [CC-GA309X-WEB] |

- The other qualifying chip families on the main page (0603HC, 0604HQ, 0805HQ, 0805HT,
  1008CT, 1008HQ, 1008HT, 1206CS, LQW15AW_80, LQW18AN_10, LQW18AS, LQW2BAN, LQW2BAS, LQW2UAS,
  Johanson LRW) were not tabulated: the families above cover every design below that a
  wirewound chip can cover.
- Hand-wound air coils stay no-go (main page, Air-core coils). The catalog coils above are
  orderable parts with fixture-tested limits and are screened exactly like chip inductors.
- **Measurement.** Coilcraft 0603CS: L per row at 250, 200, 150 or 100 MHz in an SMD-A fixture
  on an Agilent/HP 4286, Q at the same frequency on a 4291A with a 16193 fixture, SRF on an
  8720D with an SMD-D fixture. 1008CS: L per row at 50, 25, 7.9 or 2.5 MHz (SMD-A fixture), Q
  at the frequency printed beside it (4291A, 16193), SRF on an 8753D. Murata: L at 100 MHz and
  Q on a Keysight E4991A with a 16197A fixture, SRF on a Keysight N5230A (N5230 for
  LQW15AN_80). The Murata Q test frequencies are 250 MHz to 39 nH, 200 MHz 43–68 nH,
  150 MHz 72–160 nH and 100 MHz 180–470 nH for LQW18AN_00; 250 MHz to 44 nH, 200 MHz 47–69 nH, 150 MHz 72–150 nH and
  100 MHz 180–390 nH for LQW18AN_80; and 250 MHz to 43 nH for LQW15AN_80. Air coils: as in the
  table, with SRF on an 8720D or 8753D and an SMD-D or CCF1248 fixture.

## Catalog rows

### Chip inductors

| Part (tolerance code at _) | L at test | Tolerances | SRF min | Q min at | Source |
|---|---|---|---|---|---|
| 0603CS-1N6X_RW | 1.6 nH at 250 MHz | J 5 % | 12500 MHz | 24 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-1N8X_RW | 1.8 nH at 250 MHz | J 5 % | 12500 MHz | 16 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-2N2X_RW | 2.2 nH at 250 MHz | J 5 % | 12500 MHz | 13 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-3N3X_RW | 3.3 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 5900 MHz | 35 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-3N6X_RW | 3.6 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 5900 MHz | 22 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-3N9X_RW | 3.9 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 6900 MHz | 22 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-4N3X_RW | 4.3 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 5900 MHz | 22 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-4N7X_RW | 4.7 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 5800 MHz | 20 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-5N1X_RW | 5.1 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 5700 MHz | 20 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-5N6X_RW | 5.6 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 4760 MHz | 26 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-6N8X_RW | 6.8 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 5800 MHz | 27 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-7N5X_RW | 7.5 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 4800 MHz | 28 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-8N2X_RW | 8.2 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 4200 MHz | 30 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-8N7X_RW | 8.7 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 4600 MHz | 28 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-9N5X_RW | 9.5 nH at 250 MHz | G 2 %, H 3 %, J 5 % | 5400 MHz | 28 at 250 MHz | [CC-0603CS] p. 2 |
| 0603CS-R11X_RW | 110 nH at 150 MHz | G 2 %, H 3 %, J 5 % | 1350 MHz | 32 at 150 MHz | [CC-0603CS] p. 2 |
| 0603CS-R12X_RW | 120 nH at 150 MHz | G 2 %, H 3 %, J 5 % | 1300 MHz | 32 at 150 MHz | [CC-0603CS] p. 2 |
| 0603CS-R15X_RW | 150 nH at 150 MHz | G 2 %, H 3 %, J 5 % | 990 MHz | 28 at 150 MHz | [CC-0603CS] p. 2 |
| 0603CS-R18X_RW | 180 nH at 100 MHz | G 2 %, H 3 %, J 5 % | 990 MHz | 25 at 100 MHz | [CC-0603CS] p. 2 |
| 0603CS-R20X_RW | 200 nH at 100 MHz | G 2 %, H 3 %, J 5 % | 900 MHz | 25 at 100 MHz | [CC-0603CS] p. 2 |
| 0603CS-R21X_RW | 210 nH at 100 MHz | G 2 %, H 3 %, J 5 % | 895 MHz | 27 at 100 MHz | [CC-0603CS] p. 2 |
| 0603CS-R22X_RW | 220 nH at 100 MHz | G 2 %, H 3 %, J 5 % | 900 MHz | 25 at 100 MHz | [CC-0603CS] p. 2 |
| 0603CS-R25X_RW | 250 nH at 100 MHz | G 2 %, H 3 %, J 5 % | 822 MHz | 25 at 100 MHz | [CC-0603CS] p. 2 |
| 0603CS-R27X_RW | 270 nH at 100 MHz | G 2 %, H 3 %, J 5 % | 830 MHz | 26 at 100 MHz | [CC-0603CS] p. 2 |
| 0603CS-R33X_RW | 330 nH at 100 MHz | G 2 %, H 3 %, J 5 % | 900 MHz | 25 at 100 MHz | [CC-0603CS] p. 2 |
| 0603CS-R39X_RW | 390 nH at 100 MHz | G 2 %, H 3 %, J 5 % | 780 MHz | 25 at 100 MHz | [CC-0603CS] p. 2 |
| LQW18AN2N2_00D | 2.2 nH at 100 MHz | D 0.5 nH | 6000 MHz | 16 at 250 MHz | [MU-LQW18AN-00] p. 1 |
| LQW18AN3N6_00D | 3.6 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 6000 MHz | 25 at 250 MHz | [MU-LQW18AN-00] p. 1 |
| LQW18AN3N9_00D | 3.9 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 1 |
| LQW18AN4N3_00D | 4.3 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 1 |
| LQW18AN4N7_00D | 4.7 nH at 100 MHz | D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 1 |
| LQW18AN5N6_00D | 5.6 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 1 |
| LQW18AN6N2_00D | 6.2 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 1 |
| LQW18AN6N8_00D | 6.8 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 1, 2 |
| LQW18AN7N5_00D | 7.5 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 2 |
| LQW18AN8N2_00D | 8.2 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 2 |
| LQW18AN8N7_00D | 8.7 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 2 |
| LQW18AN9N1_00D | 9.1 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 2 |
| LQW18AN9N5_00D | 9.5 nH at 100 MHz | D 0.5 nH | 6000 MHz | 35 at 250 MHz | [MU-LQW18AN-00] p. 2 |
| LQW18ANR11_00D | 110 nH at 100 MHz | G 2 %, J 5 % | 1700 MHz | 32 at 150 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR12_00D | 120 nH at 100 MHz | G 2 %, J 5 % | 1600 MHz | 32 at 150 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR13_00D | 130 nH at 100 MHz | G 2 %, J 5 % | 1450 MHz | 32 at 150 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR15_00D | 150 nH at 100 MHz | G 2 %, J 5 % | 1400 MHz | 32 at 150 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR16_00D | 160 nH at 100 MHz | G 2 %, J 5 % | 1350 MHz | 32 at 150 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR18_00D | 180 nH at 100 MHz | G 2 %, J 5 % | 1300 MHz | 25 at 100 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR20_00D | 200 nH at 100 MHz | G 2 %, J 5 % | 1250 MHz | 25 at 100 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR22_00D | 220 nH at 100 MHz | G 2 %, J 5 % | 1200 MHz | 25 at 100 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR27_00D | 270 nH at 100 MHz | G 2 %, J 5 % | 960 MHz | 30 at 100 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR33_00D | 330 nH at 100 MHz | G 2 %, J 5 % | 800 MHz | 30 at 100 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR39_00D | 390 nH at 100 MHz | G 2 %, J 5 % | 800 MHz | 30 at 100 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18ANR47_00D | 470 nH at 100 MHz | G 2 %, J 5 % | 700 MHz | 30 at 100 MHz | [MU-LQW18AN-00] p. 3 |
| LQW18AN2N2_80D | 2.2 nH at 100 MHz | C 0.2 nH | 15000 MHz | 24 at 250 MHz | [MU-LQW18AN-80] p. 1 |
| LQW18AN2N4_80D | 2.4 nH at 100 MHz | C 0.2 nH | 15000 MHz | 18 at 250 MHz | [MU-LQW18AN-80] p. 1 |
| LQW18AN3N0_80D | 3 nH at 100 MHz | C 0.2 nH | 15000 MHz | 13 at 250 MHz | [MU-LQW18AN-80] p. 1 |
| LQW18AN3N9_80D | 3.9 nH at 100 MHz | B 0.1 nH, C 0.2 nH, G 2 % | 10000 MHz | 30 at 250 MHz | [MU-LQW18AN-80] p. 1 |
| LQW18AN4N1_80D | 4.1 nH at 100 MHz | B 0.1 nH, C 0.2 nH, G 2 % | 10000 MHz | 30 at 250 MHz | [MU-LQW18AN-80] p. 1 |
| LQW18AN4N2_80D | 4.2 nH at 100 MHz | B 0.1 nH, C 0.2 nH, G 2 % | 10000 MHz | 30 at 250 MHz | [MU-LQW18AN-80] p. 1 |
| LQW18AN4N3_80D | 4.3 nH at 100 MHz | B 0.1 nH, C 0.2 nH, G 2 % | 11600 MHz | 35 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN4N7_80D | 4.7 nH at 100 MHz | B 0.1 nH, C 0.2 nH, G 2 % | 10400 MHz | 25 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN4N9_80D | 4.9 nH at 100 MHz | B 0.1 nH, C 0.2 nH, G 2 % | 7300 MHz | 23 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN5N6_80D | 5.6 nH at 100 MHz | C 0.2 nH, G 2 % | 6650 MHz | 38 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN6N0_80D | 6 nH at 100 MHz | C 0.2 nH, G 2 % | 6650 MHz | 40 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN6N5_80D | 6.5 nH at 100 MHz | C 0.2 nH, G 2 % | 6650 MHz | 40 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN6N8_80D | 6.8 nH at 100 MHz | C 0.2 nH, G 2 % | 6650 MHz | 40 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN7N2_80D | 7.2 nH at 100 MHz | C 0.2 nH, G 2 % | 6650 MHz | 38 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN7N5_80D | 7.5 nH at 100 MHz | C 0.2 nH, G 2 % | 7000 MHz | 35 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN8N2_80D | 8.2 nH at 100 MHz | C 0.2 nH, G 2 % | 4750 MHz | 38 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN8N4_80D | 8.4 nH at 100 MHz | C 0.2 nH, G 2 % | 4750 MHz | 38 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN8N7_80D | 8.7 nH at 100 MHz | C 0.2 nH, G 2 % | 4750 MHz | 38 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN9N1_80D | 9.1 nH at 100 MHz | C 0.2 nH, G 2 % | 4750 MHz | 38 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN9N5_80D | 9.5 nH at 100 MHz | C 0.2 nH, G 2 % | 4750 MHz | 38 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18AN9N9_80D | 9.9 nH at 100 MHz | C 0.2 nH, G 2 % | 4750 MHz | 38 at 250 MHz | [MU-LQW18AN-80] p. 2 |
| LQW18ANR11_80D | 110 nH at 100 MHz | G 2 %, J 5 % | 1730 MHz | 32 at 150 MHz | [MU-LQW18AN-80] p. 4 |
| LQW18ANR12_80D | 120 nH at 100 MHz | G 2 %, J 5 % | 1650 MHz | 32 at 150 MHz | [MU-LQW18AN-80] p. 4 |
| LQW18ANR15_80D | 150 nH at 100 MHz | G 2 %, J 5 % | 1580 MHz | 28 at 150 MHz | [MU-LQW18AN-80] p. 4 |
| LQW18ANR18_80D | 180 nH at 100 MHz | G 2 %, J 5 % | 1380 MHz | 25 at 100 MHz | [MU-LQW18AN-80] p. 4 |
| LQW18ANR20_80D | 200 nH at 100 MHz | G 2 %, J 5 % | 1350 MHz | 25 at 100 MHz | [MU-LQW18AN-80] p. 4 |
| LQW18ANR21_80D | 210 nH at 100 MHz | G 2 %, J 5 % | 1330 MHz | 27 at 100 MHz | [MU-LQW18AN-80] p. 4 |
| LQW18ANR22_80D | 220 nH at 100 MHz | G 2 %, J 5 % | 1330 MHz | 25 at 100 MHz | [MU-LQW18AN-80] p. 4 |
| LQW18ANR25_80D | 250 nH at 100 MHz | G 2 %, J 5 % | 1330 MHz | 24 at 100 MHz | [MU-LQW18AN-80] p. 4 |
| LQW18ANR27_80D | 270 nH at 100 MHz | G 2 %, J 5 % | 1250 MHz | 24 at 100 MHz | [MU-LQW18AN-80] p. 4 |
| LQW18ANR30_80D | 300 nH at 100 MHz | G 2 %, J 5 % | 1200 MHz | 25 at 100 MHz | [MU-LQW18AN-80] p. 4 |
| LQW18ANR33_80D | 330 nH at 100 MHz | G 2 %, J 5 % | 1100 MHz | 25 at 100 MHz | [MU-LQW18AN-80] p. 4, 5 |
| LQW18ANR36_80D | 360 nH at 100 MHz | G 2 %, J 5 % | 1050 MHz | 25 at 100 MHz | [MU-LQW18AN-80] p. 5 |
| LQW18ANR39_80D | 390 nH at 100 MHz | G 2 %, J 5 % | 1100 MHz | 25 at 100 MHz | [MU-LQW18AN-80] p. 5 |
| LQW15AN1N3_80D | 1.3 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 18000 MHz | 20 at 250 MHz | [MU-LQW15AN-80] p. 1 |
| LQW15AN1N5_80D | 1.5 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 18000 MHz | 20 at 250 MHz | [MU-LQW15AN-80] p. 1 |
| LQW15AN1N6_80D | 1.6 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 18000 MHz | 20 at 250 MHz | [MU-LQW15AN-80] p. 1 |
| LQW15AN1N7_80D | 1.7 nH at 100 MHz | C 0.2 nH, D 0.5 nH | 18000 MHz | 20 at 250 MHz | [MU-LQW15AN-80] p. 1 |
| LQW15AN2N2_80D | 2.2 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 15500 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 1 |
| LQW15AN2N3_80D | 2.3 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 15500 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 1, 2 |
| LQW15AN2N4_80D | 2.4 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 15500 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 2 |
| LQW15AN2N5_80D | 2.5 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 15500 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 2 |
| LQW15AN2N6_80D | 2.6 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 14500 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 2 |
| LQW15AN2N7_80D | 2.7 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 14000 MHz | 28 at 250 MHz | [MU-LQW15AN-80] p. 2 |
| LQW15AN2N8_80D | 2.8 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 13500 MHz | 27 at 250 MHz | [MU-LQW15AN-80] p. 2 |
| LQW15AN2N9_80D | 2.9 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 12500 MHz | 25 at 250 MHz | [MU-LQW15AN-80] p. 2 |
| LQW15AN3N0_80D | 3 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 12500 MHz | 20 at 250 MHz | [MU-LQW15AN-80] p. 2 |
| LQW15AN3N3_80D | 3.3 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 14000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 2 |
| LQW15AN3N4_80D | 3.4 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 10000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 2 |
| LQW15AN3N5_80D | 3.5 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 10000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 2 |
| LQW15AN3N6_80D | 3.6 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 10000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 2, 3 |
| LQW15AN3N7_80D | 3.7 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 10000 MHz | 35 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN3N8_80D | 3.8 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 10000 MHz | 35 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN3N9_80D | 3.9 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 10000 MHz | 35 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN4N0_80D | 4 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 10000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN4N1_80D | 4.1 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 9600 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN4N2_80D | 4.2 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 9600 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN4N3_80D | 4.3 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 9600 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN4N4_80D | 4.4 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 9600 MHz | 34 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN4N5_80D | 4.5 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 9600 MHz | 34 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN4N6_80D | 4.6 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 9600 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN4N7_80D | 4.7 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 31 at 250 MHz | [MU-LQW15AN-80] p. 3 |
| LQW15AN4N8_80D | 4.8 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 3, 4 |
| LQW15AN4N9_80D | 4.9 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 27 at 250 MHz | [MU-LQW15AN-80] p. 4 |
| LQW15AN5N0_80D | 5 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 10000 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 4 |
| LQW15AN5N1_80D | 5.1 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 35 at 250 MHz | [MU-LQW15AN-80] p. 4 |
| LQW15AN5N2_80D | 5.2 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 35 at 250 MHz | [MU-LQW15AN-80] p. 4 |
| LQW15AN5N3_80D | 5.3 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 35 at 250 MHz | [MU-LQW15AN-80] p. 4 |
| LQW15AN5N4_80D | 5.4 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 35 at 250 MHz | [MU-LQW15AN-80] p. 4 |
| LQW15AN5N5_80D | 5.5 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 35 at 250 MHz | [MU-LQW15AN-80] p. 4 |
| LQW15AN5N6_80D | 5.6 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 35 at 250 MHz | [MU-LQW15AN-80] p. 4 |
| LQW15AN5N7_80D | 5.7 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 4 |
| LQW15AN5N8_80D | 5.8 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 4 |
| LQW15AN5N9_80D | 5.9 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 4, 5 |
| LQW15AN6N0_80D | 6 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN6N1_80D | 6.1 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN6N2_80D | 6.2 nH at 100 MHz | B 0.1 nH, C 0.2 nH, D 0.5 nH, G 2 % | 8000 MHz | 33 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN6N3_80D | 6.3 nH at 100 MHz | G 2 %, J 5 % | 7800 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN6N4_80D | 6.4 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 33 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN6N5_80D | 6.5 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN6N6_80D | 6.6 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN6N7_80D | 6.7 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN6N8_80D | 6.8 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN6N9_80D | 6.9 nH at 100 MHz | G 2 %, J 5 % | 8500 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN7N0_80D | 7 nH at 100 MHz | G 2 %, J 5 % | 8000 MHz | 33 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN7N1_80D | 7.1 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN7N2_80D | 7.2 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN7N3_80D | 7.3 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN7N4_80D | 7.4 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN7N5_80D | 7.5 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 35 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN7N6_80D | 7.6 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN7N7_80D | 7.7 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN7N8_80D | 7.8 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 5 |
| LQW15AN7N9_80D | 7.9 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 5, 6 |
| LQW15AN8N0_80D | 8 nH at 100 MHz | G 2 %, J 5 % | 7000 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN8N1_80D | 8.1 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN8N2_80D | 8.2 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN8N3_80D | 8.3 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN8N4_80D | 8.4 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN8N5_80D | 8.5 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN8N6_80D | 8.6 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 31 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN8N7_80D | 8.7 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 31 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN8N8_80D | 8.8 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 31 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN8N9_80D | 8.9 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 31 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN9N0_80D | 9 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 30 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN9N1_80D | 9.1 nH at 100 MHz | G 2 %, J 5 % | 6500 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN9N2_80D | 9.2 nH at 100 MHz | G 2 %, J 5 % | 6000 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN9N3_80D | 9.3 nH at 100 MHz | G 2 %, J 5 % | 6000 MHz | 34 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN9N4_80D | 9.4 nH at 100 MHz | G 2 %, J 5 % | 6000 MHz | 33 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN9N5_80D | 9.5 nH at 100 MHz | G 2 %, J 5 % | 6000 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN9N6_80D | 9.6 nH at 100 MHz | G 2 %, J 5 % | 6000 MHz | 33 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN9N7_80D | 9.7 nH at 100 MHz | G 2 %, J 5 % | 6000 MHz | 33 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN9N8_80D | 9.8 nH at 100 MHz | G 2 %, J 5 % | 6000 MHz | 34 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| LQW15AN9N9_80D | 9.9 nH at 100 MHz | G 2 %, J 5 % | 6000 MHz | 32 at 250 MHz | [MU-LQW15AN-80] p. 6 |
| 1008CS-121X_RC | 120 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 950 MHz | 60 at 350 MHz | [CC-1008CS] p. 2 |
| 1008CS-151X_RC | 150 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 850 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-181X_RC | 180 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 750 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-221X_RC | 220 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 700 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-271X_RC | 270 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 600 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-331X_RC | 330 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 570 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-391X_RC | 390 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 500 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-471X_RC | 470 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 450 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-561X_RC | 560 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 415 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-621X_RC | 620 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 375 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-681X_RC | 680 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 375 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-751X_RC | 750 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 360 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-821X_RC | 820 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 350 MHz | 45 at 100 MHz | [CC-1008CS] p. 2 |
| 1008CS-911X_RC | 910 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 320 MHz | 35 at 50 MHz | [CC-1008CS] p. 2 |
| 1008CS-102X_RC | 1000 nH at 25 MHz | F 1 %, G 2 %, J 5 % | 290 MHz | 35 at 50 MHz | [CC-1008CS] p. 2 |
| 1008CS-122X_RC | 1200 nH at 7.9 MHz | G 2 %, J 5 % | 250 MHz | 35 at 50 MHz | [CC-1008CS] p. 2 |
| 1008CS-132X_RC | 1300 nH at 7.9 MHz | G 2 %, J 5 % | 200 MHz | 25 at 50 MHz | [CC-1008CS] p. 2 |
| 1008CS-152X_RC | 1500 nH at 7.9 MHz | G 2 %, J 5 % | 200 MHz | 28 at 50 MHz | [CC-1008CS] p. 2 |
| 1008CS-182X_RC | 1800 nH at 7.9 MHz | G 2 %, J 5 % | 160 MHz | 28 at 50 MHz | [CC-1008CS] p. 2 |
| 1008CS-222X_RC | 2200 nH at 7.9 MHz | G 2 %, J 5 % | 160 MHz | 28 at 50 MHz | [CC-1008CS] p. 2 |
| 1008CS-272X_RC | 2700 nH at 7.9 MHz | G 2 %, J 5 % | 140 MHz | 22 at 25 MHz | [CC-1008CS] p. 2 |
| 1008CS-332X_RC | 3300 nH at 7.9 MHz | G 2 %, J 5 % | 110 MHz | 22 at 25 MHz | [CC-1008CS] p. 2 |
| 1008CS-392X_RC | 3900 nH at 7.9 MHz | G 2 %, J 5 % | 100 MHz | 20 at 25 MHz | [CC-1008CS] p. 2 |
| 1008CS-472X_RC | 4700 nH at 7.9 MHz | G 2 %, J 5 % | 90 MHz | 20 at 25 MHz | [CC-1008CS] p. 2 |
| 1008CS-562X_RC | 5600 nH at 7.9 MHz | J 5 % | 20 MHz | 16 at 7.9 MHz | [CC-1008CS] p. 2 |
| 1008CS-682X_RC | 6800 nH at 7.9 MHz | J 5 % | 40 MHz | 18 at 7.9 MHz | [CC-1008CS] p. 2 |
| 1008CS-822X_RC | 8200 nH at 2.5 MHz | J 5 % | 25 MHz | 18 at 7.9 MHz | [CC-1008CS] p. 2 |

### Air-core coils

| Part (tolerance code at _) | L at test | Tolerances | SRF min | Q min at | Source |
|---|---|---|---|---|---|
| 0906-2_LC | 1.65 nH at 800 MHz | G 2 %, J 5 %, K 10 % | 10000 MHz | 100 at 800 MHz | [CC-MICRO-SPRING] p. 1 |
| 0906-3_LC | 2.55 nH at 800 MHz | F 1 %, G 2 %, J 5 % | 8200 MHz | 100 at 800 MHz | [CC-MICRO-SPRING] p. 1 |
| 0906-4_LC | 3.85 nH at 800 MHz | F 1 %, G 2 %, J 5 % | 7500 MHz | 100 at 800 MHz | [CC-MICRO-SPRING] p. 1 |
| 0906-5_LC | 5.4 nH at 800 MHz | F 1 %, G 2 %, J 5 % | 7000 MHz | 100 at 800 MHz | [CC-MICRO-SPRING] p. 1 |
| 1606-6_LC | 5.6 nH at 800 MHz | F 1 %, G 2 %, J 5 % | 6500 MHz | 100 at 800 MHz | [CC-MICRO-SPRING] p. 1 |
| 1606-7_LC | 7.15 nH at 800 MHz | F 1 %, G 2 %, J 5 % | 6000 MHz | 100 at 800 MHz | [CC-MICRO-SPRING] p. 1 |
| 1606-8_LC | 8.8 nH at 800 MHz | F 1 %, G 2 %, J 5 % | 6000 MHz | 100 at 800 MHz | [CC-MICRO-SPRING] p. 1 |
| 1606-9_LC | 9.85 nH at 800 MHz | F 1 %, G 2 %, J 5 % | 5200 MHz | 100 at 800 MHz | [CC-MICRO-SPRING] p. 1 |
| 1606-10_LC | 12.55 nH at 800 MHz | F 1 %, G 2 %, J 5 % | 4600 MHz | 100 at 800 MHz | [CC-MICRO-SPRING] p. 1 |
| A01T_LC | 2.5 nH at 150 MHz | K 10 % | 12500 MHz | 145 at 150 MHz | [CC-MINI-SPRING] p. 1 |
| A02T_LC | 5 nH at 150 MHz | F 1 %, G 2 %, J 5 % | 6500 MHz | 140 at 150 MHz | [CC-MINI-SPRING] p. 1 |
| A03T_LC | 8 nH at 150 MHz | F 1 %, G 2 %, J 5 % | 5000 MHz | 140 at 150 MHz | [CC-MINI-SPRING] p. 1 |
| A04T_LC | 12.5 nH at 150 MHz | F 1 %, G 2 %, J 5 % | 3300 MHz | 137 at 150 MHz | [CC-MINI-SPRING] p. 1 |
| B06T_LC | 17.5 nH at 150 MHz | F 1 %, G 2 %, J 5 % | 2200 MHz | 100 at 150 MHz | [CC-MINI-SPRING] p. 1 |
| A05T_LC | 18.5 nH at 150 MHz | F 1 %, G 2 %, J 5 % | 2500 MHz | 132 at 150 MHz | [CC-MINI-SPRING] p. 1 |
| B07T_LC | 22 nH at 150 MHz | F 1 %, G 2 %, J 5 % | 2100 MHz | 102 at 150 MHz | [CC-MINI-SPRING] p. 1 |
| B08T_LC | 28 nH at 150 MHz | F 1 %, G 2 %, J 5 % | 1800 MHz | 105 at 150 MHz | [CC-MINI-SPRING] p. 1 |
| B09T_LC | 35.5 nH at 150 MHz | F 1 %, G 2 %, J 5 % | 1500 MHz | 112 at 150 MHz | [CC-MINI-SPRING] p. 1 |
| B10T_LC | 43 nH at 150 MHz | F 1 %, G 2 %, J 5 % | 1200 MHz | 106 at 150 MHz | [CC-MINI-SPRING] p. 1 |
| 1508-5N5_LC | 5.5 nH at 250 MHz | G 2 %, J 5 % | 5000 MHz | 115 at 250 MHz | [CC-MINI-SPRING-LP] p. 1 |
| 1508-9N0_LC | 9 nH at 250 MHz | G 2 %, J 5 % | 4000 MHz | 120 at 250 MHz | [CC-MINI-SPRING-LP] p. 1 |
| 1508-13N_LC | 13 nH at 250 MHz | G 2 %, J 5 % | 3000 MHz | 100 at 250 MHz | [CC-MINI-SPRING-LP] p. 1 |
| 2508-16N_LC | 16 nH at 250 MHz | G 2 %, J 5 % | 3000 MHz | 110 at 250 MHz | [CC-MINI-SPRING-LP] p. 1 |
| 2508-18N_LC | 18 nH at 250 MHz | G 2 %, J 5 % | 2900 MHz | 110 at 250 MHz | [CC-MINI-SPRING-LP] p. 1 |
| 2508-23N_LC | 23 nH at 250 MHz | G 2 %, J 5 % | 2600 MHz | 110 at 250 MHz | [CC-MINI-SPRING-LP] p. 1 |
| 2508-27N_LC | 27 nH at 250 MHz | G 2 %, J 5 % | 2300 MHz | 110 at 250 MHz | [CC-MINI-SPRING-LP] p. 1 |
| 1812SMS-22N_LC | 22 nH at 150 MHz | G 2 %, J 5 % | 3200 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 1812SMS-27N_LC | 27 nH at 150 MHz | G 2 %, J 5 % | 2700 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 1812SMS-33N_LC | 33 nH at 150 MHz | G 2 %, J 5 % | 2500 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 1812SMS-39N_LC | 39 nH at 150 MHz | G 2 %, J 5 % | 2100 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 1812SMS-47N_LC | 47 nH at 150 MHz | G 2 %, J 5 % | 2100 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 1812SMS-56N_LC | 56 nH at 150 MHz | G 2 %, J 5 % | 1500 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 1812SMS-68N_LC | 68 nH at 150 MHz | G 2 %, J 5 % | 1500 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 1812SMS-82N_LC | 82 nH at 150 MHz | G 2 %, J 5 % | 1300 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 1812SMS-R10_LC | 100 nH at 150 MHz | G 2 %, J 5 % | 1200 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 1812SMS-R12_LC | 120 nH at 150 MHz | G 2 %, J 5 % | 1100 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 1812SMS-R15_LC | 150 nH at 150 MHz | G 2 %, J 5 % | 750 MHz | 100 at 150 MHz | [CC-MIDI-SPRING] p. 1 |
| 132-09SM_LD | 90 nH at 50 MHz | G 2 %, J 5 % | 1140 MHz | 95 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-10SM_LD | 111 nH at 50 MHz | G 2 %, J 5 % | 1020 MHz | 87 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-11SM_LD | 130 nH at 50 MHz | G 2 %, J 5 % | 900 MHz | 87 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-12SM_LD | 169 nH at 50 MHz | G 2 %, J 5 % | 875 MHz | 95 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-13SM_LD | 206 nH at 50 MHz | G 2 %, J 5 % | 800 MHz | 95 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-14SM_LD | 222 nH at 50 MHz | G 2 %, J 5 % | 730 MHz | 92 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-15SM_LD | 246 nH at 50 MHz | G 2 %, J 5 % | 685 MHz | 95 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-16SM_LD | 307 nH at 50 MHz | G 2 %, J 5 % | 660 MHz | 95 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-17SM_LD | 380 nH at 50 MHz | G 2 %, J 5 % | 590 MHz | 95 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-18SM_LD | 422 nH at 50 MHz | G 2 %, J 5 % | 540 MHz | 95 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-19SM_LD | 491 nH at 50 MHz | G 2 %, J 5 % | 535 MHz | 95 at 50 MHz | [CC-MAXI-SPRING] p. 1 |
| 132-20SM_LD | 538 nH at 50 MHz | G 2 %, J 5 % | 490 MHz | 87 at 50 MHz | [CC-MAXI-SPRING] p. 1 |

Rows with a Coilcraft 1 % (F) code: 32 (15 1008CS, 9 Mini Spring and 8 Micro Spring rows:
every Coilcraft row whose datasheet lists 1 % for that part); see How to read this page.

## Coverage of the hand-entered matrix designs

Each design is `filter-calc <command> -e E24`, with the defaults of the acceptance matrix
(50 Ω; Chebyshev 0.1 dB; band-pass `top -n 3`; ladders `pi -n 5`). The toroid column is
today's pick: the toroid kind is unchanged by these families. The air-coil and chip columns
give the best part, the number of qualifying variants, and the worst-case range in percent of
the target; where none qualifies, they count the rejected variants by the limit they fail.
"Default pick" is the first kind with a part in the fixed order (toroid, air coil, chip),
which is what the build and the tank sizing use.

| Design | Inductor (target) | Window | Toroid | Air coil (count) | Chip (count) | Default pick |
|---|---|---|---|---|---|---|
| bp-50.0-50.5 | L1, L2, L3 (158.368 nH) | DC to 50.5 MHz | none | 132-12SMGLD (1), +4.24 to +8.85 % | LQW18ANR16G00D (7), -1.53 to +3.05 % | 132-12SMGLD (air-coil) |
| bp-144.0-145.5 | L1, L2, L3 (54.978 nH) | DC to 145.5 MHz | none | 1812SMS-56NGLC (2), -1.18 to +3.90 % | 0603CS-56NXGRW (16), -1.28 to +3.90 % | 1812SMS-56NGLC (air-coil) |
| bp-222.0-223.0 | L1, L2, L3 (35.765 nH) | DC to 223 MHz | none | B09TFLC (4), -2.72 to +1.49 % | 0603CS-36NXGRW (16), -2.78 to +2.67 % | B09TFLC (air-coil) |
| bp-430-440 | L1, L2, L3 (18.297 nH) | DC to 440 MHz | none | 2508-18NGLC (8), -4.31 to +1.95 % | LQW18AN18NG00D (15), -3.62 to +0.96 % | 2508-18NGLC (air-coil) |
| bp-432-434 | L1, L2, L3 (18.378 nH) | DC to 434 MHz | none | A05TFLC (8), -0.70 to +4.45 % | LQW18AN18NG00D (15), -4.05 to +0.49 % | A05TFLC (air-coil) |
| r1 | L1, L2, L3 (55.277 nH) | DC to 146.5 MHz | none | 1812SMS-56NGLC (2), -1.71 to +3.33 % | 0603CS-56NXGRW (16), -1.82 to +3.33 % | 1812SMS-56NGLC (air-coil) |
| r3 | L1, L2, L3 (54.882 nH) | DC to 145.8 MHz | none | 1812SMS-56NGLC (2), -1.00 to +4.08 % | 0603CS-56NXGRW (17), -1.11 to +4.08 % | 1812SMS-56NGLC (air-coil) |
| lp-30-pi | L1, L2 (363.725 nH) | DC to 30 MHz | T68-2 | 132-17SMGLD (2), +1.65 to +6.56 % | LQW18ANR36G80D (7), -3.88 to +0.96 % | T68-2 (toroid) |
| lp-30-t | L1, L3 (304.202 nH) | DC to 30 MHz | T50-2 | 132-16SMGLD (2), -1.67 to +2.94 % | LQW18ANR30G80D (3), -4.02 to +0.59 % | T50-2 (toroid) |
| lp-30-t | L2 (523.886 nH) | DC to 30 MHz | T25-6 | 132-20SMGLD (3), -0.41 to +4.75 % | 1008CS-561XFRC (2), +5.44 to +8.14 % | T25-6 (toroid) |
| hp-450-n5-pi | L1, L3 (15.420 nH) | 450 MHz to 900 MHz | none | none: 38 miss the allowance, 55 miss both, 22 have a minimum SRF at or below the window top | 0603CS-15NXGRW (12), -4.67 to +4.10 % | 0603CS-15NXGRW (chip) |
| hp-450-n5-pi | L2 (8.954 nH) | 450 MHz to 900 MHz | none | 1606-8FLC (4), -3.89 to -0.26 % | LQW15AN8N9G80D (32), -2.59 to +3.34 % | 1606-8FLC (air-coil) |
| hp-450-n9-3db-pi | L1, L5 (5.004 nH) | 450 MHz to 900 MHz | none | A02TFLC (4), -1.08 to +2.84 % | LQW15AN5N0B80D (30), -2.08 to +2.74 % | A02TFLC (air-coil) |
| hp-450-n9-3db-pi | L2, L4 (3.787 nH) | 450 MHz to 900 MHz | none | 0906-4FLC (3), -0.15 to +2.98 % | LQW15AN3N8G80D (23), -1.68 to +3.16 % | 0906-4FLC (air-coil) |
| hp-450-n9-3db-pi | L3 (3.741 nH) | 450 MHz to 900 MHz | none | 0906-4FLC (3), +1.09 to +4.26 % | LQW15AN3N7G80D (22), -3.07 to +1.70 % | 0906-4FLC (air-coil) |
| hp-450-n9-3db-t | L1, L4 (22.787 nH) | 450 MHz to 900 MHz | none | none: 38 miss the allowance, 53 miss both, 2 drift too far, 22 have a minimum SRF at or below the window top | LQW15AN22NG80D (6), -5.39 to +2.53 % | LQW15AN22NG80D (chip) |
| hp-450-n9-3db-t | L2, L3 (21.783 nH) | 450 MHz to 900 MHz | none | none: 38 miss the allowance, 55 miss both, 22 have a minimum SRF at or below the window top | LQW15AN21NG80D (4), -5.52 to +2.38 % | LQW15AN21NG80D (chip) |
| hp-450-n9-3db-t-z200 | L1, L4 (91.149 nH) | 450 MHz to 900 MHz | none | none: 38 miss the allowance, 55 miss both, 22 have a minimum SRF at or below the window top | none: 425 miss the allowance, 238 miss both, 90 have a minimum SRF at or below the window top | none |
| hp-450-n9-3db-t-z200 | L2, L3 (87.133 nH) | 450 MHz to 900 MHz | none | none: 38 miss the allowance, 55 miss both, 22 have a minimum SRF at or below the window top | none: 425 miss the allowance, 238 miss both, 90 have a minimum SRF at or below the window top | none |
| bp-40-1pct | L1, L2, L3 (198.948 nH) | DC to 40.2 MHz | none | 132-13SMGLD (2), +1.08 to +5.62 % | LQW18ANR20G00D (10), -2.11 to +2.54 % | 132-13SMGLD (air-coil) |
| bp-60-1pct | L1, L2, L3 (132.632 nH) | DC to 60.3 MHz | none | 132-11SMGLD (2), -4.24 to +0.12 % | LQW18ANR13G00D (2), -4.40 to -0.02 % | 132-11SMGLD (air-coil) |
| bp-70-1pct | L1, L2, L3 (113.685 nH) | DC to 70.35 MHz | none | 132-10SMGLD (3), -4.54 to -0.17 % | LQW18ANR11G80D (13), -5.49 to -1.31 % | 132-10SMGLD (air-coil) |
| lp-40 | L1, L2 (272.794 nH) | DC to 40 MHz | T25-6 | none: 115 miss the allowance | 1008CS-271XFRC (10), -2.18 to +0.24 % | T25-6 (toroid) |
| lp-60 | L1, L2 (181.863 nH) | DC to 60 MHz | none | 132-12SMGLD (1), -9.23 to -5.08 % | 1008CS-181XFRC (10), -2.12 to +0.50 % | 132-12SMGLD (air-coil) |
| lp-70 | L1, L2 (155.882 nH) | DC to 70 MHz | none | 1812SMS-R15GLC (1), -9.47 to -1.85 % | LQW18ANR16G00D (11), +0.04 to +4.69 % | 1812SMS-R15GLC (air-coil) |
| hf-stress | L1, L2, L3 (284.205 nH) | DC to 28 MHz | T68-2 | none: 115 miss the allowance | 1008CS-271XFRC (8), -6.11 to -4.01 % | T68-2 (toroid) |

| Design | Command | Qualified range of the default picks |
|---|---|---|
| bp-50.0-50.5 | `bp ch top --fl 50MHz --fh 50.5MHz -n 3 -r 0.1` | DC to 102.4 MHz |
| bp-144.0-145.5 | `bp ch top --fl 144MHz --fh 145.5MHz -n 3 -r 0.1` | DC to 358.5 MHz |
| bp-222.0-223.0 | `bp ch top --fl 222MHz --fh 223MHz -n 3 -r 0.1` | DC to 358.5 MHz |
| bp-430-440 | `bp ch top --fl 430MHz --fh 440MHz -n 3 -r 0.1` | DC to 678.2 MHz |
| bp-432-434 | `bp ch top --fl 432MHz --fh 434MHz -n 3 -r 0.1` | DC to 564.8 MHz |
| r1 | `bp ch top -f 144MHz -b 5MHz -n 3 -r 0.1` | DC to 358.5 MHz |
| r3 | `bp ch top -f 145MHz -b 1.5MHz -n 3 -r 0.1` | DC to 358.5 MHz |
| lp-30-pi | `lp ch pi 30MHz -n 5 -r 0.1` | none (toroid picks) |
| lp-30-t | `lp ch t 30MHz -n 5 -r 0.1` | none (toroid picks) |
| hp-450-n5-pi | `hp ch pi 450MHz -n 5 -r 0.1` | DC to 906.3 MHz |
| hp-450-n9-3db-pi | `hp ch pi 450MHz -n 9 -r 3` | DC to 1.425 GHz |
| hp-450-n9-3db-t | `hp ch t 450MHz -n 9 -r 3` | DC to 986.8 MHz |
| hp-450-n9-3db-t-z200 | `hp ch t 450MHz -n 9 -r 3 -z 200` | none (no part) |
| bp-40-1pct | `bp ch top -f 40MHz -b 400kHz -n 3 -r 0.1` | DC to 167 MHz |
| bp-60-1pct | `bp ch top -f 60MHz -b 600kHz -n 3 -r 0.1` | DC to 202.3 MHz |
| bp-70-1pct | `bp ch top -f 70MHz -b 700kHz -n 3 -r 0.1` | DC to 227.8 MHz |
| lp-40 | `lp ch pi 40MHz -n 5 -r 0.1` | none (toroid picks) |
| lp-60 | `lp ch pi 60MHz -n 5 -r 0.1` | DC to 197 MHz |
| lp-70 | `lp ch pi 70MHz -n 5 -r 0.1` | DC to 219.5 MHz |
| hf-stress | `bp ch top -f 28MHz -b 500Hz -n 3 -r 0.1` | none (toroid picks) |

- **Coverage.** With chips alone, every inductor gets a part except in one design, the HP
  450 MHz n = 9, 3 dB T at 200 Ω: its two targets (87.133 nH for L2 and L3, 91.149 nH for L1
  and L4, from 450 to 900 MHz) have no part. Air coils alone cover fewer targets; they have no
  part, for example, for 15.420 nH at 450–900 MHz or for 272.794 nH at DC–40 MHz. Taking every
  kind together, only that one design has no part, and no part fails only drift there: of
  the 868 air-coil and chip variants, 463 miss the allowance only, 293 miss both limits, and
  for 112 the window reaches the guaranteed minimum SRF, so their drift cannot be bounded.
  Where the actual self-resonance lies is not known.
- **Displacement.** Where a catalog air coil qualifies it comes before the chip in kind
  order, so it becomes the default pick. That happens in the 144.0–145.5, 222.0–223.0, 430–440
  and 432–434 MHz band-pass designs and in R1 and R3, which changes their default tank splits.
  Chips stay the default where no air coil qualifies: HP 450 MHz L1/L3, and the HP T section.
- Absolute codes matter at the bottom of the range: LQW15AN5N0B80D (5.0 nH ±0.1 nH) is the
  best chip for 5.004 nH.
- No qualified range applies where a toroid is the default pick, because toroids are not
  SRF-checked. Ranges are rounded inward, so every printed frequency is within both limits.

## Screen results by variant

[`tests/fixtures/inductor_family_screen_results.json`](../tests/fixtures/inductor_family_screen_results.json)
records the screen in full, for every distinct target and window above and in the preset
preview below:

- for every variant of the catalog, one letter for its result: P passes, A misses the 10 %
  allowance only, D drifts more than 5 % only, B misses both, S the window reaches its
  guaranteed minimum SRF;
- every qualifying variant, with its worst-case range, its drift at both window ends and its
  qualified range;
- the number of rejected variants by the limit they fail;
- the exact target the screen used (`target_h`).

The product's screen reproduces it, variant by variant
(`tests/test_inductor_family_coverage.py`).

## Preset ladder windows (preview)

Ladder presets are not calibrated, so their derived designs can be screened now.

- **Chebyshev** puts the ripple edge on the padded mask edge.
- **Butterworth** puts the −0.5 dB point there: f_c = I_high / x (low-pass) or I_low · x
  (high-pass), with x = (10^(0.5/10) − 1)^(1/(2n)).
- **Bessel** uses the same edge with the order's own −0.5 dB point, read from the
  calculator's n = 5 circuit: 0.41759 × f_c for the low-pass, 2.3947 × f_c for the high-pass.
- The 60 m mask is the FCC's 60 m band, 5330.5–5406.4 kHz, plus 10 %: 5322.91–5413.99 kHz
  ([Band Edges](component-data-sources-band-edges.md#band-edges)).
- The rows cover every ladder preset cell of the matrix, and the 70 cm Butterworth low-pass
  as a check of the derived 559.06 MHz window.
- Band-pass presets need their calibrated designs and are screened when presets exist.

| Preset ladder | Derived cutoff | Window | Inductor: default pick (kind) |
|---|---|---|---|
| `160m` LP Chebyshev 0.1 dB n = 5 | 2.02 MHz | DC to 2.02 MHz | L1, L2 5401.863 nH: T68-2 (toroid) |
| `160m` HP Chebyshev 0.1 dB n = 5 | 1.78 MHz | 1.78 MHz to 3.56 MHz | L1, L3 3898.320 nH: 1008CS-392XGRC (chip); L2 2263.614 nH: 1008CS-222XGRC (chip) |
| `80m` LP Chebyshev 0.1 dB n = 5 | 4.05 MHz | DC to 4.05 MHz | L1, L2 2694.262 nH: T68-2 (toroid) |
| `80m` HP Chebyshev 0.1 dB n = 5 | 3.45 MHz | 3.45 MHz to 6.9 MHz | L1, L3 2011.307 nH: T68-2 (toroid); L2 1167.894 nH: T68-2 (toroid) |
| `60m` LP Chebyshev 0.1 dB n = 5 | 5.41399 MHz | DC to 5.41399 MHz | L1, L2 2015.475 nH: T68-2 (toroid) |
| `60m` HP Chebyshev 0.1 dB n = 5 | 5.32291 MHz | 5.32291 MHz to 10.6458 MHz | L1, L3 1303.612 nH: T68-2 (toroid); L2 756.961 nH: 1008CS-751XFRC (chip) |
| `40m` LP Chebyshev 0.1 dB n = 5 | 7.33 MHz | DC to 7.33 MHz | L1, L2 1488.644 nH: T68-2 (toroid) |
| `40m` HP Chebyshev 0.1 dB n = 5 | 6.97 MHz | 6.97 MHz to 13.94 MHz | L1, L3 995.554 nH: T68-2 (toroid); L2 578.082 nH: T68-2 (toroid) |
| `40m` LP Butterworth n = 5 | 9.0461 MHz | DC to 9.0461 MHz | L1, L2 1423.365 nH: T50-2 (toroid) |
| `40m` HP Butterworth n = 5 | 5.64775 MHz | 5.64775 MHz to 11.2955 MHz | L1, L3 2279.830 nH: T68-2 (toroid); L2 704.506 nH: T50-2 (toroid) |
| `40m` LP Bessel n = 5 | 17.5532 MHz | DC to 17.5532 MHz | L1 229.940 nH: T50-2 (toroid); L2 503.673 nH: T50-2 (toroid) |
| `40m` HP Bessel n = 5 | 2.91059 MHz | 2.91059 MHz to 5.82119 MHz | L1 15685.962 nH: T68-2 (toroid); L2 3400.576 nH: T68-2 (toroid); L3 1210.727 nH: T50-2 (toroid) |
| `30m` LP Chebyshev 0.1 dB n = 5 | 10.155 MHz | DC to 10.155 MHz | L1, L2 1074.521 nH: T25-6 (toroid) |
| `30m` HP Chebyshev 0.1 dB n = 5 | 10.095 MHz | 10.095 MHz to 20.19 MHz | L1, L3 687.371 nH: T68-2 (toroid); L2 399.132 nH: T50-2 (toroid) |
| `20m` LP Chebyshev 0.1 dB n = 5 | 14.385 MHz | DC to 14.385 MHz | L1, L2 758.551 nH: T25-6 (toroid) |
| `20m` HP Chebyshev 0.1 dB n = 5 | 13.965 MHz | 13.965 MHz to 27.93 MHz | L1, L3 496.886 nH: T50-2 (toroid); L2 288.524 nH: T68-2 (toroid) |
| `17m` LP Chebyshev 0.1 dB n = 5 | 18.178 MHz | DC to 18.178 MHz | L1, L2 600.273 nH: T50-2 (toroid) |
| `17m` HP Chebyshev 0.1 dB n = 5 | 18.058 MHz | 18.058 MHz to 36.116 MHz | L1, L3 384.262 nH: T50-2 (toroid); L2 223.127 nH: T25-6 (toroid) |
| `15m` LP Chebyshev 0.1 dB n = 5 | 21.495 MHz | DC to 21.495 MHz | L1, L2 507.642 nH: T50-2 (toroid) |
| `15m` HP Chebyshev 0.1 dB n = 5 | 20.955 MHz | 20.955 MHz to 41.91 MHz | L1, L3 331.139 nH: T25-6 (toroid); L2 192.280 nH: 132-13SMGLD (air coil) |
| `12m` LP Chebyshev 0.1 dB n = 5 | 25 MHz | DC to 25 MHz | L1, L2 436.471 nH: T25-6 (toroid) |
| `12m` HP Chebyshev 0.1 dB n = 5 | 24.88 MHz | 24.88 MHz to 49.76 MHz | L1, L3 278.899 nH: T68-2 (toroid); L2 161.947 nH: 132-12SMGLD (air coil) |
| `10m` LP Chebyshev 0.1 dB n = 5 | 29.87 MHz | DC to 29.87 MHz | L1, L2 365.308 nH: T68-2 (toroid) |
| `10m` HP Chebyshev 0.1 dB n = 5 | 27.83 MHz | 27.83 MHz to 55.66 MHz | L1, L3 249.336 nH: T50-2 (toroid); L2 144.780 nH: T68-2 (toroid) |
| `6m` LP Chebyshev 0.1 dB n = 5 | 54.4 MHz | DC to 54.4 MHz | L1, L2 200.584 nH: 132-13SMGLD (air coil) |
| `6m` HP Chebyshev 0.1 dB n = 5 | 49.6 MHz | 49.6 MHz to 99.2 MHz | L1, L3 139.899 nH: 132-11SMGLD (air coil); L2 81.235 nH: 1812SMS-82NGLC (air coil) |
| `2m` LP Chebyshev 0.1 dB n = 5 | 148.4 MHz | DC to 148.4 MHz | L1, L2 73.529 nH: LQW18AN73NG80D (chip) |
| `2m` HP Chebyshev 0.1 dB n = 5 | 143.6 MHz | 143.6 MHz to 287.2 MHz | L1, L3 48.322 nH: 1812SMS-47NGLC (air coil); L2 28.059 nH: B08TFLC (air coil) |
| `2m` LP Butterworth n = 5 | 183.143 MHz | DC to 183.143 MHz | L1, L2 70.305 nH: 1812SMS-68NGLC (air coil) |
| `2m` HP Butterworth n = 5 | 116.358 MHz | 116.358 MHz to 232.716 MHz | L1, L3 110.657 nH: LQW18ANR11G80D (chip); L2 34.195 nH: 1812SMS-33NGLC (air coil) |
| `2m` LP Bessel n = 5 | 355.374 MHz | DC to 355.374 MHz | L1 11.358 nH: LQW15AN11NG80D (chip); L2 24.878 nH: LQW15AN25NG80D (chip) |
| `2m` HP Bessel n = 5 | 59.9657 MHz | 59.9657 MHz to 119.931 MHz | L1 761.359 nH: **no part**: no toroid, and of the air coils and chips 818 miss the ±10 % allowance, 41 miss both limits, 9 have a minimum SRF at or below the window top; L2 165.056 nH: 132-12SMGLD (air coil); L3 58.766 nH: 1812SMS-56NGLC (air coil) |
| `2m` LP Butterworth n = 2 | 251.089 MHz | DC to 251.089 MHz | L1 44.821 nH: B10TFLC (air coil) |
| `2m` LP Chebyshev 0.1 dB n = 9 | 148.4 MHz | DC to 148.4 MHz | L1, L4 77.358 nH: 1812SMS-82NGLC (air coil); L2, L3 86.695 nH: 132-09SMGLD (air coil) |
| `1.25m` LP Chebyshev 0.1 dB n = 5 | 225.3 MHz | DC to 225.3 MHz | L1, L2 48.432 nH: 1812SMS-47NGLC (air coil) |
| `1.25m` HP Chebyshev 0.1 dB n = 5 | 221.7 MHz | 221.7 MHz to 443.4 MHz | L1, L3 31.299 nH: LQW18AN31NG80D (chip); L2 18.174 nH: 2508-18NGLC (air coil) |
| `70cm` LP Chebyshev 0.1 dB n = 5 | 453 MHz | DC to 453 MHz | L1, L2 24.088 nH: 2508-23NGLC (air coil) |
| `70cm` HP Chebyshev 0.1 dB n = 5 | 417 MHz | 417 MHz to 834 MHz | L1, L3 16.640 nH: LQW15AN16NG80D (chip); L2 9.662 nH: 1606-9FLC (air coil) |
| `70cm` LP Butterworth n = 5 | 559.056 MHz | DC to 559.056 MHz | L1, L2 23.031 nH: 2508-23NGLC (air coil) |

- Every preset ladder inductor here gets a part except L1 of the `2m` Bessel high-pass
  (761.359 nH from 59.97 to 119.93 MHz). No toroid is rated there, and every air coil and chip
  either misses a limit or has a guaranteed minimum SRF at or below the window top.
- 1008CS closes three HF gaps that no toroid covers: the `160m` high-pass (3.898 and
  2.264 µH) and L2 of the `60m` high-pass (757 nH).

## Q and loss

No qualifying part states a minimum Q near the resonator Q that the narrow band-pass designs
need. The highest stated minimum is 145 (Mini Spring A01T, 2.5 nH, 10 % only, at 150 MHz),
then 140 (A02T, A03T). The chips state 13 to 60. Figures below come from the exact design's
centre loss under a uniform resonator Q on every inductor, with lossless capacitors (the model
of the existing loss check), by bisection over Q 1 to 10⁹. Sampled at Q 1, 10, 100, 10³, 10⁴,
10⁶ and 10⁹, the loss falls at every step in every design; monotonicity between the samples is
not checked here.

| Design | Q for 1 / 2 / 3 dB added loss | Default pick, stated Q min | Added loss at that Q |
|---|---|---|---|
| bp-50.0-50.5 | 1938.05 / 964.87 / 640.45 | 132-12SMGLD, 95 at 50 MHz | 17.90 dB |
| bp-144.0-145.5 | 1860.93 / 926.47 / 614.96 | 1812SMS-56NGLC, 100 at 150 MHz | 16.59 dB |
| bp-222.0-223.0 | 4289.83 / 2135.71 / 1417.61 | B09TFLC, 112 at 150 MHz | 28.71 dB |
| bp-430-440 | 839.22 / 417.81 / 277.33 | 2508-18NGLC, 110 at 250 MHz | 7.39 dB |
| bp-432-434 | 4174.15 / 2078.12 / 1379.39 | A05TFLC, 132 at 150 MHz | 25.11 dB |
| r1 | 555.96 / 276.79 / 183.73 | 1812SMS-56NGLC, 100 at 150 MHz | 5.45 dB |
| r3 | 1864.17 / 928.09 / 616.03 | 1812SMS-56NGLC, 100 at 150 MHz | 16.61 dB |
| bp-40-1pct | 1928.43 / 960.08 / 637.27 | 132-13SMGLD, 95 at 50 MHz | 17.83 dB |
| bp-60-1pct | 1928.43 / 960.08 / 637.27 | 132-11SMGLD, 87 at 50 MHz | 19.15 dB |
| bp-70-1pct | 1928.43 / 960.08 / 637.27 | 132-10SMGLD, 87 at 50 MHz | 19.15 dB |
| hf-stress | 1.08 × 10⁶ / 5.38 × 10⁵ / 3.57 × 10⁵ | T68-2 (toroid), no stated Q | not checked |

- R1 at Q 38 (today's pick, 0603CS-56NXGRW, Q min 38 at 200 MHz) gives 13.478 dB, as the
  spec states.
- Every stated Q is measured at the maker's test frequency, not at the design's centre
  frequency, so its Q at f₀ is not stated.
- The 222–223, 430–440, 432–434 MHz and HF stress designs have end couplers below 1 pF. Tapped
  end coupling changes those designs, so their figures describe today's series-coupled
  designs only.

## Source index

Sources already on the main page's [source index](component-data-sources.md#source-index)
were downloaded again on 2026-11-29, and every SHA-256 was unchanged: CC-0603CS, CC-1008CS,
CC-MIDI-SPRING, MU-LQW18AN-00, MU-LQW18AN-80, MU-LQW15AN-80, MU-LQW15AN-00, and every other
chip-inductor source listed there. New sources:

| ID | Title | Revision or date | URL | SHA-256 |
|---|---|---|---|---|
| CC-MICRO-SPRING | Coilcraft, "Micro Spring Air Core Inductors" (0906, 1606) | Document 163, revised 05/10/21 | https://www.coilcraft.com/getmedia/c16a7c26-a30a-496f-8d57-494f3815d574/micro.pdf | fc02ee1e9563ee4dccf8f4e38b0aab769f337d22c96373fe0e04522d9a1b7204 |
| CC-MINI-SPRING | Coilcraft, "Mini Air Core Inductors" (Mini Spring AxxT, BxxT) | Document 107, revised 07/23/21 | https://www.coilcraft.com/getmedia/43c5dfe5-bff4-43e2-bb28-73b5766b7523/mini.pdf | 8cc98c0751ebfc6479b86fb05837c26db37ce4dda37c73cf6ca9e2cca31f579d |
| CC-MINI-SPRING-LP | Coilcraft, "Low Profile Mini Spring Inductors" (1508, 2508) | Document 404, revised 09/05/25 | https://www.coilcraft.com/getmedia/6d8693ef-1265-4c34-8a32-ef0bc75dbeeb/mini_lp.pdf | f36de5b439d929527d1d8c9b1169f6082317f79bfa1385f6751ae3478fdedf6d |
| CC-MAXI-SPRING | Coilcraft, "Maxi Spring Air Core Inductors" (132-xxSM) | Document 185, revised 12/01/21 | https://www.coilcraft.com/getmedia/00278fb1-1e62-470f-b300-af724bd301a4/maxi.pdf | 8c263e36e7121bcb536b539c72bb06749bf59e4e06cb9508a790a82be65a6e97 |
| CC-SQ-AIR | Coilcraft, "Square Air Core Inductors" (0806SQ, 0807SQ, 0908SQ) | Document 617, revised 12/21/22 | https://www.coilcraft.com/getmedia/b4a6ff85-4c1f-448e-aea7-541369538706/sq_spring.pdf | 2ae2e025d028e6f908701b094c586b3d1c49f674dc3a01f2ffb17620f62b8c7f |
| CC-1515SQ | Coilcraft, "Square Air Core Inductors" (1515SQ, 2222SQ, 2929SQ) | Document 720, revised 12/01/21 | https://www.coilcraft.com/getmedia/a4eed406-a97e-4630-9d8e-771bb470867f/1515sq.pdf | b90b009d0974aaab0ab7b7064042681abfd908b351f87b73f1b61170052074fe |
| CC-1010VS | Coilcraft, "High Frequency, High Current Power Inductors" (1010VS, 1212VS, 2014VS) | Document 893, revised 11/17/26 | https://www.coilcraft.com/getmedia/55a4b40a-2e02-4bf5-b0af-2ea5db75b6cf/1010vs.pdf | 0c7816a7191bf2b19b4d1d07f6053b6f39e9d4a1f3f27f9ed2c970570a8bf2db |

Web pages read through a fetch service on 2026-11-29, because direct requests were refused
(HTTP 403). The service returns extracted text, not the page itself, so no SHA-256 identifies
the copy:

- **CC-1512SP-WEB**: Coilcraft, "1512SP / 2712SP Series Mini Air Core Inductors",
  https://www.coilcraft.com/en-us/products/rf/air-core-inductors/mini-spring/1512sp-2712sp/
- **CC-GA309X-WEB**: Coilcraft, "GA309x and WA309x Series Mini Air Core Inductors",
  https://www.coilcraft.com/en-us/products/rf/air-core-inductors/mini-spring/ga309x-wa309x/
- **CC-WEB-TOLERANCE**: the Coilcraft pages behind the 1 % note: the A05T part page
  (https://www.coilcraft.com/en-us/products/rf/air-core-inductors/mini-spring/axxt-bxxt/a05t/),
  the 1606-8 part page (…/micro-spring/0906-1606/1606-8/) and the 1008CS series page
  (https://www.coilcraft.com/en-us/products/rf/ceramic-core-chip-inductors/1008-(2520)/1008cs).
