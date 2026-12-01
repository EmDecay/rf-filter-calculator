"""HF output may change only in listed, permitted ways (see ``tests/hf_baseline_tool.py``).

Each corpus design is recalculated through the CLI and compared item by item with the
committed baseline. A changed item must appear in the allow-list with a reason, a
permitted kind that can explain a change to that item, and the reviewed new value it must
equal; a listed item must still change.
"""

from __future__ import annotations

import hashlib

import pytest

from filter_lib.shared.coupler_tee import AUTO_TEE_BELOW_F
from filter_lib.shared.end_coupling import AUTO_TAPPED_BELOW_F
from filter_lib.shared.eseries import MatchPolicy
from tests import hf_baseline_tool as tool

CORPUS = tool.load_corpus()["designs"]
ALLOWED = tool.load_allowed()
DESIGNS = tool.designs()
# The corpus file as it was recorded. It is never regenerated, and a diff against the parent
# commit cannot see damage that was already merged, so its bytes are pinned.
CORPUS_SHA256 = "e63daa17f77cf82a36fcacbfe8ab2b910a958a2bdaf0a6ed6d6f28f552e9f901"


def test_the_corpus_file_is_the_recorded_file_byte_for_byte():
    assert hashlib.sha256(tool.CORPUS_PATH.read_bytes()).hexdigest() == CORPUS_SHA256


def _bandpass_values(prefix: str) -> list[float]:
    return [
        value
        for case_id, items in CORPUS.items()
        if case_id.startswith("bp-")
        for name, value in items["values"]
        if name.startswith(prefix)
    ]


def test_no_recorded_design_reaches_a_rule_for_parts_below_one_picofarad():
    """The capacitor T and the tapped end start below 1 pF, and the fine steps and the 0.5 pF
    limit apply below 1 pF. The recorded corpus never gets there (smallest coupler between
    resonators 2.425742 pF, smallest end 13.938316 pF, smallest chosen part 1 pF), so those
    rules change no recorded item; arbitrary narrow HF designs can cross them, by intent."""
    smallest_coupler = min(_bandpass_values("Cs"))
    smallest_end = min(_bandpass_values("Ce"))
    smallest_part = min(
        part
        for items in CORPUS.values()
        for item, value in items.items()
        if item.startswith("capacitor:") and value.get("parts")
        for part in value["parts"]
    )
    # In picofarads: pytest.approx's absolute tolerance (1e-12) would swallow farads.
    assert smallest_coupler * 1e12 == pytest.approx(2.425742, rel=1e-6)
    assert smallest_end * 1e12 == pytest.approx(13.938316, rel=1e-6)
    assert smallest_part * 1e12 == pytest.approx(1.0, rel=1e-9)
    assert smallest_coupler >= AUTO_TEE_BELOW_F
    assert smallest_end >= AUTO_TAPPED_BELOW_F
    assert smallest_part >= MatchPolicy().minimum_capacitance_f


def test_corpus_covers_every_design_and_dimension():
    assert [design.case_id for design in DESIGNS] == list(CORPUS)
    categories = {design.category for design in DESIGNS}
    assert categories == {"lowpass", "highpass", "bandpass"}
    orders = {design.argv[design.argv.index("-n") + 1] for design in DESIGNS}
    assert orders == {"3", "5", "9"}
    built = {design.build_series for design in DESIGNS if design.build_series}
    assert built == set(tool.SERIES)
    assert any(design.build_series is None for design in DESIGNS)
    for items in CORPUS.values():
        for series in tool.SERIES:
            assert any(item.startswith(f"capacitor:{series}:") for item in items)


def test_allow_list_entries_are_permitted_and_explained():
    cases = set(CORPUS)
    for (case_id, item), entry in ALLOWED.items():
        assert case_id in cases, case_id
        kinds = entry["kinds"]
        assert kinds, (case_id, item)
        permitted = tool.ITEM_KINDS.get(tool.item_type(item), frozenset())
        assert set(kinds) <= permitted, (case_id, item, kinds)
        assert entry["reason"].strip(), (case_id, item)


