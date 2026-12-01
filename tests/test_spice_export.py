"""Generic SPICE export from the same named circuits used by simulation."""

import math
import re

import pytest

from filter_lib.shared.build_simulation import BuildConfig, realize_nominal_build
from filter_lib.shared.netlist_builders import build_named_circuit
from filter_lib.shared.spice_export import export_spice_deck
from tests.cli_parity_helpers import cli_stdout
from tests.parts_helpers import parts_for


def _netlist(deck: str) -> dict[str, tuple[str, str, float]]:
    """Parse two-terminal deck branches as ``name -> (node1, node2, value)``."""
    branches = {}
    for line in deck.splitlines():
        if line.startswith(("*", ".", "VINPUT ")):
            continue
        name, node1, node2, value = line.split()
        branches[name] = (node1, node2, float(value))
    return branches


def _expected_netlist(circuit, source: float, load: float) -> dict[str, tuple[str, str, float]]:
    """Deck branches implied by a named circuit: series loss sits behind each lossy part."""
    expected = {
        "RSOURCE": ("NSOURCE", str(circuit.in_node), source),
        "RLOAD": (str(circuit.out_node), "0", load),
    }
    for element in circuit.elements:
        if element.series_resistance_ohm:
            internal = f"NLOSS{element.name}"
            expected[element.name] = (str(element.node1), internal, element.value)
            expected[f"RLOSS{element.name}"] = (
                internal,
                str(element.node2),
                element.series_resistance_ohm,
            )
        else:
            expected[element.name] = (str(element.node1), str(element.node2), element.value)
    return expected


def _lp_result() -> dict:
    return {
        "filter_type": "butterworth",
        "freq_hz": 10e6,
        "impedance": 50.0,
        "capacitors": [1e-9, 2e-9],
        "inductors": [3e-6],
        "order": 3,
        "topology": "pi",
    }


def _hp_result() -> dict:
    return {
        "filter_type": "butterworth",
        "freq_hz": 10e6,
        "impedance": 50.0,
        "capacitors": [1e-9, 2e-9],
        "inductors": [3e-6],
        "order": 3,
        "topology": "t",
    }


def _bp_result() -> dict:
    return {
        "filter_type": "butterworth",
        "f0": 10e6,
        "bw": 1e6,
        "f_low": 9.5e6,
        "f_high": 10.5e6,
        "z0": 50.0,
        "n_resonators": 2,
        "L_resonant": 1e-6,
        "c_tank": [10e-12, 11e-12],
        "c_coupling": [2e-12],
        "c_end_in": 3e-12,
        "c_end_out": 4e-12,
        "q_model": {
            "resonator_qu": None,
            "inductor_ql": None,
            "capacitor_qc": None,
        },
    }


class TestExactSpiceDecks:
    def test_lowpass_golden_deck(self):
        deck = export_spice_deck(
            _lp_result(),
            "lowpass",
            realization="exact",
            config=BuildConfig(source_resistance_ohm=50, load_resistance_ohm=75),
        )
        assert (
            deck
            == """* RF Filter Calculator generic AC deck
* category: lowpass
* values: calculated, lossless (exact)
* printed trace: vm(2) is load-node voltage, not gain in dB
* transducer gain: Gt=4*Rs/Rl*|V(2)/V(NSOURCE)|^2
* limitations: ideal values; no layout, parasitic, SRF, temperature, or power effects
* ports: input=1 output=2 ground=0 source=NSOURCE
VINPUT NSOURCE 0 AC 1
RSOURCE NSOURCE 1 50
C1 1 0 1e-09
L1 1 2 3e-06
C2 2 0 2e-09
RLOAD 2 0 75
.ac dec 200 1000000 100000000
.print ac vm(2)
.end
"""
        )

    @pytest.mark.parametrize(
        "category, result, expected_lines",
        [
            ("lowpass", _lp_result(), ["C1 1 0", "L1 1 2", "C2 2 0"]),
            ("highpass", _hp_result(), ["C1 1 2", "L1 2 0", "C2 2 3"]),
            (
                "bandpass",
                _bp_result(),
                [
                    "CT1 1 0",
                    "LT1 1 0",
                    "CT2 2 0",
                    "LT2 2 0",
                    "CK1 1 2",
                    "CIN 3 1",
                    "COUT 2 4",
                ],
            ),
        ],
    )
    def test_supported_topologies_have_golden_named_elements(
        self, category, result, expected_lines
    ):
        deck = export_spice_deck(result, category, realization="exact")
        for line in expected_lines:
            assert re.search(rf"(?m)^{re.escape(line)}\s", deck)


