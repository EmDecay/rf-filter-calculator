"""Tank-inductance advice for band-pass designs whose coupling capacitors are too small.

The 2 m acceptance design (``bp ch top -f 146MHz -b 4MHz -n 3 -r 0.5``) needs Cs12 = Cs23 =
0.38634 pF with its 54.51 nH tanks. Its advice must name a tank inductance a built-in
inductor suggestion supplies, and rerunning with the printed value must give every
coupling capacitor a part of 1 pF or more (21 nH gives 1.00241 pF; the inverse-L estimate
of 21.06 nH gives only 0.99955 pF).
"""

from __future__ import annotations

import dataclasses
import json
import re

import pytest

from filter_lib.design import DesignCancelled, DesignRequest, design
from filter_lib.design import coupling_advice as advice_module
from filter_lib.design.coupling_advice import (
    MAX_COUPLING_ADVICE_TRIALS,
    advice_lines_text,
    advise_coupling,
    inductance_setting,
    no_candidate_reason,
    no_value_works_reason,
)
from filter_lib.design.design_service import synthesize
from filter_lib.design.part_resolution import resolve_parts
from filter_lib.shared.parsing import parse_inductance
from tests.cli_parity_helpers import cli_full_report, cli_stdout

# These designs keep their couplers as direct parts (``--coupler-parts direct``), so they
# measure the advice for parts below 1 pF; a capacitor T that fits counts as having parts
# (``test_a_tee_that_fits_needs_no_advice``).
DIRECT = ("--coupler-parts", "direct")
TWO_METRE = ("bp", "ch", "top", "-f", "146MHz", "-b", "4MHz", "-n", "3", "-r", "0.5", *DIRECT)


def _two_metre(**overrides) -> DesignRequest:
    return DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        146e6,
        50.0,
        3,
        ripple_db=0.5,
        bandwidth_hz=4e6,
        # Without standard values there are no coupler parts to choose.
        **{"coupler_parts": "direct" if overrides.get("eseries", "E24") else "auto", **overrides},
    )


def test_the_2m_band_pass_is_advised_21_nh_and_names_the_part_its_build_uses():
    # Plan decision PD19: the advice names the rerun's build part (the first qualifying
    # suggestion, an air coil here), not a suggestion whose value matches exactly.
    outcome = design(_two_metre())
    advice = outcome.coupling_advice

    assert advice.short_couplers == ("CK1", "CK2")
    # 54.5148 nH x 0.38634 pF / 1 pF.
    assert advice.estimate_h == pytest.approx(21.061e-9, rel=1e-4)
    assert advice.setting == "21nH" and advice.inductance_h == 21e-9
    assert (advice.part.kind, advice.part.part_name) == ("air-coil", "B07TFLC")
    # The walk starts at the largest value below the estimate and tries the next one up.
    assert [(trial.setting, trial.works) for trial in advice.trials] == [
        ("21nH", True),
        ("22nH", False),
    ]
    assert {name: coupler.parts_f for name, coupler in advice.couplers.items()} == {
        "CIN": (4.3e-12,),
        "CK1": (1e-12,),
        "CK2": (1e-12,),
        "COUT": (4.3e-12,),
    }
    assert advice.response_validation_status == "validated"


@pytest.mark.parametrize(
    ("status", "sentence"),
    [
        ("validated", None),
        ("not_confirmed", "Its response check is not confirmed; see that run's warnings."),
        (
            "outside_tested_range",
            "Its passband shape is not checked (wider than the tested range); see that run's "
            "warnings.",
        ),
    ],
)
def test_the_advice_says_how_its_rerun_was_judged(status, sentence):
    advice = dataclasses.replace(
        design(_two_metre()).coupling_advice, response_validation_status=status
    )

    [_, advised] = advice_lines_text(advice)

    assert advised.endswith("use the rerun's own output.")
    assert ("Its " in advised) is (sentence is not None)
    if sentence is not None:
        assert f"B07TFLC. {sentence} Every capacitor" in advised


