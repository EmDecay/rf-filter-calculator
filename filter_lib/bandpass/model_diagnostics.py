"""Informational checks of Top-C rejection and small-loss approximations, and the loss figures.

The loss figures (spec section 11) use one model: a uniform complete-resonator Qu is one
series resistance in each tank inductor, set at f0, and the added centre loss is the exact
circuit's lossless centre gain less its lossy one, between the design's equal ports.

- **Qu needed** (``qu_needed``): the Qu that gives 1, 2 and 3 dB of added centre loss, by
  bisection in log Qu over the bracket 1 to 1e9, once the loss has been seen to fall at every
  step of a log grid over the bracket (10 points per decade); "unavailable" when it does not,
  when the bracket does not hold the target, or when the solve's residual exceeds 0.001 dB.
- **Scenario rows** (``stated_q_scenarios``): one per distinct best inductor pick, the added
  centre loss at uniform Qu equal to the part's stated minimum Q (capacitors lossless). A pick
  whose maker states no Q (a toroid winding) has no figure.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from ..shared.build_loss_models import _with_loss
from ..shared.cancellation import CancellationCheck, raise_if_cancelled
from ..shared.chip_selection import stated_q
from ..shared.circuit_builders import build_named_circuit
from ..shared.nodal_solver import solve_transducer_power_gain
from ..shared.physical_input_limits import require_component_q

if TYPE_CHECKING:
    from ..shared.resolved_parts import ResolvedParts

# An explicitly chosen reporting threshold, not a synthesis acceptance gate.
COHN_COMPARISON_TOLERANCE_DB = 0.5

# The Qu needed: the added losses it is solved for, the bracket, the residual and the grid on
# which the loss must fall at every step (spec section 11).
QU_NEEDED_LOSSES_DB = (1.0, 2.0, 3.0)
QU_BRACKET = (1.0, 1e9)
QU_RESIDUAL_DB = 0.001
QU_MONOTONIC_POINTS_PER_DECADE = 10
# Bisection in log Qu stops when the bracket is this narrow (relative).
_QU_RELATIVE_WIDTH = 1e-12
QU_LOSS_MODEL = "uniform_resonator_qu_one_series_resistance_per_tank_inductor"

# The loss limit Y (spec section 13): the added loss a band-pass may have with its coils.
LOSS_LIMIT_DB = 1.5

# Why a Qu needed is unavailable, and a scenario row's status (JSON values).
SOLVED = "solved"
UNAVAILABLE = "unavailable"
NOT_MONOTONIC = "loss_not_monotonic_over_bracket"
OUTSIDE_BRACKET = "outside_bracket"
RESIDUAL_ABOVE_LIMIT = "residual_above_limit"
OUTSIDE_NUMERIC_RANGE = "outside_numeric_range"
EVALUATED = "evaluated"
NO_STATED_Q = "no_stated_q"
NO_PART = "no_part"
UNUSABLE_RATING = "unusable_rating"


def _gain_db(circuit, z0: float, frequency: float) -> float:
    gain = solve_transducer_power_gain(
        circuit.n_nodes,
        circuit.branches(),
        z0,
        z0,
        circuit.in_node,
        circuit.out_node,
        [frequency],
    )[0]
    if gain <= 0:
        raise ValueError("gain is below the finite numeric range")
    return 10 * math.log10(gain)


def _added_loss(circuit, z0: float, f0: float) -> Callable[[float], float]:
    """The added centre loss (dB) of ``circuit`` at uniform resonator Qu, as a function."""
    lossless = _gain_db(circuit, z0, f0)

    def added(qu: float) -> float:
        lossy = replace(
            circuit,
            elements=tuple(
                _with_loss(element, qu if element.kind == "L" else None, f0)
                for element in circuit.elements
            ),
        )
        return lossless - _gain_db(lossy, z0, f0)

    return added


def added_center_loss_db(result: dict, qu: float) -> float:
    """The exact design's added centre loss (dB) at uniform resonator Qu ``qu``."""
    require_component_q(qu, "Qu")
    circuit = build_named_circuit(result, "bandpass")
    return _added_loss(circuit, result["z0"], result["f0"])(qu)


def _solve_qu(
    added: Callable[[float], float],
    target_db: float,
    should_cancel: CancellationCheck | None,
) -> dict:
    """The Qu giving ``target_db`` of added centre loss (the loss falls as Qu rises)."""
    record: dict = {"added_loss_db": target_db, "resonator_qu": None, "residual_db": None}
    low, high = QU_BRACKET
    for end in (low, high):
        if added(end) == target_db:
            return {**record, "resonator_qu": end, "residual_db": 0.0, "status": SOLVED}
    if not added(low) > target_db > added(high):
        return {**record, "status": UNAVAILABLE, "reason": OUTSIDE_BRACKET}
    log_low, log_high = math.log(low), math.log(high)
    while log_high - log_low > _QU_RELATIVE_WIDTH:
        raise_if_cancelled(should_cancel)
        middle = (log_low + log_high) / 2
        if middle in (log_low, log_high):
            break
        if added(math.exp(middle)) > target_db:
            log_low = middle
        else:
            log_high = middle
    qu = math.exp((log_low + log_high) / 2)
    residual = added(qu) - target_db
    if abs(residual) > QU_RESIDUAL_DB:
        return {**record, "status": UNAVAILABLE, "reason": RESIDUAL_ABOVE_LIMIT}
    return {**record, "resonator_qu": qu, "residual_db": residual, "status": SOLVED}


