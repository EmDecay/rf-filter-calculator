"""Capacitor-T candidates and scores (``shared/coupler_tee.py``) against the independent oracle.

``tests/coupler_tee_oracle.py`` enumerates every catalogued T with no arm ceiling and no cut and
scores it over all 16 corners; these tests check the product's candidates, scores and loading
one by one against it, the dominance drop and the cut, and whole chains on real designs.
"""

from __future__ import annotations

import random
from fractions import Fraction

import pytest

from filter_lib.design import DesignRequest, design
from filter_lib.design.design_request import band_from_edges
from filter_lib.shared.coupler_chain import ChainOption, select_chain
from filter_lib.shared.coupler_tee import (
    MAX_TEE_CANDIDATES,
    TeeCandidate,
    asks_for_tee,
    pi_equivalent,
    require_coupler_parts,
    spread,
    tee_candidates,
    tee_options,
)
from filter_lib.shared.eseries import MatchPolicy
from tests import coupler_tee_oracle as oracle

# Spec section 3's model: E24, arms 1-4.7 pF, a shunt of 1 pF or more, every corner, no stray.
SPEC_TARGETS = {
    "R1": 0.5070968e-12,
    "144-148 MHz": 0.3949051e-12,
    "R3": 0.1502411e-12,
}
SPEC_FIGURES = {
    ("R1", "standard"): (3.9, 22, 16.31),
    ("R1", "tight"): (3.9, 22, 6.74),
    ("144-148 MHz", "standard"): (4.7, 47, 13.91),
    ("144-148 MHz", "tight"): (4.7, 47, 6.23),
    ("R3", "standard"): (4.3, 120, 18.59),
    ("R3", "tight"): (2.7, 43, 9.31),
}
OMEGA = 2 * 3.141592653589793 * 144e6


def _best(options):
    return min(options, key=lambda option: (option.error, option.shunt_pf, option.arm_pf))


@pytest.mark.parametrize(("name", "grade"), sorted(SPEC_FIGURES))
def test_the_spec_section_3_table_is_reproduced(name, grade):
    arm, shunt, pct = SPEC_FIGURES[(name, grade)]
    policy = MatchPolicy(grade=grade, stray_capacitance_f=0.0)
    model = [
        option
        for option in tee_options(SPEC_TARGETS[name], policy, "E24", OMEGA, None, 144e6)
        if option.arm_pf <= Fraction(47, 10)
    ]
    best = _best(model)
    assert (float(best.arm_pf), float(best.shunt_pf)) == (arm, shunt)
    assert round(best.worst_case_pct, 2) == pct
    want = oracle.best_tee(
        SPEC_TARGETS[name],
        policy,
        "E24",
        arm_range=(Fraction(1), Fraction(47, 10)),
        stray_pf=Fraction(0),
    )
    assert (want.arm, want.shunt, want.error * oracle.X_CK) == (
        best.arm_pf,
        best.shunt_pf,
        best.error,
    )


@pytest.mark.parametrize("grade", ["standard", "tight"])
@pytest.mark.parametrize("target", sorted(SPEC_TARGETS.values()))
def test_every_candidate_scores_and_loads_as_the_oracle_says(grade, target):
    policy = MatchPolicy(grade=grade)
    product = {
        (option.arm_pf, option.shunt_pf): option
        for option in tee_options(target, policy, "E24", OMEGA, None, 144e6)
    }
    ceiling = max(Fraction(10), 4 * Fraction(target) * 10**12)
    found = {
        (option.arm, option.shunt): option
        for option in oracle.tee_options(target, policy, "E24", OMEGA, None, 144e6)
        if option.arm <= ceiling
    }
    assert set(product) == set(found)
    for key, option in product.items():
        assert option.error == found[key].error * oracle.X_CK, key
        assert option.loading_f == pytest.approx(found[key].loading, rel=1e-12, abs=0), key


def test_loading_with_part_q_matches_the_oracle_corners():
    policy = MatchPolicy()
    product = tee_options(0.5070968e-12, policy, "E24", OMEGA, 120.0, 144e6)[:40]
    found = {
        (option.arm, option.shunt): option
        for option in oracle.tee_options(0.5070968e-12, policy, "E24", OMEGA, 120.0, 144e6)
    }
    for option in product:
        want = found[(option.arm_pf, option.shunt_pf)].loading
        assert option.loading_f == pytest.approx(want, rel=1e-12, abs=0)