def test_rerunning_with_the_printed_value_gives_every_coupler_a_part(monkeypatch, capsys):
    text = cli_stdout(monkeypatch, capsys, *TWO_METRE)
    setting = re.search(r"\(--tank-inductance (\S+)\)", text)[1]

    rerun = json.loads(
        cli_stdout(
            monkeypatch, capsys, *TWO_METRE, "--tank-inductance", setting, "--format", "json"
        )
    )

    assert setting == "21nH"
    components = rerun["components"]
    couplers = components["coupling_capacitors"] + components["end_coupling_capacitors"]
    for coupler in couplers:
        parts = coupler["standard_match"]["selected"]["components"]
        assert min(part["value_farads"] for part in parts) >= 1e-12, coupler["name"]
    assert components["coupling_capacitors"][0]["value_farads"] == pytest.approx(
        1.00241e-12, abs=5e-18
    )
    assert rerun["coupling_advice"] is None


def test_the_inverse_l_estimate_itself_misses_the_floor():
    outcome = design(_two_metre(resonator_inductance=21.06e-9))

    assert outcome.result["c_coupling"][0] == pytest.approx(0.99955e-12, abs=5e-18)
    assert outcome.parts.capacitor("CK1").selected_components is None
    # So that design is advised a value a part supplies.
    assert outcome.coupling_advice.setting == "21nH"


def test_the_setting_reads_back_as_the_value_tried():
    for value in (21e-9, 1.2544e-6, 4.9e-9 * 256):
        assert parse_inductance(inductance_setting(value)) == pytest.approx(value, rel=1e-12)
    assert inductance_setting(21e-9) == "21nH"
    assert inductance_setting(1.2544e-6) == "1.2544uH"
    assert inductance_setting(21e-9, " ") == "21 nH"


@pytest.mark.parametrize(
    "request_",
    [
        _two_metre(resonator_inductance=21e-9),
        DesignRequest("bandpass", "butterworth", "top", 14.2e6, 50.0, 3, bandwidth_hz=350e3),
        DesignRequest("lowpass", "chebyshev", "pi", 146e6, 50.0, 5, ripple_db=0.1),
        _two_metre(eseries=None),
    ],
    ids=["every-coupler-has-a-part", "hf-band-pass", "low-pass", "no-standard-values"],
)
def test_no_advice_when_it_does_not_apply(request_):
    assert design(request_).coupling_advice is None


def test_a_design_without_advice_says_nothing_about_it(monkeypatch, capsys):
    table = cli_full_report(monkeypatch, capsys, *TWO_METRE, "--tank-inductance", "21nH")
    data = json.loads(
        cli_stdout(monkeypatch, capsys, *TWO_METRE, "--tank-inductance", "21nH", "--format", "json")
    )

    assert "Coupling Advice" not in table
    assert data["coupling_advice"] is None


def test_the_table_and_json_give_the_same_advice(monkeypatch, capsys):
    table = cli_full_report(monkeypatch, capsys, *TWO_METRE)
    data = json.loads(cli_stdout(monkeypatch, capsys, *TWO_METRE, "--format", "json"))
    advice = data["coupling_advice"]

    assert "\nCoupling Advice\n" in table
    flat = " ".join(table.split())
    assert 'Rerun with "Resonator inductance" set to 21 nH (--tank-inductance 21nH).' in flat
    assert "its tanks are built with air-core coil B07TFLC" in flat
    assert advice["short_coupling_capacitors"] == ["Cs12", "Cs23"]
    assert advice["advised"]["setting"] == "21nH"
    assert advice["advised"]["cli"] == "--tank-inductance 21nH"
    assert advice["advised"]["inductor_part"] == "B07TFLC"
    assert advice["max_trials"] == MAX_COUPLING_ADVICE_TRIALS
    assert [trial["setting"] for trial in advice["trials"]] == ["21nH", "22nH"]


def test_a_tank_impedance_is_cleared_by_the_advice():
    request = _two_metre(resonator_impedance=50.0)
    outcome = design(request)

    assert outcome.coupling_advice.clears_impedance
    text = " ".join(advice_module.advice_lines_text(outcome.coupling_advice))
    assert 'and clear "Resonator impedance"' in text


def _parts(request: DesignRequest):
    result = synthesize(request)
    return result, resolve_parts(request, result)


def test_with_no_candidate_value_the_advice_says_so(monkeypatch):
    request = _two_metre()
    result, parts = _parts(request)
    monkeypatch.setattr(advice_module, "_candidates", lambda *_args: [])

    advice = advise_coupling(request, result, parts)

    assert not advice.advised and advice.trials == ()
    assert advice.reason_none == no_candidate_reason(result["L_resonant"])


