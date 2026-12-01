# Band Edges, Policy References and Design Citations

This appendix to [component-data-sources.md](component-data-sources.md) records three kinds of
source:

- the U.S. amateur band edges behind the band presets (`--band`);
- the published filter specifications used to check the buildability thresholds (policy
  references, not component evidence);
- the published derivations and the alignment guide that the coupling features rest on.

**Status.** The band edges are used by the band presets (`--band`): they are packaged as
`filter_lib/shared/band_presets.json`, which `tests/test_band_presets_data.py` checks against
the band table and source index on this page. The policy references and design citations are
evidence only: no calculator output computes from them. The capacitor T and the tapped end
implement the transformations they cite, and the alignment guide is the source of the user's
alignment instructions for the adjustable couplers and ends
([tips-and-best-practices.md](tips-and-best-practices.md)). The sources were requested on 2026-11-29. The source index at the end gives the URL, revision or date and
SHA-256 of every downloaded copy the page relies on. Pages that refused direct downloads were read
through a fetch service, which returns extracted text only; they are listed after the index
without a hash. Three policy references could not be read at all and are replaced by other
sources (Policy references).

## Band edges

The edges come from 47 CFR 97.301 ("Authorized frequency bands") and, for 60 m, 97.303(h)
[ECFR-97-301], [ECFR-97-303], with the FCC orders that define the 60 m band [FCC-11-171],
[FCC-25-60].

- **Version.** eCFR point-in-time XML as of 2026-11-25: Title 47 is up to date to that date,
  and both sections were last amended on 2026-02-13. Two downloads gave the same SHA-256.
- **Region and privileges.** ITU Region 2, with the widest privileges: 97.301(a) for VHF and
  UHF, and 97.301(b) (Amateur Extra) for MF and HF. The lower licence classes have narrower
  sub-bands, which are not presets.
- **Mask.** Each preset's mask is the band plus 10 % of its width on each side:
  I = [L − 0.1(H − L), H + 0.1(H − L)].

| Preset | Rule row (Region 2) | Band | Mask | Against the spec's preset table |
|---|---|---|---|---|
| `160m` | 97.301(b), "160 m 1800-2000" kHz | 1.8–2.0 MHz | 1.78–2.02 MHz | matches |
| `80m` | 97.301(b), "80 m 3.500-3.600" and "75 m 3.600-4.000" MHz, combined | 3.5–4.0 MHz | 3.45–4.05 MHz | matches |
| `60m` | 97.303(h)(3), "the 5330.5-5406.4 kHz band (60 m band)"; see below | 5330.5–5406.4 kHz | 5322.91–5413.99 kHz | the FCC's band (owner decision, 2026-11-29); the spec's table had 5330.6 kHz |
| `40m` | 97.301(b), "40 m 7.000-7.300" MHz | 7.0–7.3 MHz | 6.97–7.33 MHz | matches |
| `30m` | 97.301(b), "30 m 10.100-10.150" MHz | 10.1–10.15 MHz | 10.095–10.155 MHz | matches |
| `20m` | 97.301(b), "20 m 14.000-14.350" MHz | 14.0–14.35 MHz | 13.965–14.385 MHz | matches |
| `17m` | 97.301(b), "17 m 18.068-18.168" MHz | 18.068–18.168 MHz | 18.058–18.178 MHz | matches |
| `15m` | 97.301(b), "15 m 21.000-21.450" MHz | 21.0–21.45 MHz | 20.955–21.495 MHz | matches |
| `12m` | 97.301(b), "12 m 24.890-24.990" MHz | 24.89–24.99 MHz | 24.88–25.00 MHz | matches |
| `10m` | 97.301(b), "10 m 28.000-29.700" MHz | 28.0–29.7 MHz | 27.83–29.87 MHz | matches |
| `6m` | 97.301(a), "6 m 50-54" MHz | 50–54 MHz | 49.6–54.4 MHz | matches |
| `2m` | 97.301(a), "2 m 144-148" MHz (Region 1: 144-146) | 144–148 MHz | 143.6–148.4 MHz | matches |
| `1.25m` | 97.301(a), "Do 222-225" MHz | 222–225 MHz | 221.7–225.3 MHz | matches |
| `70cm` | 97.301(a), "70 cm 420-450" MHz | 420–450 MHz | 417–453 MHz | matches |

