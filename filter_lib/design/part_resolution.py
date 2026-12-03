"""Resolve every chosen part of a design once, for every output to read.

``design()`` calls ``resolve_parts`` after synthesis. It is the only caller of the part
selection functions (``match_component`` for capacitors and each inductor kind's
selector); the table, JSON, CSV, both SPICE decks, the build simulation, and the web
and wizard documents read the ``ResolvedParts`` it returns.
"""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

from ..shared.adjustable_parts import (
    AdjustableEnd,
    AdjustableTee,
    adjustable_end_options,
    adjustable_tee_options,
    spread_adjustable,
)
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
    COUPLER_ADJUSTABLE_TEE,
    COUPLER_ERROR_LIMIT,
    DEFAULT_COUPLER_PARTS,
    TeeCandidates,
    asks_for_tee,
    keep_candidates,
    require_coupler_parts,
    tee_options,
    tee_possible,
)
from ..shared.coupling_tuning import aligned_tee_loading
from ..shared.end_coupling import (
    DEFAULT_END_COUPLING,
    END_ADJUSTABLE_TAPPED,
    END_COUPLERS,
    END_SERIES,
    END_TAPPED,
    INPUT,
    OUTPUT,
    end_kind,
    has_end_coupling,
    require_end_coupling,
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
    NO_SUGGESTION_PHRASE,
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
from ..shared.tank_susceptance import TWO_PI
from ..shared.tank_trimmers import (
    EndLoading,
    TankFitModel,
    direct_coupler_loading,
    size_tanks,
    tank_sizing_conditions,
    tuning_frequency,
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
NO_SUGGESTION_NOTE = f"{NO_SUGGESTION_PHRASE}."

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


def tank_inductor_qualifies(result: dict) -> bool:
    """Whether a built-in inductor suggestion qualifies for a band-pass design's tank
    inductance (``LT1``), screened as ``resolve_parts`` screens it with suggestions on.

    The coupling advice asks this of a run with suggestions off, whose own parts list none.
    """
    circuit = build_named_circuit(result, "bandpass")
    [tank] = [element for element in circuit.elements if element.name == "LT1"]
    kinds = _kind_suggestions(
        tank.value, _design_frequency(result, "bandpass"), _check_window(result, "bandpass")
    )
    return any(group.suggestions for group in kinds)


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
    variable_ends: tuple[str, ...] | None = None,
) -> TankFitModel | None:
    """The tank fits the coupler search judges chains by (``None``: tanks are not sized).

    The one replaceable entry beside ``size_tanks``: switching tank sizing off replaces both.
    ``variable_ends`` names the ends whose loading the search adds (``TankFitModel``).
    """
    return TankFitModel(result, circuit, capacitors, inductors, policy, eseries, variable_ends)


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
    tees = [
        option for option in positions[position] if option.kind in (TEE, COUPLER_ADJUSTABLE_TEE)
    ]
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


def _adjustable_tee_option(candidate: AdjustableTee) -> ChainOption:
    """An adjustable T as the chain compares it: no error (its knob sets the coupling at every
    corner), its nominal total shunt and its aligned loading."""
    return ChainOption(
        kind=COUPLER_ADJUSTABLE_TEE,
        substituted=False,
        error=Fraction(0),
        shunt_pf=Fraction(candidate.shunt_f) * _PF_PER_F,
        values=(candidate.arm_pf, *(part_pf(value) for value in candidate.split.fixed_parts_f)),
        loading_f=candidate.loading_f,
    )


def _adjustable_end_option(candidate: AdjustableEnd) -> ChainOption:
    """An adjustable tapped end as the chain compares it (as ``_adjustable_tee_option``)."""
    return ChainOption(
        kind=END_ADJUSTABLE_TAPPED,
        substituted=False,
        error=Fraction(0),
        shunt_pf=Fraction(candidate.shunt_f) * _PF_PER_F,
        values=(candidate.series_pf, *(part_pf(value) for value in candidate.split.fixed_parts_f)),
        loading_f=candidate.loading_f,
        end=True,
    )


def _fitting_adjustable(
    uncut: list[AdjustableTee], model: TankFitModel | None, alone: list[int]
) -> list[AdjustableTee]:
    """An adjustable T list as the chain and the offer search both take it: the ones that fit
    every end tank beside the coupler whose other neighbour is fixed (unless none does), then
    the cut (``spread_adjustable``)."""
    fits = _fits_alone(model, alone)
    if fits is not None and any(fits(item) for item in uncut):
        uncut = [item for item in uncut if fits(item)]
    return spread_adjustable(uncut)


def _as_substitute(option: ChainOption) -> ChainOption:
    return replace(option, substituted=True)


def _resolve_couplers(
    result: dict,
    circuit: NamedCircuit,
    capacitors: dict[str, ESeriesMatch],
    inductors: dict[str, InductorParts],
    policy: MatchPolicy,
    eseries: str,
    mode: str,
    should_cancel: CancellationCheck | None,
    end_coupling: str = DEFAULT_END_COUPLING,
) -> tuple[dict[str, CouplerRealization], dict[str, EndRealization], list[list[ChainOption]]]:
    """How each inter-resonator coupler and each end is built, chosen together
    (``coupler_chain``, with the ends as the chain's first and last positions), and every
    position's options as the search had them (the offer search reuses them).

    ``mode`` is ``--coupler-parts``: ``auto`` asks for a T below 1 pF, ``tee`` always,
    ``adjustable-tee`` an adjustable T always, ``direct`` never. A coupler asked as a T offers
    its candidates (``coupler_tee``) and its direct part as the substitute; one asked as an
    adjustable T offers its adjustable Ts (``adjustable_parts``), then the Ts and the direct
    part as substitutes; one asked as direct offers only that. A series end offers its plain
    choice; a tapped end its catalogued pairs (``tapped_end_parts``), or its calculated values
    held when there is none (that end then fails, never the Ts elsewhere); with
    ``end_coupling`` ``adjustable-tapped`` a tapped end offers its adjustable ends first and
    those as substitutes.
    """
    elements = [element for element in circuit.elements if element.name.startswith("CK")]
    adjustable_couplers = mode == COUPLER_ADJUSTABLE_TEE
    asked = [
        (COUPLER_ADJUSTABLE_TEE if adjustable_couplers else TEE)
        if asks_for_tee(mode, element.value)
        else DIRECT
        for element in elements
    ]
    stray = policy.stray_capacitance_f
    directs = [
        _direct_option(result, element, capacitors[element.name], policy, kind != DIRECT)
        for element, kind in zip(elements, asked)
    ]
    # A hand-made result may have no end capacitors: its chain is the couplers alone.
    has_ends = has_end_coupling(result)
    kinds = {
        END_COUPLERS[end]: end_kind(result, end) if has_ends else END_SERIES
        for end in (INPUT, OUTPUT)
    }
    adjustable_ends = end_coupling == END_ADJUSTABLE_TAPPED
    series_ends = {
        name: _series_end_option(result, capacitors[name], policy)
        for name, kind in kinds.items()
        if has_ends and kind == END_SERIES
    }
    if all(kind == DIRECT for kind in asked) and END_TAPPED not in kinds.values():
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
        positions = [[direct] for direct in directs]
        if has_ends:
            positions = [[series_ends["CIN"]], *positions, [series_ends["COUT"]]]
        return couplers, ends, positions
    model = tank_fit_model(result, circuit, capacitors, inductors, policy, eseries)
    omega, q, reference = tank_sizing_conditions(result)
    frequency = tuning_frequency(result)
    n = len(elements) + 1
    options_found: dict[tuple[float, float], list] = {}
    found: dict[tuple[float, float, tuple[int, ...]], TeeCandidates] = {}
    adjustable_found: dict[tuple[float, float], list[AdjustableTee]] = {}
    tapped_lists: dict[str, TappedCandidates] = {}
    adjustable_end_lists: dict[str, list[AdjustableEnd]] = {}
    shared: dict[tuple, TappedCandidates] = {}
    shared_adjustable: dict[tuple, list[AdjustableEnd]] = {}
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
        if adjustable_ends:
            if key not in shared_adjustable:
                shared_adjustable[key] = adjustable_end_options(
                    key[0],
                    float(result["z0"]),
                    frequency,
                    policy,
                    eseries,
                    should_cancel,
                    room_f=room,
                )
            adjustable_end_lists[name] = shared_adjustable[key]

    def end_options(name: str) -> tuple[list[ChainOption], list]:
        """An end's options and, for each, what it is built as (``None``: its plain choice or
        its calculated values held)."""
        if name in series_ends:
            return [series_ends[name]], [None]
        end = INPUT if name == "CIN" else OUTPUT
        fixed = _tapped_options(tapped_lists[name], _exact_tapped_loading(result, end))
        pairs = list(tapped_lists[name].candidates) or [None]
        if name not in adjustable_end_lists:
            return fixed, pairs
        adjustable = adjustable_end_lists[name]
        options = [_adjustable_end_option(candidate) for candidate in adjustable]
        return options + [_as_substitute(option) for option in fixed], [*adjustable, *pairs]

    def build(
        end_filter: bool,
    ) -> tuple[list[list[ChainOption]], list[list], list[TeeCandidates | None]]:
        """Every position's options and what each is built as, the ends first and last; with
        ``end_filter``, a T that cannot fit an end tank beside it (whose other neighbour is a
        series end, fixed) is dropped before the cut (sound only while every tank must fit)."""
        lists: list[TeeCandidates | None] = []
        positions: list[list[ChainOption]] = []
        payloads: list[list] = []
        if has_ends:
            options, built = end_options("CIN")
            positions.append(options)
            payloads.append(built)
        for index, (element, kind) in enumerate(zip(elements, asked)):
            raise_if_cancelled(should_cancel)
            if kind == DIRECT:
                positions.append([directs[index]])
                payloads.append([None])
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
            built = list(candidates.candidates)
            substitute = directs[index]
            if not substitute.held_fixed:
                options.append(substitute)
                built.append(None)
            if kind == COUPLER_ADJUSTABLE_TEE:
                if (element.value, room) not in adjustable_found:
                    # Every adjustable T, uncut: the end-tank filter comes before the cut.
                    adjustable_found[(element.value, room)] = adjustable_tee_options(
                        element.value,
                        policy,
                        eseries,
                        frequency,
                        should_cancel,
                        room_f=room,
                        limit=None,
                    )
                adjustable = _fitting_adjustable(
                    adjustable_found[(element.value, room)], model, alone
                )
                options = [_adjustable_tee_option(item) for item in adjustable] + [
                    _as_substitute(option) for option in options
                ]
                built = [*adjustable, *built]
            positions.append(options)
            payloads.append(built)
            lists.append(candidates)
        if has_ends:
            options, built = end_options("COUT")
            positions.append(options)
            payloads.append(built)
        return positions, payloads, lists

    def fits(tank: int, low: float, high: float) -> bool:
        return True if model is None else model.fits(tank, low, high)

    end_filter = True
    positions, payloads, lists = build(end_filter)
    choice = select_chain(positions, fits, should_cancel, ends=has_ends)
    if choice.hopeless or choice.as_asked:
        # No chain fits every tank, so a tank may be left out of the test: a T the end-tank
        # filter dropped could then be the one the search needs. Search again without it.
        end_filter = False
        positions, payloads, lists = build(end_filter)
        choice = select_chain(positions, fits, should_cancel, ends=has_ends)
    if model is not None and _settle_failed_ends(
        result, choice, positions, tapped_lists, model, n, should_cancel
    ):
        # An end's options changed (pairs the cut dropped that fit, or its calculated values
        # held): choose the whole chain again with them, so a pair that cannot be built never
        # decides the other parts.
        positions, payloads, lists = build(end_filter)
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
        built = payloads[position][option_index]
        if chosen.kind == TEE:
            fields["tee"] = built
            fields["worst_case"] = built.error
        elif chosen.kind == COUPLER_ADJUSTABLE_TEE:
            fields["adjustable"] = built
            fields["worst_case"] = Fraction(0)
        else:
            fields["worst_case"] = _direct_worst_case(capacitors[element.name], directs[index])
            if (
                kind != DIRECT
                and model is not None
                and tee_possible(element.value, policy, eseries)
            ):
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
        chosen = positions[position][choice.chosen[position]]
        built = payloads[position][choice.chosen[position]]
        adjustable = built if chosen.kind == END_ADJUSTABLE_TAPPED else None
        pair = built if adjustable is None else None
        worst = Fraction(0) if adjustable is not None else (None if pair is None else pair.error)
        ends[name] = EndRealization(
            name,
            END_TAPPED,
            target,
            shunt_target_f=shunt,
            tapped=pair,
            worst_case=worst,
            candidates=candidates.considered,
            candidates_cut=candidates.cut,
            chain_feasible=not choice.as_asked,
            adjustable=adjustable,
            asked=END_ADJUSTABLE_TAPPED if name in adjustable_end_lists else None,
        )
    return realizations, ends, positions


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
    if not tapped_lists:
        # No tapped end (a chain of couplers alone included): nothing to settle.
        return False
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
        if end.adjustable is not None:
            loadings[name] = EndLoading(end.adjustable.loading_f)
        elif end.tapped is None:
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
    calculated coupler it replaces; an adjustable T's is its aligned term at nominal arms.
    """
    tanks = {element.name: element for element in circuit.elements if element.name[:2] == "CT"}
    excess: dict[str, float] = {}
    for coupler in couplers.values():
        tee = coupler.tee
        if coupler.kind == COUPLER_ADJUSTABLE_TEE and coupler.adjustable is not None:
            arm = coupler.adjustable.arm_f
            term = aligned_tee_loading(arm, arm, coupler.target_f) - coupler.target_f
        elif tee is None or coupler.kind != TEE:
            continue
        else:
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


def _all_fit(choice: ChainChoice) -> bool:
    return not choice.as_asked and not choice.hopeless


def _estimated_tapped_target(result: dict, end: str) -> tuple[float, float] | None:
    """A series end's tapped values from the divider rule at this design's tank frequency and
    external Q (before any tapped calibration), or ``None`` when no exact tapped design exists
    for it: the existence test's three conditions."""
    from ..bandpass.design_constants import TAP_FRACTION
    from ..bandpass.tapped_end import DividerInfeasible, tapped_divider

    frequency = tuning_frequency(result)
    omega = TWO_PI * frequency
    inductance = float(result["L_resonant"])
    c_node = 1.0 / (omega * omega * inductance)
    external_q = result["qe_in"] if end == INPUT else result["qe_out"]
    try:
        divider = tapped_divider(c_node, external_q, omega, inductance, float(result["z0"]))
    except DividerInfeasible:
        return None
    couplers = list(result["c_coupling"])
    beside = couplers[0] if end == INPUT else couplers[-1]
    if (1.0 - TAP_FRACTION) * c_node - beside <= 0.0:
        return None
    return divider.series_f, divider.shunt_f


def _adjustable_offers(
    result: dict,
    circuit: NamedCircuit,
    capacitors: dict[str, ESeriesMatch],
    inductors: dict[str, InductorParts],
    policy: MatchPolicy,
    eseries: str,
    couplers: dict[str, CouplerRealization],
    ends: dict[str, EndRealization],
    positions: list[list[ChainOption]],
    mode: str,
    end_coupling: str,
    should_cancel: CancellationCheck | None,
) -> frozenset[str]:
    """The adjustable realizations the verdict offers (spec sections 6 and 8).

    Each is searched only when its part-level limit failed: a coupler between resonators above
    X_CK offers the adjustable T, an end above X_end (or a tapped end with no catalogued pair)
    the adjustable tapped end. An offer stands when every coupler (every end) has an adjustable
    fit and some chain of those with the other positions' own options (``positions``, as the
    joint search had them, since choosing the option chooses its neighbours again) keeps every
    tank fitted. A series end's tapped values come from the divider rule at this design's tank
    frequency and external Q; choosing the option calibrates the tapped design itself.
    """
    if not has_end_coupling(result) or not couplers:
        return frozenset()
    elements = [element for element in circuit.elements if element.name.startswith("CK")]
    frequency = tuning_frequency(result)
    n = len(elements) + 1
    offers = set()
    coupler_fails = mode != COUPLER_ADJUSTABLE_TEE and any(
        coupler.worst_case is not None and coupler.worst_case > COUPLER_ERROR_LIMIT
        for coupler in couplers.values()
    )
    end_fails = end_coupling != END_ADJUSTABLE_TAPPED and any(
        (end.worst_case is not None and end.worst_case > END_ERROR_LIMIT) or end.no_pair
        for end in ends.values()
    )
    if coupler_fails:
        model = tank_fit_model(result, circuit, capacitors, inductors, policy, eseries)
        if model is None:
            # Without tank sizing no fit can be judged, so nothing is offered.
            return frozenset()
        trial: list[list[ChainOption]] = [positions[0]]
        series = {0: ends["CIN"].kind == END_SERIES, n - 1: ends["COUT"].kind == END_SERIES}
        # Couplers with the same target and room (a symmetric chain) share one list.
        found: dict[tuple[float, float], list[AdjustableTee]] = {}
        for index, element in enumerate(elements):
            raise_if_cancelled(should_cancel)
            room = max(model.room_f(index), model.room_f(index + 1))
            if (element.value, room) not in found:
                found[(element.value, room)] = adjustable_tee_options(
                    element.value,
                    policy,
                    eseries,
                    frequency,
                    should_cancel,
                    room_f=room,
                    limit=None,
                )
            uncut = found[(element.value, room)]
            alone = [tank for tank in (index, index + 1) if series.get(tank, False)]
            options = _fitting_adjustable(uncut, model, alone)
            trial.append([_adjustable_tee_option(item) for item in options])
        trial.append(positions[-1])
        if all(trial):
            choice = select_chain(trial, model.fits, should_cancel, ends=True)
            if _all_fit(choice):
                offers.add(COUPLER_ADJUSTABLE_TEE)
    if end_fails:
        model = tank_fit_model(
            result, circuit, capacitors, inductors, policy, eseries, ("CIN", "COUT")
        )
        if model is None:
            return frozenset(offers)
        adjustable_ends = []
        # Equal ends (a symmetric design) share one list.
        end_lists: dict[tuple, list[AdjustableEnd]] = {}
        for name, end, tank in (("CIN", INPUT, 0), ("COUT", OUTPUT, n - 1)):
            raise_if_cancelled(should_cancel)
            target = (
                _tapped_target(result, end)
                if ends[name].kind == END_TAPPED
                else _estimated_tapped_target(result, end)
            )
            key = (target, model.room_f(tank))
            if target is not None and key not in end_lists:
                end_lists[key] = adjustable_end_options(
                    target,
                    float(result["z0"]),
                    frequency,
                    policy,
                    eseries,
                    should_cancel,
                    room_f=model.room_f(tank),
                )
            options = [] if target is None else end_lists[key]
            adjustable_ends.append([_adjustable_end_option(item) for item in options])
        trial = [adjustable_ends[0], *positions[1:-1], adjustable_ends[1]]
        if all(trial):
            choice = select_chain(trial, model.fits, should_cancel, ends=True)
            if _all_fit(choice):
                offers.add(END_ADJUSTABLE_TAPPED)
    return frozenset(offers)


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
    end_coupling: str = DEFAULT_END_COUPLING,
    offers: bool = False,
) -> ResolvedParts:
    """Resolve the parts of a synthesis ``result`` under explicit settings.

    ``resolve_parts`` passes the request's settings; a test or a library caller with a
    hand-made result passes its own. Capacitors are chosen only when ``eseries`` is set.
    Each distinct inductance is screened once (band-pass resonators share one), and
    ``should_cancel`` is polled before each part. A band-pass design with standard values
    also chooses how each inter-resonator coupler is built (``coupler_parts``: a capacitor
    T or its direct part, chosen together so every tank keeps a fit) and sizes each tank as
    a fixed part plus a trimmer, from the design alone (``tank_trimmers.size_tanks``).
    ``end_coupling`` ``adjustable-tapped`` builds each tapped end's part to ground with a
    trimmer (the result's tapped design is the same as for ``tapped``). With ``offers`` the
    adjustable realizations the verdict may offer are searched (``_adjustable_offers``):
    ``design()`` asks for them once per design, never inside a coupling advice trial.
    """
    require_inductor_detail(inductor_detail)
    require_coupler_parts(coupler_parts)
    require_end_coupling(end_coupling)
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
    offered: frozenset[str] = frozenset()
    if category == "bandpass" and eseries is not None:
        raise_if_cancelled(should_cancel)
        couplers, ends, positions = _resolve_couplers(
            result,
            circuit,
            capacitors,
            inductors,
            active_policy,
            eseries,
            coupler_parts,
            should_cancel,
            end_coupling,
        )
        tank_plain = _tank_plain_choices(circuit, capacitors, couplers, active_policy, eseries)
        tees = {
            name: item.tee.loading_f if item.kind == TEE else item.adjustable.loading_f
            for name, item in couplers.items()
            if (item.kind == TEE and item.tee is not None)
            or (item.kind == COUPLER_ADJUSTABLE_TEE and item.adjustable is not None)
        }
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
        if offers:
            offered = _adjustable_offers(
                result,
                circuit,
                capacitors,
                inductors,
                active_policy,
                eseries,
                couplers,
                ends,
                positions,
                coupler_parts,
                end_coupling,
                should_cancel,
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
        offers=offered,
    )


def resolve_parts(
    request: DesignRequest,
    result: dict,
    should_cancel: CancellationCheck | None = None,
    offers: bool = False,
) -> ResolvedParts:
    """Resolve the parts of ``request``'s synthesized ``result`` (``design()`` only; its
    coupling advice trials leave ``offers`` off)."""
    return resolve_parts_for(
        result,
        request.category,
        eseries=request.eseries,
        policy=resolve_match_policy(request),
        inductor_detail=request.inductor_suggestions,
        build_inductors=request.build_inductors,
        coupler_parts=request.coupler_parts,
        should_cancel=should_cancel,
        end_coupling=request.end_coupling,
        offers=offers,
    )