def test_when_no_value_works_within_the_budget_the_advice_says_so(monkeypatch):
    request = _two_metre()
    result, parts = _parts(request)
    # Only values whose couplers stay below 1 pF: the estimate's value, then the one above
    # it (near 1 pF the chosen parts need not follow the value), then nothing lower.
    monkeypatch.setattr(advice_module, "_candidates", lambda *_args: [22e-9, 30e-9])

    advice = advise_coupling(request, result, parts)

    assert not advice.advised
    assert [trial.setting for trial in advice.trials] == ["22nH", "30nH"]
    assert advice.reason_none == no_value_works_reason(advice.trials)
    assert advice.reason_none.startswith(
        "None of the 2 tank inductances tried (22.00 nH, 30.00 nH)"
    )


def test_the_search_stops_at_its_trial_budget(monkeypatch):
    request = _two_metre()
    result, parts = _parts(request)
    monkeypatch.setattr(advice_module, "MAX_COUPLING_ADVICE_TRIALS", 1)
    # The first value tried is too large; the budget leaves no room for a smaller one.
    monkeypatch.setattr(advice_module, "_candidates", lambda *_args: [21e-9, 22e-9])
    monkeypatch.setattr(advice_module, "_estimate", lambda *_args: 22e-9)

    advice = advise_coupling(request, result, parts)

    assert [trial.setting for trial in advice.trials] == ["22nH"]
    assert not advice.advised


def test_a_cancel_between_trials_stops_the_advice(monkeypatch):
    request = _two_metre()
    result, parts = _parts(request)
    from filter_lib.design import design_service, part_resolution

    synthesized: list[float] = []
    real_synthesize = design_service.synthesize
    real_resolve = part_resolution.resolve_parts
    cancelled = False

    def counting_synthesize(trial_request, should_cancel=None, **kwargs):
        synthesized.append(trial_request.resonator_inductance)
        return real_synthesize(trial_request, should_cancel, **kwargs)

    def resolve_then_cancel(*args, **kwargs):
        nonlocal cancelled
        parts = real_resolve(*args, **kwargs)
        cancelled = True  # The first trial is complete.
        return parts

    monkeypatch.setattr(design_service, "synthesize", counting_synthesize)
    monkeypatch.setattr(part_resolution, "resolve_parts", resolve_then_cancel)

    with pytest.raises(DesignCancelled):
        advise_coupling(request, result, parts, should_cancel=lambda: cancelled)

    assert synthesized == [21e-9]


def test_a_run_with_suggestions_off_is_advised_a_supplied_value_without_naming_it(
    monkeypatch, capsys
):
    # The coupling capacitors do not depend on how many suggestions a run shows; the
    # advice still checks that a part supplies the value, but does not name it.
    advice = design(_two_metre(inductor_suggestions="none")).coupling_advice
    argv = (*TWO_METRE, "--inductor-suggestions", "none")
    table = " ".join(cli_full_report(monkeypatch, capsys, *argv).split())
    data = json.loads(cli_stdout(monkeypatch, capsys, *argv, "--format", "json"))

    assert advice.setting == "21nH" and not advice.names_part
    assert "a built-in inductor suggestion qualifies for its tanks" in table
    assert "B07TFLC" not in table
    advised = data["coupling_advice"]["advised"]
    assert advised["setting"] == "21nH"
    assert advised["inductor_part"] is None and advised["inductor_kind"] is None


@pytest.mark.parametrize("coupler_parts", ["direct", "auto"])
def test_with_suggestions_off_the_advice_is_the_rerun_s_own_build(coupler_parts):
    """The advised build and couplers are what a standalone rerun with suggestions off
    gives: calculated inductors (no part), and that rerun's couplers."""
    request = _two_metre(inductor_suggestions="none", coupler_parts=coupler_parts)
    advice = design(request).coupling_advice
    if advice is None:
        # A T that fits needs no advice (test_a_tee_that_fits_needs_no_advice).
        assert coupler_parts == "auto"
        return
    rerun = design(dataclasses.replace(request, resonator_inductance=advice.inductance_h))

    assert advice.part is None
    assert rerun.parts.inductor("LT1").build_pick is None
    for name, coupler in advice.couplers.items():
        assert coupler.parts_f == rerun.parts.coupler_parts(name).parts_f, name


