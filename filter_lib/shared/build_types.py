"""Immutable configuration and result contracts for realized-build analysis."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from .cancellation import CancellationCheck, DesignCancelled
from .circuit_model import NamedCircuit
from .eseries import MatchPolicy
from .numeric import is_finite_real, positive_geometric_mean
from .physical_input_limits import require_component_q

# The one message every surface gives for resonator Q with part Q.
from .q_labels import BUILD_CAPACITOR_Q_LABEL, BUILD_INDUCTOR_Q_LABEL
from .q_labels import RESONATOR_AND_COMPONENT_Q_MESSAGE as RESONATOR_AND_COMPONENT_Q_MESSAGE

# The CLI refuses ``--seed`` without ``--sample-count`` ("--seed requires a positive
# --sample-count"); the wizard and web give this, in their labels, for a nonzero seed
# with no extra random cases (their seed field is pre-filled with the default 0).
SEED_NEEDS_SAMPLES_MESSAGE = (
    "Random seed requires a positive number of extra random tolerance cases"
)


def require_seed_with_samples(seed: int, sample_count: int) -> None:
    """Refuse a nonzero random seed when no extra random tolerance case uses it."""
    if seed and not sample_count:
        raise ValueError(SEED_NEEDS_SAMPLES_MESSAGE)


# The inductor tolerance of a toroid winding or a calculated value when none is entered.
DEFAULT_INDUCTOR_TOLERANCE_PCT = 10.0

# ``--inductor-q stated``: each built inductor takes its part's stated minimum Q (plan decision
# PD7: one option, a number or this word).
STATED_INDUCTOR_Q = "stated"
INDUCTOR_Q_MODES = (STATED_INDUCTOR_Q,)
INDUCTOR_Q_MODE_MESSAGE = 'Inductor Q must be a number or "stated"'
INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE = (
    'Inductor Q is either a number or "stated" (each suggested part\'s stated minimum Q), not both'
)


@dataclass(frozen=True)
class BuildConfig:
    """Inputs controlling nominal realization and bounded screening.

    The standard capacitor series and match policy are design inputs, not build
    settings: ``design()`` resolves them once and passes them with this config.
    """

    # None: each chip inductor (or other part with a checked SRF) at its own guaranteed
    # tolerance; the toroid windings and calculated values use
    # ``DEFAULT_INDUCTOR_TOLERANCE_PCT``. A value applies to every inductor. Which part
    # each inductor is built as is a design input (``DesignRequest.build_inductors``).
    inductor_tolerance_pct: float | None = None
    inductor_q: float | None = None
    capacitor_q: float | None = None
    resonator_q: float | None = None
    source_resistance_ohm: float | None = None
    load_resistance_ohm: float | None = None
    reference_frequency_hz: float | None = None
    sample_count: int = 0
    seed: int = 0
    grid_points: int = 601
    # ``stated``: each built inductor's Q is its part's stated minimum (``inductor_q`` stays
    # None); a part with no usable rating stays lossless, with the reason. Last, so positional
    # callers keep their fields.
    inductor_q_mode: str | None = None

    def __post_init__(self) -> None:
        # Messages use plain labels, not field names: the wizard and web show them as-is.
        value = self.inductor_tolerance_pct
        if value is not None and (not is_finite_real(value) or not 0 <= value < 100):
            raise ValueError("Inductor tolerance must be at least 0% and less than 100%")
        for name, label in (
            ("inductor_q", BUILD_INDUCTOR_Q_LABEL),
            ("capacitor_q", BUILD_CAPACITOR_Q_LABEL),
            ("resonator_q", "Resonator Q"),
        ):
            value = getattr(self, name)
            if value is not None:
                require_component_q(value, label)
        if self.inductor_q_mode is not None:
            if not isinstance(self.inductor_q_mode, str) or (
                self.inductor_q_mode not in INDUCTOR_Q_MODES
            ):
                raise ValueError(INDUCTOR_Q_MODE_MESSAGE)
            if self.inductor_q is not None:
                raise ValueError(INDUCTOR_Q_MODE_WITH_NUMBER_MESSAGE)
        if self.resonator_q is not None and (
            self.inductor_q is not None
            or self.capacitor_q is not None
            or self.inductor_q_mode is not None
        ):
            raise ValueError(RESONATOR_AND_COMPONENT_Q_MESSAGE)
        for name, label in (
            ("source_resistance_ohm", "Simulation source resistance"),
            ("load_resistance_ohm", "Simulation load resistance"),
        ):
            value = getattr(self, name)
            if value is not None and (not is_finite_real(value) or value <= 0):
                raise ValueError(f"{label} must be positive and finite")
        if (
            not isinstance(self.sample_count, int)
            or isinstance(self.sample_count, bool)
            or not 0 <= self.sample_count <= 10_000
        ):
            raise ValueError(
                "The number of extra random tolerance cases must be a whole number from 0 to 10000"
            )
        if not isinstance(self.seed, int) or isinstance(self.seed, bool):
            raise ValueError("Random seed must be a whole number")
        if (
            not isinstance(self.grid_points, int)
            or isinstance(self.grid_points, bool)
            or not 51 <= self.grid_points <= 5001
        ):
            raise ValueError("Frequency points must be a whole number from 51 to 5001")
        if self.reference_frequency_hz is not None and (
            not is_finite_real(self.reference_frequency_hz) or self.reference_frequency_hz <= 0
        ):
            raise ValueError(
                "The frequency at which the Q values apply must be positive and finite"
            )


def resolve_build_config(config: object) -> BuildConfig:
    """Return the supplied build config or the default, rejecting wrong types."""
    if config is None:
        return BuildConfig()
    if not isinstance(config, BuildConfig):
        raise ValueError("config must be a BuildConfig or None")
    return config


class BuildAnalysisCancelled(DesignCancelled):
    """Raised when the caller's cancellation check stops a realized-build analysis.

    A ``DesignCancelled``, so a caller that stops any part of ``design()`` catches one
    exception; never a ``ValueError`` (cancellation is not an input error).
    """


def raise_if_cancelled(should_cancel: CancellationCheck | None) -> None:
    """Raise ``BuildAnalysisCancelled`` when the optional check reports cancellation.

    Thread workers cannot be interrupted from outside, so long analyses poll this
    between bounded units of work. ``None`` means the caller never cancels.
    """
    if should_cancel is not None and should_cancel():
        raise BuildAnalysisCancelled("Build simulation was cancelled")


@dataclass(frozen=True)
class TrimmerSetting:
    """One trimmer's setting in one simulated circuit.

    ``role`` is what the trimmer sets (``coupling_tuning``): ``tank`` (a tank's node
    susceptance), ``coupling`` (a capacitor T's coupling) or ``end`` (a tapped end's loading);
    ``tank`` names the tank, coupler or end it belongs to (``CT1``, ``CK1``, ``CIN``).
    ``required_f`` is the capacitance equivalent the trimmer must give at the tank frequency
    (for a coupling or end knob, as the lossless closed form asks); ``setting_f`` is the knob
    value simulated (kept within the range) and ``effective_f`` what it gives there.
    ``in_range``: the setting reaches what it is for (a tank: the required value is inside the
    range; a coupling or end knob: its residual is within ``coupling_tuning.REACHED_RELATIVE``).

    A coupling or end knob also reports ``residual`` (``|value - target| / target``), its
    ``target_s`` and ``achieved_s`` (siemens: the transfer susceptance or the port-delivered
    loading) and ``leftover_conductance_s``: a coupling's residual transfer conductance, an
    end's conductance dissipated in its own parts. A tank's are ``None``.
    """

    tank: str
    required_f: float
    setting_f: float
    effective_f: float
    in_range: bool
    role: str = "tank"
    residual: float | None = None
    target_s: float | None = None
    achieved_s: float | None = None
    leftover_conductance_s: float | None = None


@dataclass(frozen=True)
class TrimmerUse:
    """The trimmer a tank is built with and its nominal setting.

    ``range_f`` is the trimmer's range at ``tuning_frequency_hz`` under
    ``series_inductance_h`` (``series_inductance_assumed``: the labelled default, else the
    bound from the maker's minimum SRF) and the build's Q; ``None`` when that Q leaves it no
    rising (capacitive) part.
    """

    maker: str
    family: str
    part_numbers: tuple[str, ...]
    series_inductance_h: float
    series_inductance_assumed: bool
    range_f: tuple[float, float] | None
    tuning_frequency_hz: float
    setting: TrimmerSetting


@dataclass(frozen=True)
class CaseTuning:
    """A tolerance case after retuning every trimmer: the settings and the response."""

    settings: tuple[TrimmerSetting, ...]
    measurement: CircuitMeasurement

    @property
    def all_in_range(self) -> bool:
        return all(setting.in_range for setting in self.settings)


@dataclass(frozen=True)
class ComponentSubstitution:
    """Trace from one calculated logical element to its nominal parts."""

    logical_name: str
    kind: str
    calculated_value: float
    nominal_value: float
    physical_parts: tuple[float, ...]
    method: str
    status: str
    warnings: tuple[str, ...] = ()
    # The suggestion an inductor was built as: its kind (``toroid``, ``air-coil``,
    # ``chip``) and part; None for capacitors and calculated values.
    inductor_kind: str | None = None
    part_name: str | None = None
    core_name: str | None = None
    turns: int | None = None
    # Screened winding wire for toroid substitutions; None for capacitors and
    # exact-value fallbacks.
    wire_awg: int | None = None
    wire_length_mm: float | None = None
    # The assumed stray across a parallel pair, simulated as a fixed capacitor across the
    # same terminals; None when there is no pair or the stray is zero.
    stray_capacitance_f: float | None = None
    # An inductor's self-capacitance from its minimum SRF, simulated as a fixed capacitor
    # across it (the inductance element is then the part model's L0); None otherwise.
    self_capacitance_f: float | None = None
    # The ± percent an inductor's tolerance cases use, and whether it is the part's own
    # guaranteed tolerance (no inductor tolerance entered); None for capacitors.
    tolerance_pct: float | None = None
    own_tolerance: bool = False
    # A tank built as its fixed part (``physical_parts``) plus a trimmer; None otherwise.
    trimmer: TrimmerUse | None = None


@dataclass(frozen=True)
class NominalRealization:
    """Named nominal-build circuit plus auditable substitution metadata.

    ``tuning`` (a ``tank_tuning.TuningPlan``) retunes the trimmers of a band-pass build in
    each tolerance case; ``None`` when no tank has one. ``trimmer_settings`` are the
    nominal settings the circuit holds.
    """

    circuit: NamedCircuit
    substitutions: tuple[ComponentSubstitution, ...]
    warnings: tuple[str, ...]
    limitations: tuple[str, ...]
    tuning: Any = None
    trimmer_settings: tuple[TrimmerSetting, ...] = ()
    # With ``--inductor-q stated``: each inductor's stated Q or why it is lossless
    # (``build_loss_models.InductorQ``); empty otherwise.
    inductor_qs: tuple[Any, ...] = ()


@dataclass(frozen=True)
class CircuitMeasurement:
    """Refined response summary on a finite simulation window."""

    f_low: float | None
    f_high: float | None
    worst_passband_db: float
    at_grid_edge: bool
    peak_transducer_gain_db: float = -math.inf
    reference_peak_frequency_hz: float | None = None
    reference_peak_gain_db: float | None = None
    threshold_db: float | None = None
    threshold_regions: tuple[tuple[float | None, float | None], ...] = ()
    selected_region_index: int | None = None
    center_in_selected_region: bool | None = None
    measurement_converged: bool = True
    response_evaluations: int = 0
    # Where ``peak_transducer_gain_db`` was found.
    peak_frequency_hz: float | None = None
    # The frequencies the measurement evaluated (its sweep's first and last point).
    sweep_hz: tuple[float, float] | None = None
    # Whether the refinement's last two passes both found separate ranges above half power,
    # each at its own threshold: a split that stands though the measurement did not converge.
    split_held: bool = False

    @property
    def f0(self) -> float | None:
        if self.f_low is None or self.f_high is None:
            return None
        return positive_geometric_mean(self.f_low, self.f_high)

    @property
    def bw(self) -> float | None:
        if self.f_low is None or self.f_high is None:
            return None
        return self.f_high - self.f_low

    def ladder_cutoff(self, category: str) -> float | None:
        """Return the -3 dB cutoff of a ladder: the upper edge for lowpass, else the lower."""
        return self.f_high if category == "lowpass" else self.f_low

    def outside_range(
        self, category: str, qualified_range: tuple[float, float] | None
    ) -> tuple[str, ...]:
        """The reported figures (JSON keys) that rest on frequencies outside the range.

        Every reported frequency is checked: the -3 dB edges or cutoff, the reference peak,
        the frequency of the peak gain, and the span of every half-power region. The edges
        are measured from the reference peak's threshold, so an outside reference makes
        every measured edge outside too; a band-pass center and bandwidth (when both edges
        are measured) come from the edges. ``open_half_power_region``: the selected region
        is left open at the end of the sweep, which is outside the range;
        ``half_power_regions``: another region reaches outside it. None without a range.
        """
        if qualified_range is None:
            return ()
        low, high = qualified_range

        def outside(value: float | None) -> bool:
            return value is not None and not low <= value <= high

        edges = (
            (("f_low_hz", self.f_low), ("f_high_hz", self.f_high))
            if category == "bandpass"
            else (("cutoff_hz", self.ladder_cutoff(category)),)
        )
        reference_outside = outside(self.reference_peak_frequency_hz)
        keys = [
            key
            for key, value in edges
            if value is not None and (reference_outside or outside(value))
        ]
        if category == "bandpass" and keys and self.f0 is not None:
            keys += ["f0_hz", "bandwidth_hz"]
        if reference_outside:
            keys.append("reference_peak_frequency_hz")
        if outside(self.peak_frequency_hz):
            keys.append("peak_frequency_hz")
        # Every region is measured against the reference's threshold, so an outside
        # reference makes each of them outside too.
        open_ends, other_ends = self._region_ends()
        if open_ends and (reference_outside or any(outside(end) for end in open_ends)):
            keys.append("open_half_power_region")
        if other_ends and (reference_outside or any(outside(end) for end in other_ends)):
            keys.append("half_power_regions")
        return tuple(keys)

    def _region_ends(self) -> tuple[list[float | None], list[float | None]]:
        """The sweep ends the selected region is left open at, and every end of the others.

        The selected region's measured ends are the edges; an open end stands for the end
        of the sweep it reaches, as does any open end of another region.
        """
        first, last = self.sweep_hz if self.sweep_hz is not None else (None, None)
        open_ends: list[float | None] = []
        other_ends: list[float | None] = []
        for index, (low, high) in enumerate(self.threshold_regions):
            selected = index == self.selected_region_index
            for end, sweep_end in ((low, first), (high, last)):
                if selected:
                    if end is None:
                        open_ends.append(sweep_end)
                else:
                    other_ends.append(sweep_end if end is None else end)
        return open_ends, other_ends


# The spread metric each figure outside the qualified range feeds, and the frequency
# metrics, which leave out a case whose -3 dB point is at the grid's edge.
_SPREAD_METRICS = {
    "cutoff_hz": "cutoff_hz",
    "f_low_hz": "f_low_hz",
    "f_high_hz": "f_high_hz",
    "f0_hz": "f0_hz",
    "bandwidth_hz": "bw_hz",
    "peak_frequency_hz": "peak_transducer_gain_db",
}
_FREQUENCY_SPREAD_METRICS = frozenset({"cutoff_hz", "f_low_hz", "f_high_hz", "f0_hz", "bw_hz"})


@dataclass(frozen=True)
class MaskMeasurement:
    """A band preset's sourced band in one built case (spec section 13).

    ``edge_gains_db`` are the gains at the band's two edges; ``minimum_db`` the lowest gain
    over the band (an edge or a refined interior minimum) at ``minimum_hz``; the lowest refined
    interior minimum is ``interior_minimum_db`` at ``interior_minimum_hz`` (``None`` when the band
    has none); ``converged`` whether the search converged. Measured on the case as it is judged
    (after retuning, when it has trimmers); the case's reference peak is its measurement's.
    """

    band_hz: tuple[float, float]
    edge_gains_db: tuple[float, float]
    minimum_db: float
    minimum_hz: float
    converged: bool
    interior_minimum_db: float | None = None
    interior_minimum_hz: float | None = None


@dataclass(frozen=True)
class ScreeningCase:
    """One stable tolerance-screening case and its simulated result.

    ``measurement`` is the case with every trimmer left at its nominal setting (the
    untuned response); ``tuning`` the case after retuning them, or ``None`` when the
    build has no trimmer. ``mask`` is a band preset's sourced band measured on the case as
    it is judged (``None`` without a preset).
    """

    case_id: str
    component_factors: tuple[tuple[str, float], ...]
    measurement: CircuitMeasurement
    tuning: CaseTuning | None = None
    mask: MaskMeasurement | None = None


@dataclass(frozen=True)
class MetricSummary:
    """Compact order-statistic envelope over the generated cases."""

    metric: str
    minimum: float
    p05: float
    p50: float
    p95: float
    maximum: float
    included_cases: int
    omitted_cases: int
    grid_censored_cases: int
    unresolved_cases: int = 0


@dataclass(frozen=True)
class BuildAnalysisResult:
    """Calculated, nominal, and bounded-screening response results."""

    category: str
    config: BuildConfig
    eseries: str
    match_policy: MatchPolicy
    # What the build used for each inductor (``--build-inductors``).
    build_inductors: str
    source_resistance_ohm: float
    load_resistance_ohm: float
    gain_metric: str
    calculated: CircuitMeasurement
    nominal_build: CircuitMeasurement
    nominal_realization: NominalRealization
    cases: tuple[ScreeningCase, ...]
    metric_summaries: tuple[MetricSummary, ...]
    limitations: tuple[str, ...]
    # The frequencies at which every built part with a checked SRF (a chip inductor) is
    # within its allowances; results outside it are predicted with the parasitic model,
    # not qualified. None when no built part has its SRF checked.
    qualified_range_hz: tuple[float, float] | None = None
    # A high-pass build's passband figures stop here (the qualified range's top, never
    # below twice the cutoff); None when they use the whole sweep.
    passband_top_hz: float | None = None
    # A high-pass build takes its peak, and so its half-power threshold, only here (the
    # qualified range within the sweep); None when the whole sweep is used.
    peak_range_hz: tuple[float, float] | None = None
    # The spread after retuning every trimmer in each case (``metric_summaries`` is with
    # the trimmers at their nominal settings); empty when no tank has a trimmer.
    tuned_metric_summaries: tuple[MetricSummary, ...] = ()

    @property
    def has_trimmers(self) -> bool:
        """Whether any tank is built with a trimmer (every case then carries its tuning)."""
        return self.nominal_realization.tuning is not None

    def out_of_range_cases(self) -> int:
        """The cases in which a trimmer could not reach its required setting."""
        return sum(case.tuning is not None and not case.tuning.all_in_range for case in self.cases)

    def metrics_outside_qualified_range(self, tuned: bool = False) -> frozenset[str]:
        """The spread metrics with an included case that rests on a frequency outside the
        qualified range, by the inclusion rule of ``tolerance_screening.summarize_cases``
        (converged cases; frequency metrics also leave out a case at the grid's edge).
        ``tuned``: the retuned cases' measurements instead of the untuned ones."""
        metrics = set()
        for case in self.cases:
            if tuned and case.tuning is None:
                continue
            measurement = case.tuning.measurement if tuned else case.measurement
            if not measurement.measurement_converged:
                continue
            for key in measurement.outside_range(self.category, self.qualified_range_hz):
                metric = _SPREAD_METRICS.get(key)
                if metric is None or (
                    metric in _FREQUENCY_SPREAD_METRICS and measurement.at_grid_edge
                ):
                    continue
                metrics.add(metric)
        return frozenset(metrics)