def test_the_pi_equivalent_of_a_tee():
    coupler, shunt_1, shunt_2 = pi_equivalent(3.9, 3.9, 22.0)
    assert coupler == pytest.approx(3.9 * 3.9 / 29.8)
    assert shunt_1 == shunt_2 == pytest.approx(3.9 * 22.0 / 29.8)


def _random_candidates(rng: random.Random, count: int) -> list[TeeCandidate]:
    candidates = []
    for index in range(count):
        low = rng.uniform(0.0, 10.0)
        candidates.append(
            TeeCandidate(
                arm_pf=Fraction(index + 1),
                arm_tolerance_pf=Fraction(1, 10),
                shunt_pf=Fraction(rng.randint(1, 100)),
                shunt_tolerance_pf=Fraction(1, 10),
                error=Fraction(rng.randint(1, 50), 100),
                loading_f=(low, low + rng.uniform(0.0, 3.0)),
            )
        )
    return candidates


def test_only_the_end_tank_filter_and_the_cut_drop_candidates():
    """No T is dropped for being beaten in error and loading: it could still win on the total
    shunt or the values (spec section 9). Without a cut every candidate is kept."""
    options = tee_options(0.5070968e-12, MatchPolicy(), "E24", OMEGA, None, 144e6)
    kept = tee_candidates(0.5070968e-12, MatchPolicy(), "E24", OMEGA, None, 144e6, limit=10**6)
    assert kept.considered == kept.eligible == len(kept.candidates) == len(options)
    assert not kept.cut
    # An end-tank filter drops what cannot fit, unless nothing can.
    narrow = tee_candidates(
        0.5070968e-12,
        MatchPolicy(),
        "E24",
        OMEGA,
        None,
        144e6,
        fits_alone=lambda c: c.arm_pf == 10,
        limit=10**6,
    )
    assert {c.arm_pf for c in narrow.candidates} == {Fraction(10)}
    none = tee_candidates(
        0.5070968e-12, MatchPolicy(), "E24", OMEGA, None, 144e6, fits_alone=lambda c: False
    )
    assert none.eligible == none.considered


def test_the_cut_keeps_the_lowest_loading_and_the_lowest_error_candidates():
    kept = _random_candidates(random.Random(7), 400)
    kept_spread = spread(kept, MAX_TEE_CANDIDATES)
    assert len(kept_spread) == MAX_TEE_CANDIDATES
    lowest_loading = min(kept, key=lambda c: (c.loading_f[1], c.loading_f[0]))
    lowest_error = min(kept, key=lambda c: (c.error, c.loading_f[1]))
    assert lowest_loading in kept_spread and lowest_error in kept_spread