class TestDeckMatchesNamedCircuit:
    @pytest.mark.parametrize(
        "category, result",
        [("lowpass", _lp_result()), ("highpass", _hp_result()), ("bandpass", _bp_result())],
        ids=["lowpass", "highpass", "bandpass"],
    )
    @pytest.mark.parametrize("realization", ["exact", "nominal_build"])
    def test_deck_branches_nodes_values_and_controls_match_the_simulated_circuit(
        self, category, result, realization
    ):
        config = BuildConfig(
            inductor_q=100, capacitor_q=400, source_resistance_ohm=25, load_resistance_ohm=100
        )
        parts = parts_for(result, category, build_inductors="calculated")
        deck = export_spice_deck(
            result, category, realization=realization, config=config, parts=parts
        )
        circuit = (
            build_named_circuit(result, category)
            if realization == "exact"
            else realize_nominal_build(result, category, config, parts=parts).circuit
        )

        netlist = _netlist(deck)
        expected = _expected_netlist(circuit, 25.0, 100.0)
        assert netlist.keys() == expected.keys()
        for name, (node1, node2, value) in expected.items():
            assert netlist[name][:2] == (node1, node2), name
            # abs=0 keeps the 12-significant-digit check meaningful for pF/nH values.
            assert netlist[name][2] == pytest.approx(value, rel=1e-11, abs=0), name
        has_loss = any(name.startswith("RLOSS") for name in netlist)
        assert has_loss is (realization == "nominal_build")

        lines = deck.splitlines()
        assert "VINPUT NSOURCE 0 AC 1" in lines
        sweep_kind = "lin" if category == "bandpass" else "dec"
        assert re.fullmatch(rf"\.ac {sweep_kind} \d+ [0-9.e+-]+ [0-9.e+-]+", lines[-3])
        assert lines[-2:] == [f".print ac vm({circuit.out_node})", ".end"]
        assert not re.search(r"(?i)(?<![a-z])(?:nan|[+-]?inf(?:inity)?)(?![a-z])", deck)


def _bp_resonators(n: int, bw: float = 1e6) -> dict:
    """Synthetic Top-C chain; exact export only needs well-formed positive values."""
    return {
        **_bp_result(),
        "bw": bw,
        "n_resonators": n,
        "c_tank": [10e-12] * n,
        "c_coupling": [2e-12] * (n - 1),
    }


class TestBandpassSweep:
    @pytest.mark.parametrize("n, bw", [(2, 1e6), (3, 10e3), (9, 200e3), (5, 9e6)])
    def test_linear_sweep_resolves_128_intervals_per_resonator_bandwidth(self, n, bw):
        deck = export_spice_deck(_bp_resonators(n, bw), "bandpass")
        _, kind, points, start, stop = next(
            line for line in deck.splitlines() if line.startswith(".ac ")
        ).split()

        assert kind == "lin"
        step = (float(stop) - float(start)) / (int(points) - 1)
        assert step <= bw / (128 * n)
        assert float(start) < 10e6 - bw / 2 and float(stop) > 10e6 + bw / 2

    def test_sweep_beyond_the_resolution_budget_is_refused(self):
        """600 resonators over a 5-20 MHz window need 1,152,001 points (limit 1,000,000)."""
        with pytest.raises(ValueError, match="exceeds the supported resolution budget"):
            export_spice_deck(_bp_resonators(600), "bandpass")


