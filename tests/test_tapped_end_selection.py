"""Catalogued parts for band-pass ends (``shared/tapped_end_parts.py``) and their search.

The tapped pairs, their exact external-Q error, their tank loading and the candidate rule are
checked against the independent end oracle (``tests/tapped_end_oracle.py``), which evaluates
every corner, samples the loading on its own and keeps every catalogued pair. Spec section 7's
worked examples are re-derived with the current inductor pick (the 2508-18NGLC air coil since
phase 3, where the spec's figures used a chip inductor).
"""

from __future__ import annotations

import math
import random
from fractions import Fraction

import pytest

from filter_lib.design import design
from filter_lib.design.design_request import DesignRequest
from filter_lib.design.design_service import synthesize
from filter_lib.design.part_resolution import resolve_parts
from filter_lib.shared.capacitor_choice import eligible_parts_pf
from filter_lib.shared.circuit_builders import build_named_circuit
from filter_lib.shared.coupler_tee import tee_loading
from filter_lib.shared.eseries import MatchPolicy
from filter_lib.shared.tank_trimmers import EndLoading, size_tanks, tank_sizing_conditions
from filter_lib.shared.tapped_end_parts import (
    END_ERROR_LIMIT,
    MAX_TAPPED_CANDIDATES,
    series_end_error,
    series_k,
    tap_h,
    tapped_candidates,
    tapped_error,
    tapped_loading,
    tapped_options,
)
from tests import tapped_end_oracle as oracle

R = 50.0
PF = Fraction(10) ** 12


@pytest.fixture(scope="module")
def uhf():
    """430-440 MHz under auto: both ends tapped, both couplers capacitor Ts."""
    request = DesignRequest(
        "bandpass", "chebyshev", "top", 435e6, R, 3, ripple_db=0.1, bandwidth_hz=10e6
    )
    result = synthesize(request)
    return request, result, resolve_parts(request, result)


def _catalogued():
    return [(v, t) for v, t in eligible_parts_pf(MatchPolicy(), "E24") if 1 <= v <= 10_000]


def _target(result):
    return (Fraction(result["c_end_in"]) * PF, Fraction(result["c_tap_in"]) * PF)


def test_the_error_is_the_oracles_four_corner_worst_case(uhf):
    _request, result, _parts = uhf
    omega = 2 * math.pi * result["f_tank_hz"]
    h = tap_h(omega, R)
    parts = _catalogued()
    rng = random.Random(8)
    for _ in range(200):
        series, shunt = rng.choice(parts), rng.choice(parts)
        want = oracle.tapped_error(_target(result), series, shunt, h)
        assert tapped_error(_target(result), series, shunt, h) == want


def test_the_series_end_error_is_exact():
    k = series_k(2 * math.pi * 144e6, R)
    target = Fraction(18, 10)
    low, high = Fraction(155, 100), Fraction(205, 100)
    goal = target**2 / (1 + k * target**2)
    want = max(abs(goal / (c**2 / (1 + k * c**2)) - 1) for c in (low, high))
    assert series_end_error(target, low, high, k) == want


def test_the_loading_matches_the_oracles_own_evaluation(uhf):
    """Compared in pF; the second box holds the stationary point S = h of its edges."""
    _request, result, _parts = uhf
    omega = 2 * math.pi * result["f_tank_hz"]
    h_pf = 1e12 / (omega * R)
    boxes = (
        ((Fraction(33, 10), Fraction(1, 4)), (Fraction(22), Fraction(11, 10))),
        ((Fraction(1), Fraction(1, 4)), (Fraction(62, 10), Fraction(1, 2))),
    )
    assert 1.25 + 5.7 <= h_pf <= 0.75 + 6.7
    for series, shunt in boxes:
        ends = [(float((v - t) * 1e-12), float((v + t) * 1e-12)) for v, t in (series, shunt)]
        got = tapped_loading(*ends, R, omega, None, 1.0)
        want = oracle.tapped_loading(series, shunt, R, omega, None, 1.0)
        assert [x * 1e12 for x in got] == pytest.approx([x * 1e12 for x in want], rel=1e-9)


