"""Resolve every chosen part of a design once, for every output to read.

``design()`` calls ``resolve_parts`` after synthesis. It is the only caller of the part
selection functions (``match_component`` for capacitors and each inductor kind's
selector); the table, JSON, CSV, both SPICE decks, the build simulation, and the web
and wizard documents read the ``ResolvedParts`` it returns.
"""

from __future__ import annotations

from fractions import Fraction

from ..shared.cancellation import (
    CancellationCheck,
    raise_if_cancelled,
    require_cancellation_check,
)
from ..shared.capacitor_choice import capacitor_tolerance_pf, part_pf, stray_pf
from ..shared.chip_selection import suggest_catalog_parts
from ..shared.circuit_builders import build_named_circuit
from ..shared.circuit_model import CircuitElement, NamedCircuit
from ..shared.coupler_chain import DIRECT, TEE, ChainChoice, ChainOption, select_chain
from ..shared.coupler_tee import (
    COUPLER_ERROR_LIMIT,
    DEFAULT_COUPLER_PARTS,
    TeeCandidates,
    asks_for_tee,
    keep_candidates,
    require_coupler_parts,
    tee_options,
    tee_possible,
)
from ..shared.end_coupling import (
    END_COUPLERS,
    END_SERIES,
    END_TAPPED,
    INPUT,
    OUTPUT,
    end_kind,
    has_end_coupling,
)
from ..shared.eseries import (
    BELOW_SMALLEST_SOURCED_STATUS,
    DEFAULT_MATCH_POLICY,
    E_SERIES,
    ESeriesMatch,
    MatchPolicy,
    match_component,
)
from ..shared.inductor_suggestion import (
    AUTO,
    CALCULATED,
    DEFAULT_BUILD_INDUCTORS,
    DEFAULT_INDUCTOR_DETAIL,
    NO_QUALIFYING_SUGGESTION,
    SUGGESTIONS_NOT_USED,
    InductorSuggestion,
    KindSuggestions,
    require_build_inductors,
    require_build_with_suggestions,
    require_inductor_detail,
)
from ..shared.resolved_parts import (
    CouplerRealization,
    EndRealization,
    InductorParts,
    ResolvedParts,
    TankPlainChoice,
)
from ..shared.srf_screen import CheckWindow, check_window
from ..shared.tank_trimmers import (
    EndLoading,
    TankFitModel,
    direct_coupler_loading,
    size_tanks,
    tank_sizing_conditions,
)
from ..shared.tapped_end_parts import (
    END_ERROR_LIMIT,
    TappedCandidates,
    series_end_error,
    series_k,
    tapped_candidates,
    tapped_loading,
)
from ..shared.toroid_selection import suggest_toroids
from .design_request import DesignRequest
from .render_options import needs_eseries_message

# Why the build uses an inductor's calculated value when suggestions are not used.
SUGGESTIONS_NOT_USED_NOTE = "Inductor suggestions are not used."
NO_SUGGESTION_NOTE = "No inductor suggestion qualifies."

__all__ = [
    "NO_SUGGESTION_NOTE",
    "SUGGESTIONS_NOT_USED_NOTE",
    "resolve_match_policy",
    "resolve_parts",
    "resolve_parts_for",
]


def resolve_match_policy(request: DesignRequest) -> MatchPolicy:
    """The capacitor match policy for ``request``; ``design()`` is its only user."""
    return MatchPolicy(
        allow_sub_pf=request.allow_sub_pf,
        grade=request.capacitor_grade,
        tolerance_override_pct=request.capacitor_tolerance_pct,
        stray_capacitance_f=request.stray_capacitance_f,
    )


def _check_window(result: dict, category: str) -> CheckWindow:
    """The window the suggestions are checked over (``srf_screen.check_window``).

    A band-pass result made without ``f_high`` (a hand-made one) gets its upper -3 dB
    edge from ``f0`` and ``bw``, as synthesis computes it.
    """
    if category == "bandpass" and "f_high" not in result and "bw" in result:
        from ..bandpass.resonator_math import compute_bandpass_3db_edges

        _f_low, f_high = compute_bandpass_3db_edges(result["f0"], result["bw"])
        result = {**result, "f_high": f_high}
    return check_window(result, category)


def _design_frequency(result: dict, category: str) -> float:
    """The frequency the inductor kinds check against: the cutoff or the center."""
    return result["f0"] if category == "bandpass" else result["freq_hz"]