def qu_needed(result: dict, should_cancel: CancellationCheck | None = None) -> dict:
    """The uniform resonator Qu needed for each of ``QU_NEEDED_LOSSES_DB`` of added centre loss.

    ``should_cancel`` is polled before each step of the monotonicity grid and each bisection
    step; it raises ``DesignCancelled``.
    """
    circuit = build_named_circuit(result, "bandpass")
    f0, z0 = result["f0"], result["z0"]
    record = {
        "model": QU_LOSS_MODEL,
        "frequency_hz": f0,
        "bracket": list(QU_BRACKET),
        "residual_limit_db": QU_RESIDUAL_DB,
        "monotonic_over_bracket": None,
    }

    def unavailable(reason: str) -> dict:
        return {
            **record,
            "added_center_loss": [
                {
                    "added_loss_db": target,
                    "resonator_qu": None,
                    "residual_db": None,
                    "status": UNAVAILABLE,
                    "reason": reason,
                }
                for target in QU_NEEDED_LOSSES_DB
            ],
        }

    try:
        added = _added_loss(circuit, z0, f0)
        decades = round(math.log10(QU_BRACKET[1] / QU_BRACKET[0]))
        points = decades * QU_MONOTONIC_POINTS_PER_DECADE + 1
        previous = None
        monotonic = True
        for index in range(points):
            raise_if_cancelled(should_cancel)
            loss = added(QU_BRACKET[0] * 10 ** (index / QU_MONOTONIC_POINTS_PER_DECADE))
            if previous is not None and not loss < previous:
                monotonic = False
                break
            previous = loss
        record["monotonic_over_bracket"] = monotonic
        if not monotonic:
            return unavailable(NOT_MONOTONIC)
        return {
            **record,
            "added_center_loss": [
                _solve_qu(added, target, should_cancel) for target in QU_NEEDED_LOSSES_DB
            ],
        }
    except ValueError:
        return unavailable(OUTSIDE_NUMERIC_RANGE)


@dataclass(frozen=True)
class LossScenario:
    """One scenario row: the added centre loss at uniform Qu equal to a pick's stated Q.

    ``part_name`` is the pick (``None`` for inductors with no part), ``inductors`` the
    circuit names it is the best pick of, ``stated_q`` and ``q_test_frequency_hz`` what its
    maker states (``None`` for a toroid winding), ``model_frequency_hz`` where the model
    applies that Q (f0), ``added_loss_db`` the figure (``None`` without one) and ``status``
    ``evaluated``, ``no_stated_q``, ``no_part``, ``unusable_rating`` or
    ``outside_numeric_range``.
    """

    part_name: str | None
    kind: str | None
    inductors: tuple[str, ...]
    status: str
    model_frequency_hz: float
    stated_q: float | None = None
    q_test_frequency_hz: float | None = None
    added_loss_db: float | None = None

    @property
    def q_stated_at_model_frequency(self) -> bool:
        """Whether the maker states the Q at the frequency the model applies it."""
        return self.q_test_frequency_hz == self.model_frequency_hz


@dataclass(frozen=True)
class LossFigures:
    """A band-pass design's loss figures with its parts: the scenario rows, in inductor
    order, and the uniform Qu the model needs to stay within the loss limit (``None`` when
    the Qu needed is unavailable)."""

    scenarios: tuple[LossScenario, ...]
    qu_for_limit: float | None


def loss_figures(
    result: dict, parts: ResolvedParts, should_cancel: CancellationCheck | None = None
) -> LossFigures:
    """The scenario rows and the Qu for the loss limit (``should_cancel`` as ``qu_needed``)."""
    scenarios = stated_q_scenarios(result, parts, should_cancel)
    qu_for_limit = None
    if result.get("qu_needed", {}).get("monotonic_over_bracket"):
        try:
            circuit = build_named_circuit(result, "bandpass")
            added = _added_loss(circuit, result["z0"], result["f0"])
            solved = _solve_qu(added, LOSS_LIMIT_DB, should_cancel)
        except ValueError:
            solved = {"status": UNAVAILABLE}
        if solved["status"] == SOLVED:
            qu_for_limit = solved["resonator_qu"]
    return LossFigures(scenarios, qu_for_limit)


