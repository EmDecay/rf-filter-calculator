"""Simulation-gated acceptance tests: build the prescribed circuits, measure them.

The solver itself is validated against analytic references; LP/HP designs are
locked in as regression (their math is known-good), and the bandpass Top-C
acceptance matrix gates the synthesized response against the design spec.
"""

import functools
import math
import re
import time

import pytest

from filter_lib.bandpass.bandpass_design import calculate_bandpass_preset
from filter_lib.bandpass.calculations import calculate_bandpass_filter
from filter_lib.bandpass.g_values import get_g_values
from filter_lib.bandpass.ideal_response import chebyshev_3db_deviation
from filter_lib.bandpass.response_verification import validate_netlist_shape
from filter_lib.shared.band_presets import band_preset_names
from filter_lib.shared.cancellation import DesignCancelled
from filter_lib.shared.lp_hp_base_calculations import (
    calculate_highpass_bessel,
    calculate_highpass_butterworth,
    calculate_highpass_chebyshev,
    calculate_lowpass_bessel,
    calculate_lowpass_butterworth,
    calculate_lowpass_chebyshev,
)
from filter_lib.shared.netlist_builders import (
    CircuitElement,
    NamedCircuit,
    build_bandpass_top_c_netlist,
    build_hp_netlist,
    build_lp_netlist,
    build_named_circuit,
)
from filter_lib.shared.netlist_simulation import (
    Branch,
    find_3db_edges,
    logspace,
    passband_ripple_db,
    solve_s21,
    solve_transducer_power_gain,
)
from filter_lib.shared.nodal_solver import make_transducer_gain_evaluator
from tests import band_preset_oracle as oracle
from tests import bandpass_response_oracle as response_oracle


def test_netlist_facades_preserve_models_builders_solver_and_measurements():
    from filter_lib.shared import netlist_builders, netlist_simulation
    from filter_lib.shared.circuit_model import (
        Branch as ExtractedBranch,
    )
    from filter_lib.shared.circuit_model import (
        CircuitElement as ExtractedCircuitElement,
    )
    from filter_lib.shared.circuit_model import (
        NamedCircuit as ExtractedNamedCircuit,
    )
    from filter_lib.shared.nodal_solver import solve_s21 as extracted_solve_s21
    from filter_lib.shared.response_measurement import (
        find_3db_edges as extracted_find_3db_edges,
    )

    assert CircuitElement is ExtractedCircuitElement
    assert NamedCircuit is ExtractedNamedCircuit
    assert Branch == ExtractedBranch
    assert netlist_builders.CircuitElement is ExtractedCircuitElement
    assert netlist_simulation.solve_s21 is extracted_solve_s21
    assert netlist_simulation.find_3db_edges is extracted_find_3db_edges


def _lp_result(filter_type: str, fc: float, z0: float, n: int, topology: str, ripple=0.5) -> dict:
    if filter_type == "butterworth":
        caps, inds, order = calculate_lowpass_butterworth(fc, z0, n, topology)
    elif filter_type == "chebyshev":
        caps, inds, order = calculate_lowpass_chebyshev(fc, z0, ripple, n, topology)
    else:
        caps, inds, order = calculate_lowpass_bessel(fc, z0, n, topology)
    return {"capacitors": caps, "inductors": inds, "order": order, "topology": topology}


def _hp_result(filter_type: str, fc: float, z0: float, n: int, topology: str, ripple=0.5) -> dict:
    if filter_type == "butterworth":
        inds, caps, order = calculate_highpass_butterworth(fc, z0, n, topology)
    elif filter_type == "chebyshev":
        inds, caps, order = calculate_highpass_chebyshev(fc, z0, ripple, n, topology)
    else:
        inds, caps, order = calculate_highpass_bessel(fc, z0, n, topology)
    return {"capacitors": caps, "inductors": inds, "order": order, "topology": topology}


class TestSolverSelfTests:
    """Solver vs analytic references."""

    def test_rc_shunt_matches_analytic(self):
        """Shunt C between 50 Ω source and load: |S21| = |2/(2 + jωC·50)|."""
        rs = rl = 50.0
        c = 100e-12
        freqs = logspace(5, 9, 41)
        mags = solve_s21(1, [(1, 0, "C", c)], rs, rl, 1, 1, freqs)
        for f, measured in zip(freqs, mags):
            omega = 2 * math.pi * f
            analytic = abs(2 / (2 + 1j * omega * c * rs))
            assert abs(measured - analytic) <= 1e-9

    def test_series_resistor_matches_analytic(self):
        """Series R: |S21| = 2·rl/(rs + R + rl), flat over frequency."""
        rs, rl, r = 50.0, 50.0, 100.0
        mags = solve_s21(2, [(1, 2, "R", r)], rs, rl, 1, 2, [1e3, 1e6, 1e9])
        analytic = 2 * rl / (rs + r + rl)
        for measured in mags:
            assert abs(measured - analytic) <= 1e-9

    @pytest.mark.parametrize(
        "resistance",
        [
            50.0,
            # A 1e-9 Ω branch against 50 Ω ports exceeds the float solver's dynamic range.
            1e-9,
        ],
    )
    def test_floating_node_raises(self, resistance):
        with pytest.raises(ValueError, match="Singular nodal matrix"):
            # Node 3 has no connection at all -> zero row in the nodal matrix
            solve_s21(3, [(1, 2, "R", resistance)], 50.0, 50.0, 1, 2, [1e6])

    def test_isolated_output_reports_zero_transmission(self):
        """Grounded but unconnected ports are a valid circuit with no transfer."""
        assert solve_transducer_power_gain(2, [], 50.0, 50.0, 1, 2, [1e6]) == [0.0]

    def test_high_dynamic_range_cancelling_reactances_match_abcd_cascade(self):
        """At ω = 1 rad/s a shunt 1 H and series 1 F cancel at the input node, leaving
        only the 1e-8 S source conductance on the diagonal; the solve must pivot."""
        rs, rl, series_r = 1e8, 1.0, 2.0
        branches = [(1, 0, "L", 1.0), (1, 2, "C", 1.0), (2, 3, "R", series_r)]
        (gain,) = solve_transducer_power_gain(3, branches, rs, rl, 1, 3, [1 / (2 * math.pi)])

        # ABCD: shunt Y_L = -j, then series Z_C = -j and series R.
        a, b, c, d = 1, 0, -1j, 1
        a, b, c, d = a, a * (-1j + series_r) + b, c, c * (-1j + series_r) + d
        expected = 4 * rs * rl / abs(a * rl + b + c * rs * rl + d * rs) ** 2
        assert gain == pytest.approx(expected, rel=1e-9, abs=0)

    def test_non_positive_terminations_rejected(self):
        with pytest.raises(ValueError, match="must be positive"):
            solve_s21(1, [(1, 0, "C", 1e-12)], 0.0, 50.0, 1, 1, [1e6])
        with pytest.raises(ValueError, match="must be positive"):
            solve_s21(1, [(1, 0, "C", 1e-12)], 50.0, float("inf"), 1, 1, [1e6])

    def test_unknown_branch_kind_rejected(self):
        with pytest.raises(ValueError, match="Unknown branch kind"):
            solve_s21(1, [(1, 0, "X", 1.0)], 50.0, 50.0, 1, 1, [1e6])

    def test_branch_node_out_of_range_rejected(self):
        with pytest.raises(ValueError, match="out of range"):
            solve_s21(1, [(1, 2, "C", 1e-12)], 50.0, 50.0, 1, 1, [1e6])

    @pytest.mark.parametrize("node", [True, 1.0, "1"])
    @pytest.mark.parametrize("solver", [solve_s21, solve_transducer_power_gain])
    def test_port_nodes_require_exact_integers(self, solver, node):
        with pytest.raises(ValueError, match="must be integers"):
            solver(1, [], 50.0, 50.0, node, 1, [1e6])
        with pytest.raises(ValueError, match="must be integers"):
            solver(1, [], 50.0, 50.0, 1, node, [1e6])

    def test_unequal_ports_report_analytic_transducer_power_gain(self):
        """A direct Rs/Rl divider has Gt = 4*Rs*Rl/(Rs+Rl)^2."""
        rs, rl = 25.0, 100.0
        (gain,) = solve_transducer_power_gain(1, [], rs, rl, 1, 1, [1e6])
        assert gain == pytest.approx(4.0 * rs * rl / (rs + rl) ** 2, rel=1e-12)

    @pytest.mark.parametrize(
        ("rs", "rl"),
        [
            (1e308, 1.0),
            (1e300, 1.0),
            (1.0, 1e-300),
            (1e308, 1e308),
            (1e-308, 1e-308),
            (1e-309, 1e-309),
            (1e-320, 1e-320),
            (5e-324, 5e-324),
        ],
    )
    def test_direct_divider_is_scale_safe_for_extreme_finite_ports(self, rs, rl):
        (gain,) = solve_transducer_power_gain(1, [], rs, rl, 1, 1, [1e6])
        ratio = min(rs, rl) / max(rs, rl)
        expected = 4.0 * ratio / (1.0 + ratio) ** 2

        assert math.isfinite(gain)
        # abs=0: several expected gains are ~1e-300, far below approx's default abs floor.
        assert gain == pytest.approx(expected, rel=1e-12, abs=0)

    @pytest.mark.parametrize("series_resistance", [1e-8, 1e-10, 1e-12, 1e-14, 1e-16])
    def test_near_short_series_resistor_retains_analytic_passive_gain(self, series_resistance):
        (gain,) = solve_transducer_power_gain(
            2,
            [(1, 2, "R", series_resistance)],
            1.0,
            1.0,
            1,
            2,
            [1e6],
        )
        expected = 4.0 / (2.0 + series_resistance) ** 2

        assert gain <= 1.0
        assert gain == pytest.approx(expected, rel=1e-12, abs=1e-15)

    def test_subnormal_series_resistor_with_tiny_ports_is_not_false_singular(self):
        rs = rl = 1e-200
        (gain,) = solve_transducer_power_gain(2, [(1, 2, "R", 5e-324)], rs, rl, 1, 2, [1e6])
        expected = 4.0 / (2.0 + 5e-324 / rs) ** 2

        assert gain <= 1.0
        assert gain == pytest.approx(expected, rel=1e-12)

    def test_equal_port_s21_remains_sqrt_transducer_gain(self):
        branches = [(1, 2, "R", 25.0)]
        gains = solve_transducer_power_gain(2, branches, 50.0, 50.0, 1, 2, [1e6])
        mags = solve_s21(2, branches, 50.0, 50.0, 1, 2, [1e6])
        assert mags[0] ** 2 == pytest.approx(gains[0], rel=1e-12)

    @pytest.mark.parametrize("kind, value, series_resistance", [("L", 2e-6, 3.0), ("C", 1e-9, 4.0)])
    def test_lossy_reactive_branch_matches_series_impedance(self, kind, value, series_resistance):
        rs, rl, freq = 50.0, 75.0, 2e6
        omega = 2.0 * math.pi * freq
        reactance = 1j * omega * value if kind == "L" else 1.0 / (1j * omega * value)
        expected = 4.0 * rs * rl / abs(rs + rl + series_resistance + reactance) ** 2

        (gain,) = solve_transducer_power_gain(
            2,
            [(1, 2, kind, value, series_resistance)],
            rs,
            rl,
            1,
            2,
            [freq],
        )

        assert gain == pytest.approx(expected, rel=1e-12)

    @pytest.mark.parametrize(
        "branches, freqs, message",
        [
            ([(1, 1, "C", 1e-9, -1.0)], [1e6], "series resistance"),
            ([(1, 1, "L", float("inf"))], [1e6], "value"),
            ([], [0.0], "frequencies"),
        ],
    )
    def test_lossy_solver_rejects_invalid_values(self, branches, freqs, message):
        with pytest.raises(ValueError, match=message):
            solve_transducer_power_gain(1, branches, 50.0, 50.0, 1, 1, freqs)