def test_toroid_candidates_reach_each_core_s_winding_capacity():
    # 400 µH tanks at 2 MHz need values above 200 turns of T68-2 (228 µH); its winding
    # table holds 950 turns, and the advice reaches 312.1092 µH.
    request = DesignRequest(
        "bandpass",
        "butterworth",
        "top",
        2e6,
        500.0,
        3,
        bandwidth_hz=140e3,
        resonator_inductance=400e-6,
        coupler_parts="direct",
    )
    advice = design(request).coupling_advice

    assert advice.setting == "312.1092uH" and advice.part.part_name == "T68-2"
    rerun = design(
        dataclasses.replace(request, resonator_inductance=parse_inductance(advice.setting))
    )
    assert rerun.coupling_advice is None


# A 1 kOhm tank at 7.1 MHz with a 10 kHz band needs 0.03 pF couplers.
HF_ADVICE = ("bp", "bw", "top", "-f", "7.1MHz", "-b", "10kHz", "-n", "3", *DIRECT)


def _without_catalog_air_coils(monkeypatch) -> None:
    """Advise from the toroid windings and chip inductors alone, as if no catalog air coil
    were packaged."""
    from filter_lib.design import coupling_advice
    from filter_lib.shared import chip_selection

    packaged = chip_selection.catalog_parts

    def without_air_coils(kind=None):
        return tuple(part for part in packaged(kind) if part.kind != "air-coil")

    monkeypatch.setattr(chip_selection, "catalog_parts", without_air_coils)
    monkeypatch.setattr(coupling_advice, "catalog_parts", without_air_coils)


def test_an_hf_tank_is_advised_a_catalog_air_coil_value(monkeypatch, capsys):
    # The Maxi Spring 132-19SM air coil (491 nH) is the highest supplied value that works,
    # one nanohenry above the T50-2 winding below. The advice names the part the rerun builds
    # with (plan decision PD19): its first qualifying suggestion, the T50-2 winding.
    text = " ".join(
        cli_full_report(monkeypatch, capsys, *HF_ADVICE, "--tank-impedance", "1000").split()
    )

    assert "(--tank-inductance 491nH)" in text
    assert "its tanks are built with toroid winding T50-2" in text
    rerun = json.loads(
        cli_stdout(
            monkeypatch, capsys, *HF_ADVICE, "--tank-inductance", "491nH", "--format", "json"
        )
    )
    assert rerun["coupling_advice"] is None
    assert {
        item["kind"]: item["suggestions"][0]["part_name"]
        for item in rerun["components"]["inductors"][0]["inductor_suggestions"]["kinds"]
        if item["suggestions"]
    }["air-coil"] == "132-19SMGLD"


def test_an_hf_tank_is_advised_a_toroid_winding_and_told_to_clear_its_impedance(
    monkeypatch, capsys
):
    # Without the catalog air coils, a 10-turn T50-2 winding (4.9 nH per turn squared)
    # supplies 490 nH.
    _without_catalog_air_coils(monkeypatch)
    argv = HF_ADVICE
    text = " ".join(cli_full_report(monkeypatch, capsys, *argv, "--tank-impedance", "1000").split())
    setting = re.search(r"\(--tank-inductance (\S+)\)", text)[1]

    assert setting == "490nH"
    assert 'set to 490 nH and clear "Resonator impedance"' in text
    assert "its tanks are built with toroid winding T50-2" in text
    rerun = json.loads(
        cli_stdout(monkeypatch, capsys, *argv, "--tank-inductance", setting, "--format", "json")
    )
    assert rerun["coupling_advice"] is None
    for coupler in rerun["components"]["coupling_capacitors"]:
        parts = coupler["standard_match"]["selected"]["components"]
        assert min(part["value_farads"] for part in parts) >= 1e-12


def _without_options(argv: tuple[str, ...], options: list[str]) -> list[str]:
    """``argv`` with each listed option and its value removed, in either form."""
    kept, skip = [], False
    for argument in argv:
        if skip:
            skip = False
        elif argument in options:
            skip = True
        elif argument.split("=", 1)[0] not in options:
            kept.append(argument)
    return kept