class TestNominalSpiceDecks:
    def test_parallel_physical_caps_and_loss_resistors_are_exported_separately(self):
        result = {
            "filter_type": "butterworth",
            "freq_hz": 10e6,
            "impedance": 50.0,
            "capacitors": [318.31e-12],
            "inductors": [],
            "order": 1,
            "topology": "pi",
        }
        deck = export_spice_deck(
            result,
            "lowpass",
            realization="nominal_build",
            config=BuildConfig(capacitor_q=200),
            parts=parts_for(result, "lowpass", build_inductors="calculated"),
        )

        netlist = _netlist(deck)
        # 318.31 pF is realized as 47 pF || 270 pF, each with its own Q=200 series loss
        # R = 1 / (2*pi*f*C*Q) at the 10 MHz design frequency.
        for name, capacitance in (("C1A", 47e-12), ("C1B", 270e-12)):
            assert netlist[name] == (
                "1",
                f"NLOSS{name}",
                pytest.approx(capacitance, rel=1e-12, abs=0),
            )
            assert netlist[f"RLOSS{name}"] == (
                f"NLOSS{name}",
                "0",
                pytest.approx(1 / (2 * math.pi * 10e6 * capacitance * 200), rel=1e-11, abs=0),
            )
        assert "* part used: C1 E24 parallel pair calculated=" in deck
        assert "47e-12" not in deck  # values are canonical generic SPICE numbers
        assert "C1A 1 NLOSSC1A 4.7e-11" in deck
        assert "C1B 1 NLOSSC1B 2.7e-10" in deck

    def test_a_tank_with_a_trimmer_is_its_fixed_part_stray_and_trimmer_in_series(self):
        from filter_lib.design import DesignRequest, design, export_spice

        # A 48 MHz, 5% band-pass with T25-6 tanks: Cp1 is 39 pF plus a Vishay trimmer with an
        # SRF bound.
        outcome = design(
            DesignRequest(
                "bandpass", "chebyshev", "top", 48e6, 50.0, 3, ripple_db=0.5, bandwidth_hz=2.4e6
            )
        )
        deck = export_spice(outcome, "nominal_build")
        netlist = _netlist(deck)
        setting = outcome.parts.tank("CT1")
        realization = realize_nominal_build(
            outcome.result, "bandpass", BuildConfig(), parts=outcome.parts
        )
        [nominal] = [item for item in realization.trimmer_settings if item.tank == "CT1"]

        assert netlist["CT1"] == ("1", "0", pytest.approx(39e-12, rel=1e-12))
        assert netlist["CSTRAY_CT1"] == ("1", "0", pytest.approx(0.2e-12, rel=1e-12))
        assert netlist["CTRIM_CT1"] == (
            "1",
            "NSERIESCTRIM_CT1",
            pytest.approx(nominal.setting_f, rel=1e-11),
        )
        assert netlist["LTRIM_CT1"] == (
            "NSERIESCTRIM_CT1",
            "0",
            pytest.approx(setting.split.series_inductance_h, rel=1e-11),
        )
        assert "trimmer=BFC280831229" in deck
        assert "series-inductance=2.8144773234e-08-bound-from-minimum-SRF" in deck
        assert "* names: CT1+CTRIM_CT1=Cp1 " in deck
        # The calculated-values deck has no trimmer.
        assert "CTRIM_" not in export_spice(outcome, "exact")

    def test_missing_toroid_candidate_fallback_is_visible_in_comments(self):
        deck = self._fallback_toroid_deck()
        assert "* part used: L1 calculated value (no inductor suggestion used) calculated=" in deck
        assert (
            "* warning: L1: No inductor suggestion qualifies. The simulation uses the calculated "
            "value." in deck
        )

    def test_toroid_caveat_only_when_a_toroid_winding_was_used(self):
        """Same rule as the table's build block; JSON keeps every limitation."""
        from filter_lib.shared.nominal_realization import TOROID_LIMITATION

        without = self._fallback_toroid_deck()
        assert TOROID_LIMITATION not in without
        assert "* limitation: Chosen parts are simulated at their nominal values" in without

        result = {
            "filter_type": "butterworth",
            "freq_hz": 10e6,
            "impedance": 50.0,
            "capacitors": [3.18309886184e-10, 3.18309886184e-10],
            "inductors": [1.59154943092e-06],
            "order": 3,
            "topology": "pi",
        }
        with_toroid = export_spice_deck(
            result, "lowpass", realization="nominal_build", parts=parts_for(result, "lowpass")
        )
        assert "* part used: L1 toroid winding" in with_toroid
        assert "part=T50-2" in with_toroid
        assert f"* limitation: {TOROID_LIMITATION}" in with_toroid
        assert with_toroid.count(TOROID_LIMITATION) == 1

    @staticmethod
    def _fallback_toroid_deck() -> str:
        result = {
            "filter_type": "butterworth",
            "freq_hz": 1e12,
            "impedance": 50.0,
            "capacitors": [],
            "inductors": [1e-6],
            "order": 1,
            "topology": "t",
        }
        return export_spice_deck(
            result, "lowpass", realization="nominal_build", parts=parts_for(result, "lowpass")
        )

    def test_nominal_deck_is_deterministic(self):
        config = BuildConfig(inductor_q=100, capacitor_q=200)
        first = export_spice_deck(
            _lp_result(),
            "lowpass",
            realization="nominal_build",
            config=config,
            parts=parts_for(_lp_result(), "lowpass"),
        )
        second = export_spice_deck(
            _lp_result(),
            "lowpass",
            realization="nominal_build",
            config=config,
            parts=parts_for(_lp_result(), "lowpass"),
        )
        assert first == second


