"""Validation and design-range warnings for public bandpass synthesis inputs."""

from ..shared.numeric import require_count, require_positive_finite
from .design_constants import (
    BANDPASS_LUMPED_MODEL_CAUTION_FBW,
    BANDPASS_TESTED_FBW_MAX,
)

# Shared with the wizard, which checks the same rules before calculating.
BANDWIDTH_NOT_BELOW_CENTER = "Bandwidth must be less than center frequency"
RESONATOR_COUNT_MESSAGE = "Number of resonators must be from 2 to 9"


def _validate_inputs(
    f0: float,
    bw: float,
    z0: float,
    n_resonators: int,
    filter_type: str,
    coupling: str,
) -> None:
    """Validate core bandpass inputs before any synthesis work."""
    require_positive_finite(f0, "Center frequency")
    require_positive_finite(bw, "Bandwidth")
    if bw >= f0:
        raise ValueError(BANDWIDTH_NOT_BELOW_CENTER)
    require_positive_finite(z0, "Impedance")
    require_count(n_resonators, RESONATOR_COUNT_MESSAGE)
    if filter_type not in ("butterworth", "chebyshev", "bessel"):
        raise ValueError("Filter type must be 'butterworth', 'chebyshev', or 'bessel'")
    if coupling == "shunt":
        raise ValueError(
            "Shunt-C coupling has been removed: capacitive bottom coupling cannot "
            "realize the designed response (simulation-verified). Use top coupling ('top')."
        )
    if coupling != "top":
        raise ValueError("Coupling must be 'top'")


def _percent(fraction: float) -> str:
    """Format a fraction as a percentage without trailing zeros (0.1 -> ``10%``)."""
    return f"{fraction * 100:g}%"


def _fbw_above_text(fbw: float) -> str:
    """``fbw`` as a percentage with one decimal, or more when one would print a limit it is
    above (25.0001%, not 25.0%)."""
    limits = [
        limit * 100
        for limit in (BANDPASS_TESTED_FBW_MAX, BANDPASS_LUMPED_MODEL_CAUTION_FBW)
        if fbw > limit
    ]
    for places in range(1, 10):
        text = f"{fbw * 100:.{places}f}"
        if all(float(text) > limit for limit in limits):
            return f"{text}%"
    return f"{fbw * 100!r}%"


def fbw_untested_warning(fbw: float, *, preset: bool = False) -> str:
    """Caution for a fractional bandwidth above the range the Top-C design was tested for.

    Above that range the -3 dB edges are still placed and independently verified (a
    design whose edges miss is rejected), but the passband shape is not checked. A band
    preset places the crossings of its passband limit on the mask instead.
    """
    placed = (
        "The passband edges are still placed to keep the band's mask inside"
        if preset
        else "The -3 dB edges still match your request"
    )
    return (
        f"Fractional bandwidth {_fbw_above_text(fbw)} is above the "
        f"{_percent(BANDPASS_TESTED_FBW_MAX)} this design method was tested up to. "
        f"{placed}, but the passband shape is not checked; check the response plot before "
        "building."
    )


def fbw_tested_hint(fbw: float) -> str:
    """Live hint for a fractional bandwidth inside the tested range, before calculating."""
    return (
        f"Fractional bandwidth {fbw * 100:.1f}% is within the "
        f"{_percent(BANDPASS_TESTED_FBW_MAX)} this design method was tested up to. "
        "The Response check line in the result says whether this design passed."
    )


def fbw_impractical_warning(fbw: float) -> str:
    """Advice for a fractional bandwidth too wide for a coupled-resonator design."""
    return (
        f"Fractional bandwidth {_fbw_above_text(fbw)} is above "
        f"{_percent(BANDPASS_LUMPED_MODEL_CAUTION_FBW)}, where a coupled-resonator design "
        "becomes impractical. Consider a high-pass filter followed by a low-pass filter "
        "instead."
    )


def _get_fbw_warnings(fbw: float, *, preset: bool = False) -> list[str]:
    """Return cautions beyond the tested and coupled-resonator bandwidth ranges."""
    warnings: list[str] = []
    if fbw > BANDPASS_TESTED_FBW_MAX:
        warnings.append(fbw_untested_warning(fbw, preset=preset))
    if fbw > BANDPASS_LUMPED_MODEL_CAUTION_FBW:
        warnings.append(fbw_impractical_warning(fbw))
    return warnings