@pytest.mark.parametrize("design", DESIGNS, ids=[design.case_id for design in DESIGNS])
def test_hf_design_matches_baseline_or_allowed_change(design):
    changes = tool.changed_items(CORPUS[design.case_id], tool.record(design))
    unexplained = sorted(item for item in changes if (design.case_id, item) not in ALLOWED)
    assert not unexplained, {item: changes[item] for item in unexplained}
    # A listed item must equal the value reviewed for it, so no other change can hide in it.
    unreviewed = sorted(
        item
        for item, (_before, after) in changes.items()
        if not tool._same(item, ALLOWED[(design.case_id, item)]["after"], after)
    )
    assert not unreviewed, unreviewed
    stale = sorted(
        item for case_id, item in ALLOWED if case_id == design.case_id and item not in changes
    )
    assert not stale, f"listed changes that no longer happen: {stale}"


def test_a_chip_substitution_is_recognised_only_with_its_inductor_kept():
    """A CSELF_ branch explains a changed inductor only when that inductor stays on its
    terminals and the branch is across them; a removed inductor is never a chip."""
    design = next(item for item in tool.designs() if item.case_id == "hp-ch-pi-28MHz-n9")
    before = [["L1", "1", "0", 1e-7], ["C1", "1", "2", 1e-11]]
    chip = [["L1", "1", "0", 9.97e-8], ["CSELF_L1", "1", "0", 7.8e-14], ["C1", "1", "2", 1e-11]]
    removed = [["CSELF_L1", "99", "0", 1.0], ["C1", "1", "2", 1e-11]]
    moved = [["L1", "1", "0", 9.97e-8], ["CSELF_L1", "2", "0", 7.8e-14], ["C1", "1", "2", 1e-11]]
    # A real chip substitution beside an unrelated removal, and a "chip" across a capacitor.
    two = [["L1", "1", "0", 1e-7], ["L2", "2", "0", 1e-7], ["C1", "1", "2", 1e-11]]
    chip_and_removal = [
        ["L1", "1", "0", 9.97e-8],
        ["CSELF_L1", "1", "0", 7.8e-14],
        ["C1", "1", "2", 1e-11],
    ]
    capacitor = [["L1", "1", "0", 1e-7], ["C1", "1", "2", 1e-11], ["CSELF_C1", "1", "2", 1e-14]]

    kinds, reason = tool.classify(design, "spice_nominal", before, chip, {}, {})
    assert (kinds, reason) == (
        ["b", "c"],
        "inductors built as chip inductors with their self-capacitance (L1)",
    )
    for after in (removed, moved, capacitor):
        assert tool.classify(design, "spice_nominal", before, after, {}, {})[0] == []
    assert tool.classify(design, "spice_nominal", two, chip_and_removal, {}, {})[0] == []


def test_the_peak_fix_explains_a_change_only_where_recomputing_shows_it():
    """Kind (f) needs the item recorded under the old peak rule to differ from the new one;
    an ideal band-pass measurement may change by (f) alone."""
    design = next(item for item in tool.designs() if item.case_id == "bp-bw-top-1.9MHz-50kHz-n3")
    before = {"f_low_hz": 1.0, "f_high_hz": 2.0, "worst_design_passband_gain_db": -3.0}
    after = {**before, "f_low_hz": 1.1}
    worse = {**before, "worst_design_passband_gain_db": -300.0}

    fixed = tool.classify(
        design, "build_calculated", before, after, {}, {}, {"build_calculated": before}
    )
    assert fixed[0] == ["f"]
    # Recomputing under the old rule gives the same regression: the fix did not cause it.
    assert (
        tool.classify(
            design, "build_calculated", before, worse, {}, {}, {"build_calculated": worse}
        )[0]
        == []
    )
    assert tool.classify(design, "build_calculated", before, after, {}, {}, None)[0] == []