def _kind_suggestions(
    target_h: float, design_freq_hz: float, window: CheckWindow
) -> tuple[KindSuggestions, ...]:
    """Every kind's suggestions for one inductance, in the fixed build order.

    Toroid windings are screened at the design frequency (their rated range); catalog
    air-core coils and chip inductors over the check window (``srf_screen.check_window``).
    """
    return (
        suggest_toroids(target_h, design_freq_hz),
        suggest_catalog_parts("air-coil", target_h, window),
        suggest_catalog_parts("chip", target_h, window),
    )


def _build_pick(
    kinds: tuple[KindSuggestions, ...], build_inductors: str
) -> tuple[InductorSuggestion | None, str, str | None]:
    """The suggestion the build uses, its JSON ``status``, and why when there is none."""
    if build_inductors == AUTO:
        candidates = tuple(item for group in kinds for item in group.suggestions)
        reason_none = NO_SUGGESTION_NOTE
    else:
        group = next(group for group in kinds if group.kind == build_inductors)
        candidates = group.suggestions
        reason_none = group.reason_none
    if not candidates:
        return None, NO_QUALIFYING_SUGGESTION, reason_none
    return candidates[0], candidates[0].status, None


def _inductor_parts(
    element: CircuitElement,
    kinds: tuple[KindSuggestions, ...],
    detail: str,
    build_inductors: str,
) -> InductorParts:
    """Choose the part the build uses for one inductor and say why when there is none."""
    if detail == "none" or build_inductors == CALCULATED:
        pick, status, note = None, SUGGESTIONS_NOT_USED, SUGGESTIONS_NOT_USED_NOTE
    else:
        pick, status, note = _build_pick(kinds, build_inductors)
    return InductorParts(
        name=element.name,
        target_h=element.value,
        kinds=() if detail == "none" else kinds,
        build_pick=pick,
        build_status=status,
        build_note=note,
    )


# A direct part held at its calculated value has no error to compare; it ranks last.
_HELD_ERROR = Fraction(10) ** 9
_PF_PER_F = Fraction(10) ** 12


def tank_fit_model(
    result: dict,
    circuit: NamedCircuit,
    capacitors: dict[str, ESeriesMatch],
    inductors: dict[str, InductorParts],
    policy: MatchPolicy,
    eseries: str,
) -> TankFitModel | None:
    """The tank fits the coupler search judges chains by (``None``: tanks are not sized).

    The one replaceable entry beside ``size_tanks``: switching tank sizing off replaces both.
    """
    return TankFitModel(result, circuit, capacitors, inductors, policy, eseries)


def _direct_option(
    result: dict,
    element: CircuitElement,
    match: ESeriesMatch,
    policy: MatchPolicy,
    substituted: bool,
) -> ChainOption:
    """A coupler as its direct part (its plain choice), as the chain search compares it."""
    low, high, held = direct_coupler_loading(result, element, match, policy)
    target = Fraction(match.target) * _PF_PER_F
    selected = match.selected_components
    if held is not None:
        error = _HELD_ERROR
    elif selected is None:
        error = Fraction(match.fallback_tolerance_f) * _PF_PER_F / target
    else:
        values = [part_pf(value) for value in selected]
        tolerances = [capacitor_tolerance_pf(value, policy) for value in values]
        stray = stray_pf(policy) if len(values) > 1 else Fraction(0)
        lowest = sum(v - t for v, t in zip(values, tolerances))
        highest = sum(v + t for v, t in zip(values, tolerances)) + stray
        error = max(abs(lowest - target), abs(highest - target)) / target
    return ChainOption(
        kind=DIRECT,
        substituted=substituted,
        error=error if held is not None else error / COUPLER_ERROR_LIMIT,
        shunt_pf=Fraction(0),
        values=tuple(part_pf(value) for value in selected or ()),
        loading_f=(low, high),
        held_fixed=held is not None,
    )


def _direct_worst_case(match: ESeriesMatch, option: ChainOption) -> Fraction | None:
    """A direct coupler's worst case, relative; ``None`` with no part or no tolerance."""
    if option.held_fixed or match.selected_components is None:
        return None
    return option.error * COUPLER_ERROR_LIMIT


def _tee_option(candidate) -> ChainOption:
    return ChainOption(
        kind=TEE,
        substituted=False,
        error=candidate.normalized_error,
        shunt_pf=candidate.shunt_pf,
        values=(candidate.arm_pf, candidate.shunt_pf),
        loading_f=candidate.loading_f,
    )