def _evaluator_circuit(category: str) -> tuple[int, list, int, int]:
    if category == "lowpass":
        circuit = build_named_circuit(_lp_result("chebyshev", 10e6, 50.0, 5, "pi"), category)
    elif category == "highpass":
        circuit = build_named_circuit(_hp_result("butterworth", 14e6, 50.0, 5, "t"), category)
    else:
        circuit = build_named_circuit(
            calculate_bandpass_filter(14.175e6, 350e3, 50, 3, "butterworth", "top"), category
        )
    return circuit.n_nodes, circuit.branches(), circuit.in_node, circuit.out_node


class TestTransducerGainEvaluator:
    """The validate-once evaluator must be arithmetically identical to the list solver."""

    @pytest.mark.parametrize("category", ["lowpass", "highpass", "bandpass"])
    def test_matches_list_solver_exactly_on_dense_grid(self, category):
        n_nodes, branches, in_node, out_node = _evaluator_circuit(category)
        freqs = logspace(5, 8.5, 701)
        evaluate = make_transducer_gain_evaluator(n_nodes, branches, 50.0, 75.0, in_node, out_node)

        expected = solve_transducer_power_gain(
            n_nodes, branches, 50.0, 75.0, in_node, out_node, freqs
        )

        assert [evaluate(frequency) for frequency in freqs] == expected

    def test_matches_list_solver_exactly_through_decimal_fallback(self, monkeypatch):
        from filter_lib.shared import nodal_solver

        decimal_calls = []
        real_decimal_solver = nodal_solver.solve_decimal_nodal

        def counting_decimal_solver(*args):
            decimal_calls.append(args)
            return real_decimal_solver(*args)

        monkeypatch.setattr(nodal_solver, "solve_decimal_nodal", counting_decimal_solver)
        branches = [(1, 2, "R", 1e-9), (2, 0, "C", 1e-12), (2, 3, "L", 1e-6, 0.5)]
        freqs = logspace(5, 9, 81)
        evaluate = make_transducer_gain_evaluator(3, branches, 50.0, 50.0, 1, 3)

        expected = solve_transducer_power_gain(3, branches, 50.0, 50.0, 1, 3, freqs)
        list_decimal_calls = len(decimal_calls)
        actual = [evaluate(frequency) for frequency in freqs]

        assert list_decimal_calls == len(freqs)
        assert len(decimal_calls) == 2 * len(freqs)
        assert actual == expected

    @pytest.mark.parametrize("frequency", [0.0, -1.0, math.nan, math.inf, True, "1e6"])
    def test_rejects_invalid_frequency_with_list_solver_message(self, frequency):
        evaluate = make_transducer_gain_evaluator(1, [(1, 0, "C", 1e-12)], 50.0, 50.0, 1, 1)
        with pytest.raises(ValueError, match="frequencies must be positive and finite"):
            evaluate(frequency)

    @pytest.mark.parametrize(
        "arguments, message",
        [
            ((0, [], 50.0, 50.0, 1, 1), "n_nodes must be a positive integer"),
            ((1, [], 0.0, 50.0, 1, 1), "rs must be positive and finite"),
            ((1, [], 50.0, math.inf, 1, 1), "rl must be positive and finite"),
            ((1, [], 50.0, 50.0, 1, 2), "within 1..n_nodes"),
            ((1, [(1, 2, "C", 1e-12)], 50.0, 50.0, 1, 1), "out of range"),
        ],
    )
    def test_validates_circuit_once_at_construction(self, arguments, message):
        with pytest.raises(ValueError, match=message):
            make_transducer_gain_evaluator(*arguments)


class TestNamedCircuitBuilders:
    @pytest.mark.parametrize(
        "category, result, names",
        [
            (
                "lowpass",
                {
                    "topology": "pi",
                    "order": 3,
                    "capacitors": [1e-9, 2e-9],
                    "inductors": [3e-6],
                },
                ["C1", "L1", "C2"],
            ),
            (
                "highpass",
                {
                    "topology": "t",
                    "order": 3,
                    "capacitors": [1e-9, 2e-9],
                    "inductors": [3e-6],
                },
                ["C1", "L1", "C2"],
            ),
            (
                "bandpass",
                {
                    "n_resonators": 2,
                    "L_resonant": 1e-6,
                    "c_tank": [10e-12, 11e-12],
                    "c_coupling": [2e-12],
                    "c_end_in": 3e-12,
                    "c_end_out": 4e-12,
                },
                ["CT1", "LT1", "CT2", "LT2", "CK1", "CIN", "COUT"],
            ),
        ],
    )
    def test_named_topology_is_deterministic(self, category, result, names):
        circuit = build_named_circuit(result, category)
        assert [element.name for element in circuit.elements] == names
        assert len(set(names)) == len(names)

    @pytest.mark.parametrize(
        "category, builder, result",
        [
            (
                "lowpass",
                build_lp_netlist,
                {
                    "topology": "pi",
                    "order": 3,
                    "capacitors": [1e-9, 2e-9],
                    "inductors": [3e-6],
                },
            ),
            (
                "highpass",
                build_hp_netlist,
                {
                    "topology": "t",
                    "order": 3,
                    "capacitors": [1e-9, 2e-9],
                    "inductors": [3e-6],
                },
            ),
            (
                "bandpass",
                build_bandpass_top_c_netlist,
                {
                    "n_resonators": 2,
                    "L_resonant": 1e-6,
                    "c_tank": [10e-12, 11e-12],
                    "c_coupling": [2e-12],
                    "c_end_in": 3e-12,
                    "c_end_out": 4e-12,
                },
            ),
        ],
    )
    def test_legacy_branch_builders_derive_from_named_topology(self, category, builder, result):
        circuit = build_named_circuit(result, category)
        assert builder(result) == circuit.as_legacy_netlist()