- **1.25 m.** 97.301(a) also lists "1.25 m 219-220" MHz, with sharing requirement (l). It is
  not a preset (owner decision). It can be entered by hand.
- **60 m.** 97.301(b) lists only the segment "60 m 5.3515-5.3665" MHz. 97.303(h)(3) reads: "In
  the 5330.5-5406.4 kHz band (60 m band), amateur stations may transmit only in the
  5351.5-5366.5 kHz band and on the four center frequencies specified in the table below." Its
  table gives:

  | Carrier (kHz) | Center (kHz) |
  |---|---|
  | 5330.5 | 5332.0 |
  | 5346.5 | 5348.0 |
  | 5371.5 | 5373.0 |
  | 5403.5 | 5405.0 |

  It adds: "For all 60 m spectrum, Amateur operators shall ensure that their emissions do not
  occupy more than 2.8 kHz."
  - **The band edge has not changed since 2011.** The FCC's Report and Order of November 18,
    2011 (FCC 11-171, effective March 5, 2012) amended § 97.303(h) "by defining the 60 meter
    band as the 5330.5-5406.4 kHz band" [FCC-11-171], [FR-2012-2477].
  - **What changed in 2026.** The Report and Order released December 9, 2025 (FCC 25-60,
    ET Docket 23-120), effective February 13, 2026, allocated the 5351.5-5366.5 kHz segment and
    kept the four channels at 5332, 5348, 5373 and 5405 kHz [FCC-25-60], [FR-2026-00587]. Its
    footnote US23 still reads: "In the band 5330.5-5406.4 kHz, the assigned frequencies 5332,
    5348, 5373, and 5405 kHz are allocated to the amateur service on a secondary basis."
  - **Why 5330.5 and not 5330.6 kHz.** The lower edge is the lowest channel's carrier for
    upper sideband (5330.5 kHz). The emission on that channel occupies 5330.6–5333.4 kHz
    (FCC 11-171 gives that range), which is where the earlier envelope's 5330.6 kHz came from.
    The upper edge is the highest centre plus 1.4 kHz.
  - The preset uses the FCC's band, 5330.5–5406.4 kHz (owner decision, 2026-11-29): 0.1 kHz
    wider than the occupied envelope, which the filter therefore also passes.

## Policy references

These sources check that the owner's advisory buildability thresholds sit inside published
norms. They are distributor pages, marketplace listings, magazine reviews and maker product
pages, so they are **not component evidence**: the main page's rule ("Distributor pages are
never used as evidence") still holds, and no part value comes from them.