# Why a tapped end with no catalogued pair holds its calculated values (spec section 7).
NO_TAPPED_PAIR_REASON = "no catalogued pair of parts fits its calculated tapped values"


def _series_end_option(result: dict, match: ESeriesMatch, policy: MatchPolicy) -> ChainOption:
    """A series end as its one option: its plain choice, scored by its worst-case external-Q
    error over X_end. It stays in its tank's own branches, so it adds no loading here. An end
    with no part has its own cause and no error to judge (as in the verdict), so it scores
    nothing and never decides the chain's regime."""
    omega, _q, _reference = tank_sizing_conditions(result)
    selected = match.selected_components
    values = tuple(part_pf(value) for value in selected or ())
    error = Fraction(0)
    if selected is not None:
        target = Fraction(match.target) * _PF_PER_F
        tolerances = [capacitor_tolerance_pf(value, policy) for value in values]
        stray = stray_pf(policy) if len(values) > 1 else Fraction(0)
        lowest = sum(v - t for v, t in zip(values, tolerances))
        highest = sum(v + t for v, t in zip(values, tolerances)) + stray
        k = series_k(omega, float(result["z0"]))
        error = series_end_error(target, lowest, highest, k) / END_ERROR_LIMIT
    return ChainOption(
        kind=END_SERIES,
        substituted=False,
        error=error,
        shunt_pf=Fraction(0),
        values=values,
        loading_f=(0.0, 0.0),
        end=True,
    )


def _tapped_target(result: dict, end: str) -> tuple[float, float]:
    """A tapped end's calculated parts: to the tank, then to ground."""
    if end == INPUT:
        return result["c_end_in"], result["c_tap_in"]
    return result["c_end_out"], result["c_tap_out"]


def _exact_tapped_loading(result: dict, end: str) -> tuple[float, float]:
    """A tapped end's loading at its calculated values (no tolerance)."""
    omega, q, reference = tank_sizing_conditions(result)
    series, shunt = _tapped_target(result, end)
    return tapped_loading(
        (series, series), (shunt, shunt), float(result["z0"]), omega, q, reference
    )


def _tapped_options(candidates: TappedCandidates, exact_loading) -> list[ChainOption]:
    """A tapped end's pairs as options; with none, its calculated values held (no tank beside
    it can be fitted, and it ranks last)."""
    if not candidates.candidates:
        return [
            ChainOption(
                kind=END_TAPPED,
                substituted=False,
                error=_HELD_ERROR,
                shunt_pf=Fraction(0),
                values=(),
                loading_f=exact_loading,
                held_fixed=True,
                end=True,
            )
        ]
    return [
        ChainOption(
            kind=END_TAPPED,
            substituted=False,
            error=candidate.normalized_error,
            # Its part to ground counts in the total shunt, as a T's does.
            shunt_pf=candidate.shunt_pf,
            values=(candidate.series_pf, candidate.shunt_pf),
            loading_f=candidate.loading_f,
            end=True,
        )
        for candidate in candidates.candidates
    ]


def _fallback_tanks(
    position: int,
    choice: ChainChoice,
    positions: list[list[ChainOption]],
    model: TankFitModel,
    ends: bool,
) -> tuple[str, ...]:
    """The tanks the best T at ``position`` cannot fit beside, with the chosen neighbours.

    With ``ends`` the chain's first and last positions are the end couplers, so the coupler
    at ``position`` lies between tanks ``position - 1`` and ``position`` (0-based); without,
    between tanks ``position`` and ``position + 1``.
    """
    tees = [option for option in positions[position] if option.kind == TEE]
    if not tees:
        return ()
    best = min(tees, key=lambda option: (option.error, option.shunt_pf, option.values))
    chosen = [positions[p][index] for p, index in enumerate(choice.chosen)]
    chosen[position] = best
    shift = 1 if ends else 0
    failing = []
    for tank in (position - shift, position + 1 - shift):
        beside = [chosen[p] for p in (tank - 1 + shift, tank + shift) if 0 <= p < len(chosen)]
        low = sum(option.loading_f[0] for option in beside)
        high = sum(option.loading_f[1] for option in beside)
        if any(option.held_fixed for option in beside) or not model.fits(tank, low, high):
            failing.append(f"CT{tank + 1}")
    return tuple(failing)