def test_a_catalog_gap_keeps_a_feasible_higher_loading_tee():
    # Tank sizes that reject the lowest-loading T and the lowest-error T alike: only a T in
    # between fits, and the cut keeps one there.
    policy = MatchPolicy()
    candidates = tee_candidates(0.5070968e-12, policy, "E24", OMEGA, None, 144e6).candidates
    loadings = sorted(candidate.loading_f[1] for candidate in candidates)
    band = (loadings[len(loadings) // 3], loadings[2 * len(loadings) // 3])
    options = [
        ChainOption("tee", False, c.normalized_error, c.shunt_pf, (c.arm_pf,), c.loading_f)
        for c in candidates
    ]

    def fit(tank: int, low: float, high: float) -> bool:
        return band[0] <= high <= band[1]

    choice = select_chain([options], fit)
    assert choice.feasible
    chosen = options[choice.chosen[0]]
    assert band[0] <= chosen.loading_f[1] <= band[1]


def test_coupler_parts_choices_and_the_auto_rule():
    assert require_coupler_parts("tee") == "tee"
    assert require_coupler_parts("adjustable-tee") == "adjustable-tee"
    with pytest.raises(ValueError, match="Coupler parts must be"):
        require_coupler_parts("pi")
    assert asks_for_tee("auto", 0.99e-12) and not asks_for_tee("auto", 1e-12)
    assert asks_for_tee("tee", 5e-12) and not asks_for_tee("direct", 0.1e-12)
    assert asks_for_tee("adjustable-tee", 5e-12)


def _oracle_choice(request: DesignRequest, mode: str):
    outcome = design(request)
    parts = outcome.parts
    cell = oracle.prepare(outcome.result, parts, parts.match_policy, parts.eseries)
    targets = [parts.capacitor(f"CK{i}").target for i in range(1, cell.n)]
    asked = [
        "tee" if mode == "tee" or (mode == "auto" and t < 1e-12) else "direct" for t in targets
    ]
    return outcome, oracle.choose(cell, asked)


def _assert_same_chain(outcome, choice) -> None:
    for index, option in enumerate(choice.chain, start=1):
        coupler = outcome.parts.coupler(f"CK{index}")
        assert coupler.kind == option.kind, index
        if option.kind == "tee":
            assert (coupler.tee.arm_pf, coupler.tee.shunt_pf) == (option.arm, option.shunt)
    without = [name for name, tank in outcome.parts.tanks.items() if tank.split is None]
    assert without == [f"CT{tank + 1}" for tank in choice.tanks_without_fit]


def test_a_forced_tee_above_5_pf_matches_the_oracle():
    request = DesignRequest(
        "bandpass",
        "butterworth",
        "top",
        14e6,
        50.0,
        2,
        bandwidth_hz=1.5e6,
        eseries="E24",
        coupler_parts="tee",
    )
    outcome, choice = _oracle_choice(request, "tee")
    assert outcome.parts.coupler("CK1").target_f > 5e-12
    _assert_same_chain(outcome, choice)


def test_a_four_coupler_chain_matches_the_oracle():
    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        14e6,
        50.0,
        5,
        ripple_db=0.1,
        bandwidth_hz=1e6,
        eseries="E24",
        coupler_parts="tee",
    )
    outcome, choice = _oracle_choice(request, "tee")
    _assert_same_chain(outcome, choice)


def test_the_430_440_mhz_chain_matches_the_oracle():
    """The UHF tanks (3.5-7 pF) cannot take the lowest-error Ts or tapped pairs: the search
    must trade error for loading, as the untruncated end oracle does (its ends are tapped
    under auto, so the ends join the chain)."""
    from tests import tapped_end_oracle

    argv = ["bp", "ch", "top", "--fl", "430MHz", "--fh", "440MHz", "-n", "3", "-r", "0.1"]
    want = tapped_end_oracle.expected_outcomes([*argv, "-e", "E24"])
    center, bandwidth = band_from_edges(430e6, 440e6)
    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        center,
        50.0,
        3,
        ripple_db=0.1,
        bandwidth_hz=bandwidth,
        requested_f_low_hz=430e6,
        requested_f_high_hz=440e6,
        eseries="E24",
    )
    parts = design(request).parts
    assert want["tanks_without_fit"] == []
    for index in (1, 2):
        coupler, expected = parts.coupler(f"CK{index}"), want["couplers"][f"Cs{index}{index + 1}"]
        assert coupler.kind == expected["realization"] == "tee"
        assert (float(coupler.tee.arm_pf), float(coupler.tee.shunt_pf)) == (
            expected["arms_pf"],
            expected["shunt_pf"],
        )
    for name, table in (("CIN", "Ce_in"), ("COUT", "Ce_out")):
        pair = parts.end(name).tapped
        assert (float(pair.series_pf), float(pair.shunt_pf)) == (
            want["end_coupling"]["parts"][f"{table}1"]["part_pf"],
            want["end_coupling"]["parts"][f"{table}2"]["part_pf"],
        )


def test_a_tolerance_just_below_100_percent_does_not_break_the_search():
    """A tolerance that rounds a part to its whole value in farads keeps exact part ends."""
    outcome = design(
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            144e6,
            50.0,
            3,
            0.1,
            bandwidth_hz=5e6,
            capacitor_tolerance_pct=99.99999999999999,
        )
    )
    assert outcome.parts.coupler("CK1").kind in ("tee", "direct")


def test_the_json_says_which_tanks_beside_a_tee_fit(monkeypatch, capsys):
    """435 MHz with 200 ohm tanks: the middle tank fits nothing, so it is left out of the
    search, the chain is not kept "as asked", and the JSON says the Ts' tanks do not all fit."""
    import json

    from tests.cli_parity_helpers import cli_stdout

    data = json.loads(
        cli_stdout(
            monkeypatch,
            capsys,
            *("bp", "ch", "top", "-f", "435MHz", "-b", "2MHz", "-n", "3", "-r", "0.1"),
            *("--tank-impedance", "200", "--format", "json"),
        )
    )
    record = data["components"]["coupling_capacitors"][0]["coupler_parts"]
    assert record["used"] == "tee" and record["tee_possible"]
    assert record["tanks_beside_fit"] is False
    assert record["kept_as_asked_without_fit"] is False