| ID | Supports | What the copy read on 2026-11-29 says |
|---|---|---|
| LARK | coupler and bandwidth limits: a 3 dB bandwidth can run about 10 % over | Lark "General Performance Specifications": for a 30 % bandwidth "The factor = 1.10. Therefore, the 3 dB relative bandwidth could vary from 30 MHz to 33 MHz", described as "the typical variation incurred in the manufacturing process" |
| ARRL-OCI | loss: < 0.6 dB at 146 MHz, < 1.0 dB at the band edges | QST product review, September 2017 (reprinted with permission by repeater-builder.com), OCI model 146-4: "Insertion loss: <0.6 dB @ 146 MHz; <1.0 dB @ 144 and 148 MHz", which is the maker's specification; the review's measurement column reads "As specified." |
| PROCOM | loss: ≤ 1.5 dB | Amphenol Procom BPF 2/4 page (the recorded URL now redirects to `/product/bpf-2-4/`): "Frequency 144 – 175 MHz", "Insertion Loss ≤ 1.5 dB (at fc)", "VSWR < 1.5:1"; "Last Revision 07/10/2026" |
| MC-C59 | end-coupling limit: typical VSWR 1.28:1, maximum 1.92:1 | Mini-Circuits BPF-C59+: "VSWR F1-F2 30-88 [MHz] — 1.28 1.92 :1" |
| MC-BV440 | the pairing the spec asked to verify | Mini-Circuits BPF-BV440+ datasheet: "Return Loss F1-F2 410 - 470 [MHz] 10 [min.] 16 [typ.] dB"; "Insertion Loss … 1.9 [typ.] 2.5 [max.] dB" |
| AA-6290-WEB, AA-6320-WEB | loss: a commercial 2 m filter at about 0.1–0.2 dB (replaces AA-2M) | Antennas-Amplifiers filters as listed by distributors: model 6290 (100 W) "Insertion Loss … 144 – 148 MHz: 0.15 dB" (DX Engineering); BPF-2M-1.5K, model 6320 (1500 W), "Very low insertion loss of better than 0.09 dB in the passband", measured "144 MHz: -0.09 dB … 148 MHz: -0.089 dB" (WiMo; DX Engineering gives the same figures) |
| BUDGET-VXB | loss: a budget 2 m filter at about 2.5 dB (replaces BUDGET) | VXB listing of a compact SMA 144 MHz filter (passband 127–157 MHz): "Insertion loss: ~2.5 dB at 144 MHz" |

The three sources first read for these figures could not be read on 2026-11-29, either
directly or through the fetch service:

- MC-LIST (https://www.mouser.in/new/mini-circuits/mini-circuits-bpf-bandpass-filters/):
  "Access to this page has been denied." Mini-Circuits' own datasheet [MC-BV440] replaces it.
- AA-2M (https://antennas-amplifiers.com/?p=4272) answered HTTP 403, and so did the maker's
  other product pages. The distributor listings above replace it.
- BUDGET (https://www.onbuy.com/gb/p/2x-144mhz-2m-band-pass-filter-bandpass-filter-sma-interface-bandwidth-for-rfid-receiver~p244743921/)
  answered HTTP 403. The VXB listing replaces it.

- **No re-read source moves a threshold.** The 10 % coupler and bandwidth limits, the 1.5 dB
  loss limit and the 20 % end-coupling limit stand.
- **The BPF-BV440+ pairing is not confirmed.** Mini-Circuits' own datasheet states 16 dB
  typical and 10 dB minimum return loss over 410–470 MHz, not the 18 dB that the distributor
  list was read as giving. The 20 % end-coupling limit gives a centre reflection of
  |δ/(2 + δ)|: 0.091 (20.8 dB) at +20 % and 0.111 (19.1 dB) at −20 %. The worse end, about
  19 dB, is stricter than both figures and still inside 1.5:1 VSWR (14 dB), so the threshold
  holds. Its basis should cite the maker's 16 dB typical, 10 dB minimum.
- The replacement figures agree with the first readings: commercial 2 m filters at 0.09 to
  0.15 dB, against 0.2 dB first read; a budget filter at about 2.5 dB, against 2.5–3.0 dB.

## Design citations

- **Y–Δ (star–triangle) transformation** [KENNELLY-1899]: A. E. Kennelly, "The Equivalence of
  Triangles and Three-Pointed Stars in Conducting Networks," *Electrical World and Engineer*
  34(12), pp. 413–414, September 16, 1899. The copy is the archive.org scan of that issue; its
  SHA-1 matches archive.org's own file record.
- **Capacitive impedance transformation** (the principle of a tapped-capacitor end)
  [QEX-CRAWFORD-2018]: J. Crawford, "High-Power HF Band-Pass Filter Design," *QEX*,
  March/April 2018, ARRL.
  - Its Figure A tabulates Norton transforms, "rather simply derived from cascaded ABCD
    matrices".
  - Its Figure 6 "allows for an impedance step-up or step-down for a parallel LC network with
    an ideal capacitor".
  - It notes that the transforms "always" leave some negative-valued components, which other
    parts must absorb.
  - It treats ideal Norton networks. It does not derive the loaded two-capacitor tap of a
    tapped-capacitor end, with the port resistance at the junction of the two capacitors.
  - It cites Matthaei, Young and Jones. The Stanford Research Institute report the book grew
    from (DTIC AD0402852 and AD0402930) could not be downloaded (HTTP 403). A scan of the book
    (Artech House reprint, 1980, of the 1964 edition) was read from archive.org [MYJ-1980]; its
    text layer has no passage on a tapped-capacitor end.
- **Loaded tapped-capacitor network** [UCSB-ECE145B-RESONATORS]: course notes "Quality
  factor, Q" for ECE 145B at the University of California, Santa Barbara
  (web.ece.ucsb.edu/~long). They show the loaded tap: a 50 Ω source at the junction of C1 and
  C2, transformed to 1150 Ω with the ratio (C1 + C2)/C1 and the series value C1C2/(C1 + C2),
  checked by an AC simulation. The notes print no author or date, and the ratio is the high-Q
  approximation, not the exact admittance a design with low loaded Q needs. **Open:** no
  published, downloadable source for the exact loaded-tap admittance was found.
- **Alignment guide** [DISHAL-1951]: M. Dishal, "Alignment and Adjustment of Synchronously
  Tuned Multiple-Resonant-Circuit Filters," *Proc. IRE* 39(11), pp. 1448–1455, November 1951.
  The paper summarizes the method:

  > "Very loosely couple a detector to the first resonator of the filter; then, proceeding in
  > consecutive order, tune all odd-numbered resonators for maximum detector output, and all
  > even-numbered resonators for minimum detector output (always making sure that the
  > resonator immediately following the one to be resonated is completely detuned)."

  It sets each coupling "by considering the rth and (r+1)th adjacent resonators as a
  double-tuned circuit (all other resonators completely detuned) and setting the bandwidth
  between the resulting response peaks to the required value." Each resonator's loading, the
  end couplings included, is set "by considering the rth resonator as a single-tuned circuit
  (all other resonators completely detuned) and setting the bandwidth between the 3-db-down
  points to the required value."
  - **What it supports:** the order of tuning (each resonator in turn, with the next one
    detuned), and setting each coupling and each end loading by a bandwidth measured on the
    isolated resonator or pair.
  - **What it does not:** it uses a detector at one frequency, not a swept response, and it
    does not describe repeating the passes.
- **Swept measurement of the same quantities** [HAGENSEN-MWJ]: M. Hagensen (Guided Wave
  Technology), "Narrowband Microwave Bandpass Filter Design by Coupling Matrix Synthesis",
  hosted by Microwave Journal. With a loosely coupled "sniffer" port, "The external coupling is
  found by measuring the 3 dB bandwidth of the resonance curve", which gives the loaded Q;
  Qext = Qloaded = f0/Δf3dB holds "where it is assumed that the unloaded Q is much bigger than
  loaded Q". The influence of the sniffer port can be neglected if the resonance peak stays
  below about 25 to 30 dB. A coupling between two resonators is "the distance between the two
  resonance peaks", measured with the ports loosely connected so that the two peaks (or the
  valley between them) stay below about −30 dB. It treats cavity filters; the measurements
  carry over to lumped resonators only when their unloaded Q is high enough for that
  assumption. **Open:** no published source for repeating the alignment passes
  was obtained; Keysight's application note "Simplified Filter Tuning Using Time Domain"
  (5968-5328) served only its web page, not the PDF.

## Source index

| ID | Title | Revision or date | URL | SHA-256 |
|---|---|---|---|---|
| ECFR-97-301 | 47 CFR 97.301, Authorized frequency bands (eCFR point-in-time XML) | as of 2026-11-25; amended 2026-02-13 | https://www.ecfr.gov/api/versioner/v1/full/2026-11-25/title-47.xml?part=97&section=97.301 | 8c5f50dd10fb97052d9ebb6aec6efe651f875c164e16a52c18cdaf4ca29c6f3a |
| ECFR-97-303 | 47 CFR 97.303, Frequency sharing requirements (eCFR point-in-time XML) | as of 2026-11-25; amended 2026-02-13 | https://www.ecfr.gov/api/versioner/v1/full/2026-11-25/title-47.xml?part=97&section=97.303 | 528e2ac5163d1b442e343d6c85bc6471ddfc642c967914f11acc0dd6c2af2daf |
| FCC-11-171 | FCC, Report and Order, Amendment of Parts 2 and 97 … Allocation at 5 MHz, ET Docket No. 10-98 | adopted November 16, 2011; released November 18, 2011 | https://docs.fcc.gov/public/attachments/FCC-11-171A1.pdf | 133ba7088b21349a90c7e284ce449ab523ef81abd65f2c1423a9e418f28e6867 |
| FR-2012-2477 | Federal Register 77(23), final rule of FCC 11-171 (effective March 5, 2012) | February 3, 2012 | https://www.govinfo.gov/content/pkg/FR-2012-02-03/pdf/2012-2477.pdf | 37c2036fbc59b33139c9697d76e084b8d297d1303224bfaaae77ec8c57836fde |
| FCC-25-60 | FCC, Report and Order implementing WRC-15 Final Acts, including 5351.5-5366.5 kHz for the amateur service, ET Docket No. 23-120 | adopted September 23, 2025; released December 9, 2025 | https://docs.fcc.gov/public/attachments/FCC-25-60A1.pdf | 65b47829fe0187d53660d2b34f111a4521e883c6b1b3a041d116813ef77c0826 |
| FR-2026-00587 | Federal Register 91(9), final rule of FCC 25-60 (effective February 13, 2026) | January 14, 2026 | https://www.govinfo.gov/content/pkg/FR-2026-01-14/pdf/2026-00587.pdf | bb15001ece4cf0df8de1b57e709e6394f0ccc8a421d923d343e064a94bc9af44 |
| LARK | Lark Engineering, "General Performance Specifications" (5° phase bandwidth and 3 dB bandwidth variation) | no revision printed; PDF dated 2014-07-10 | https://www.bench.com/hubfs/Lark-filters-content/files/bandwidthvsphase.pdf | 46b7e80f8e7a1e852e4966da1ebc6a2da82ca4256d26af186ff0795322f63e9f |
| ARRL-OCI | ARRL, QST product review of OCI 146-4 and 445-10 band-pass filters (copy on repeater-builder.com) | QST, September 2017 | https://www.repeater-builder.com/antenna/dci-filters/arrl-product-review-oci.pdf | 51e657c981e44f7c7b047e5ec0130adcc3dde96aa8480261fcce097a6df77911 |
| PROCOM | Amphenol Procom, BPF 2/4 band-pass filter product page (rendered web page; each read hashes differently) | "Last Revision 07/10/2026"; page modified 2026-11-10 | https://amphenolprocom.com/product/bpf-2-4/ | d5b4d85dc0bea1f5b50cf85b295e8af1ad1cc56a5ca8b059271e5266606a7900 |
| MC-C59 | Mini-Circuits, BPF-C59+ bandpass filter | REV. B, M174392 | https://www.minicircuits.com/pdfs/BPF-C59+.pdf | f6cde9ae1db45a606ddc49f92e4fc80d61753aa634a165f5245aade222c11cde |
| MC-BV440 | Mini-Circuits, BPF-BV440+ bandpass filter | REV. OR, ECO-026999 | https://www.minicircuits.com/pdfs/BPF-BV440+.pdf | f8236003490c8ee00fb972acb0c265c090b764b39035c07a8faddd884ee8c7d3 |
| BUDGET-VXB | VXB, "144MHz 2M Band Pass Filter For Radio Communication" (marketplace listing; rendered page) | read 2026-11-29 | https://vxb.com/products/144mhz-2m-band-pass-filter-for-radio-communication | 8e6ef539fbb891468120fa9f74240c3a18286e4545b566af95296dfd5421f2b9 |
| KENNELLY-1899 | Electrical World and Engineer 34(12), the issue with Kennelly's article on pp. 413–414 (archive.org scan) | September 16, 1899 | https://archive.org/download/sim_electrical-world_1899-09-16_34_12/sim_electrical-world_1899-09-16_34_12.pdf | f4ac095f9347c3242220a5c250aab09ef7b63a3a713063d97e860276b6c8cb5b |
| QEX-CRAWFORD-2018 | J. Crawford, "High-Power HF Band-Pass Filter Design," QEX (ARRL) | March/April 2018 | https://www.arrl.org/files/file/QEX_Next_Issue/March-April2018/Crawford.pdf | 60eaa9c75bc96af6aafdacf1ec4fc9bfd1ef2f43f4c198eff662bde900514904 |
| UCSB-ECE145B-RESONATORS | University of California, Santa Barbara, ECE 145B course notes, "Quality factor, Q" (resonators and tapped-C matching) | no date printed; PDF modified 2008-04-15 | https://web.ece.ucsb.edu/~long/ece145b/Resonators.pdf | 0d456c0897023cd7e4714432c823eda95c209af10de0b438f65fef3a39311793 |
| MYJ-1980 | G. L. Matthaei, L. Young, E. M. T. Jones, "Microwave Filters, Impedance-Matching Networks, and Coupling Structures" (Artech House reprint of the McGraw-Hill 1964 edition; archive.org scan) | 1980 | https://archive.org/download/MicrowaveFiltersImpedanceMatchingNetworksAndCouplingStructures/Microwave%20Filters%2C%20Impedance-Matching%20Networks%2C%20and%20Coupling%20Structures.pdf | 873fb45cf0cad1ad98d41e5c698dfb044355766e032dd2ebb3b912ad9b0c8514 |
| DISHAL-1951 | Proceedings of the IRE 39(11), the issue with Dishal's paper on pp. 1448–1455 (worldradiohistory.com scan) | November 1951 | https://www.worldradiohistory.com/Archive-IRE/50s/IRE-1951-11.pdf | ad47408f5d8b641e1fb541dce162c943d05468a7db91a26b2824749e7b84c332 |
| HAGENSEN-MWJ | M. Hagensen, "Narrowband Microwave Bandpass Filter Design by Coupling Matrix Synthesis" (Guided Wave Technology; hosted by Microwave Journal) | PDF dated 2010-04-15 | https://www.microwavejournal.com/ext/resources/pdf-downloads/Hagensen3.pdf | 9e64039952c8df6e6d8630268b2f7658194b40c45cfde5c87d6d5f8e663adae9 |

Pages read through a fetch service on 2026-11-29 (direct requests were refused; the service
returns extracted text, so no SHA-256 identifies the copy):

- **AA-6290-WEB**: DX Engineering, "Antennas-Amplifiers 6290 2m 100W Transmit Band Pass
  Filters", https://www.dxengineering.com/parts/ATF-6290
- **AA-6320-WEB**: WiMo, "Antennas Amplifiers bandpass filter 144-148 MHz, 1500W" (BPF-2M-1.5K),
  https://www.wimo.com/en/antennas-amplifiers-vhf-bandpass-filter-1500w, and DX Engineering,
  "Antennas-Amplifiers 6320 2-meter 1500W Transmit Band Pass Filters",
  https://www.dxengineering.com/parts/ATF-6320