def _fits_alone(model: TankFitModel | None, tanks: list[int]):
    """A test that a T fits every end tank of ``tanks`` beside it, or ``None`` for none."""
    if model is None or not tanks:
        return None

    def fits(candidate) -> bool:
        low, high = candidate.loading_f
        return all(model.fits(tank, low, high) for tank in tanks)

    return fits


def _series_end(name: str, match: ESeriesMatch, option: ChainOption, feasible: bool):
    """A series end's realization: its plain choice and its worst case (none without a part
    or with one held at its calculated value)."""
    worst = None
    if match.selected_components is not None and not match.tolerance_unavailable:
        worst = option.error * END_ERROR_LIMIT
    return EndRealization(name, END_SERIES, match.target, worst_case=worst, chain_feasible=feasible)


def _resolve_couplers(
    result: dict,
    circuit: NamedCircuit,
    capacitors: dict[str, ESeriesMatch],
    inductors: dict[str, InductorParts],
    policy: MatchPolicy,
    eseries: str,
    mode: str,
    should_cancel: CancellationCheck | None,
) -> tuple[dict[str, CouplerRealization], dict[str, EndRealization]]:
    """How each inter-resonator coupler and each end is built, chosen together
    (``coupler_chain``, with the ends as the chain's first and last positions).

    ``mode`` is ``--coupler-parts``: ``auto`` asks for a T below 1 pF, ``tee`` always,
    ``direct`` never. A coupler asked as a T offers its candidates (``coupler_tee``) and its
    direct part as the substitute; one asked as direct offers only that. A series end offers
    its plain choice; a tapped end its catalogued pairs (``tapped_end_parts``), or its
    calculated values held when there is none (that end then fails, never the Ts elsewhere).
    """
    elements = [element for element in circuit.elements if element.name.startswith("CK")]
    asked = [TEE if asks_for_tee(mode, element.value) else DIRECT for element in elements]
    stray = policy.stray_capacitance_f
    directs = [
        _direct_option(result, element, capacitors[element.name], policy, kind == TEE)
        for element, kind in zip(elements, asked)
    ]
    # A hand-made result may have no end capacitors: its chain is the couplers alone.
    has_ends = has_end_coupling(result)
    kinds = {
        END_COUPLERS[end]: end_kind(result, end) if has_ends else END_SERIES
        for end in (INPUT, OUTPUT)
    }
    series_ends = {
        name: _series_end_option(result, capacitors[name], policy)
        for name, kind in kinds.items()
        if has_ends and kind == END_SERIES
    }
    if TEE not in asked and END_TAPPED not in kinds.values():
        couplers = {
            element.name: CouplerRealization(
                element.name,
                element.value,
                mode,
                DIRECT,
                DIRECT,
                worst_case=_direct_worst_case(capacitors[element.name], direct),
                junction_stray_f=stray,
                no_tee_possible=not tee_possible(element.value, policy, eseries),
            )
            for element, direct in zip(elements, directs)
        }
        ends = {
            name: _series_end(name, capacitors[name], option, True)
            for name, option in series_ends.items()
        }
        return couplers, ends
    model = tank_fit_model(result, circuit, capacitors, inductors, policy, eseries)
    omega, q, reference = tank_sizing_conditions(result)
    n = len(elements) + 1
    options_found: dict[tuple[float, float], list] = {}
    found: dict[tuple[float, float, tuple[int, ...]], TeeCandidates] = {}
    tapped_lists: dict[str, TappedCandidates] = {}
    shared: dict[tuple, TappedCandidates] = {}
    for name, kind in kinds.items():
        if kind != END_TAPPED:
            continue
        end = INPUT if name == "CIN" else OUTPUT
        tank = 0 if end == INPUT else n - 1
        room = model.room_f(tank) if model is not None else float(result["C_resonant"])
        key = (_tapped_target(result, end), room)
        if key not in shared:
            # Equal ends (a symmetric design) share one list.
            shared[key] = tapped_candidates(
                key[0],
                float(result["z0"]),
                omega,
                q,
                reference,
                policy,
                eseries,
                should_cancel,
                room_f=room,
            )
        tapped_lists[name] = shared[key]

    def end_options(name: str) -> list[ChainOption]:
        if name in series_ends:
            return [series_ends[name]]
        end = INPUT if name == "CIN" else OUTPUT
        return _tapped_options(tapped_lists[name], _exact_tapped_loading(result, end))

    def build(end_filter: bool) -> tuple[list[list[ChainOption]], list[TeeCandidates | None]]:
        """Every position's options, the ends first and last; with ``end_filter``, a T that
        cannot fit an end tank beside it (whose other neighbour is a series end, fixed) is
        dropped before the cut (sound only while every tank must fit)."""
        lists: list[TeeCandidates | None] = []
        positions: list[list[ChainOption]] = [end_options("CIN")] if has_ends else []
        for index, (element, kind) in enumerate(zip(elements, asked)):
            raise_if_cancelled(should_cancel)
            if kind == DIRECT:
                positions.append([directs[index]])
                lists.append(None)
                continue
            room = 0.0 if model is None else max(model.room_f(index), model.room_f(index + 1))
            fixed_end = {0: kinds["CIN"] == END_SERIES, n - 1: kinds["COUT"] == END_SERIES}
            alone = [
                tank
                for tank in (index, index + 1)
                if end_filter and model is not None and fixed_end.get(tank, False)
            ]
            if (element.value, room) not in options_found:
                # Couplers with the same target and room (a symmetric chain) share one list.
                options_found[(element.value, room)] = tee_options(
                    element.value, policy, eseries, omega, q, reference, should_cancel, room_f=room
                )
            key = (element.value, room, tuple(alone))
            if key not in found:
                found[key] = keep_candidates(
                    options_found[(element.value, room)],
                    should_cancel,
                    fits_alone=_fits_alone(model, alone),
                )
            candidates = found[key]
            options = [_tee_option(candidate) for candidate in candidates.candidates]
            substitute = directs[index]
            if not substitute.held_fixed:
                options.append(substitute)
            positions.append(options)
            lists.append(candidates)
        if has_ends:
            positions.append(end_options("COUT"))
        return positions, lists

    def fits(tank: int, low: float, high: float) -> bool:
        return True if model is None else model.fits(tank, low, high)

    end_filter = True
    positions, lists = build(end_filter)
    choice = select_chain(positions, fits, should_cancel, ends=has_ends)
    if choice.hopeless or choice.as_asked:
        # No chain fits every tank, so a tank may be left out of the test: a T the end-tank
        # filter dropped could then be the one the search needs. Search again without it.
        end_filter = False
        positions, lists = build(end_filter)
        choice = select_chain(positions, fits, should_cancel, ends=has_ends)
    if model is not None and _settle_failed_ends(
        result, choice, positions, tapped_lists, model, n, should_cancel
    ):
        # An end's options changed (pairs the cut dropped that fit, or its calculated values
        # held): choose the whole chain again with them, so a pair that cannot be built never
        # decides the other parts.
        positions, lists = build(end_filter)
        choice = select_chain(positions, fits, should_cancel, ends=has_ends)
    offset = 1 if has_ends else 0
    realizations = {}
    for index, (element, kind) in enumerate(zip(elements, asked)):
        position = index + offset
        option_index = choice.chosen[position]
        candidates = lists[index]
        fields: dict = {"chain_feasible": not choice.as_asked}
        if candidates is not None:
            fields["candidates"] = candidates.considered
            fields["candidates_cut"] = candidates.cut
        chosen = positions[position][option_index]
        if chosen.kind == TEE:
            assert candidates is not None
            fields["tee"] = candidates.candidates[option_index]
            fields["worst_case"] = fields["tee"].error
        else:
            fields["worst_case"] = _direct_worst_case(capacitors[element.name], directs[index])
            if kind == TEE and model is not None and tee_possible(element.value, policy, eseries):
                fields["fallback_tanks"] = _fallback_tanks(
                    position, choice, positions, model, has_ends
                )
        realizations[element.name] = CouplerRealization(
            name=element.name,
            target_f=element.value,
            mode=mode,
            asked=kind,
            kind=chosen.kind,
            junction_stray_f=stray,
            no_tee_possible=not tee_possible(element.value, policy, eseries),
            **fields,
        )
    ends = {}
    for name, position in (("CIN", 0), ("COUT", len(positions) - 1)):
        if not has_ends:
            break
        if name in series_ends:
            ends[name] = _series_end(name, capacitors[name], series_ends[name], not choice.as_asked)
            continue
        end = INPUT if name == "CIN" else OUTPUT
        target, shunt = _tapped_target(result, end)
        candidates = tapped_lists[name]
        pair = candidates.candidates[choice.chosen[position]] if candidates.candidates else None
        ends[name] = EndRealization(
            name,
            END_TAPPED,
            target,
            shunt_target_f=shunt,
            tapped=pair,
            worst_case=None if pair is None else pair.error,
            candidates=candidates.considered,
            candidates_cut=candidates.cut,
            chain_feasible=not choice.as_asked,
        )
    return realizations, ends


