"""Finite-Q loss assumptions used by nominal build realization."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from .build_types import STATED_INDUCTOR_Q, BuildConfig
from .circuit_display_names import display_component_name, format_name_list
from .circuit_model import CircuitElement
from .numeric import is_finite_real, require_positive_finite
from .physical_input_limits import MAX_COMPONENT_Q, MIN_COMPONENT_Q, require_component_q

if TYPE_CHECKING:
    from .resolved_parts import ResolvedParts

# Where an inductor's Q in the build comes from (JSON ``source``).
Q_STATED = "stated"
Q_ENTERED = "entered"
Q_RESONATOR = "resonator_q"
Q_DESIGN_MODEL = "design_q_model"
Q_LOSSLESS = "lossless"
# Why an inductor stays lossless with ``--inductor-q stated``.
NO_Q_TOROID = "a toroid winding's maker states no Q"
NO_Q_CALCULATED = "it is built at its calculated value, which has no part to state a Q"
NO_Q_GIVEN = "no inductor Q was given"


def unusable_q_reason(stated_q: float) -> str:
    """A stated Q outside the range every Q input must lie in (``require_component_q``)."""
    return (
        f"its stated Q ({stated_q:g}) is outside the {MIN_COMPONENT_Q:g} to "
        f"{MAX_COMPONENT_Q:g} the calculator accepts"
    )


@dataclass(frozen=True)
class InductorQ:
    """One inductor's Q in the build (``None``: lossless) and where it comes from.

    ``name`` is the calculated circuit's element name; ``part_name`` and
    ``test_frequency_hz`` name the part and the frequency its maker states the Q at (stated
    mode); ``reason`` says why the inductor is lossless.
    """

    name: str
    quality_factor: float | None
    source: str
    part_name: str | None = None
    test_frequency_hz: float | None = None
    reason: str | None = None


def derive_series_resistance(
    kind: str, value: float, quality_factor: float, reference_frequency_hz: float
) -> float:
    """Convert Q at one reference frequency to a constant series resistance."""
    if not isinstance(kind, str) or kind not in {"C", "L"}:
        raise ValueError("kind must be 'C' or 'L'")
    for name, candidate in (
        ("value", value),
        ("quality_factor", quality_factor),
        ("reference_frequency_hz", reference_frequency_hz),
    ):
        if not is_finite_real(candidate) or candidate <= 0:
            raise ValueError(f"{name} must be positive and finite")
    log_reactance = math.log(2.0 * math.pi) + math.log(reference_frequency_hz) + math.log(value)
    log_resistance = (
        log_reactance - math.log(quality_factor)
        if kind == "L"
        else -log_reactance - math.log(quality_factor)
    )
    try:
        resistance = math.exp(log_resistance)
    except OverflowError as error:
        raise ValueError("derived series resistance is outside the finite numeric range") from error
    if not math.isfinite(resistance) or resistance <= 0:
        raise ValueError("derived series resistance is outside the finite numeric range")
    return resistance


def _design_frequency(result: dict, category: str) -> float:
    key = "f0" if category == "bandpass" else "freq_hz"
    frequency = result.get(key)
    if not is_finite_real(frequency) or frequency <= 0:
        raise ValueError(f"{key} must be positive and finite")
    return frequency


def _loss_reference_frequency(result: dict, category: str, config: BuildConfig) -> float:
    if config.reference_frequency_hz is not None:
        return config.reference_frequency_hz
    if category == "bandpass":
        q_model = result.get("q_model")
        if isinstance(q_model, dict) and q_model.get("reference_frequency_hz") is not None:
            reference = q_model["reference_frequency_hz"]
            require_positive_finite(reference, "q_model reference_frequency_hz")
            return reference
    return _design_frequency(result, category)


def _loss_quality_factors(
    result: dict, category: str, config: BuildConfig
) -> tuple[float | None, float | None, bool, tuple[str, ...]]:
    limitations: list[str] = []
    if config.resonator_q is not None:
        if category != "bandpass":
            raise ValueError("resonator_q is supported only for bandpass build analysis")
        limitations.append(
            "The resonator Q you gave (inductor and capacitor losses together) is modeled as "
            "one series resistance in each resonator inductor; the capacitors are lossless."
        )
        return config.resonator_q, None, False, tuple(limitations)
    if (
        config.inductor_q is not None
        or config.capacitor_q is not None
        or config.inductor_q_mode is not None
    ):
        return config.inductor_q, config.capacitor_q, False, ()
    if category != "bandpass":
        return None, None, False, ()

    q_model = result.get("q_model") or {}
    ql = q_model.get("inductor_ql")
    qc = q_model.get("capacitor_qc")
    if ql is not None or qc is not None:
        if qc is not None:
            tank_capacitors = format_name_list(
                display_component_name(f"CT{index}")
                for index in range(1, len(result.get("c_tank") or ()) + 1)
            )
            limitations.append(
                f"The capacitor Q applies only to the resonator capacitors ({tank_capacitors}); "
                "the coupling and end capacitors are modeled as lossless."
            )
        return ql, qc, True, tuple(limitations)
    resonator_qu = q_model.get("resonator_qu")
    if resonator_qu is not None:
        limitations.append(
            "The resonator Qu from the design (inductor and capacitor losses together) is "
            "modeled as one series resistance in each resonator inductor; the capacitors "
            "are lossless."
        )
        return resonator_qu, None, False, tuple(limitations)
    return None, None, False, ()


@dataclass(frozen=True)
class LossModel:
    """The part losses (Q) a build or a tank sizing applies, and where they apply.

    ``capacitor_q_tank_only``: the capacitor Q came from the design's resonator Q model,
    so it applies to the resonator (tank) capacitors only.
    """

    inductor_q: float | None
    capacitor_q: float | None
    capacitor_q_tank_only: bool
    reference_frequency_hz: float
    limitations: tuple[str, ...]
    # ``stated``: each inductor's Q is looked up by name in ``inductor_qs``.
    inductor_q_mode: str | None = None
    inductor_qs: tuple[InductorQ, ...] = ()

    @property
    def has_inductor_q(self) -> bool:
        """Whether any inductor has a Q (an entered one, or a stated one in use)."""
        if self.inductor_q_mode == STATED_INDUCTOR_Q:
            return any(item.quality_factor is not None for item in self.inductor_qs)
        return self.inductor_q is not None

    def inductor_q_for(self, element_name: str) -> float | None:
        """The Q of inductor ``element_name`` (a calculated circuit's element name)."""
        if self.inductor_q_mode != STATED_INDUCTOR_Q:
            return self.inductor_q
        for item in self.inductor_qs:
            if item.name == element_name:
                return item.quality_factor
        raise ValueError(f"no stated inductor Q was resolved for {element_name}")

    def capacitor_q_for(self, element_name: str) -> float | None:
        """The Q of capacitor ``element_name`` (a calculated circuit's element name)."""
        if self.capacitor_q_tank_only and not element_name.startswith("CT"):
            return None
        return self.capacitor_q

    def q_for(self, kind: str, element_name: str) -> float | None:
        """The Q of the calculated element ``element_name`` of ``kind`` (``C`` or ``L``)."""
        return (
            self.inductor_q_for(element_name) if kind == "L" else self.capacitor_q_for(element_name)
        )


def stated_inductor_qs(parts: ResolvedParts) -> tuple[InductorQ, ...]:
    """Each inductor's stated minimum Q from its build pick, or why it stays lossless.

    A toroid winding states no Q; an inductor built at its calculated value (no part, a
    forced kind with no part, suggestions off, ``calculated``) has no part to state one; a
    stated Q outside the range every Q input must lie in is not used.
    """
    from .chip_selection import stated_q

    records = []
    for name, inductor in parts.inductors.items():
        pick = inductor.build_pick
        if pick is None:
            records.append(InductorQ(name, None, Q_LOSSLESS, reason=NO_Q_CALCULATED))
            continue
        stated = stated_q(pick)
        if stated is None:
            records.append(InductorQ(name, None, Q_LOSSLESS, pick.part_name, reason=NO_Q_TOROID))
            continue
        try:
            require_component_q(stated.q_min, "Stated inductor Q")
        except ValueError:
            records.append(
                InductorQ(
                    name,
                    None,
                    Q_LOSSLESS,
                    pick.part_name,
                    stated.test_frequency_hz,
                    unusable_q_reason(stated.q_min),
                )
            )
            continue
        records.append(
            InductorQ(name, stated.q_min, Q_STATED, pick.part_name, stated.test_frequency_hz)
        )
    return tuple(records)


def _stated_limitations(records: tuple[InductorQ, ...], reference_hz: float) -> list[str]:
    """What the stated mode used: each part's stated minimum Q, and the lossless ones."""
    from .formatting import format_frequency

    lines = []
    used = [item for item in records if item.quality_factor is not None]
    if used:
        names = format_name_list(display_component_name(item.name) for item in used)
        lines.append(
            f"The inductor Q of {names} is each part's stated minimum Q, which its maker states at "
            f"the frequency it names; it is applied at {format_frequency(reference_hz)}, where "
            "the part's Q is not stated unless that is the same frequency."
        )
    reasons: dict[str, list[str]] = {}
    for item in records:
        if item.quality_factor is None:
            reasons.setdefault(item.reason, []).append(display_component_name(item.name))
    for reason, names in reasons.items():
        lines.append(f"{format_name_list(names)}: lossless, because {reason}.")
    return lines


def loss_model(
    result: dict, category: str, config: BuildConfig, parts: ResolvedParts | None = None
) -> LossModel:
    """The losses ``config`` and the design's Q model give the parts of ``result``.

    With ``--inductor-q stated`` each inductor's Q comes from its build pick in ``parts``
    (``stated_inductor_qs``), which must then be given.
    """
    inductor_q, capacitor_q, tank_only, limitations = _loss_quality_factors(
        result, category, config
    )
    reference = _loss_reference_frequency(result, category, config)
    records: tuple[InductorQ, ...] = ()
    if config.inductor_q_mode == STATED_INDUCTOR_Q:
        if parts is None:
            raise ValueError("stated inductor Q needs the resolved parts")
        records = stated_inductor_qs(parts)
        limitations = (*limitations, *_stated_limitations(records, reference))
    return LossModel(
        inductor_q=inductor_q,
        capacitor_q=capacitor_q,
        capacitor_q_tank_only=tank_only,
        reference_frequency_hz=reference,
        limitations=limitations,
        inductor_q_mode=config.inductor_q_mode,
        inductor_qs=records,
    )


def _with_loss(
    element: CircuitElement,
    quality_factor: float | None,
    reference_frequency_hz: float,
) -> CircuitElement:
    if quality_factor is None or element.kind not in {"C", "L"}:
        return element
    return replace(
        element,
        quality_factor=quality_factor,
        loss_reference_frequency_hz=reference_frequency_hz,
        series_resistance_ohm=derive_series_resistance(
            element.kind, element.value, quality_factor, reference_frequency_hz
        ),
    )