class TestSolverInputValidation:
    def test_out_of_range_port_node_rejected(self):
        with pytest.raises(ValueError, match="in_node and out_node"):
            solve_s21(n_nodes=2, branches=[], rs=50, rl=50, in_node=1, out_node=3, freqs=[1e6])

    @pytest.mark.parametrize("n_nodes", [0, True, 2.0])
    def test_node_count_must_be_positive_integer(self, n_nodes):
        with pytest.raises(ValueError, match="n_nodes must be a positive integer"):
            solve_s21(n_nodes, [], 50.0, 50.0, 1, 1, [1e6])

    @pytest.mark.parametrize(
        "branch, message",
        [
            ("1-0-C", "Branch must be a tuple or list"),
            ((1, 0, "C"), "four fields plus optional series resistance"),
            ((1, 0, "C", 1e-12, 0.0, 0.0, 0.0), "four fields plus optional series resistance"),
            ((1, 0, "C", 0.0), "branch value must be positive and finite"),
            ((1, 0, "R", 50.0, 1.0), "resistor branches cannot specify a series resistance"),
            # The sixth field is a capacitor's series inductance (a trimmer's).
            ((1, 0, "L", 1e-9, 0.0, 1e-9), "only capacitor branches can specify a series"),
            ((1, 0, "C", 1e-12, 0.0, -1e-9), "series inductance must be finite and non-negative"),
        ],
    )
    def test_malformed_branch_rejected(self, branch, message):
        with pytest.raises(ValueError, match=message):
            solve_s21(1, [branch], 50.0, 50.0, 1, 1, [1e6])

    def test_logspace_requires_two_points(self):
        with pytest.raises(ValueError, match="points must be >= 2"):
            logspace(0, 1, 1)

    def test_output_voltage_beyond_the_float_range_is_a_clear_value_error(self):
        branches = [
            (1, 2, "C", 1.9151111077974432),
            (2, 0, "L", 0.522162915732912),
            (2, 3, "L", 1.342559409883648e308),
        ]

        with pytest.raises(ValueError, match="output voltage magnitude must be finite"):
            solve_transducer_power_gain(3, branches, 1e-309, 1.6e308, 1, 3, [1 / (2 * math.pi)])


class TestEdgeFinding:
    def test_find_3db_edges_interpolates(self):
        """Synthetic triangle response: edges at the sqrt(1/2) crossings."""
        freqs = [1.0, 2.0, 3.0, 4.0, 5.0]
        mags = [0.1, 0.9, 1.0, 0.9, 0.1]
        f_lo, f_hi = find_3db_edges(freqs, mags)
        threshold = 1 / math.sqrt(2)
        expected_lo = 1.0 + (threshold - 0.1) / (0.9 - 0.1)
        expected_hi = 5.0 + (threshold - 0.1) / (0.9 - 0.1) * (4.0 - 5.0)
        assert f_lo == pytest.approx(expected_lo)
        assert f_hi == pytest.approx(expected_hi)

    def test_find_3db_edges_grid_boundary(self):
        """Response above threshold at the grid edge returns the boundary freq."""
        freqs = [1.0, 2.0, 3.0]
        mags = [1.0, 0.9, 0.1]
        f_lo, f_hi = find_3db_edges(freqs, mags)
        assert f_lo == 1.0
        assert 2.0 < f_hi < 3.0

    def test_find_3db_edges_uses_reference_passband_peak(self):
        """A stronger disconnected spur cannot re-baseline the intended passband."""
        freqs = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]
        mags = [0.1, 0.7, 0.55, 0.1, 0.1, 1.0, 0.8, 0.1, 0.1]

        f_lo, f_hi = find_3db_edges(freqs, mags, reference_frequency=2.0)

        assert f_lo is not None and 1.0 < f_lo < 2.0
        assert f_hi is not None and 3.0 < f_hi < 4.0

    def test_passband_ripple_requires_points(self):
        with pytest.raises(ValueError, match="below f_limit"):
            passband_ripple_db([10.0], [1.0], 5.0)

    @pytest.mark.parametrize("reference", [True, "2", float("nan")])
    def test_find_edges_rejects_non_real_reference(self, reference):
        with pytest.raises(ValueError, match="positive and finite"):
            find_3db_edges([1.0, 2.0], [0.5, 1.0], reference_frequency=reference)

    @pytest.mark.parametrize("limit", [True, "2", float("inf")])
    def test_passband_ripple_rejects_non_real_limit(self, limit):
        with pytest.raises(ValueError, match="positive and finite"):
            passband_ripple_db([1.0, 2.0], [1.0, 1.0], limit)

    @pytest.mark.parametrize(
        ("freqs", "mags", "message"),
        [
            ([1.0, float("nan")], [1.0, 0.5], "frequencies"),
            ([1.0, 2.0], [1.0, float("inf")], "magnitudes"),
            ([1.0, True], [1.0, 0.5], "frequencies"),
            ([1.0, 2.0], [1.0, True], "magnitudes"),
        ],
    )
    def test_measurement_helpers_reject_invalid_arrays(self, freqs, mags, message):
        with pytest.raises(ValueError, match=message):
            find_3db_edges(freqs, mags)
        with pytest.raises(ValueError, match=message):
            passband_ripple_db(freqs, mags, 2.0)

    def test_empty_edges_still_validate_reference(self):
        with pytest.raises(ValueError, match="reference_frequency"):
            find_3db_edges([], [], reference_frequency=True)

    @pytest.mark.parametrize(
        "freqs, mags",
        [
            ([], []),
            # No transmission anywhere: there is no peak to measure edges against.
            ([1.0, 2.0, 3.0], [0.0, 0.0, 0.0]),
        ],
    )
    def test_responses_without_a_peak_have_no_edges(self, freqs, mags):
        assert find_3db_edges(freqs, mags) == (None, None)

    @pytest.mark.parametrize(
        "freqs, mags, message",
        [
            ([1.0, 2.0], [1.0], "same length"),
            ([1.0, 3.0, 2.0], [0.5, 1.0, 0.5], "strictly increasing"),
            ([1.0, 1.0], [0.5, 1.0], "strictly increasing"),
        ],
    )
    def test_find_edges_rejects_malformed_response_grids(self, freqs, mags, message):
        with pytest.raises(ValueError, match=message):
            find_3db_edges(freqs, mags)

    @pytest.mark.parametrize(
        "arguments, message",
        [
            ((True, 1.0, 3), "exponents must be finite"),
            ((0.0, "1", 3), "exponents must be finite"),
            ((0.0, 1.0, True), "points must be"),
            ((0.0, 400.0, 3), "values must be positive and finite"),
            ((-400.0, 0.0, 3), "values must be positive and finite"),
        ],
    )
    def test_logspace_rejects_invalid_or_nonfinite_grid(self, arguments, message):
        with pytest.raises(ValueError, match=message):
            logspace(*arguments)


class TestLowpassHighpassAcceptance:
    """Simulated -3 dB cutoffs for known-good LP/HP synthesis (regression lock)."""

    @pytest.mark.parametrize("n", [3, 5])
    @pytest.mark.parametrize("topology", ["pi", "t"])
    def test_lp_butterworth_cutoff(self, n, topology):
        fc = 10e6
        result = _lp_result("butterworth", fc, 50, n, topology)
        n_nodes, branches, in_node, out_node = build_lp_netlist(result)
        freqs = logspace(5.5, 8.5, 4001)
        mags = solve_s21(n_nodes, branches, 50, 50, in_node, out_node, freqs)
        _, f_hi = find_3db_edges(freqs, mags)
        assert f_hi == pytest.approx(fc, rel=0.005)

    @pytest.mark.parametrize("n", [3, 5])
    @pytest.mark.parametrize("topology", ["pi", "t"])
    def test_hp_butterworth_cutoff(self, n, topology):
        fc = 10e6
        result = _hp_result("butterworth", fc, 50, n, topology)
        n_nodes, branches, in_node, out_node = build_hp_netlist(result)
        freqs = logspace(5.5, 8.5, 4001)
        mags = solve_s21(n_nodes, branches, 50, 50, in_node, out_node, freqs)
        f_lo, _ = find_3db_edges(freqs, mags)
        assert f_lo == pytest.approx(fc, rel=0.005)

    @pytest.mark.parametrize("topology", ["pi", "t"])
    def test_lp_chebyshev_ripple_and_edge(self, topology):
        """0.5 dB Chebyshev n=5: ripple stays in [-0.52, 0.02] dB; fc is the ripple edge."""
        fc = 10e6
        result = _lp_result("chebyshev", fc, 50, 5, topology, ripple=0.5)
        n_nodes, branches, in_node, out_node = build_lp_netlist(result)
        freqs = logspace(6, 8, 8001)
        mags = solve_s21(n_nodes, branches, 50, 50, in_node, out_node, freqs)
        max_db, min_db = passband_ripple_db(freqs, mags, fc)
        assert max_db <= 0.02
        assert min_db >= -0.52
        # Chebyshev passband edge: attenuation equals the ripple at fc
        (mag_fc,) = solve_s21(n_nodes, branches, 50, 50, in_node, out_node, [fc])
        assert 20 * math.log10(mag_fc) == pytest.approx(-0.5, abs=0.05)

    def test_lp_bessel_cutoff(self):
        fc = 10e6
        result = _lp_result("bessel", fc, 50, 3, "pi")
        n_nodes, branches, in_node, out_node = build_lp_netlist(result)
        freqs = logspace(5.5, 8.5, 4001)
        mags = solve_s21(n_nodes, branches, 50, 50, in_node, out_node, freqs)
        _, f_hi = find_3db_edges(freqs, mags)
        assert f_hi == pytest.approx(fc, rel=0.01)

    def test_hp_bessel_cutoff(self):
        fc = 10e6
        result = _hp_result("bessel", fc, 50, 3, "t")
        n_nodes, branches, in_node, out_node = build_hp_netlist(result)
        freqs = logspace(5.5, 8.5, 4001)
        mags = solve_s21(n_nodes, branches, 50, 50, in_node, out_node, freqs)
        f_lo, _ = find_3db_edges(freqs, mags)
        assert f_lo == pytest.approx(fc, rel=0.01)

    @pytest.mark.parametrize("fc", [1e3, 1e9])
    def test_lp_extreme_frequency_corners(self, fc):
        """Numerical stability at extreme component ratios (1 kHz and 1 GHz)."""
        result = _lp_result("butterworth", fc, 50, 5, "pi")
        n_nodes, branches, in_node, out_node = build_lp_netlist(result)
        center = math.log10(fc)
        freqs = logspace(center - 1.5, center + 1.5, 4001)
        mags = solve_s21(n_nodes, branches, 50, 50, in_node, out_node, freqs)
        _, f_hi = find_3db_edges(freqs, mags)
        assert f_hi == pytest.approx(fc, rel=0.005)