class TestSpiceValidation:
    def test_invalid_realization_rejected(self):
        with pytest.raises(ValueError, match="realization"):
            export_spice_deck(_lp_result(), "lowpass", realization="measured")

    @pytest.mark.parametrize("config", [False, 0, {}, [], "config"])
    def test_wrong_config_type_is_rejected(self, config):
        with pytest.raises(ValueError, match="config must be a BuildConfig or None"):
            export_spice_deck(_lp_result(), "lowpass", config=config)

    @pytest.mark.parametrize(
        "category, key, value, message",
        [
            ("lowpass", "freq_hz", 1e308, "frequency span must be positive and finite"),
            ("lowpass", "freq_hz", float("nan"), "freq_hz must be positive and finite"),
            ("lowpass", "impedance", -50.0, "impedance must be positive and finite"),
            ("bandpass", "bw", 0.0, "bandpass f0 and bw must be positive and finite"),
            # 10 * bw is below the resolution of f0, so the sweep would have zero width.
            (
                "bandpass",
                "bw",
                1e-12,
                "bandpass bandwidth is too small relative to f0 to form a sweep span",
            ),
            # f0 + 10 * bw overflows binary64.
            ("bandpass", "bw", 1e308, "frequency span must be finite"),
        ],
    )
    def test_nonphysical_design_values_are_rejected_before_rendering(
        self, category, key, value, message
    ):
        result = _lp_result() if category == "lowpass" else _bp_result()
        result[key] = value
        with pytest.raises(ValueError, match=message):
            export_spice_deck(result, category)


class TestSpiceDeckIsAscii:
    """Readable comment text uses symbols like an en dash or Ω; the deck must stay ASCII."""

    @pytest.mark.parametrize(
        "argv",
        [
            ("lp", "bw", "pi", "10MHz", "-n", "7", "--format", "spice", "--inductor-q", "100"),
            ("bp", "bw", "top", "-f", "10MHz", "-b", "500kHz", "--format", "spice", "--qc", "500"),
            ("lp", "bw", "pi", "5GHz", "-n", "3", "--format", "spice"),
            ("bp", "bw", "top", "-f", "500MHz", "-b", "10MHz", "--format", "spice"),
        ],
    )
    def test_cli_decks_contain_only_ascii(self, monkeypatch, capsys, argv):
        deck = cli_stdout(monkeypatch, capsys, *argv)
        assert deck.isascii()
        # The comments that carry part ranges still read naturally in ASCII.
        assert "–" not in deck and "Ω" not in deck

    def test_unmapped_non_ascii_text_is_transliterated_not_refused(self, monkeypatch, capsys):
        """New wording with any other symbol must never break the export."""
        import filter_lib.shared.spice_export as spice_module

        monkeypatch.setattr(
            spice_module,
            "grouped_part_warnings",
            lambda _substitutions: ["Café part – 5 µH ≈ 2 Ω → check"],
        )
        deck = cli_stdout(
            monkeypatch,
            capsys,
            *("lp", "bw", "pi", "10MHz", "--format", "spice"),
            *("--spice-realization", "nominal-build"),
        )

        assert deck.isascii()
        assert "* warning: Cafe part - 5 uH ? 2 ohm ? check" in deck