def test_a_pair_far_from_the_calculated_values_that_fits_a_tight_tank_is_kept():
    """Codex's counterexample: a tank that takes at most 1.15 pF beside the UHF tap. Only
    pairs far off the calculated values fit (1 pF / 4.3 pF loads it 0.71-1.15 pF); every pair
    below the room is a candidate, and the cut keeps the lowest-loading one."""
    h = 7.32e-12
    omega = 1 / (R * h)
    target = (4.1747e-12, 27.9889e-12)
    options = tapped_options(target, R, omega, None, 1.0, MatchPolicy(), "E24", room_f=1.15e-12)
    assert (Fraction(1), Fraction(43, 10)) in {(c.series_pf, c.shunt_pf) for c in options}
    kept = tapped_candidates(target, R, omega, None, 1.0, MatchPolicy(), "E24", room_f=1.15e-12)
    lowest = min(options, key=lambda c: (c.loading_f[1], c.loading_f[0]))
    assert lowest in kept.candidates


def test_a_pair_off_the_exact_contour_is_still_a_candidate():
    """Codex's second case: h = 10000 pF and a calculated 10005 / 1 pF tap. No catalogued part
    to the tank lies on the exact conductance contour, but 10000 / 1 pF is within 5.5 %."""
    h = 10000e-12
    omega = 1 / (R * h)
    options = tapped_options((10005e-12, 1e-12), R, omega, None, 1.0, MatchPolicy(), "E24")
    pair = next(c for c in options if (c.series_pf, c.shunt_pf) == (10000, 1))
    assert pair.worst_case_pct == pytest.approx(5.457, abs=1e-3)


def test_a_pair_whose_loading_can_reach_the_room_is_never_a_candidate():
    """With 1 pF of room every E24 pair's loading reaches 1.14 pF or more at some corner."""
    h = 7.32e-12
    omega = 1 / (R * h)
    target = (4.1747e-12, 27.9889e-12)
    assert tapped_options(target, R, omega, None, 1.0, MatchPolicy(), "E24", room_f=1e-12) == []


def test_without_a_room_every_catalogued_pair_is_a_candidate(uhf):
    _request, result, _parts = uhf
    omega = 2 * math.pi * result["f_tank_hz"]
    found = tapped_options(
        (result["c_end_in"], result["c_tap_in"]), R, omega, None, 1.0, MatchPolicy(), "E24"
    )
    assert len(found) == len(_catalogued()) ** 2


def test_the_room_drops_only_pairs_whose_loading_can_reach_it(uhf):
    _request, result, _parts = uhf
    omega = 2 * math.pi * result["f_tank_hz"]
    room = 2e-12
    every = tapped_options(
        (result["c_end_in"], result["c_tap_in"]), R, omega, None, 1.0, MatchPolicy(), "E24"
    )
    kept = tapped_options(
        (result["c_end_in"], result["c_tap_in"]),
        R,
        omega,
        None,
        1.0,
        MatchPolicy(),
        "E24",
        room_f=room,
    )
    assert {(c.series_pf, c.shunt_pf) for c in kept} == {
        (c.series_pf, c.shunt_pf) for c in every if c.loading_f[1] < room
    }


def test_a_long_list_is_cut_to_the_limit_keeping_both_extremes():
    result = synthesize(
        DesignRequest("bandpass", "chebyshev", "top", 28e6, R, 3, ripple_db=0.1, bandwidth_hz=500)
    )
    omega = 2 * math.pi * result["f_tank_hz"]
    target = (result["c_end_in"], result["c_tap_in"])
    every = tapped_options(target, R, omega, None, 1.0, MatchPolicy(), "E24")
    kept = tapped_candidates(target, R, omega, None, 1.0, MatchPolicy(), "E24", limit=8)
    assert kept.considered == len(every) > 8 and len(kept.candidates) == 8 and kept.cut
    lowest_error = min(every, key=lambda c: (c.error, c.loading_f[1]))
    lowest_loading = min(every, key=lambda c: (c.loading_f[1], c.loading_f[0]))
    assert lowest_error in kept.candidates and lowest_loading in kept.candidates
    assert MAX_TAPPED_CANDIDATES == 48