_MATRIX_F0 = 10e6
# The original columns, then three wider ones up to the tested range (25% FBW).
_ORIGINAL_MATRIX_FBWS = (0.01, 0.02, 0.05, 0.10)
_WIDE_MATRIX_FBWS = (0.15, 0.20, 0.25)
_MATRIX_FBWS = _ORIGINAL_MATRIX_FBWS + _WIDE_MATRIX_FBWS
_MATRIX_RIPPLES = (0.1, 0.5, 1.0, 3.0)
# Each rejected cell maps to (user message pattern, solver reason chained as __cause__).
_END_COUPLING_TOO_WIDE = "bandwidth is too wide for the end capacitors"
_EDGES_NOT_PLACED = "^Could not place both -3 dB edges where requested .* Try a smaller ripple"


def _negative_tanks(*names: str) -> str:
    noun = "capacitor" if len(names) == 1 else "capacitors"
    return f"^Cannot realize this design: resonator {noun} {', '.join(names)} would be negative"


_UNSUPPORTED_MATRIX_CELLS = {
    ("bessel", 8, 0.10, None): (_END_COUPLING_TOO_WIDE, None),
    ("bessel", 9, 0.10, None): (_negative_tanks("Cp2"), None),
    ("chebyshev", 5, 0.02, 3.0): (_EDGES_NOT_PLACED, "Top-C calibration"),
    ("chebyshev", 7, 0.01, 3.0): (_EDGES_NOT_PLACED, "Top-C calibration"),
    ("chebyshev", 9, 0.02, 3.0): (_EDGES_NOT_PLACED, "Top-C calibration"),
    # The wide columns: Bessel ends that cannot couple and resonators that go negative.
    ("bessel", 6, 0.15, None): (_END_COUPLING_TOO_WIDE, None),
    ("bessel", 7, 0.15, None): (_negative_tanks("Cp2"), None),
    ("bessel", 8, 0.15, None): (_negative_tanks("Cp2"), None),
    ("bessel", 9, 0.15, None): (_negative_tanks("Cp1", "Cp2"), None),
    ("bessel", 5, 0.20, None): (_END_COUPLING_TOO_WIDE, None),
    ("bessel", 6, 0.20, None): (_negative_tanks("Cp2"), None),
    ("bessel", 7, 0.20, None): (_negative_tanks("Cp1", "Cp2"), None),
    ("bessel", 8, 0.20, None): (_negative_tanks("Cp1", "Cp2"), None),
    ("bessel", 9, 0.20, None): (_negative_tanks("Cp1", "Cp2", "Cp3"), None),
    ("bessel", 4, 0.25, None): (_END_COUPLING_TOO_WIDE, None),
    ("bessel", 5, 0.25, None): (_negative_tanks("Cp2"), None),
    ("bessel", 6, 0.25, None): (_negative_tanks("Cp1", "Cp2"), None),
    ("bessel", 7, 0.25, None): (_negative_tanks("Cp1", "Cp2", "Cp3"), None),
    ("bessel", 8, 0.25, None): (_negative_tanks("Cp1", "Cp2", "Cp3"), None),
    ("bessel", 9, 0.25, None): (_negative_tanks("Cp1", "Cp2", "Cp3", "Cp4"), None),
}
# The count per column for today's series synthesis: cells that pass the edge,
# outer-edge and shape gates, cells returned with a check missed, and rejected cells.
_SPEC_BASELINE_COUNTS = {0.15: (9, 19, 4), 0.20: (1, 26, 5), 0.25: (0, 26, 6)}

_EXHAUSTIVE_BANDPASS_MATRIX = tuple(
    (filter_type, order, fbw, None)
    for filter_type in ("butterworth", "bessel")
    for order in range(2, 10)
    for fbw in _MATRIX_FBWS
) + tuple(
    ("chebyshev", order, fbw, ripple_db)
    for order in (3, 5, 7, 9)
    for fbw in _MATRIX_FBWS
    for ripple_db in _MATRIX_RIPPLES
)


def _matrix_case_id(case: tuple[str, int, float, float | None]) -> str:
    filter_type, order, fbw, ripple_db = case
    ripple_suffix = "" if ripple_db is None else f"-r{ripple_db:g}"
    return f"{filter_type}-n{order}-fbw{fbw:g}{ripple_suffix}"


@functools.cache
def _matrix_outcome(cell: tuple[str, int, float, float | None]) -> tuple[object, dict | None]:
    """One synthesis per cell, shared by its own test and the column counts.

    Returns the result and its independent measurement, or the rejection and ``None``.
    """
    filter_type, order, fbw, ripple_db = cell
    f0 = _MATRIX_F0
    kwargs = {} if ripple_db is None else {"ripple_db": ripple_db}
    try:
        result = calculate_bandpass_filter(f0, f0 * fbw, 50, order, filter_type, "top", **kwargs)
    except ValueError as exc:
        return exc, None
    return result, response_oracle.independent_top_c_validation(result, f0, f0 * fbw)


def _column_counts(fbws: tuple[float, ...]) -> tuple[int, int, int]:
    """Independently validated, returned with a check missed, and rejected cells."""
    counts = {"validated": 0, "not_confirmed": 0, "rejected": 0}
    for cell in _EXHAUSTIVE_BANDPASS_MATRIX:
        if cell[2] not in fbws:
            continue
        result, independent = _matrix_outcome(cell)
        if independent is None:
            counts["rejected"] += 1
            continue
        status, _ = response_oracle.independent_response_check(
            result, _MATRIX_F0, _MATRIX_F0 * cell[2], independent
        )
        counts[status] += 1
    return counts["validated"], counts["not_confirmed"], counts["rejected"]