def stated_q_scenarios(
    result: dict, parts: ResolvedParts, should_cancel: CancellationCheck | None = None
) -> tuple[LossScenario, ...]:
    """One row per distinct best pick of the resonator inductors, in inductor order.

    A stated Q outside the range every Q input must lie in (``require_component_q``) is not
    used: its row is ``unusable_rating``, as the build would leave that coil lossless.
    ``should_cancel`` is polled before each row's evaluation.
    """
    f0, z0 = result["f0"], result["z0"]
    groups: dict[str | None, list] = {}
    for name, inductor in parts.inductors.items():
        pick = inductor.best
        key = None if pick is None else pick.part_name
        groups.setdefault(key, [pick, []])[1].append(name)
    added = None
    rows = []
    for key, (pick, names) in groups.items():
        raise_if_cancelled(should_cancel)
        common = {"inductors": tuple(names), "model_frequency_hz": f0}
        if pick is None:
            rows.append(LossScenario(None, None, status=NO_PART, **common))
            continue
        stated = stated_q(pick)
        if stated is None:
            rows.append(LossScenario(key, pick.kind, status=NO_STATED_Q, **common))
            continue
        given = {
            "stated_q": stated.q_min,
            "q_test_frequency_hz": stated.test_frequency_hz,
            **common,
        }
        try:
            require_component_q(stated.q_min, "Stated inductor Q")
        except ValueError:
            rows.append(LossScenario(key, pick.kind, status=UNUSABLE_RATING, **given))
            continue
        try:
            if added is None:
                added = _added_loss(build_named_circuit(result, "bandpass"), z0, f0)
            loss = added(stated.q_min)
        except ValueError:
            rows.append(LossScenario(key, pick.kind, status=OUTSIDE_NUMERIC_RANGE, **given))
            continue
        rows.append(LossScenario(key, pick.kind, status=EVALUATED, added_loss_db=loss, **given))
    return tuple(rows)


def model_diagnostics(result: dict, should_cancel: CancellationCheck | None = None) -> dict:
    """Compare model predictions without changing calibrated design validity.

    Cohn uses complete resonator Q. Its comparison uses a single equivalent
    inductor loss per tank, exact component values and equal synthesis ports.
    It does not predict a rounded build or certify physical component Q. The result also
    carries the Qu needed for 1, 2 and 3 dB of added centre loss (``qu_needed``).
    """
    circuit = build_named_circuit(result, "bandpass")
    f0, z0 = result["f0"], result["z0"]
    harmonic_samples = []
    for multiple in (2, 3):
        frequency = f0 * multiple
        try:
            gain = _gain_db(circuit, z0, frequency)
            harmonic_samples.append(
                {
                    "multiple": multiple,
                    "frequency_hz": frequency,
                    "transducer_gain_db": gain,
                    "status": "evaluated",
                }
            )
        except ValueError:
            harmonic_samples.append(
                {
                    "multiple": multiple,
                    "frequency_hz": frequency if math.isfinite(frequency) else None,
                    "transducer_gain_db": None,
                    "status": "outside_numeric_range",
                }
            )

    comparisons = {}
    for key, estimate in result["il_estimates"].items():
        q = float(key)
        record = {"resonator_qu": q, "cohn_estimate_db": estimate}
        try:
            lossy = replace(
                circuit,
                elements=tuple(
                    _with_loss(element, q if element.kind == "L" else None, f0)
                    for element in circuit.elements
                ),
            )
            lossless_gain = _gain_db(circuit, z0, f0)
            lossy_gain = _gain_db(lossy, z0, f0)
            added_loss = lossless_gain - lossy_gain
            error = estimate - added_loss
            record.update(
                {
                    "lossless_center_gain_db": lossless_gain,
                    "lossy_center_gain_db": lossy_gain,
                    "circuit_added_center_loss_db": added_loss,
                    "estimate_minus_circuit_db": error,
                    "status": "agrees_at_center"
                    if abs(error) <= COHN_COMPARISON_TOLERANCE_DB
                    else "poor_approximation_at_center",
                }
            )
        except ValueError:
            record["status"] = "outside_numeric_range"
        comparisons[key] = record

    return {
        "qu_needed": qu_needed(result, should_cancel),
        "harmonic_response": {
            "model": "exact_lossless_top_c_circuit_equal_synthesis_ports",
            "informational_only": True,
            "acceptance_mask_applied": False,
            "samples": harmonic_samples,
        },
        "loss_estimate_validation": {
            "method": "cohn_small_loss_vs_exact_component_center_loss",
            "loss_model": "one_equivalent_inductor_series_loss_per_resonator",
            "reference_frequency_hz": f0,
            "comparison_tolerance_db": COHN_COMPARISON_TOLERANCE_DB,
            "tolerance_is_reporting_policy_not_design_gate": True,
            "scope": "center_frequency_model_comparison_not_hardware_or_full_passband_accuracy",
            "comparisons": comparisons,
        },
    }