def test_a_capacitor_change_explains_only_that_capacitor_s_rows():
    design = next(item for item in tool.designs() if item.case_id == "hp-ch-pi-28MHz-n9")
    before = [["L1", "1", "0", 1e-7], ["L2", "2", "0", 1e-7], ["C1", "1", "2", 1e-11]]
    # A real chip substitution, a changed C1, and L2 removed.
    after = [["L1", "1", "0", 9.97e-8], ["CSELF_L1", "1", "0", 7.8e-14], ["C1", "1", "2", 1.1e-11]]
    changes = {"capacitor:E24:C1": ({"parts": [1e-11]}, {"parts": [1.1e-11]})}

    assert tool.classify(design, "spice_nominal", before, after, changes, {})[0] == []
    kept = [*after[:2], ["L2", "2", "0", 1e-7], after[2]]
    assert sorted(tool.classify(design, "spice_nominal", before, kept, changes, {})[0]) == [
        "a",
        "b",
        "c",
    ]


def test_a_capacitor_change_must_be_its_recorded_parts_and_a_stray_a_pair_s():
    design = next(item for item in tool.designs() if item.case_id == "hp-ch-pi-28MHz-n9")
    before = [["L1", "1", "0", 1e-7], ["C1", "1", "2", 1e-11]]
    changes = {"capacitor:E24:C1": ({"parts": [1e-11]}, {"parts": [1.1e-11]})}

    def kinds(after, recorded=changes):
        return tool.classify(design, "spice_nominal", before, after, recorded, {})[0]

    assert kinds([["L1", "1", "0", 1e-7], ["C1", "1", "2", 1.1e-11]]) == ["a"]
    assert kinds([["L1", "1", "0", 1e-7]]) == []  # deleted
    assert kinds([["L1", "1", "0", 1e-7], ["C1", "1", "0", 1.1e-11]]) == []  # moved
    assert kinds([["L1", "1", "0", 1e-7], ["C1", "1", "2", 1.2e-11]]) == []  # other value
    # A stray must be the assumed 0.2 pF across a pair of the same capacitor.
    pair = [["L1", "1", "0", 1e-7], ["C1A", "1", "2", 4.7e-12], ["C1B", "1", "2", 5.6e-12]]
    pair_changes = {"capacitor:E24:C1": ({"parts": [1e-11]}, {"parts": [4.7e-12, 5.6e-12]})}
    assert sorted(kinds([*pair, ["CSTRAY_C1", "1", "2", 2e-13]], pair_changes)) == ["a", "c"]
    assert kinds([*before, ["CSTRAY_L1", "1", "0", 1.0]], {}) == []


def test_a_trimmer_split_explains_only_its_own_tanks_rows():
    design = next(item for item in tool.designs() if item.case_id == "bp-bs-top-21.2MHz-500kHz-n3")
    splits = tool.split_rows(design)
    others = [["LT1", "1", "0", 3.6e-7], ["CK1", "1", "2", 6.2e-12], ["COUT", "3", "5", 1.5e-11]]
    untrimmed = [[tank, tank.removeprefix("CT"), "0", 1.2e-10] for tank in sorted(splits)]
    trimmed = [row for tank in sorted(splits) for row in splits[tank]]
    before = {"spice_nominal": [*untrimmed, *others]}

    def kinds(rows):
        actual = {"spice_nominal": rows}
        return tool._classify_with_trimmers(design, "spice_nominal", {}, actual, before, {}, None)[
            0
        ]

    assert splits and kinds([*trimmed, *others]) == ["d"]
    tank_rows = splits["CT1"]
    fixed = next(row for row in tank_rows if row[0].startswith("CT1"))
    trimmer = next(row for row in tank_rows if row[0] == "CTRIM_CT1")
    inductance = next(row for row in tank_rows if row[0] == "LTRIM_CT1")
    stray = next(row for row in tank_rows if row[0] == "CSTRAY_CT1")

    def without(*rows):
        return [row for row in trimmed if row not in rows]

    def replacing(row, replacement):
        return [replacement if item is row else item for item in trimmed]

    # Adding trimmers does not explain a removed end capacitor ...
    assert kinds([*trimmed, *others[:-1]]) == []
    # ... nor a trimmer moved to ground without its series inductance ...
    assert (
        kinds([*without(trimmer, inductance), ["CTRIM_CT1", "0", "0", trimmer[3]], *others]) == []
    )
    # ... nor a trimmer on another tank's node ...
    assert kinds([*replacing(trimmer, ["CTRIM_CT1", "2", *trimmer[2:]]), *others]) == []
    # ... nor a missing fixed part or stray, a changed series inductance, or an extra part.
    assert kinds([*without(fixed), *others]) == []
    assert kinds([*without(stray), *others]) == []
    assert kinds([*replacing(inductance, [*inductance[:3], 100.0]), *others]) == []
    assert kinds([*trimmed, ["CT1Z", "1", "0", 1.0], *others]) == []
    # A tank the build does not split is not explained either.
    assert kinds([*without(*tank_rows), ["CT1", "1", "0", 1.2e-10], *others]) == []