def _settle_failed_ends(
    result: dict,
    choice: ChainChoice,
    positions: list[list[ChainOption]],
    tapped_lists: dict[str, TappedCandidates],
    model: TankFitModel,
    n: int,
    should_cancel: CancellationCheck | None,
) -> bool:
    """Give each tapped end whose tank no kept pair fits its last chance; whether any changed.

    The cut may have dropped the pairs that fit, so the uncut list is searched for pairs that
    fit beside some option of the coupler beside the end, and they join the end's options.
    When none fits while the end's calculated values would, no catalogued pair fits (spec
    section 7): the end holds its calculated values, a hard failure. When even those would not
    fit, the tank fails for its other branches and the end keeps its pairs.
    """
    changed = False
    for name, end, tank, neighbour in (
        ("CIN", INPUT, 0, positions[1]),
        ("COUT", OUTPUT, n - 1, positions[-2]),
    ):
        listed = tapped_lists.get(name)
        if listed is None or not listed.candidates or tank not in choice.hopeless:
            continue
        beside = [option for option in neighbour if not option.held_fixed]

        def fits_beside(
            loading: tuple[float, float], tank: int = tank, beside: list = beside
        ) -> bool:
            raise_if_cancelled(should_cancel)
            low, high = loading
            return any(
                model.fits(tank, low + option.loading_f[0], high + option.loading_f[1])
                for option in beside
            )

        witnesses = [pair for pair in listed.uncut if fits_beside(pair.loading_f)]
        if witnesses:
            tapped_lists[name] = listed.with_witnesses(witnesses)
        elif fits_beside(_exact_tapped_loading(result, end)):
            tapped_lists[name] = listed.without_pairs()
        else:
            continue
        changed = True
    return changed


