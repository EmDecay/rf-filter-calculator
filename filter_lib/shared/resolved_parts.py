"""The chosen parts of one design, resolved once by ``design()`` and read by every output.

``filter_lib.design.part_resolution`` builds a ``ResolvedParts`` from the request; the
table, JSON, CSV, values-only, both SPICE decks, the build simulation, and the web and
wizard documents read their capacitor choices and inductor suggestions from it and never
select parts themselves. Parts are keyed by the named circuit's element names: ``C1``
and ``L1`` for ladders; ``CT1``, ``LT1``, ``CK1``, ``CIN`` and ``COUT`` for band-pass
(``circuit_display_names`` maps them to the table names).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from fractions import Fraction
from typing import TYPE_CHECKING

from .capacitor_choice import part_pf
from .capacitor_grades import is_made
from .coupler_tee import COUPLER_TEE, TeeCandidate
from .eseries import ESeriesMatch, MatchPolicy
from .inductor_suggestion import (
    DEFAULT_BUILD_INDUCTORS,
    DEFAULT_INDUCTOR_DETAIL,
    InductorSuggestion,
    KindSuggestions,
)
from .srf_screen import CheckWindow, common_range

if TYPE_CHECKING:
    from .tank_trimmers import TankParts


def _tanks_beside(name: str) -> tuple[int, ...]:
    """The tank numbers beside a band-pass coupler (``CK2`` sits between tanks 2 and 3)."""
    if name.startswith("CK"):
        index = int(name[2:])
        return (index, index + 1)
    return ()


# A build or deck given another design's parts (the same element names, other values).
PARTS_FROM_ANOTHER_DESIGN_MESSAGE = "The resolved parts belong to another design"


@dataclass(frozen=True)
class InductorParts:
    """One inductor's suggestions by kind, and the part the build uses.

    ``kinds`` lists every kind in the fixed order, each with its ranked suggestions or
    the limit that failed; it is empty when suggestions are off. ``build_pick`` is the
    suggestion the build simulation and the chosen-parts SPICE deck use, or ``None`` for
    the calculated value, with ``build_status`` (JSON ``status``) and ``build_note``
    (the plain reason) saying why.
    """

    name: str
    target_h: float
    kinds: tuple[KindSuggestions, ...]
    build_pick: InductorSuggestion | None
    build_status: str
    build_note: str | None = None

    @property
    def suggestions(self) -> tuple[InductorSuggestion, ...]:
        """Every suggestion, by kind in the fixed order and then by rank."""
        return tuple(item for group in self.kinds for item in group.suggestions)

    @property
    def default_pick(self) -> InductorSuggestion | None:
        """The first suggestion in the fixed order: what the default build (``auto``) uses.

        Unlike ``best`` it never depends on the build's inductor choice, so the band-pass
        tank sizing, which rests on the design alone, uses it.
        """
        suggestions = self.suggestions
        return suggestions[0] if suggestions else None

    @property
    def best(self) -> InductorSuggestion | None:
        """The suggestion "best" shows: the build pick, else the first in the fixed order."""
        if self.build_pick is not None:
            return self.build_pick
        suggestions = self.suggestions
        return suggestions[0] if suggestions else None

    def kind(self, kind: str) -> KindSuggestions:
        """The suggestions of one kind."""
        for group in self.kinds:
            if group.kind == kind:
                return group
        raise KeyError(kind)


@dataclass(frozen=True)
class CouplerRealization:
    """How one inter-resonator coupler (``CK1`` ...) is built.

    ``asked`` is what the coupler option asked for it (``tee`` or ``direct``) and ``kind``
    what the joint search chose: a capacitor T (``tee``, its parts in ``tee``) or the direct
    part (the plain choice ``ResolvedParts.capacitors`` holds); ``no_tee_possible`` says no
    catalogued part can make a T for this coupler (each arm must be more than twice it),
    whatever was asked. ``worst_case`` is the exact
    worst-case relative error of what is built (``None`` for a direct coupler with no part or
    one held at its calculated value). A T asked but not used names
    in ``fallback_tanks`` the tanks (circuit names) the T it would rather use cannot fit
    beside. ``chain_feasible`` is false when no choice kept every tank fitted, so every
    coupler kept what was asked. ``junction_stray_f`` is the stray the build puts at a T's
    junction; ``candidates`` counts the T candidates searched and ``candidates_cut`` says the
    list was cut to its limit.
    """

    name: str
    target_f: float
    mode: str
    asked: str
    kind: str
    tee: TeeCandidate | None = None
    worst_case: Fraction | None = None
    junction_stray_f: float = 0.0
    fallback_tanks: tuple[str, ...] = ()
    no_tee_possible: bool = False
    chain_feasible: bool = True
    candidates: int = 0
    candidates_cut: bool = False

    @property
    def worst_case_pct(self) -> float | None:
        return None if self.worst_case is None else float(self.worst_case * 100)

    @property
    def substituted(self) -> bool:
        """A T was asked and the direct part is used."""
        return self.kind != self.asked

    @property
    def forced(self) -> bool:
        """The T was asked by ``--coupler-parts tee``, not by ``auto``."""
        return self.mode == COUPLER_TEE


@dataclass(frozen=True)
class TankPlainChoice:
    """The plain part of a tank beside a capacitor T, for its value net of what the Ts add.

    A T loads each tank beside it by its whole diagonal term ``Ca(Ca + Cb)/S``, more than the
    calculated coupler did, so a tank built without its trimmer needs its calculated value
    less that excess (``net_f``); ``match`` is the plain choice for it (``None`` when the net
    value is not positive, so no part can stand in for the tank).
    """

    name: str
    net_f: float
    match: ESeriesMatch | None


@dataclass(frozen=True)
class CouplerParts:
    """The parts of one coupler as every output and check reads them.

    ``kind`` is ``tee`` or ``direct``; ``parts_f`` the physical parts (a T's arm, arm and
    shunt; the direct part or pair; empty when none is chosen). ``catalogued``: every part is
    in the sourced table (always so for a T). ``fits``: every tank beside the coupler has a
    trimmer fit whose need is demonstrated (no part held at its calculated value).
    """

    name: str
    kind: str
    parts_f: tuple[float, ...]
    catalogued: bool
    fits: bool = True

    @property
    def has_parts(self) -> bool:
        return bool(self.parts_f)


@dataclass(frozen=True)
class ResolvedParts:
    """Every chosen part of one design and the policy that chose them.

    ``eseries`` is the standard capacitor series (``None`` for no standard values, when
    ``capacitors`` is empty); ``match_policy`` decided the capacitors.
    ``inductor_detail`` is how much of the suggestions the table shows (``none`` leaves
    them out of every output) and ``build_inductors`` what the build uses.
    ``check_window`` is the frequencies the inductor suggestions were checked over.
    ``tanks`` holds each band-pass tank's fixed-plus-trimmer sizing, keyed by its tank
    capacitor (``CT1``); empty for ladders and without standard values. ``couplers`` holds
    how each band-pass inter-resonator coupler is built (``CK1`` ...), chosen together with
    the tank sizing; empty for ladders and without standard values. ``tank_plain`` holds,
    for each tank beside a T, its plain part net of what the T adds (``TankPlainChoice``).
    """

    eseries: str | None
    match_policy: MatchPolicy
    capacitors: Mapping[str, ESeriesMatch] = field(default_factory=dict)
    inductors: Mapping[str, InductorParts] = field(default_factory=dict)
    inductor_detail: str = DEFAULT_INDUCTOR_DETAIL
    build_inductors: str = DEFAULT_BUILD_INDUCTORS
    check_window: CheckWindow | None = None
    tanks: Mapping[str, TankParts] = field(default_factory=dict)
    couplers: Mapping[str, CouplerRealization] = field(default_factory=dict)
    tank_plain: Mapping[str, TankPlainChoice] = field(default_factory=dict)

    def __post_init__(self) -> None:
        # Own copies, so a caller's later change to its mapping cannot reach the parts.
        object.__setattr__(self, "capacitors", dict(self.capacitors))
        object.__setattr__(self, "inductors", dict(self.inductors))
        object.__setattr__(self, "tanks", dict(self.tanks))
        object.__setattr__(self, "couplers", dict(self.couplers))
        object.__setattr__(self, "tank_plain", dict(self.tank_plain))

    @property
    def shows_suggestions(self) -> bool:
        """Whether outputs list inductor suggestions (every detail but ``none``)."""
        return self.inductor_detail != "none"

    def qualified_range_hz(self) -> tuple[float, float] | None:
        """The frequencies at which every built part with a checked SRF is within allowance.

        ``None`` when no part in the build has its SRF checked (toroid windings and
        calculated values impose no range), so the build's figures are not limited.
        """
        return common_range(
            inductor.build_pick.allowance_range_hz
            for inductor in self.inductors.values()
            if inductor.build_pick is not None
            and inductor.build_pick.allowance_range_hz is not None
        )

    def capacitor(self, name: str) -> ESeriesMatch:
        """The standard-value choice of capacitor ``name`` (a circuit element name)."""
        if self.eseries is None:
            raise ValueError("No standard capacitor values were chosen for this design")
        return self.capacitors[name]

    def tank(self, name: str) -> TankParts | None:
        """The fixed-plus-trimmer sizing of tank capacitor ``name``, or ``None`` if unsized."""
        return self.tanks.get(name)

    def tank_plain_choice(self, name: str) -> TankPlainChoice | None:
        """The plain part of tank ``name`` net of its Ts' excess, or ``None`` when no
        capacitor T is beside it (its plain choice is then ``capacitor(name)``)."""
        return self.tank_plain.get(name)

    def coupler(self, name: str) -> CouplerRealization | None:
        """How inter-resonator coupler ``name`` is built, or ``None`` (ladders, no E-series)."""
        return self.couplers.get(name)

    def tee(self, name: str) -> TeeCandidate | None:
        """The capacitor T coupler ``name`` is built as, or ``None`` for its direct part."""
        realization = self.couplers.get(name)
        return realization.tee if realization is not None and realization.kind == "tee" else None

    def coupler_parts(self, name: str) -> CouplerParts:
        """The parts of coupler ``name`` (``CK1`` ..., ``CIN``, ``COUT``) and whether they are
        catalogued and fit beside their tanks: the one answer every output and check uses."""
        tee = self.tee(name)
        tanks = [self.tanks.get(f"CT{index}") for index in _tanks_beside(name)]
        fits = all(
            tank is None or (tank.split is not None and tank.need.demonstrated) for tank in tanks
        )
        if tee is not None:
            return CouplerParts(name, "tee", (tee.arm_f, tee.arm_f, tee.shunt_f), True, fits)
        selected = tuple(self.capacitor(name).selected_components or ())
        catalogued = bool(selected) and all(is_made(part_pf(value)) for value in selected)
        return CouplerParts(name, "direct", selected, catalogued, fits)

    def inductor(self, name: str) -> InductorParts:
        """The suggestions and build part of inductor ``name`` (a circuit element name)."""
        return self.inductors[name]

    def target(self, name: str) -> float:
        """The calculated value part ``name`` was chosen for (to check the parts' design)."""
        if name in self.inductors:
            return self.inductors[name].target_h
        return self.capacitor(name).target