# The parent's reviewed build summaries of ``hp-ch-t-30MHz-n9`` (E96 build), before the grade
# floor: its 8.87 pF parts then varied by 5%. The floor-off record must reproduce them. They
# were reviewed with the catalog before the wider inductor coverage, which now builds that
# design's L2 and L3 as air coils (kind b), so the floor is switched off under that catalog.
_UNFLOORED_SUMMARIES = [
    [
        "peak_transducer_gain_db",
        -0.004784066610297195,
        -0.00017375413826454863,
        1.928654933106574e-15,
        25,
        0,
    ],
    ["worst_passband_db", -16.778740920841578, -0.8869270063553851, -0.610136784650621, 25, 0],
    ["cutoff_hz", 27408952.047325067, 29474530.005089927, 31898895.57671136, 25, 0],
]


def _coherent_low(record: dict) -> dict[str, float]:
    """Each varied part's factor in the build's all-low tolerance case."""
    return dict(next(case[1] for case in record["build_cases"] if case[0] == "coherent:low"))


def test_the_floor_counterfactual_restores_the_old_five_percent_cases():
    """Switching the grade floor off (kind g) restores the reviewed summaries and factors."""
    design = next(item for item in tool.designs() if item.case_id == "hp-ch-t-30MHz-n9")
    with tool._without_new_inductors():
        actual, unfloored = tool.record(design), tool.record_without_floor(design)

    assert tool._same("build_summaries", _UNFLOORED_SUMMARIES, unfloored["build_summaries"])
    assert not tool._same("build_cases", unfloored["build_cases"], actual["build_cases"])
    # C2A is the unsourced 8.87 pF part: 5% without the floor, ±0.5 pF (5.64%) with it.
    low, old_low = _coherent_low(actual), _coherent_low(unfloored)
    assert old_low["C2A"] == pytest.approx(0.95, rel=1e-12)
    assert low["C2A"] == pytest.approx(1 - 0.5 / 8.87, rel=1e-12)
    # A part the floor does not raise (60.4 pF, whose floor is 5%) keeps its factor.
    assert low["C1"] == old_low["C1"] == pytest.approx(0.95, rel=1e-12)
    kinds, reason = tool.classify(
        design,
        "build_cases",
        None,
        actual["build_cases"],
        {},
        actual,
        None,
        unfloored,
    )
    assert "g" in kinds and "grade floor (C2, C4)" in reason


def test_every_floor_change_returns_to_its_reviewed_value_with_the_floor_off():
    """Each kind (g) entry stores its value before the floor; switching the floor off gives it."""
    floor_entries = [entry for entry in ALLOWED.values() if "g" in entry["kinds"]]
    assert {entry["case"] for entry in floor_entries} == {
        "lp-bw-pi-14.2MHz-n9",
        "hp-ch-t-30MHz-n9",
        "bp-ch-top-14.2MHz-350kHz-n5",
        "bp-bs-top-21.2MHz-500kHz-n3",
    }
    by_case = {design.case_id: design for design in DESIGNS}
    for case_id in {entry["case"] for entry in floor_entries}:
        unfloored = tool.record_without_floor(by_case[case_id])
        # A floor change the wider catalog also moved (b) was reviewed with the old catalog.
        with tool._without_new_inductors():
            unfloored_before_coverage = tool.record_without_floor(by_case[case_id])
        for entry in (entry for entry in floor_entries if entry["case"] == case_id):
            item = entry["item"]
            record = unfloored_before_coverage if "after_before_coverage" in entry else unfloored
            assert tool._same(item, entry["after_without_floor"], record[item]), (case_id, item)