class TestBandpassTopCAcceptance:
    """The Top-C circuit as prescribed must realize the designed response.

    The exhaustive matrix runs from 1% to 25% FBW, the tested range. Each cell's own
    independently measured edge, outer-edge and shape gates decide its status: ``validated``
    when all pass, ``not_confirmed`` with the failed checks otherwise.
    """

    def test_matrix_definition_has_all_224_requested_cells(self):
        assert len(_EXHAUSTIVE_BANDPASS_MATRIX) == 224
        assert sum(cell[2] in _WIDE_MATRIX_FBWS for cell in _EXHAUSTIVE_BANDPASS_MATRIX) == 96

    @pytest.mark.parametrize("fbw", _WIDE_MATRIX_FBWS)
    def test_each_wide_column_matches_the_spec_baseline(self, fbw):
        """The counts recorded for today's series synthesis before the rule changed, as a
        cross-check."""
        assert _column_counts((fbw,)) == _SPEC_BASELINE_COUNTS[fbw]

    def test_the_original_columns_keep_their_outcomes(self):
        """106 validated, 17 not and 5 rejected with the ripple sampled on the sweep alone;
        measured at the ripple band's own edges too, three 10% Chebyshev cells (three and five
        resonators at 1 dB, seven at 0.5 dB) miss the ripple limit by 0.006 to 0.021 dB."""
        assert _column_counts(_ORIGINAL_MATRIX_FBWS) == (103, 20, 5)
        for cell in (
            ("chebyshev", 3, 0.10, 1.0),
            ("chebyshev", 5, 0.10, 1.0),
            ("chebyshev", 7, 0.10, 0.5),
        ):
            result, _ = _matrix_outcome(cell)
            assert result["synthesis_validation"]["failed_checks"] == ["ripple"], cell

    @pytest.mark.parametrize(
        "filter_type, order, fbw, ripple_db",
        _EXHAUSTIVE_BANDPASS_MATRIX,
        ids=[_matrix_case_id(case) for case in _EXHAUSTIVE_BANDPASS_MATRIX],
    )
    def test_exhaustive_response_matrix(self, filter_type, order, fbw, ripple_db):
        f0 = _MATRIX_F0
        cell = (filter_type, order, fbw, ripple_db)
        result, independent = _matrix_outcome(cell)
        if cell in _UNSUPPORTED_MATRIX_CELLS:
            message, solver_reason = _UNSUPPORTED_MATRIX_CELLS[cell]
            assert isinstance(result, ValueError), f"{cell} was not rejected"
            assert re.search(message, str(result)), str(result)
            if solver_reason is not None:
                # Users see one plain message; the solver's reason stays on the chain.
                assert solver_reason in str(result.__cause__)
            return
        assert independent is not None, f"{cell} was rejected: {result}"
        validation = result["synthesis_validation"]

        lower_error = independent["f_low"] / result["f_low"] - 1.0
        upper_error = independent["f_high"] / result["f_high"] - 1.0
        outer_lower_error = independent["outer_f_low"] / result["f_low"] - 1.0
        outer_upper_error = independent["outer_f_high"] / result["f_high"] - 1.0
        assert abs(lower_error) <= 1e-3
        assert abs(upper_error) <= 1e-3
        assert validation["measured_f_low_hz"] == pytest.approx(independent["f_low"], rel=2e-5)
        assert validation["measured_f_high_hz"] == pytest.approx(independent["f_high"], rel=2e-5)
        assert validation["measured_outer_f_low_hz"] == pytest.approx(
            independent["outer_f_low"], rel=2e-5
        )
        assert validation["measured_outer_f_high_hz"] == pytest.approx(
            independent["outer_f_high"], rel=2e-5
        )
        assert validation["connected_region_count"] == independent["connected_region_count"]
        assert validation["internal_hole_count"] == max(
            0, independent["connected_region_count"] - 1
        )

        max_stopband_error = max(
            abs(actual_db - ideal_db)
            for actual_db, ideal_db in independent["stopband_samples"].values()
        )
        shape_ok = (
            independent["max_passband_shape_error_db"] <= 0.30
            and max_stopband_error <= response_oracle.STOPBAND_SAMPLE_ERROR_LIMIT_DB
        )
        if filter_type == "chebyshev":
            shape_ok = shape_ok and independent["measured_ripple_db"] <= ripple_db + 0.20
        status, failed_checks = response_oracle.independent_response_check(
            result, f0, f0 * fbw, independent
        )
        # Each verdict is decided far above the rounding of two independent measurements.
        assert (
            response_oracle.closest_limit_margin_db(result, independent)
            > response_oracle.LIMIT_MARGIN_DB
        )
        assert validation["shape_validated"] is shape_ok
        assert validation["outer_skirt_edge_validated"] is (
            independent["connected_region_count"] == 1
            and max(abs(outer_lower_error), abs(outer_upper_error)) <= 1e-3
        )
        # Each gate separately, then the status they decide.
        independently_validated = status == "validated"
        assert validation["failed_checks"] == failed_checks
        assert result["response_validation_status"] == status
        assert validation["validated"] is independently_validated

        for key, (actual_db, ideal_db) in independent["stopband_samples"].items():
            assert math.isfinite(actual_db)
            assert math.isfinite(ideal_db)
            recorded = validation["stopband_samples"][key]
            assert recorded["actual_db"] == pytest.approx(actual_db, abs=1e-9)
            assert recorded["ideal_db"] == pytest.approx(ideal_db, abs=1e-9)
        assert validation["max_stopband_sample_error_db"] == pytest.approx(
            max_stopband_error, abs=1e-9
        )
        assert validation["stopband_samples_validated"] is (
            max_stopband_error <= response_oracle.STOPBAND_SAMPLE_ERROR_LIMIT_DB
        )
        assert validation["validation_limits"] == {
            "edge_error_rel": 1e-3,
            "passband_shape_error_db": 0.30,
            "chebyshev_ripple_allowance_db": 0.20,
            "representative_stopband_sample_error_db": response_oracle.STOPBAND_SAMPLE_ERROR_LIMIT_DB,
        }
        if independently_validated:
            assert max_stopband_error <= response_oracle.STOPBAND_SAMPLE_ERROR_LIMIT_DB

        assert validation["iterations"] <= 12
        assert validation["calibration_points"] == 401
        assert validation["validation_points"] == 2001

        if filter_type == "chebyshev" and ripple_db == 3.0:
            assert independent["connected_region_count"] > 1
            assert validation["outer_skirt_edge_validated"] is False
            assert result["response_validation_status"] == "not_confirmed"
            assert validation["failed_checks"][0] == "single_passband"
            assert any(
                "Only the edges of the range around the center were matched" in warning
                for warning in result["warnings"]
            )

    @pytest.mark.runtime_budget
    @pytest.mark.parametrize("order", [3, 9])
    def test_calibration_runtime_is_bounded(self, order):
        started = time.perf_counter()
        calculate_bandpass_filter(10e6, 0.5e6, 50, order, "butterworth", "top")
        assert time.perf_counter() - started < 2.0

    def test_chebyshev_arbitrary_ripple(self):
        """Formula-based g-values: a ripple between the matrix's table entries simulates
        with its own requested ripple, shape, and true -3 dB edges."""
        f0, bw = 10e6, 0.5e6
        result = calculate_bandpass_filter(f0, bw, 50, 3, "chebyshev", "top", ripple_db=0.25)
        independent = response_oracle.independent_top_c_validation(result, f0, bw)

        assert result["ripple_db"] == 0.25
        assert independent["connected_region_count"] == 1
        assert independent["f_low"] == pytest.approx(result["f_low"], rel=1e-3)
        assert independent["f_high"] == pytest.approx(result["f_high"], rel=1e-3)
        assert independent["measured_ripple_db"] == pytest.approx(0.25, abs=0.20)
        assert independent["max_passband_shape_error_db"] <= 0.30

    def test_bessel_asymmetric_prototype_has_distinct_end_caps(self):
        """Bessel g-values are asymmetric, so Qe_in/Qe_out = g1/gn and Ce_in != Ce_out."""
        result = calculate_bandpass_filter(10e6, 0.5e6, 50, 4, "bessel", "top")
        g_values = result["g_values"]
        assert result["qe_in"] / result["qe_out"] == pytest.approx(g_values[0] / g_values[-1])
        assert result["c_end_in"] != pytest.approx(result["c_end_out"], rel=0.1, abs=0)

    def test_infeasible_end_coupling_raises(self):
        """High-order Bessel at wide FBW needs Rp <= Z0: no real series-C exists."""
        with pytest.raises(ValueError, match="too wide for the end capacitors|would be negative"):
            calculate_bandpass_filter(10e6, 1.5e6, 50, 7, "bessel", "top")


@functools.cache
def _tapped_outcome(cell: tuple[str, int, float, float | None]) -> tuple[object, dict | None]:
    """One forced-tapped synthesis per cell, with its independent measurement (the verifier
    builds the tapped circuit itself), or the rejection and ``None``."""
    filter_type, order, fbw, ripple_db = cell
    kwargs = {} if ripple_db is None else {"ripple_db": ripple_db}
    try:
        result = calculate_bandpass_filter(
            _MATRIX_F0,
            _MATRIX_F0 * fbw,
            50,
            order,
            filter_type,
            "top",
            end_coupling="tapped",
            **kwargs,
        )
    except ValueError as exc:
        return exc, None
    return result, response_oracle.independent_top_c_validation(
        result, _MATRIX_F0, _MATRIX_F0 * fbw
    )


def _hand_conditions(cell: tuple[str, int, float, float | None]) -> set[int]:
    """The existence-test conditions an end fails at the calibration's start, by hand.

    With the tank impedance equal to the ports' (the matrix default), ``rho = 1 / Qe`` and
    ``h = C_node``, so condition 2 holds whenever ``rho < 1`` and ``rho != 1/2``; condition 3
    is the end coupling coefficient ``k`` reaching one half (the tap takes the other half).
    """
    filter_type, order, fbw, ripple_db = cell
    g = get_g_values(filter_type, order, ripple_db if ripple_db is not None else 0.5)
    start = fbw / chebyshev_3db_deviation(order, ripple_db) if ripple_db is not None else fbw
    failed = set()
    for qe_g, pair in ((g[0], (g[0], g[1])), (g[-1], (g[-2], g[-1]))):
        rho = start / qe_g
        if not rho < 1.0:
            failed.add(1)
        elif not 0.5 > math.sqrt(rho * (1.0 - rho)):
            failed.add(2)
        if start / math.sqrt(pair[0] * pair[1]) >= 0.5:
            failed.add(3)
    return failed