def _end_loadings(result: dict, ends: dict[str, EndRealization]) -> dict[str, EndLoading]:
    """Each tapped end's loading of its tank for tank sizing: its chosen pair's, or its
    calculated values held when no catalogued pair was found."""
    loadings = {}
    for name, end in ends.items():
        if end.kind != END_TAPPED:
            continue
        if end.tapped is None:
            side = INPUT if name == "CIN" else OUTPUT
            loadings[name] = EndLoading(_exact_tapped_loading(result, side), NO_TAPPED_PAIR_REASON)
        else:
            loadings[name] = EndLoading(end.tapped.loading_f)
    return loadings


def _tank_plain_choices(
    circuit: NamedCircuit,
    capacitors: dict[str, ESeriesMatch],
    couplers: dict[str, CouplerRealization],
    policy: MatchPolicy,
    eseries: str,
) -> dict[str, TankPlainChoice]:
    """Each tank beside a T: its plain part for its value net of the Ts' excess loading.

    The excess of a T is its nominal diagonal term (with the junction stray) less the
    calculated coupler it replaces.
    """
    tanks = {element.name: element for element in circuit.elements if element.name[:2] == "CT"}
    excess: dict[str, float] = {}
    for coupler in couplers.values():
        tee = coupler.tee
        if tee is None:
            continue
        arm, shunt = tee.arm_f, tee.shunt_f + coupler.junction_stray_f
        term = arm * (arm + shunt) / (2.0 * arm + shunt) - coupler.target_f
        index = int(coupler.name[2:])
        for tank in (f"CT{index}", f"CT{index + 1}"):
            excess[tank] = excess.get(tank, 0.0) + term
    choices = {}
    for name, extra in excess.items():
        if capacitors[name].status == BELOW_SMALLEST_SOURCED_STATUS:
            # A tank below the smallest sourced value gets no part at all (tank sizing says
            # so); what the T adds only lowers its value further.
            continue
        net = tanks[name].value - extra
        match = (
            match_component(net, eseries, parallel_mode="additive", policy=policy)
            if net > 0
            else None
        )
        choices[name] = TankPlainChoice(name, net, match)
    return choices