def test_the_floor_cannot_explain_a_change_it_does_not_cause():
    """A build item whose floor-off record still differs from its reviewed value is refused."""
    reviewed = [["coherent:low", [["C2A", 0.95], ["L1", 0.9]], {}]]
    floored_only = [["coherent:low", [["C2A", 1 - 0.5 / 8.87], ["L1", 0.9]], {}]]
    unfloored_wrong = [["coherent:low", [["C2A", 0.95], ["L1", 0.25]], {}]]
    entry = {"kinds": ["c"], "after": reviewed}

    assert tool.floor_explains("build_cases", reviewed, entry, None)
    assert not tool.floor_explains("build_cases", unfloored_wrong, entry, None)
    # No entry yet: the floor-off record must be the corpus value.
    assert tool.floor_explains("build_cases", reviewed, None, reviewed)
    assert not tool.floor_explains("build_cases", floored_only, None, reviewed)
    # An entry already explained by the floor needs its stored value.
    assert tool.floor_explains(
        "build_cases", reviewed, {"kinds": ["g"], "after_without_floor": reviewed}, None
    )
    assert not tool.floor_explains("build_cases", reviewed, {"kinds": ["g"], "after": []}, None)


def test_regenerating_the_allow_list_keeps_the_reviewed_value_before_the_floor():
    """Each run compares with, and stores, the first reviewed value: it never creeps."""
    reviewed = [["coherent:low", [["C2A", 0.95], ["L1", 0.9]], {}]]
    first = [["coherent:low", [["C2A", 0.95], ["L1", 0.9 * (1 + 7.5e-8)]], {}]]
    second = [["coherent:low", [["C2A", 0.95], ["L1", 0.9 * (1 + 1.5e-7)]], {}]]
    entry = {"kinds": ["c"], "after": reviewed}

    assert tool.floor_explains("build_cases", first, entry, None)
    stored = {"kinds": ["c", "g"], "after_without_floor": tool.reviewed_without_floor(entry, None)}
    assert stored["after_without_floor"] == reviewed
    # The next run compares with the original value, so a drift past the tolerance fails.
    assert not tool.floor_explains("build_cases", second, stored, None)


def _design(case_id: str):
    return next(item for item in DESIGNS if item.case_id == case_id)


def test_the_catalog_counterfactual_is_the_catalog_before_the_new_families():
    parts = tool.catalog_before_coverage()

    assert len(parts) == 259
    assert {part.family.name for part in parts} == {
        "0603CS",
        "LQW18AN_00",
        "LQW18AN_80",
        "LQW15AN_80",
    }
    assert tool.catalog_before_coverage("air-coil") == ()


def test_the_catalog_counterfactual_restores_the_calculated_values_the_corpus_built():
    """With the old catalog, hp-ch-t-30MHz-n9 builds its 194 nH L2 and L3 at their calculated
    values, as the corpus recorded; the wider catalog builds the 206 nH air coil."""
    design = _design("hp-ch-t-30MHz-n9")
    actual, uncatalogued = tool.record(design), tool.record_without_new_inductors(design)
    now = {row[0]: row for row in actual["build_parts"]}
    before = {row[0]: row for row in uncatalogued["build_parts"]}
    corpus = {row[0]: row for row in CORPUS[design.case_id]["build_parts"]}

    for name in ("L2", "L3"):
        assert now[name][2:] == [
            [2.06e-07],
            None,
            None,
            "suggested_inductor",
            "qualified_by_guaranteed_limits",
        ]
        assert before[name][5:] == ["exact_fallback", "no_verified_candidate"]
        assert tool._close(before[name], corpus[name], tool.VALUE_REL_TOL)
    assert tool.catalog_explains(design, "build_parts", actual, uncatalogued) == ["L2", "L3"]
    assert tool.catalog_explains(design, "build_cases", actual, uncatalogued) == ["L2", "L3"]
    assert tool.catalog_explains(design, "spice_nominal", actual, uncatalogued) == ["L2", "L3"]


def _air_coil(number: str = "132-13SMGLD"):
    from filter_lib.shared.chip_inductor_data import catalog_parts

    return next(part for part in catalog_parts() if part.part_number == number)


