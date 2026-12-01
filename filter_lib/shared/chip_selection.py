"""Choose catalog inductors (chip inductors and catalog air-core coils) for a target.

Every orderable part of one kind in ``chip_inductor_data`` is screened over the design's
check window (``srf_screen``) with its guaranteed tolerance and minimum SRF; a part whose
maker states an absolute tolerance (±0.1 nH) is screened with it exactly. Qualifying parts
rank by the smallest worst-case error, then by part number; the minimum Q is shown, never
used for ranking. Both kinds share this screen, this ranking and one suggestion record.
"""

from __future__ import annotations

from dataclasses import dataclass

from .chip_inductor_data import CATALOG_KINDS, CatalogPart, catalog_parts, catalog_range_h
from .formatting import format_inductance
from .inductor_suggestion import (
    AIR_COIL_EXCLUSION,
    MAX_SUGGESTIONS_PER_KIND,
    SRF_GUARANTEED_MINIMUM,
    ErrorBudget,
    InductorSuggestion,
    KindSuggestions,
    PartSource,
)
from .numeric import require_positive_finite
from .srf_screen import (
    DESIGN_ALLOWANCE_PCT,
    DRIFT_ALLOWANCE_PCT,
    LIMIT_ALLOWANCE,
    LIMIT_DRIFT,
    CheckWindow,
    PartModel,
    ScreenResult,
    screen_part,
)

# Stated once per table section and with every JSON/CSV suggestion and build.
CATALOG_NOT_ASSESSED_WARNING = (
    "Not checked: Q in part selection (the maker's minimum Q is shown; it does not affect "
    "which part is chosen), current rating, heating, power handling, and the SRF once "
    "mounted on a board. Measure before use."
)
# The same warning in a build that uses each part's stated minimum Q (``--inductor-q stated``).
CATALOG_STATED_Q_WARNING = (
    "Not checked: current rating, heating, power handling, and the SRF once mounted on a "
    "board; the build uses its stated minimum Q, which its maker states at one frequency. "
    "Measure before use."
)
CATALOG_STATUS = "qualified_by_guaranteed_limits"
# How each kind names a part, and its part of the built-in catalog, in a no-part reason.
_PART_NAMES = {"chip": "chip inductor", "air-coil": "catalog air-core coil"}
_CATALOG_NAMES = {"chip": "chip catalog", "air-coil": "air-core coil catalog"}
# Why a kind with no packaged part offers none: hand-wound air coils are never offered, and
# a catalog that lists no chip inductor says so.
EMPTY_CHIP_CATALOG_REASON = "No chip inductor is offered: the built-in catalog lists none."
_EMPTY_CATALOG_REASONS = {"air-coil": AIR_COIL_EXCLUSION, "chip": EMPTY_CHIP_CATALOG_REASON}


@dataclass(frozen=True)
class CatalogSuggestion:
    """One qualifying catalog part: the part, its model, and its screen over the window."""

    part: CatalogPart
    window: CheckWindow
    model: PartModel
    screen: ScreenResult


@dataclass(frozen=True)
class StatedQ:
    """A part's guaranteed minimum Q and the frequency its maker states it at."""

    q_min: float
    test_frequency_hz: float


def stated_q(suggestion: InductorSuggestion | None) -> StatedQ | None:
    """The minimum Q a suggestion's maker states, or ``None`` (a toroid winding, no part).

    Every packaged catalog family states a guaranteed minimum Q (the catalog refuses a family
    whose Q is typical only); a toroid winding's maker states none.
    """
    if suggestion is None or not isinstance(suggestion.build, CatalogSuggestion):
        return None
    part = suggestion.build.part
    return StatedQ(part.q_min, part.q_test_frequency_hz)


def part_model(part: CatalogPart) -> PartModel:
    """The parallel-LC model of a catalog part, from its catalog value and minimum SRF."""
    return PartModel(part.inductance_h, part.test_frequency_hz, part.srf_min_hz)


def screen_catalog_part(target_h: float, window: CheckWindow, part: CatalogPart) -> ScreenResult:
    """Screen one catalog part with its own tolerance (exact when the maker states nH)."""
    return screen_part(
        target_h, window, part_model(part), part.tolerance_pct, tolerance_h=part.tolerance_h
    )