_CONDITION_TEXT = {
    1: "the source and load resistance must be stepped up",
    2: "too little for a tap",
    3: "the tap takes half the end resonator's capacitance",
}


class TestForcedTappedMatrix:
    """Spec section 7 and acceptance criterion C6: the maintained matrix with
    ``--end-coupling tapped`` forced, each cell's gates asserted against the independent
    verifier, which builds the tapped circuit without the product builder; each rejection is
    justified independently."""

    @pytest.mark.parametrize(
        "filter_type, order, fbw, ripple_db",
        _EXHAUSTIVE_BANDPASS_MATRIX,
        ids=[_matrix_case_id(case) for case in _EXHAUSTIVE_BANDPASS_MATRIX],
    )
    def test_forced_tapped_cell(self, filter_type, order, fbw, ripple_db):
        cell = (filter_type, order, fbw, ripple_db)
        result, independent = _tapped_outcome(cell)
        series, series_independent = _matrix_outcome(cell)
        if independent is None:
            message = str(result)
            if message.startswith("No exact tapped-end design exists"):
                # The condition the message names fails at the start, by hand.
                failed = _hand_conditions(cell)
                assert any(_CONDITION_TEXT[c] in message for c in failed), (cell, failed)
            elif message.startswith("Could not calibrate this design with tapped end coupling"):
                # A solver failure only where the response is ill-conditioned: a 3 dB ripple
                # dips to the edge level inside the band (the series design splits there, or
                # cannot place its edges either).
                assert ripple_db == 3.0, cell
                assert series_independent is None or (
                    series_independent["connected_region_count"] > 1
                ), cell
            else:
                # Any other rejection is the series design's own (couplers alone).
                assert isinstance(series, ValueError) and str(series) == message, cell
            return
        assert result["c_tap_in"] is not None and result["c_tap_out"] is not None, cell
        assert response_oracle.check_tapped_divider(result)
        status, failed_checks = response_oracle.independent_response_check(
            result, _MATRIX_F0, _MATRIX_F0 * fbw, independent
        )
        assert (
            response_oracle.closest_limit_margin_db(result, independent)
            > response_oracle.LIMIT_MARGIN_DB
        )
        assert result["synthesis_validation"]["failed_checks"] == failed_checks
        assert result["response_validation_status"] == status

    _COUNTS = {
        0.01: (28, 2, 2),
        0.02: (28, 2, 2),
        0.05: (28, 4, 0),
        0.10: (22, 7, 3),
        0.15: (10, 17, 5),
        0.20: (4, 22, 6),
        0.25: (1, 25, 6),
    }

    @pytest.mark.parametrize("fbw", _MATRIX_FBWS)
    def test_the_counts_per_column(self, fbw):
        """Forced tapped at 10 MHz into 50 Ω: validated, returned with a check missed, and
        rejected cells in each fractional-bandwidth column (recorded when phase 8 landed)."""
        counts = {"validated": 0, "not_confirmed": 0, "rejected": 0}
        for cell in _EXHAUSTIVE_BANDPASS_MATRIX:
            if cell[2] != fbw:
                continue
            result, independent = _tapped_outcome(cell)
            if independent is None:
                counts["rejected"] += 1
                continue
            status, _ = response_oracle.independent_response_check(
                result, _MATRIX_F0, _MATRIX_F0 * fbw, independent
            )
            counts[status] += 1
        assert tuple(counts.values()) == self._COUNTS[fbw]


class TestBandpassResponseCheckStatus:
    """Within the tested range (25% FBW) each design's own gates decide its status."""

    def test_the_20_percent_bessel_four_resonator_cell_is_validated(self):
        """Only the old 10% ceiling kept this cell from passing; its gates all pass."""
        result, _ = _matrix_outcome(("bessel", 4, 0.20, None))
        validation = result["synthesis_validation"]

        assert result["response_validation_status"] == "validated"
        assert validation["failed_checks"] == []
        assert validation["validated"] is True
        assert validation["max_passband_shape_error_db"] == pytest.approx(0.1673, abs=5e-5)

    def test_a_measured_shape_failure_inside_the_range_is_a_missed_limit(self):
        result, _ = _matrix_outcome(("butterworth", 3, 0.20, None))
        validation = result["synthesis_validation"]

        assert result["response_validation_status"] == "not_confirmed"
        assert validation["failed_checks"] == ["passband_shape"]
        assert (
            validation["max_passband_shape_error_db"]
            > response_oracle.PASSBAND_SHAPE_ERROR_LIMIT_DB
        )

    def test_a_30_percent_design_is_outside_the_tested_range(self):
        """Its shape error is measured, above the limit, but not judged: "Not checked"."""
        result = calculate_bandpass_filter(10e6, 3e6, 50, 3, "butterworth", "top")
        validation = result["synthesis_validation"]

        assert result["response_validation_status"] == "outside_tested_range"
        assert validation["failed_checks"] == []
        assert validation["validated"] is False
        assert (
            validation["max_passband_shape_error_db"]
            > response_oracle.PASSBAND_SHAPE_ERROR_LIMIT_DB
        )

    def test_above_the_range_a_split_passband_is_still_a_failure(self):
        """The one-passband gate observes the circuit directly, so it applies at any width."""
        result = calculate_bandpass_filter(10e6, 3e6, 50, 3, "chebyshev", "top", ripple_db=3.0)

        assert result["response_validation_status"] == "outside_tested_range"
        assert result["synthesis_validation"]["failed_checks"] == ["single_passband"]

    def test_the_ripple_is_measured_at_the_band_edges_and_refined_peaks(self):
        """Sampled on the sweep alone these designs read under their ripple limit: 0.4457 dB of
        0.45 dB (the band edge, 0.4602 dB down, falls between points) and 1.19999 dB of 1.2 dB
        (an interior peak does). The oracle must find the same figures on its own."""
        for bw, ripple_db, measured in ((1.2e6, 0.25, 0.46015613), (927.6e3, 1.0, 1.20003329)):
            result = calculate_bandpass_filter(
                10e6, bw, 50, 3, "chebyshev", "top", ripple_db=ripple_db
            )
            validation = result["synthesis_validation"]
            independent = response_oracle.independent_top_c_validation(result, 10e6, bw)

            assert validation["measured_passband_variation_db"] == pytest.approx(measured, abs=1e-7)
            assert independent["measured_ripple_db"] == pytest.approx(measured, abs=1e-7)
            assert validation["failed_checks"] == ["ripple"]

    def test_a_sweep_point_just_past_a_ripple_edge_is_not_in_the_band(self):
        """Within the sweep's 1e-12 deviation tolerance a point beyond each exact edge would
        read lower than the edge itself and fail this design by 4e-12 dB."""
        bw, ripple_db = 943783.0735463649, 1.086152656094172
        result = calculate_bandpass_filter(10e6, bw, 50, 3, "chebyshev", "top", ripple_db=ripple_db)
        independent = response_oracle.independent_top_c_validation(result, 10e6, bw)

        assert result["synthesis_validation"]["failed_checks"] == []
        assert independent["measured_ripple_db"] < ripple_db + 0.20

    def test_the_oracle_handles_a_ripple_whose_epsilon_rounds_to_zero(self):
        result = calculate_bandpass_filter(10e6, 1e6, 50, 3, "chebyshev", "top", ripple_db=1e-16)
        independent = response_oracle.independent_top_c_validation(result, 10e6, 1e6)

        assert response_oracle.independent_response_check(result, 10e6, 1e6, independent) == (
            "validated",
            [],
        )

    def test_the_ripple_refinement_stops_at_the_first_poll_after_the_flag(self):
        """The flag rises inside the peak refinement (about 250 polls for this design), so
        the check must poll there, not only before it."""
        result = calculate_bandpass_filter(10e6, 1.2e6, 50, 3, "chebyshev", "top", ripple_db=0.25)
        polls = []

        def cancelled() -> bool:
            polls.append(None)
            return len(polls) >= 40

        started = time.perf_counter()
        with pytest.raises(DesignCancelled):
            validate_netlist_shape(result, result["f0"], result["bw"], should_cancel=cancelled)

        assert len(polls) == 40
        assert time.perf_counter() - started < 1.0

    def test_a_hand_entered_design_passes_its_cancellation_to_the_check(self, monkeypatch):
        from filter_lib.bandpass import bandpass_design

        seen = []
        real = bandpass_design.validate_netlist_shape

        def recording(*args, **kwargs):
            seen.append(kwargs.get("should_cancel"))
            return real(*args, **kwargs)

        monkeypatch.setattr(bandpass_design, "validate_netlist_shape", recording)

        def never() -> bool:
            return False

        calculate_bandpass_filter(10e6, 1e6, 50, 3, "chebyshev", "top", should_cancel=never)

        assert seen == [never]

    def test_the_tested_range_includes_its_25_percent_end(self):
        result, _ = _matrix_outcome(("butterworth", 2, 0.25, None))

        assert result["fbw"] == 0.25
        assert result["response_validation_status"] == "not_confirmed"