def test_raw_units_draw_the_calculated_couplers(monkeypatch, capsys):
    from tests.cli_parity_helpers import cli_stdout

    argv = ("bp", "ch", "top", "-f", "144MHz", "-b", "5MHz", "-n", "3", "-r", "0.1")
    main_line = next(
        line for line in cli_stdout(monkeypatch, capsys, *argv).splitlines() if "  IN " in line
    )
    raw_line = next(
        line
        for line in cli_stdout(monkeypatch, capsys, *argv, "--raw").splitlines()
        if "  IN " in line
    )
    assert main_line.count("┤├") == 6  # two ends and two arms per T
    assert raw_line.count("┤├") == 4  # the calculated circuit: ends and two couplers


def test_the_csv_carries_a_tee_s_three_values_and_recommends_the_tee(monkeypatch, capsys):
    import csv
    import io

    from tests.cli_parity_helpers import cli_stdout

    text = cli_stdout(
        monkeypatch,
        capsys,
        *("bp", "ch", "top", "-f", "144MHz", "-b", "5MHz", "-n", "3", "-r", "0.1"),
        *("--format", "csv"),
    )
    rows = list(csv.reader(io.StringIO(text)))
    row = dict(zip(rows[0], next(row for row in rows if row[0] == "Cs12")))
    assert (row["CouplerArmPF"], row["CouplerShuntPF"]) == ("10.00", "180.00")
    assert (row["CouplerBeforeStrayPF"], row["CouplerWithStrayPF"]) == ("0.5000", "0.4995")
    assert row["CouplerWorstCasePct"] == "14.52"
    assert (row["RecommendedStdKind"], row["RecommendationStatus"]) == ("tee", "recommended")


def test_a_forced_tee_that_no_part_can_make_says_so():
    """A 20 kHz band-pass's coupler needs arms above 10 nF: no T is possible, so the direct
    part is used and every output says why, not which tank."""
    from filter_lib.design.render import render_lines
    from filter_lib.design.render_options import RenderOptions

    outcome = design(
        DesignRequest(
            "bandpass",
            "butterworth",
            "top",
            20e3,
            50.0,
            2,
            bandwidth_hz=1e3,
            eseries="E24",
            coupler_parts="tee",
        )
    )
    coupler = outcome.parts.coupler("CK1")
    assert (coupler.kind, coupler.no_tee_possible, coupler.fallback_tanks) == ("direct", True, ())
    table = " ".join("\n".join(render_lines(outcome, RenderOptions(detail="full"))).split())
    assert "is not possible: no catalogued arm is more than twice this coupler" in table
    assert "no catalogued arm is more than twice the coupler's value." in table


def test_a_tank_beside_a_tee_has_its_plain_part_for_its_net_value():
    """R1: each T adds about 9 pF to the tanks beside it, so the part to use without a
    trimmer is for the calculated value less that (Cp1 9.21 pF: 9.1 pF, not 18 pF)."""
    outcome = design(
        DesignRequest("bandpass", "chebyshev", "top", 144e6, 50.0, 3, 0.1, bandwidth_hz=5e6)
    )
    plain = outcome.parts.tank_plain_choice("CT1")
    tee = outcome.parts.tee("CK1")
    arm, shunt = tee.arm_f, tee.shunt_f + 0.2e-12
    excess = arm * (arm + shunt) / (2 * arm + shunt) - outcome.parts.coupler("CK1").target_f
    assert plain.net_f == pytest.approx(outcome.result["c_tank"][0] - excess, rel=1e-12)
    assert plain.match.selected_components == (9.1e-12,)
    middle = outcome.parts.tank_plain_choice("CT2")
    assert middle.net_f == pytest.approx(outcome.result["c_tank"][1] - 2 * excess, rel=1e-9)