def test_the_430_440_mhz_design_builds_with_tapped_ends(uhf):
    """Success S2: both ends tapped with catalogued pairs and every tank fitted."""
    _request, _result, parts = uhf
    for name in ("CIN", "COUT"):
        end = parts.end(name)
        assert end.kind == "tapped" and end.tapped is not None
        assert parts.coupler_parts(name).catalogued and parts.coupler_parts(name).fits
        assert end.worst_case == end.tapped.error
    assert all(tank.split is not None for tank in parts.tanks.values())
    assert parts.end("CIN").worst_case > END_ERROR_LIMIT


class TestWorkedExamples:
    """Spec section 7 at 430-440 MHz, re-derived with today's inductor pick."""

    def _need(self, uhf, series, shunt):
        _request, result, parts = uhf
        omega, q, reference = tank_sizing_conditions(result)

        def ends(value, tolerance):
            return ((value - tolerance) * 1e-12, (value + tolerance) * 1e-12)

        tee = tee_loading(ends(1.0, 0.25), ends(6.8, 0.5), 0.2e-12, omega, q, reference)
        end = EndLoading(tapped_loading(ends(*series), ends(*shunt), R, omega, q, reference))
        circuit = build_named_circuit(result, "bandpass")
        return size_tanks(
            result,
            circuit,
            parts.capacitors,
            parts.inductors,
            parts.match_policy,
            "E24",
            tees={"CK1": tee, "CK2": tee},
            ends={"CIN": end, "COUT": end},
        )["CT1"]

    def test_the_ideal_pair_with_a_22_pf_shunt(self, uhf):
        """b = 22 pF on the conductance contour gives a = 3.337 pF and Cp1 = 4.276 pF (spec:
        3.33725 and 4.27637 pF)."""
        _request, result, _parts = uhf
        omega = 2 * math.pi * result["f_tank_hz"]
        h = 1 / (omega * R)
        a0, b0 = result["c_end_in"], result["c_tap_in"]
        goal = a0 * a0 / (h * h + (a0 + b0) ** 2)
        b = 22e-12
        # a^2 / goal = h^2 + (a + b)^2: a quadratic in a.
        qa, qb, qc = 1 / goal - 1, -2 * b, -(h * h + b * b)
        a = (-qb + math.sqrt(qb * qb - 4 * qa * qc)) / (2 * qa)
        s = a + b
        cp1 = result["C_resonant"] - (a - a * a * s / (h * h + s * s)) - result["c_coupling"][0]
        assert a == pytest.approx(3.33725e-12, rel=2e-3)
        assert cp1 == pytest.approx(4.27637e-12, rel=2e-3)

    def test_3_3_and_22_pf_beside_a_1_6_8_1_pf_tee_fits(self, uhf):
        tank = self._need(uhf, (3.3, 0.25), (22.0, 1.1))
        assert (tank.need.low_f, tank.need.high_f) == pytest.approx(
            (2.979e-12, 4.218e-12), abs=1e-15
        )
        assert tank.split is not None and tank.split.trimmer.part_name == "AT 9402G-0"

    def test_6_8_and_47_pf_leave_no_fit(self, uhf):
        tank = self._need(uhf, (6.8, 0.5), (47.0, 2.35))
        assert (tank.need.low_f, tank.need.high_f) == pytest.approx(
            (-0.286e-12, 1.376e-12), abs=1e-15
        )
        assert tank.split is None


def test_a_tapped_pair_counts_its_part_to_ground_in_the_total_shunt(uhf):
    from filter_lib.design.part_resolution import _tapped_options
    from filter_lib.shared.tapped_end_parts import TappedCandidates

    _request, result, _parts = uhf
    omega = 2 * math.pi * result["f_tank_hz"]
    kept = tapped_candidates(
        (result["c_end_in"], result["c_tap_in"]), R, omega, None, 1.0, MatchPolicy(), "E24"
    )
    options = _tapped_options(TappedCandidates(kept.candidates, kept.considered), (0.0, 0.0))
    assert [option.shunt_pf for option in options] == [c.shunt_pf for c in kept.candidates]