_PARTS = [
    ["C1", "C", [1e-10], None, None, "eseries", "sourced"],
    ["L1", "L", [1.94e-07], None, None, "exact_fallback", "no_verified_candidate"],
]
_CATALOG_L1 = ["L1", "L", [2.06e-07], None, None, *tool._CATALOG_BUILD]


def test_the_catalog_explains_only_inductors_now_built_from_catalog_parts():
    design = _design("hp-ch-t-30MHz-n9")
    picks = {"L1": _air_coil()}

    def explains(item, after_parts, category_design=design, picks=picks):
        return tool.catalog_explains(
            category_design, item, {"build_parts": after_parts}, {"build_parts": _PARTS}, picks
        )

    assert explains("build_parts", [_PARTS[0], _CATALOG_L1]) == ["L1"]
    # A capacitor that changed too is not the catalog's doing ...
    moved_capacitor = ["C1", "C", [1.1e-10], None, None, "eseries", "sourced"]
    assert explains("build_parts", [moved_capacitor, _CATALOG_L1]) == []
    # ... nor an inductor now wound on a toroid, nor a row added or lost ...
    toroid = ["L1", "L", [1.9e-07], "T50-2", 20, "verified_toroid_integer_turns", "x"]
    assert explains("build_parts", [_PARTS[0], toroid]) == []
    assert explains("build_parts", [_CATALOG_L1]) == []
    # ... nor a part built at another value than its pick's, or with no catalog pick.
    off_value = ["L1", "L", [2.1e-07], None, None, *tool._CATALOG_BUILD]
    assert explains("build_parts", [_PARTS[0], off_value]) == []
    assert explains("build_parts", [_PARTS[0], _CATALOG_L1], picks={}) == []
    # The calculated circuit changes only where a high-pass build stops at the new range.
    assert explains("build_calculated", [_PARTS[0], _CATALOG_L1]) == ["L1"]
    lowpass = _design("lp-bs-pi-21MHz-n9")
    assert explains("build_calculated", [_PARTS[0], _CATALOG_L1], lowpass) == []
    # Other items never follow from the catalog.
    assert explains("toroid:L1", [_PARTS[0], _CATALOG_L1]) == []


def test_the_catalog_explains_a_deck_only_through_the_new_parts_and_their_branches():
    design = _design("hp-ch-t-30MHz-n9")
    _value, l0, self_capacitance = tool.catalog_model(_air_coil())
    before = [["C1", "1", "0", 1e-10], ["L1", "1", "2", 1.94e-07]]
    built = [
        ["C1", "1", "0", 1e-10],
        ["L1", "1", "2", l0],
        ["CSELF_L1", "1", "2", self_capacitance],
    ]

    def explains(after):
        return tool.catalog_explains(
            design,
            "spice_nominal",
            {"spice_nominal": after},
            {"spice_nominal": before},
            {"L1": _air_coil()},
        )

    assert explains(built) == ["L1"]
    # No branch, a branch on other terminals, a moved inductor or another changed row: refused.
    assert explains(built[:2]) == []
    assert explains([*built[:2], ["CSELF_L1", "1", "0", self_capacitance]]) == []
    assert (
        explains([built[0], ["L1", "1", "3", l0], ["CSELF_L1", "1", "3", self_capacitance]]) == []
    )
    assert explains([["C1", "1", "0", 1.1e-10], *built[1:]]) == []
    # The inductance and its branch must be the pick's L0 and self-capacitance.
    assert explains([*built[:2], ["CSELF_L1", "1", "2", 1.0]]) == []
    assert explains([built[0], ["L1", "1", "2", l0 * 1.01], built[2]]) == []


def test_the_catalog_model_reproduces_the_catalog_value_at_its_test_frequency():
    part = _air_coil()
    value, l0, self_capacitance = tool.catalog_model(part)
    omega = 2 * 3.141592653589793 * part.test_frequency_hz

    effective = l0 / (1 - omega**2 * l0 * self_capacitance)
    assert value == part.inductance_h
    assert effective == pytest.approx(value, rel=1e-12)