def _require_kind(kind: str) -> None:
    if kind not in CATALOG_KINDS:
        raise ValueError(f"A catalog kind is one of: {', '.join(CATALOG_KINDS)}")


def _screen_catalog(
    kind: str, target_h: float, window: CheckWindow
) -> tuple[list[CatalogSuggestion], frozenset[str]]:
    """Every qualifying part of ``kind``, ranked, and the limits that rejected the others."""
    _require_kind(kind)
    require_positive_finite(target_h, "target inductance")
    qualifying = []
    rejected: set[str] = set()
    for part in catalog_parts(kind):
        screen = screen_catalog_part(target_h, window, part)
        if screen.passed:
            qualifying.append(CatalogSuggestion(part, window, part_model(part), screen))
        else:
            rejected |= screen.failed_limits
    qualifying.sort(key=lambda item: (item.screen.worst_abs_pct, item.part.part_number))
    return qualifying, frozenset(rejected)


def qualifying_parts(kind: str, target_h: float, window: CheckWindow) -> list[CatalogSuggestion]:
    """Every catalog part of ``kind`` that qualifies for ``target_h`` over ``window``, best
    first."""
    return _screen_catalog(kind, target_h, window)[0]


def no_qualifying_part_reason(kind: str, rejected: frozenset[str], window: CheckWindow) -> str:
    """Why no catalog part of ``kind`` qualifies, naming the limit (or limits) that failed."""
    _require_kind(kind)
    low, high = catalog_range_h(kind)
    catalog = (
        f"the built-in {_CATALOG_NAMES[kind]} ({format_inductance(low)} to "
        f"{format_inductance(high)})"
    )
    span = window.describe()
    allowance = (
        f"misses this inductance by more than ±{DESIGN_ALLOWANCE_PCT:g}% once its tolerance "
        "and SRF drift are counted"
    )
    drift = (
        f"drifts more than ±{DRIFT_ALLOWANCE_PCT:g}% from its catalog value from {span} "
        "because of its self-resonance"
    )
    if rejected == {LIMIT_ALLOWANCE}:
        limit = f"every part in {catalog} {allowance} (checked from {span})"
    elif rejected == {LIMIT_DRIFT}:
        limit = f"every part in {catalog} {drift}"
    else:
        limit = f"each part in {catalog} either {drift} or {allowance}"
    return f"No {_PART_NAMES[kind]} qualifies: {limit}."


def _source(part: CatalogPart) -> PartSource:
    source = part.family.source
    return PartSource(
        publisher=source.publisher,
        title=f"{source.title}, {source.revision}",
        url=source.url,
    )


def _suggestion(target_h: float, rank: int, item: CatalogSuggestion) -> InductorSuggestion:
    screen = item.screen
    assert screen.budget_pct is not None and screen.achieved_h is not None
    mismatch, tolerance, drift = screen.budget_pct
    return InductorSuggestion(
        kind=item.part.kind,
        rank=rank,
        part_name=item.part.part_number,
        target_h=target_h,
        achieved_h=screen.achieved_h,
        tolerance_pct=item.part.tolerance_pct,
        srf_basis=SRF_GUARANTEED_MINIMUM,
        error_budget=ErrorBudget(mismatch, tolerance, drift),
        source=_source(item.part),
        build=item,
        status=CATALOG_STATUS,
        warnings=(CATALOG_NOT_ASSESSED_WARNING,),
        part_model=item.model,
        allowance_range_hz=screen.allowance_range_hz,
    )


def suggest_catalog_parts(kind: str, target_h: float, window: CheckWindow) -> KindSuggestions:
    """Up to three catalog parts of ``kind`` for ``target_h``, or the limit that failed.

    A kind with no packaged part says why it offers none (for air coils, that hand-wound
    coils are not offered; for chips, that the catalog lists none).
    """
    _require_kind(kind)
    if not catalog_parts(kind):
        return KindSuggestions(kind, reason_none=_EMPTY_CATALOG_REASONS[kind])
    qualifying, rejected = _screen_catalog(kind, target_h, window)
    if not qualifying:
        return KindSuggestions(kind, reason_none=no_qualifying_part_reason(kind, rejected, window))
    return KindSuggestions(
        kind,
        tuple(
            _suggestion(target_h, rank, item)
            for rank, item in enumerate(qualifying[:MAX_SUGGESTIONS_PER_KIND], start=1)
        ),
    )