@pytest.mark.parametrize(
    "impedance",
    [("--tank-impedance", "50"), ("--resonator-impedance", "50"), ("--resonator-impedance=50",)],
    ids=["tank", "resonator", "equals"],
)
def test_a_rerun_rebuilt_from_the_json_advice_runs(monkeypatch, capsys, impedance):
    # With a tank impedance set, the advice must also say to drop it, in whichever spelling
    # the command used, or the rerun fails.
    argv = (*TWO_METRE, *impedance)
    advised = json.loads(cli_stdout(monkeypatch, capsys, *argv, "--format", "json"))[
        "coupling_advice"
    ]["advised"]

    assert advised["remove_options"] == ["--resonator-impedance", "--tank-impedance"]
    kept = _without_options(argv, advised["remove_options"])
    assert kept == list(TWO_METRE)
    rerun = json.loads(
        cli_stdout(monkeypatch, capsys, *kept, *advised["cli"].split(), "--format", "json")
    )
    assert rerun["coupling_advice"] is None


def test_the_advice_drops_nothing_without_a_tank_impedance(monkeypatch, capsys):
    no_impedance = json.loads(cli_stdout(monkeypatch, capsys, *TWO_METRE, "--format", "json"))
    assert no_impedance["coupling_advice"]["advised"]["remove_options"] == []


def test_a_value_too_low_to_couple_the_ports_turns_the_search_upward():
    # At 1200 ohm the series end coupling needs more than about 21.06 nH, below which the
    # design cannot be recalculated; the search goes up from there instead of giving up.
    request = DesignRequest(
        "bandpass",
        "chebyshev",
        "top",
        146e6,
        1200.0,
        3,
        ripple_db=0.5,
        bandwidth_hz=4.38e6,
        coupler_parts="direct",
        end_coupling="series",
    )
    advice = design(request).coupling_advice

    assert advice.trials[0].reason is not None
    # The first suggestion in kind order whose own value is 23 nH: the 2508-23N air coil
    # comes before the chip LQW15AN23NG80D.
    assert advice.setting == "23nH" and advice.part.part_name == "2508-23NGLC"
    assert len(advice.trials) <= MAX_COUPLING_ADVICE_TRIALS
    rerun = design(dataclasses.replace(request, resonator_inductance=parse_inductance("23nH")))
    assert rerun.coupling_advice is None


@pytest.mark.parametrize(
    ("argv", "advised"),
    [
        # With parts below 1 pF allowed, 30 and 31 nH (the values either side of the 30.7 nH
        # estimate) leave each coupler a 0.9 pF fine step, which scores better than 1 pF
        # (±0.1 against ±0.25 pF); the search then goes down and 28 nH gets 1.1 pF parts.
        (("-f", "146MHz", "-b", "5.84MHz", "-n", "3", "-r", "0.5", "--allow-sub-pf"), "28nH"),
        # 17 nH is too low to couple 1350 ohm ports, and the failure names about 24.71 nH:
        # the search jumps there instead of spending its trials one value at a time.
        (("-f", "140MHz", "-b", "4.2MHz", "-n", "3", "-r", "0.5", "-z", "1350"), "25nH"),
    ],
    ids=["probe-above", "jump-past-limit"],
)
def test_the_search_reaches_a_working_value_its_neighbours_hide(monkeypatch, capsys, argv, advised):
    command = ("bp", "ch", "top", *argv, *DIRECT)
    advice = json.loads(cli_stdout(monkeypatch, capsys, *command, "--format", "json"))[
        "coupling_advice"
    ]

    assert advice["advised"]["cli"] == f"--tank-inductance {advised}"
    assert len(advice["trials"]) <= MAX_COUPLING_ADVICE_TRIALS
    rerun = json.loads(
        cli_stdout(monkeypatch, capsys, *command, "--tank-inductance", advised, "--format", "json")
    )
    assert rerun["coupling_advice"] is None


def test_a_tee_that_fits_needs_no_advice():
    # R1's couplers are capacitor Ts of catalogued parts that keep every tank fitted, and its
    # end capacitors have parts of 1 pF or more, so nothing is short.
    outcome = design(
        DesignRequest("bandpass", "chebyshev", "top", 144e6, 50.0, 3, 0.1, bandwidth_hz=5e6)
    )
    assert all(coupler.kind == "tee" for coupler in outcome.parts.couplers.values())
    assert outcome.coupling_advice is None