_PRESET_FAMILIES = (("chebyshev", 0.1), ("chebyshev", 0.5), ("butterworth", None), ("bessel", None))
# Every band at three resonators, at the 0.1 dB and 0.5 dB ripples and at the 0.5 dB limit of
# Butterworth and Bessel, then the cell whose remedies run out: nine resonators on 70cm try
# every edge headroom and every internal ripple down to 75% of the request, and miss the mask.
_PRESET_EXHAUSTION_CELL = ("70cm", "chebyshev", 0.1, 9)
_PRESET_MATRIX = tuple(
    (band, filter_type, ripple_db, 3)
    for band in band_preset_names()
    for filter_type, ripple_db in _PRESET_FAMILIES
) + (_PRESET_EXHAUSTION_CELL,)
_UNSUPPORTED_PRESET_CELLS = {("80m", "bessel", None, 3): _END_COUPLING_TOO_WIDE}
_CONTAINMENT_ALLOWANCE_DB = 0.001
_RIPPLE_REMEDY_FLOOR = 0.75


def _preset_case_id(case: tuple[str, str, float | None, int]) -> str:
    band, filter_type, ripple_db, order = case
    ripple_suffix = "" if ripple_db is None else f"-r{ripple_db:g}"
    return f"{band}-{filter_type}-n{order}{ripple_suffix}"


class TestBandpassPresetAcceptance:
    """Band-pass presets: the edge gate, containment and the response check, each separately.

    A preset's edge gate: the two crossings of the passband level land on their
    calibration targets. Containment is the lowest gain over the whole mask. The response
    check is the same per-gate rule as for a hand-entered design, about the calculated
    half-power landmarks.
    """

    @pytest.mark.parametrize(
        "band, filter_type, ripple_db, order",
        _PRESET_MATRIX,
        ids=[_preset_case_id(case) for case in _PRESET_MATRIX],
    )
    def test_preset_response_matrix(self, band, filter_type, ripple_db, order):
        kwargs = {} if ripple_db is None else {"ripple_db": ripple_db}
        cell = (band, filter_type, ripple_db, order)
        if cell in _UNSUPPORTED_PRESET_CELLS:
            with pytest.raises(ValueError, match=_UNSUPPORTED_PRESET_CELLS[cell]):
                calculate_bandpass_preset(band, 50.0, order, filter_type, "top", **kwargs)
            return

        result = calculate_bandpass_preset(band, 50.0, order, filter_type, "top", **kwargs)
        preset = result["band_preset"]
        validation = result["synthesis_validation"]
        f0, bw = result["f0"], result["bw"]
        # The limit, the mask and the targets come from the cell and the band data, never from
        # the result under test: the mask, or the mask widened by its edge headroom step.
        limit_db = oracle.passband_limit_db(filter_type, ripple_db)
        level_db = -limit_db
        mask_low, mask_high = oracle.mask(*oracle.band_edges(band))
        targets = (mask_low, mask_high)
        if preset["remedy"]["kind"] == "edge_headroom":
            span = (mask_high - mask_low) * (
                1 + oracle.WIDENING_STEPS[preset["remedy"]["step"] - 1]
            )
            t_high = span / 2 + math.sqrt(span**2 / 4 + mask_low * mask_high)
            targets = (mask_low * mask_high / t_high, t_high)
        assert preset["passband_limit_db"] == limit_db
        assert preset["mask_hz"] == pytest.approx([mask_low, mask_high], rel=1e-12)
        assert preset["remedy"]["targets_hz"] == pytest.approx(list(targets), rel=1e-12)
        independent = response_oracle.independent_top_c_validation(
            result, f0, bw, level_db=level_db
        )

        # Edge gate: the level's two crossings on their targets.
        for measured, target in zip(independent["level_crossings"], targets):
            assert abs(measured / target - 1.0) <= response_oracle.EDGE_ERROR_LIMIT_REL
        assert validation["measured_level_crossings_hz"] == pytest.approx(
            list(independent["level_crossings"]), rel=1e-5
        )
        # The printed -3 dB edges are the circuit's own half-power landmarks.
        assert independent["f_low"] == pytest.approx(
            result["f_low"], rel=response_oracle.EDGE_ERROR_LIMIT_REL
        )
        assert independent["f_high"] == pytest.approx(
            result["f_high"], rel=response_oracle.EDGE_ERROR_LIMIT_REL
        )

        # Containment: the lowest gain over the whole mask, found independently.
        lowest_db, _ = oracle.minimum_over(oracle.Circuit(result), mask_low, mask_high)
        met = lowest_db >= level_db - _CONTAINMENT_ALLOWANCE_DB
        assert preset["containment"]["status"] == ("mask_met" if met else "mask_missed")
        assert preset["containment"]["min_gain_db"] == pytest.approx(lowest_db, abs=1e-5)

        # Response check: gate by gate, then the status they decide, each verdict decided far
        # above the rounding of two independent measurements.
        status, failed_checks = response_oracle.independent_response_check(
            result, f0, bw, independent
        )
        if status != "outside_tested_range":
            assert (
                response_oracle.closest_limit_margin_db(result, independent)
                > response_oracle.LIMIT_MARGIN_DB
            )
        assert validation["failed_checks"] == failed_checks
        assert result["response_validation_status"] == status

        # The internal-ripple remedy stays within its bound (75% of the request), and the shape
        # is still judged against the requested ripple: a lower internal ripple validates a
        # cell only when the circuit demonstrates it.
        internal = preset["internal_ripple_db"]
        if internal is not None:
            assert _RIPPLE_REMEDY_FLOOR * ripple_db - 1e-12 <= internal < ripple_db
            assert result["ripple_db"] == ripple_db
        if cell == _PRESET_EXHAUSTION_CELL:
            # 1 trial, 8 widenings and 10 ripple steps: every remedy ran out, the internal
            # ripple down to 75%.
            assert preset["calibrations"] == 19
            assert preset["containment"]["status"] == "mask_missed"
            assert (preset["remedy"]["kind"], preset["remedy"]["step"]) == ("edge_headroom", 3)


class TestBuilders:
    @pytest.mark.parametrize("result", [None, 1, [], "result"])
    def test_builder_requires_result_mapping(self, result):
        with pytest.raises(ValueError, match="result must be a mapping"):
            build_named_circuit(result, "lowpass")

    @pytest.mark.parametrize("category", [None, 1, [], {}])
    def test_builder_requires_string_category(self, category):
        with pytest.raises(ValueError, match="category must be"):
            build_named_circuit({}, category)

    def test_builder_rejects_unknown_category(self):
        with pytest.raises(ValueError, match="Unknown category 'bandstop'"):
            build_named_circuit({}, "bandstop")

    @pytest.mark.parametrize(
        "result, message",
        [
            ({}, "missing required field 'topology'"),
            (
                {"topology": [], "capacitors": [], "inductors": [], "order": 1},
                "topology must be 'pi' or 't'",
            ),
            (
                {"topology": "pi", "capacitors": 1, "inductors": [], "order": 1},
                "'capacitors' must be a component sequence",
            ),
            (
                {"topology": "pi", "capacitors": [], "inductors": [], "order": 0},
                "order must be a positive integer",
            ),
            (
                {"topology": "pi", "capacitors": [1e-12], "inductors": [], "order": 3},
                "shorter than ladder order at position 2",
            ),
        ],
    )
    def test_ladder_builder_rejects_malformed_result_shape(self, result, message):
        with pytest.raises(ValueError, match=message):
            build_lp_netlist(result)

    @pytest.mark.parametrize(
        "result, message",
        [
            ({}, "missing required field 'n_resonators'"),
            (
                {"n_resonators": 1, "c_tank": 1, "c_coupling": [], "L_resonant": 1e-6},
                "'c_tank' must be a component sequence",
            ),
            (
                {"n_resonators": 0, "c_tank": [], "c_coupling": [], "L_resonant": 1e-6},
                "n_resonators must be a positive integer",
            ),
            (
                {"n_resonators": 2, "c_tank": [1e-12], "c_coupling": [], "L_resonant": 1e-6},
                "do not match n_resonators",
            ),
        ],
    )
    def test_bandpass_builder_rejects_malformed_result_shape(self, result, message):
        with pytest.raises(ValueError, match=message):
            build_bandpass_top_c_netlist(result)

    def test_lp_builder_unknown_topology_rejected(self):
        result = {"capacitors": [1e-12], "inductors": [], "order": 1, "topology": "x"}
        with pytest.raises(ValueError, match="Unknown topology"):
            build_lp_netlist(result)

    def test_ladder_rejects_excess_components(self):
        result = {
            "capacitors": [1e-12, 1e-12, 1e-12],
            "inductors": [1e-6],
            "order": 3,
            "topology": "pi",
        }
        with pytest.raises(ValueError, match="longer than the ladder"):
            build_lp_netlist(result)

    _THREE_TANKS = {
        "n_resonators": 3,
        "L_resonant": 1e-6,
        "c_tank": [200e-12, 190e-12, 200e-12],
        "c_coupling": [5e-12, 5e-12],
    }

    def test_bandpass_builder_without_end_caps_uses_end_tanks(self):
        result = {**self._THREE_TANKS, "c_end_in": None, "c_end_out": None}
        n_nodes, branches, in_node, out_node = build_bandpass_top_c_netlist(result)
        assert (n_nodes, in_node, out_node) == (3, 1, 3)
        # 3 tanks (C+L each) + 2 coupling caps
        assert len(branches) == 8

    def test_bandpass_builder_with_end_caps_adds_source_load_nodes(self):
        result = {**self._THREE_TANKS, "c_end_in": 100e-12, "c_end_out": 90e-12}
        n_nodes, branches, in_node, out_node = build_bandpass_top_c_netlist(result)
        assert (n_nodes, in_node, out_node) == (5, 4, 5)
        assert (4, 1, "C", 100e-12) in branches
        assert (3, 5, "C", 90e-12) in branches

    def test_bandpass_builder_rejects_one_sided_end_caps(self):
        result = {**self._THREE_TANKS, "c_end_in": 100e-12, "c_end_out": None}
        with pytest.raises(ValueError, match="both"):
            build_bandpass_top_c_netlist(result)