def test_a_tank_without_a_fit_beside_a_tee_is_built_from_its_net_part(monkeypatch, capsys):
    """435 MHz, 200 ohm tanks: the middle tank fits no trimmer, so the build uses its plain
    part, which beside the Ts is the one for its net value."""
    import json

    from tests.cli_parity_helpers import cli_stdout

    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        435e6,
        50.0,
        3,
        0.1,
        bandwidth_hz=2e6,
        resonator_impedance=200.0,
        run_build_analysis=True,
    )
    outcome = design(request)
    plain = outcome.parts.tank_plain_choice("CT2")
    assert outcome.parts.tank("CT2").split is None and plain is not None
    used = next(
        item
        for item in outcome.build_analysis.nominal_realization.substitutions
        if item.logical_name == "CT2"
    )
    if plain.match is None:
        # Nothing is left beside the Ts: the calculated value's part, with the reason.
        assert used.physical_parts == outcome.parts.capacitor("CT2").selected_components
        assert any("no part without a trimmer is left" in w for w in used.warnings)
    elif plain.match.selected_components is None:
        # The net value has no part: the build uses that net value itself.
        assert used.physical_parts == (plain.net_f,) and used.method == "exact_fallback"
    else:
        assert used.physical_parts == plain.match.selected_components
        assert used.calculated_value == plain.net_f
    data = json.loads(
        cli_stdout(
            monkeypatch,
            capsys,
            *("bp", "ch", "top", "-f", "435MHz", "-b", "2MHz", "-n", "3", "-r", "0.1"),
            *("--tank-impedance", "200", "--format", "json"),
        )
    )
    record = next(t for t in data["tank_trimmers"]["tanks"] if t["circuit_name"] == "CT2")
    assert record["plain_part_beside_tees"]["net_farads"] == pytest.approx(plain.net_f)


def test_when_no_chain_fits_every_tank_the_end_filter_does_not_hide_a_fit():
    """Codex phase 7 pass 2: tanks of 5 pF, 2.499 nF and 5 pF. Each tank can fit alone but no
    chain fits all three; the end-tank filter, sound only while every tank must fit, would
    have dropped the Ts the middle tank needs, made it look hopeless and picked another chain.
    The search runs again without the filter, so the chain kept as asked is the one the whole
    candidate list gives."""
    from filter_lib.design.part_resolution import resolve_parts_for

    result = design(
        DesignRequest("bandpass", "chebyshev", "top", 144e6, 50.0, 3, 0.1, bandwidth_hz=2e6)
    ).result
    result = dict(result, c_tank=[5e-12, 2499e-12, 5e-12])
    parts = resolve_parts_for(result, "bandpass")
    for name in ("CK1", "CK2"):
        coupler = parts.coupler(name)
        assert (float(coupler.tee.arm_pf), float(coupler.tee.shunt_pf)) == (43.0, 9100.0)
        assert not coupler.chain_feasible


def test_a_held_part_beside_a_coupler_means_its_tanks_do_not_fit(monkeypatch, capsys):
    import json

    from tests.cli_parity_helpers import cli_stdout

    data = json.loads(
        cli_stdout(
            monkeypatch,
            capsys,
            *("bp", "ch", "top", "-f", "435MHz", "-b", "2MHz", "-n", "3", "-r", "0.1"),
            *("--coupler-parts", "direct", "--format", "json"),
        )
    )
    record = data["components"]["coupling_capacitors"][0]["coupler_parts"]
    tanks = {tank["name"]: tank["fits"] for tank in data["tank_trimmers"]["tanks"]}
    assert not tanks["Cp1"] and record["tanks_beside_fit"] is False


@pytest.mark.parametrize("mode", ["auto", "tee"])
def test_whether_a_tee_is_possible_does_not_depend_on_the_mode(mode):
    outcome = design(
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            20e3,
            50.0,
            3,
            0.1,
            bandwidth_hz=1e3,
            coupler_parts=mode,
        )
    )
    assert outcome.parts.coupler("CK1").no_tee_possible


def test_the_csv_tank_row_recommends_the_net_plain_part(monkeypatch, capsys):
    import csv
    import io

    from tests.cli_parity_helpers import cli_stdout

    text = cli_stdout(
        monkeypatch,
        capsys,
        *("bp", "ch", "top", "-f", "144MHz", "-b", "5MHz", "-n", "3", "-r", "0.1"),
        *("--format", "csv"),
    )
    rows = list(csv.reader(io.StringIO(text)))
    row = dict(zip(rows[0], next(row for row in rows if row[0] == "Cp1")))
    assert row["RecommendedStdValues"] == "9.10 pF"