def test_a_capacitor_tee_is_written_as_two_arms_and_a_shunt_on_its_own_junction(
    monkeypatch, capsys
):
    """R1's couplers are Ts: each arm runs from its tank to a junction after the port nodes,
    the shunt and the junction stray from that junction to ground, every name led by its kind
    letter, and the names comment joins a T's parts with commas (a pair's with ``+``)."""
    from tests.cli_parity_helpers import cli_stdout

    deck = cli_stdout(
        monkeypatch,
        capsys,
        *("bp", "ch", "top", "-f", "144MHz", "-b", "5MHz", "-n", "3", "-r", "0.1"),
        *("--format", "spice", "--spice-realization", "chosen-parts"),
    )
    lines = {line.split()[0]: line.split()[1:] for line in deck.splitlines() if line[:1] == "C"}
    for index, (left, right) in ((1, ("1", "2")), (2, ("2", "3"))):
        junction = lines[f"CK{index}A"][1]
        assert int(junction) > 5  # after the tanks (1-3) and the ports (4, 5)
        assert lines[f"CK{index}A"][:2] == [left, junction]
        assert lines[f"CK{index}B"][:2] == [junction, right]
        assert lines[f"CK{index}G"][:2] == [junction, "0"]
        assert lines[f"CSTRAY_CK{index}G"][:2] == [junction, "0"]
    assert "CK1" not in lines
    assert "CK1A,CK1B,CK1G=Cs12" in deck and "CK2A,CK2B,CK2G=Cs23" in deck
    assert "* part used: CK1 E24 capacitor T calculated=" in deck


def test_adjustable_parts_are_written_with_their_trimmers_and_series_inductances(
    monkeypatch, capsys
):
    """R1 with an adjustable T and adjustable tapped ends: each T's trimmer ``CTRIM_CK<i>`` runs
    from its junction to ground through ``LTRIM_CK<i>``; each end's trimmer ``CTRIM_CIN``
    (``CTRIM_COUT``) runs from its tap to ground through ``LTRIM_CIN``; the names comment lists
    a T's parts with commas, its trimmer among them, and joins an end's part to ground and its
    trimmer with ``+``."""
    from filter_lib.design import DesignRequest, design, export_spice
    from tests.cli_parity_helpers import cli_stdout

    deck = cli_stdout(
        monkeypatch,
        capsys,
        *("bp", "ch", "top", "-f", "144MHz", "-b", "5MHz", "-n", "3", "-r", "0.1"),
        *("--coupler-parts", "adjustable-tee", "--end-coupling", "adjustable-tapped"),
        *("--format", "spice", "--spice-realization", "chosen-parts"),
    )
    lines = {line.split()[0]: line.split()[1:] for line in deck.splitlines() if line[:1] in "CL"}
    for index in (1, 2):
        junction = lines[f"CK{index}A"][1]
        trimmer = lines[f"CTRIM_CK{index}"]
        assert trimmer[0] == junction
        assert lines[f"LTRIM_CK{index}"] == [trimmer[1], "0", "1e-08"]
        assert lines[f"CSTRAY_CK{index}G"][:2] == [junction, "0"]
    for name, tap in (("CIN", "4"), ("COUT", "5")):
        trimmer = lines[f"CTRIM_{name}"]
        assert trimmer[0] == tap
        assert lines[f"LTRIM_{name}"][1] == "0"
    names = next(line for line in deck.splitlines() if line.startswith("* names:"))
    assert "CK1A,CK1B,CTRIM_CK1=Cs12" in names
    assert "CIN2+CTRIM_CIN=Ce_in2" in names
    assert "* part used: CK1 E24 adjustable capacitor T calculated=" in deck
    assert "* trimmer: CTRIM_CIN is this tapped end's trimmer" in deck
    assert "CTRIM_CK1" not in export_spice(
        design(
            DesignRequest(
                "bandpass",
                "chebyshev",
                "top",
                144e6,
                50.0,
                3,
                0.1,
                bandwidth_hz=5e6,
                coupler_parts="adjustable-tee",
            )
        ),
        "exact",
    )
