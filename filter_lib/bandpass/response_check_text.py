"""The response check's texts: one per check, each built from that check's own measurement.

A failed check names its measured figure and its limit; a check that passed is never given as
a reason. Above the tested range the passband shape is "Not checked", on its own line, apart
from any failure.
"""

from typing import Any

from .design_constants import (
    BANDPASS_TESTED_FBW_MAX,
    CHEBYSHEV_RIPPLE_ALLOWANCE_DB,
    EDGE_ERROR_LIMIT_REL,
    PASSBAND_SHAPE_ERROR_LIMIT_DB,
    STOPBAND_SAMPLE_ERROR_LIMIT_DB,
)
from .response_verification import (
    NEAR_STOPBAND,
    OUTER_EDGES,
    OUTSIDE_TESTED_RANGE,
    PASSBAND_SHAPE,
    RIPPLE,
    SINGLE_PASSBAND,
)

SINGLE_PASSBAND_TEXT = (
    "single passband not confirmed: the response is above -3 dB in {count} separate ranges"
)
OUTER_EDGES_TEXT = (
    "outer -3 dB edges not confirmed: {error}% from the calculated edges (limit {limit}%)"
)
PASSBAND_SHAPE_TEXT = "passband shape not confirmed: shape error {error} dB (limit {limit} dB)"
RIPPLE_TEXT = (
    "passband ripple not confirmed: ripple {ripple} dB (limit {limit} dB, the requested "
    "{requested} dB plus {allowance} dB)"
)
NEAR_STOPBAND_TEXT = (
    "response just outside the passband not confirmed: {error} dB from the ideal response "
    "(limit {limit} dB)"
)
SHAPE_NOT_CHECKED_TEXT = (
    "Not checked: passband shape. The bandwidth is wider than the range the calculator has "
    f"validated ({BANDPASS_TESTED_FBW_MAX * 100:g}%)."
)


def _exact_text(number: float) -> str:
    """A number as entered or calculated, without rounding it (0.1211117, not 0.121112)."""
    return f"{number:.15g}"


def _limit_text(limit: float) -> str:
    """A limit with two decimals (0.30), or in full when two would round it."""
    text = f"{limit:.2f}"
    if abs(float(text) - limit) <= 1e-12 * max(1.0, abs(limit)):
        return text
    return _exact_text(limit)


def _beyond(value: float, limit: float) -> tuple[str, str]:
    """A measured value and its limit, the value with enough decimals to read above it.

    When the short limit cannot be exceeded (a value just above a limit that two decimals
    round up), the limit is printed in full as well.
    """
    for limit_text in dict.fromkeys((_limit_text(limit), _exact_text(limit), repr(limit))):
        for places in range(2, 18):
            value_text = f"{value:.{places}f}"
            if float(value_text) > float(limit_text):
                return value_text, limit_text
    return repr(value), repr(limit)


def failed_check_text(check: str, validation: dict[str, Any], ripple_db: float | None) -> str:
    """The text of one failed check, from the validation record's own measurement of it."""
    if check == SINGLE_PASSBAND:
        return SINGLE_PASSBAND_TEXT.format(count=validation["connected_region_count"])
    if check == OUTER_EDGES:
        error = max(
            abs(validation["outer_lower_edge_error_rel"]),
            abs(validation["outer_upper_edge_error_rel"]),
        )
        shown, limit = _beyond(error * 100.0, EDGE_ERROR_LIMIT_REL * 100.0)
        return OUTER_EDGES_TEXT.format(error=shown, limit=limit)
    if check == PASSBAND_SHAPE:
        shown, limit = _beyond(
            validation["max_passband_shape_error_db"], PASSBAND_SHAPE_ERROR_LIMIT_DB
        )
        return PASSBAND_SHAPE_TEXT.format(error=shown, limit=limit)
    if check == RIPPLE:
        assert ripple_db is not None, "only a Chebyshev design has a ripple check"
        shown, limit = _beyond(
            validation["measured_passband_variation_db"], ripple_db + CHEBYSHEV_RIPPLE_ALLOWANCE_DB
        )
        return RIPPLE_TEXT.format(
            ripple=shown,
            limit=limit,
            requested=_exact_text(ripple_db),
            allowance=f"{CHEBYSHEV_RIPPLE_ALLOWANCE_DB:g}",
        )
    if check == NEAR_STOPBAND:
        shown, limit = _beyond(
            validation["max_stopband_sample_error_db"], STOPBAND_SAMPLE_ERROR_LIMIT_DB
        )
        return NEAR_STOPBAND_TEXT.format(error=shown, limit=limit)
    raise ValueError(f"unknown response check {check!r}")


def failed_check_texts(validation: dict[str, Any], ripple_db: float | None) -> list[str]:
    """Each failed check's text, in the order the checks are listed."""
    return [
        failed_check_text(check, validation, ripple_db) for check in validation["failed_checks"]
    ]


def capitalized(text: str) -> str:
    """A check's text as the start of a line or sentence."""
    return text[:1].upper() + text[1:]


def response_check_findings(result: dict[str, Any]) -> list[str]:
    """What a response check that did not pass found, one finding per line.

    Above the tested range the "Not checked" line comes first; each failed check follows on
    its own line. Empty for a validated design.
    """
    findings = []
    if result.get("response_validation_status") == OUTSIDE_TESTED_RANGE:
        findings.append(SHAPE_NOT_CHECKED_TEXT)
    texts = failed_check_texts(result["synthesis_validation"], result.get("ripple_db"))
    findings.extend(capitalized(text) for text in texts)
    return findings