def test_the_reviewed_value_before_the_wider_catalog_never_creeps():
    reviewed = [["L1", "L", [1.94e-07]]]
    assert tool.reviewed_before_coverage(None, reviewed) == reviewed
    assert tool.reviewed_before_coverage({"kinds": ["a"], "after": reviewed}, None) == reviewed
    # Once stored, the stored value wins over a later reviewed ``after``.
    stored = {
        "kinds": ["a", "b"],
        "after": [["L1", "L", [2.06e-07]]],
        "after_before_coverage": reviewed,
    }
    assert tool.reviewed_before_coverage(stored, None) == reviewed


def test_every_catalog_change_returns_to_its_reviewed_value_with_the_old_catalog():
    """Each entry the wider catalog moved stores its value before the catalog; recording the
    design with the old catalog gives exactly that value."""
    moved = [entry for entry in ALLOWED.values() if "after_before_coverage" in entry]
    assert {entry["case"] for entry in moved} == {
        "lp-bw-t-18.1MHz-n9",
        "lp-bs-pi-21MHz-n9",
        "hp-bw-pi-1.8MHz-n5",
        "hp-bw-t-10.1MHz-n9",
        "hp-ch-pi-28MHz-n9",
        "hp-ch-t-30MHz-n9",
        "hp-bs-pi-14.2MHz-n9",
        "bp-bw-top-1.9MHz-50kHz-n3",
    }
    assert len(moved) == 25
    for case_id in {entry["case"] for entry in moved}:
        before = tool.record_without_new_inductors(_design(case_id))
        for entry in (entry for entry in moved if entry["case"] == case_id):
            item = entry["item"]
            assert tool._same(item, entry["after_before_coverage"], before[item]), (case_id, item)
            assert "b" in entry["kinds"], (case_id, item)


def test_a_catalog_change_needs_the_rest_of_its_change_permitted(monkeypatch):
    design = _design("hp-ch-t-30MHz-n9")
    actual = {"build_parts": [_PARTS[0], _CATALOG_L1]}
    uncatalogued = {"build_parts": _PARTS}
    monkeypatch.setattr(tool, "catalog_picks", lambda _design: {"L1": _air_coil()})

    kinds, reason = tool._classify_with_catalog(design, "build_cases", actual, uncatalogued, None)
    assert kinds == ["b", "c"] and "wider catalog" in reason
    inner = {"kinds": ["c", "g"], "reason": "values without a sourced part at their grade floor"}
    kinds, reason = tool._classify_with_catalog(design, "build_cases", actual, uncatalogued, inner)
    assert kinds == ["b", "c", "g"] and reason.startswith(inner["reason"])
    refused = {"kinds": [], "reason": "not a permitted change"}
    assert (
        tool._classify_with_catalog(design, "build_cases", actual, uncatalogued, refused)[0] == []
    )
    kinds, _reason = tool._classify_with_catalog(design, "build_parts", actual, uncatalogued, None)
    assert kinds == ["b"]


def test_switching_tank_sizing_off_replaces_every_tank_sizing_entry():
    """The kind (d) counterfactual reaches the coupler search's tank fits as well as the
    sizing, so a tank split cannot move a coupler choice that the counterfactual leaves."""
    from filter_lib.design import DesignRequest, design, part_resolution

    assert tool.TANK_SIZING_ENTRIES == ("size_tanks", "tank_fit_model")
    assert all(callable(getattr(part_resolution, name)) for name in tool.TANK_SIZING_ENTRIES)
    r1 = DesignRequest("bandpass", "chebyshev", "top", 144e6, 50.0, 3, 0.1, bandwidth_hz=5e6)
    with tool._without_trimmers():
        assert part_resolution.tank_fit_model(None, None, None, None, None, None, None) is None
        parts = design(r1).parts
    assert parts.tanks == {}
    # With no tank fits to judge, every coupler keeps what was asked.
    assert all(coupler.kind == coupler.asked == "tee" for coupler in parts.couplers.values())
    assert part_resolution.tank_fit_model is not None


def test_switching_tank_sizing_off_still_changes_a_known_item():
    design = next(item for item in tool.designs() if item.case_id == "bp-bs-top-21.2MHz-500kHz-n3")
    assert tool.record_without_trimmers(design) != tool.record(design)