def resolve_parts_for(
    result: dict,
    category: str,
    *,
    eseries: str | None = "E24",
    policy: MatchPolicy | None = None,
    inductor_detail: str = DEFAULT_INDUCTOR_DETAIL,
    build_inductors: str = DEFAULT_BUILD_INDUCTORS,
    coupler_parts: str = DEFAULT_COUPLER_PARTS,
    should_cancel: CancellationCheck | None = None,
) -> ResolvedParts:
    """Resolve the parts of a synthesis ``result`` under explicit settings.

    ``resolve_parts`` passes the request's settings; a test or a library caller with a
    hand-made result passes its own. Capacitors are chosen only when ``eseries`` is set.
    Each distinct inductance is screened once (band-pass resonators share one), and
    ``should_cancel`` is polled before each part. A band-pass design with standard values
    also chooses how each inter-resonator coupler is built (``coupler_parts``: a capacitor
    T or its direct part, chosen together so every tank keeps a fit) and sizes each tank as
    a fixed part plus a trimmer, from the design alone (``tank_trimmers.size_tanks``).
    """
    require_inductor_detail(inductor_detail)
    require_coupler_parts(coupler_parts)
    require_build_inductors(build_inductors)
    require_build_with_suggestions(inductor_detail, build_inductors)
    require_cancellation_check(should_cancel)
    if eseries is not None and (not isinstance(eseries, str) or eseries not in E_SERIES):
        raise ValueError("E-series must be E12, E24, or E96")
    if policy is not None and not isinstance(policy, MatchPolicy):
        raise ValueError("policy must be a MatchPolicy or None")
    active_policy = DEFAULT_MATCH_POLICY if policy is None else policy
    if eseries is None and active_policy != DEFAULT_MATCH_POLICY:
        # The request's rule: every capacitor policy choice needs standard values.
        raise ValueError(needs_eseries_message("A capacitor match policy"))
    circuit = build_named_circuit(result, category)
    design_freq_hz = _design_frequency(result, category)
    # Suggestions off: nothing is screened, so no window is needed.
    window = None if inductor_detail == "none" else _check_window(result, category)
    capacitors = {}
    inductors = {}
    screened: dict[float, tuple[KindSuggestions, ...]] = {}
    for element in circuit.elements:
        raise_if_cancelled(should_cancel)
        if element.kind == "C":
            if eseries is not None:
                capacitors[element.name] = match_component(
                    element.value, eseries, parallel_mode="additive", policy=active_policy
                )
            continue
        if element.value not in screened:
            # Suggestions off: nothing is screened, and the build uses calculated values.
            screened[element.value] = (
                ()
                if inductor_detail == "none"
                else _kind_suggestions(element.value, design_freq_hz, window)
            )
        inductors[element.name] = _inductor_parts(
            element, screened[element.value], inductor_detail, build_inductors
        )
    tanks = {}
    couplers: dict[str, CouplerRealization] = {}
    ends: dict[str, EndRealization] = {}
    tank_plain: dict[str, TankPlainChoice] = {}
    if category == "bandpass" and eseries is not None:
        raise_if_cancelled(should_cancel)
        couplers, ends = _resolve_couplers(
            result,
            circuit,
            capacitors,
            inductors,
            active_policy,
            eseries,
            coupler_parts,
            should_cancel,
        )
        tank_plain = _tank_plain_choices(circuit, capacitors, couplers, active_policy, eseries)
        tees = {name: item.tee.loading_f for name, item in couplers.items() if item.tee is not None}
        tanks = size_tanks(
            result,
            circuit,
            capacitors,
            inductors,
            active_policy,
            eseries,
            should_cancel,
            tees=tees,
            ends=_end_loadings(result, ends),
        )
    return ResolvedParts(
        eseries=eseries,
        match_policy=active_policy,
        capacitors=capacitors,
        inductors=inductors,
        inductor_detail=inductor_detail,
        build_inductors=build_inductors,
        check_window=window,
        tanks=tanks,
        couplers=couplers,
        tank_plain=tank_plain,
        ends=ends,
    )


def resolve_parts(
    request: DesignRequest, result: dict, should_cancel: CancellationCheck | None = None
) -> ResolvedParts:
    """Resolve the parts of ``request``'s synthesized ``result`` (``design()`` only)."""
    return resolve_parts_for(
        result,
        request.category,
        eseries=request.eseries,
        policy=resolve_match_policy(request),
        inductor_detail=request.inductor_suggestions,
        build_inductors=request.build_inductors,
        coupler_parts=request.coupler_parts,
        should_cancel=should_cancel,
    )