def test_a_series_end_without_a_part_scores_nothing_in_the_chain():
    """Its own cause judges it; an error from its fallback tolerance would force leximin."""
    from filter_lib.design.part_resolution import _series_end_option

    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        28e6,
        R,
        3,
        ripple_db=0.1,
        bandwidth_hz=500,
        end_coupling="series",
    )
    result = synthesize(request)
    parts = resolve_parts(request, result)
    assert parts.capacitor("CIN").selected_components is None
    option = _series_end_option(result, parts.capacitor("CIN"), parts.match_policy)
    assert option.error == 0 and option.end


def test_an_end_whose_pairs_cannot_fit_while_its_calculated_values_would_has_no_pair(
    monkeypatch,
):
    """Its only pairs load the end tank far beyond its room, while its calculated values fit:
    the end holds its calculated values (headline 1) instead of an unfittable pair, and the Ts
    are kept."""
    from filter_lib.design import part_resolution
    from filter_lib.shared.tapped_end_parts import TappedCandidate, TappedCandidates

    heavy = TappedCandidate(
        series_pf=Fraction(100),
        series_tolerance_pf=Fraction(5),
        shunt_pf=Fraction(1000),
        shunt_tolerance_pf=Fraction(50),
        error=Fraction(1, 2),
        loading_f=(20e-12, 21e-12),
    )
    monkeypatch.setattr(
        part_resolution, "tapped_candidates", lambda *a, **k: TappedCandidates((heavy,), 1)
    )
    outcome = design(
        DesignRequest("bandpass", "chebyshev", "top", 435e6, R, 3, ripple_db=0.1, bandwidth_hz=10e6)
    )
    assert outcome.parts.end("CIN").no_pair and outcome.parts.end("COUT").no_pair
    assert all(coupler.kind == "tee" for coupler in outcome.parts.couplers.values())


def test_a_fitting_pair_the_cut_dropped_is_found_before_an_end_is_declared_failed(
    monkeypatch,
):
    """The kept list holds only an unfittable pair; the uncut list still has the pairs that
    fit, so the end gets one of them, never "no catalogued pair"."""
    from filter_lib.design import part_resolution
    from filter_lib.shared.tapped_end_parts import TappedCandidate, TappedCandidates

    real = part_resolution.tapped_candidates
    heavy = TappedCandidate(
        series_pf=Fraction(100),
        series_tolerance_pf=Fraction(5),
        shunt_pf=Fraction(1000),
        shunt_tolerance_pf=Fraction(50),
        error=Fraction(1, 2),
        loading_f=(20e-12, 21e-12),
    )

    def kept_only_heavy(*args, **kwargs):
        found = real(*args, **kwargs)
        return TappedCandidates((heavy,), found.considered + 1, True, (*found.uncut, heavy))

    monkeypatch.setattr(part_resolution, "tapped_candidates", kept_only_heavy)
    outcome = design(
        DesignRequest("bandpass", "chebyshev", "top", 435e6, R, 3, ripple_db=0.1, bandwidth_hz=10e6)
    )
    for name in ("CIN", "COUT"):
        end = outcome.parts.end(name)
        assert end.tapped is not None and end.tapped is not heavy
        assert outcome.parts.coupler_parts(name).fits