def test_a_tee_that_leaves_a_tank_without_a_fit_still_triggers_the_advice():
    # With 200 ohm tanks at 435 MHz the middle tank gets no trimmer fit whatever the couplers
    # are, so the Ts beside it do not count as having parts that fit.
    outcome = design(
        DesignRequest(
            "bandpass",
            "chebyshev",
            "top",
            435e6,
            50.0,
            3,
            0.1,
            bandwidth_hz=2e6,
            resonator_impedance=200.0,
        )
    )
    assert outcome.parts.coupler("CK1").kind == "tee"
    assert outcome.parts.tank("CT2").split is None
    assert {"CK1", "CK2"} <= set(outcome.coupling_advice.short_couplers)
    [opening, *_] = advice_lines_text(outcome.coupling_advice)
    assert opening.startswith("Part availability: ")


def test_a_trial_with_parts_not_in_the_sourced_data_does_not_work():
    trial = advice_module.AdviceTrial(21e-9, "21nH", True, True, unsourced=("CK1",))
    assert not trial.works
    reason = no_value_works_reason((trial,))
    assert "catalogued parts of 1 pF or more" in reason
    assert "not in the sourced part data (an E96 value that is not made)" in reason


def test_the_advice_names_no_part_when_the_rerun_builds_the_calculated_inductance():
    advice = design(_two_metre(build_inductors="calculated")).coupling_advice
    assert advice.advised and advice.part is None
    [_, advised] = advice_lines_text(advice)
    assert "a built-in inductor suggestion qualifies for its tanks" in advised


def test_each_trial_records_its_couplers_worst_case_and_response_check():
    advice = design(_two_metre()).coupling_advice
    first = advice.trials[0]
    assert dict(first.worst_cases)["CK1"] == pytest.approx(25.18, abs=0.01)
    assert first.response_validation_status == "validated"


def _uhf_tapped() -> DesignRequest:
    """430-440 MHz: under auto both ends are tapped and both couplers are capacitor Ts."""
    return DesignRequest(
        "bandpass", "chebyshev", "top", 435e6, 50.0, 3, ripple_db=0.1, bandwidth_hz=10e6
    )


def test_a_tapped_end_with_a_catalogued_pair_needs_no_advice():
    outcome = design(_uhf_tapped())
    assert {end.kind for end in outcome.parts.ends.values()} == {"tapped"}
    assert all(end.tapped is not None for end in outcome.parts.ends.values())
    assert outcome.coupling_advice is None


def test_a_tapped_end_without_a_catalogued_pair_still_triggers_the_advice(monkeypatch):
    from filter_lib.design import part_resolution
    from filter_lib.shared.tapped_end_parts import TappedCandidates

    monkeypatch.setattr(
        part_resolution, "tapped_candidates", lambda *a, **k: TappedCandidates((), 0)
    )
    outcome = design(_uhf_tapped())
    assert outcome.parts.end("CIN").no_pair
    assert outcome.coupling_advice is not None
    assert {"CIN", "COUT"} <= set(outcome.coupling_advice.short_couplers)


def test_a_rerun_cut_before_its_tapped_ends_is_discarded():
    """One calibration pays for the series reference; the tapped recalibration then meets the
    limit, so auto would keep series ends a standalone rerun would tap: no trial is recorded."""
    from filter_lib.design import part_resolution
    from filter_lib.design.coupling_advice import _Search
    from filter_lib.shared.calibration_budget import CalibrationBudget

    resolved = []
    real = part_resolution.resolve_parts

    def spy(*args, **kwargs):
        resolved.append(args)
        return real(*args, **kwargs)

    import pytest as _pytest

    with _pytest.MonkeyPatch.context() as patch:
        patch.setattr(part_resolution, "resolve_parts", spy)
        search = _Search(_uhf_tapped(), None, CalibrationBudget(1))
        assert search.run(0, 18e-9) is None
    assert search.stopped_at_limit and search.trials == []
    # Discarded before its parts were chosen.
    assert resolved == []


@pytest.mark.parametrize("inductance_h", [21e-9, 1e-9], ids=["a-part-qualifies", "none-qualifies"])
def test_the_qualification_check_is_the_one_part_resolution_makes(inductance_h):
    """With suggestions off the advice asks ``tank_inductor_qualifies``; it agrees with the
    suggestions a full resolution lists for the same design (1 nH is below every catalogue)."""
    from filter_lib.design.part_resolution import tank_inductor_qualifies

    request = _two_metre(resonator_inductance=inductance_h)
    result = synthesize(request)
    listed = resolve_parts(request, result).inductor("LT1").suggestions

    assert tank_inductor_qualifies(result) is bool(listed)
    assert bool(listed) is (inductance_h == 21e-9)