class TestCircuitModelValidation:
    """Named circuits are validated on construction, whatever builds them."""

    @pytest.mark.parametrize(
        "fields, message",
        [
            ({"name": ""}, "name must be non-empty"),
            ({"name": "C 1"}, "contain no whitespace"),
            ({"kind": "X"}, "kind must be 'C', 'L', or 'R'"),
            ({"node1": -1}, "nodes must be non-negative integers"),
            ({"node2": True}, "nodes must be non-negative integers"),
            ({"value": 0.0}, "value must be positive and finite"),
            ({"value": math.nan}, "value must be positive and finite"),
            ({"series_resistance_ohm": -1.0}, "series resistance must be finite and non-negative"),
            ({"name": "R1", "kind": "R", "series_resistance_ohm": 1.0}, "resistors cannot carry"),
            ({"name": "L1"}, "name must start with the letter of its kind"),
            ({"tolerance": 1.0}, "tolerance must be a fraction from 0 to under 1"),
            ({"tolerance": math.nan}, "tolerance must be a fraction from 0 to under 1"),
            ({"fixed": 1}, "fixed flag must be a boolean"),
            ({"quality_factor": 0.0}, "quality factor must be positive and finite"),
            ({"loss_reference_frequency_hz": math.inf}, "loss reference frequency must be"),
        ],
    )
    def test_element_rejects_invalid_fields(self, fields, message):
        element = {"name": "C1", "node1": 1, "node2": 0, "kind": "C", "value": 1e-12}
        element.update(fields)
        with pytest.raises(ValueError, match=message):
            CircuitElement(**element)

    @pytest.mark.parametrize(
        "fields, message",
        [
            ({"category": "bandstop"}, "Unknown category 'bandstop'"),
            ({"n_nodes": 0}, "n_nodes must be >= 1"),
            ({"n_nodes": True}, "n_nodes must be >= 1"),
            ({"in_node": True}, "circuit ports must be integers"),
            ({"out_node": 3}, "ports must be within 1..n_nodes"),
            (
                {"elements": (CircuitElement("C1", 1, 0, "C", 1e-12),) * 2},
                "element names must be unique",
            ),
            (
                {"elements": (CircuitElement("C1", 1, 3, "C", 1e-12),)},
                "element node exceeds n_nodes",
            ),
        ],
    )
    def test_circuit_rejects_inconsistent_topology(self, fields, message):
        circuit = {
            "category": "lowpass",
            "n_nodes": 2,
            "elements": (CircuitElement("L1", 1, 2, "L", 1e-6),),
            "in_node": 1,
            "out_node": 2,
        }
        circuit.update(fields)
        with pytest.raises(ValueError, match=message):
            NamedCircuit(**circuit)


class TestCapacitorWithSeriesInductance:
    """A capacitor branch carrying its series inductance (a trimmer's) matches the same
    two elements through an internal node, including exactly at the series resonance."""

    RESONANCE = 1 / (2 * math.pi * math.sqrt(20e-12 * 10e-9))

    @pytest.mark.parametrize("offset", [0.0, -1e-3, 1e-3])
    def test_a_series_branch_matches_the_expanded_circuit(self, offset):
        frequency = self.RESONANCE * (1 + offset)
        folded = solve_s21(2, [(1, 2, "C", 20e-12, 0.0, 10e-9)], 50, 50, 1, 2, [frequency])
        expanded = solve_s21(
            3, [(1, 3, "C", 20e-12), (3, 2, "L", 10e-9)], 50, 50, 1, 2, [frequency]
        )
        assert folded[0] == pytest.approx(expanded[0], rel=1e-9, abs=1e-12)

    @pytest.mark.parametrize("offset", [0.0, -1e-3, 1e-3])
    def test_a_shunt_branch_matches_the_expanded_circuit(self, offset):
        frequency = self.RESONANCE * (1 + offset)
        folded = solve_s21(1, [(1, 0, "C", 20e-12, 0.0, 10e-9)], 50, 50, 1, 1, [frequency])
        expanded = solve_s21(
            2, [(1, 2, "C", 20e-12), (2, 0, "L", 10e-9)], 50, 50, 1, 1, [frequency]
        )
        assert folded[0] == pytest.approx(expanded[0], rel=1e-9, abs=1e-9)


def _series_and_tee_netlists(result: dict) -> tuple[tuple, tuple]:
    """The calculated Top-C circuit, and the same with every coupler built as an exact T.

    Spec section 2, C4: per coupler, ``s = min(Cs, C_left/4, C_right/4)`` from the original
    adjacent tank values; arms ``2Cs + s``; shunt ``(2Cs + s)·s/Cs`` (so ``Cy = Cs`` and the
    Π shunt at each tank is ``s``); each incident ``s`` deducted once from its tank. Junction
    nodes come after the port nodes.
    """
    n = result["n_resonators"]
    tanks = list(result["c_tank"])
    couplers = list(result["c_coupling"])
    inductance = result["L_resonant"]
    source, load = n + 1, n + 2
    ends = [(source, 1, "C", result["c_end_in"]), (n, load, "C", result["c_end_out"])]
    series = [(i, 0, "L", inductance) for i in range(1, n + 1)]
    series += [(i, 0, "C", value) for i, value in enumerate(tanks, start=1)]
    series += [(i, i + 1, "C", value) for i, value in enumerate(couplers, start=1)]
    series += ends
    reduced = list(tanks)
    tee = [(i, 0, "L", inductance) for i in range(1, n + 1)]
    for index, cs in enumerate(couplers, start=1):
        s = min(cs, tanks[index - 1] / 4, tanks[index] / 4)
        arm = 2 * cs + s
        junction = n + 2 + index
        tee += [
            (index, junction, "C", arm),
            (junction, index + 1, "C", arm),
            (junction, 0, "C", arm * s / cs),
        ]
        reduced[index - 1] -= s
        reduced[index] -= s
    tee += [(i, 0, "C", value) for i, value in enumerate(reduced, start=1)]
    tee += ends
    return (n + 2, series, source, load, reduced), (n + 2 + len(couplers), tee, source, load)


def _deviation_sweep(result: dict, points: int = 2001) -> list[float]:
    """Frequencies at normalized deviation ``(f² − f0²)/(BW·f)`` from −4 to +4."""
    f0, bw = result["f0"], result["bw"]
    sweep = []
    for index in range(points):
        x = -4.0 + 8.0 * index / (points - 1)
        sweep.append((x * bw + math.sqrt((x * bw) ** 2 + 4.0 * f0 * f0)) / 2.0)
    return sweep


_ORIGINAL_MATRIX = tuple(
    cell for cell in _EXHAUSTIVE_BANDPASS_MATRIX if cell[2] in _ORIGINAL_MATRIX_FBWS
)


class TestCapacitorTeeEquivalence:
    """C4: an exact capacitor T reproduces each returning cell's series response."""

    def test_every_returning_cell_keeps_positive_tanks_and_its_response(self):
        returning = rejected = 0
        worst = 0.0
        for cell in _ORIGINAL_MATRIX:
            result, _independent = _matrix_outcome(cell)
            if isinstance(result, ValueError):
                rejected += 1
                continue
            returning += 1
            (n_series, series, source, load, reduced), (n_tee, tee, _s, _l) = (
                _series_and_tee_netlists(result)
            )
            assert all(value > 0 for value in reduced), _matrix_case_id(cell)
            sweep = _deviation_sweep(result)
            z0 = result["z0"]
            original = solve_transducer_power_gain(n_series, series, z0, z0, source, load, sweep)
            with_tees = solve_transducer_power_gain(n_tee, tee, z0, z0, source, load, sweep)
            for a, b in zip(original, with_tees):
                worst = max(worst, abs(10 * math.log10(a) - 10 * math.log10(b)))
        assert (returning, rejected) == (123, 5)
        assert worst <= 1e-9, worst