def test_no_catalogued_pair_is_headline_1_and_the_build_holds_the_calculated_values(
    monkeypatch,
):
    from filter_lib.design import part_resolution
    from filter_lib.design.buildability import buildability_verdict
    from filter_lib.design.render_options import RenderOptions
    from filter_lib.shared.tapped_end_parts import TappedCandidates

    monkeypatch.setattr(
        part_resolution, "tapped_candidates", lambda *a, **k: TappedCandidates((), 0)
    )
    outcome = design(
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            435e6,
            R,
            3,
            ripple_db=0.1,
            bandwidth_hz=10e6,
            run_build_analysis=True,
        )
    )
    verdict = buildability_verdict(outcome, RenderOptions(output_format="table"))
    assert verdict.headline == "cannot_be_built"
    line = next(line for line in verdict.lines if line.code == "no_tapped_pair")
    assert line.parts == ("Ce_in1", "Ce_in2", "Ce_out1", "Ce_out2")
    assert '"Resonator impedance" (--resonator-impedance)' in line.text
    held = {
        element.name: element
        for element in outcome.build_analysis.nominal_realization.circuit.elements
        if element.name in ("CIN1", "CIN2")
    }
    assert all(element.fixed and element.fixed_reason for element in held.values())
    assert held["CIN1"].value == outcome.result["c_end_in"]
    # The Ts between the resonators are kept: a failed end never discards them.
    assert outcome.parts.coupler("CK1").kind == "tee"
    # Every output of the build reports the held parts as calculated values, never as parts.
    from filter_lib.design import render_lines
    from filter_lib.shared.build_output_model import realization_summary

    summary = realization_summary(outcome.build_analysis.nominal_realization)
    ends = ["CIN1", "CIN2", "COUT1", "COUT2"]
    assert summary["has_calculated_exact_fallbacks"]
    assert set(ends) <= set(summary["calculated_exact_fallback_elements"])
    table = "\n".join(render_lines(outcome, RenderOptions(output_format="table", detail="full")))
    for name in ("Ce_in1", "Ce_in2", "Ce_out1", "Ce_out2"):
        [row] = [line for line in table.splitlines() if line.startswith(f"  {name}:")]
        assert row.endswith("calculated value used (no catalogued tapped pair; no part chosen)")
    count = len(summary["calculated_exact_fallback_elements"])
    assert f"calculated value used for {count} of " in table


def test_an_adjustable_end_with_no_pair_either_names_only_the_missing_pair(monkeypatch):
    """Asked as adjustable, with no adjustable end and no pair that fits: the end holds its
    calculated values, and the verdict gives the "no catalogued pair" cause alone, never a line
    saying it is built as a fixed pair."""
    from filter_lib.design import part_resolution
    from filter_lib.shared.tapped_end_parts import TappedCandidate, TappedCandidates

    heavy = TappedCandidate(
        series_pf=Fraction(100),
        series_tolerance_pf=Fraction(5),
        shunt_pf=Fraction(1000),
        shunt_tolerance_pf=Fraction(50),
        error=Fraction(1, 2),
        loading_f=(20e-12, 21e-12),
    )
    monkeypatch.setattr(
        part_resolution, "tapped_candidates", lambda *a, **k: TappedCandidates((heavy,), 1)
    )
    monkeypatch.setattr(part_resolution, "adjustable_end_options", lambda *a, **k: [])
    outcome = design(
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            435e6,
            R,
            3,
            ripple_db=0.1,
            bandwidth_hz=10e6,
            end_coupling="adjustable-tapped",
        )
    )

    end = outcome.parts.end("CIN")
    assert end.no_pair and end.substituted and end.adjustable is None
    codes = [finding.code for finding in outcome.findings]
    assert "no_tapped_pair" in codes and "adjustable_end_fallback" not in codes


def test_a_chain_of_couplers_without_ends_resolves_in_every_coupler_mode():
    """A hand-made two-resonator result with no end capacitors: one coupler, no ends."""
    from filter_lib.bandpass import calculate_bandpass_filter
    from filter_lib.design.part_resolution import resolve_parts_for

    result = calculate_bandpass_filter(435e6, 10e6, 50, 2, "butterworth", "top")
    for key in ("c_end_in", "c_end_out", "c_tap_in", "c_tap_out"):
        result.pop(key, None)

    for mode in ("auto", "tee", "adjustable-tee"):
        parts = resolve_parts_for(result, "bandpass", coupler_parts=mode, offers=True)
        assert list(parts.couplers) == ["CK1"] and parts.ends == {}
