"""Limits and tolerances shared by bandpass synthesis and response checks."""

import math

# The tested range: up to this fractional bandwidth each design's own response-check gates
# decide whether it is validated; above it the passband shape is not checked.
BANDPASS_TESTED_FBW_MAX = 0.25
BANDPASS_LUMPED_MODEL_CAUTION_FBW = 0.40

CALIBRATION_POINTS = 401
VALIDATION_POINTS = 2001
# A band preset's calculated -3 dB edges are refined from a sweep of this many points.
LANDMARK_POINTS = 201
CALIBRATION_TOLERANCE = 2e-5
# A band preset's crossings sit on the mask edges, where the containment check allows only
# 0.001 dB: on the steepest skirt (a 0.5% band at nine resonators) 1e-9 in log frequency is
# about 1e-5 dB.
PRESET_CALIBRATION_TOLERANCE = 1e-9
# The finer derivative step of a preset calibration's one retry (the standard step is 1e-3).
PRESET_RETRY_FINITE_STEP = 1e-5
CALIBRATION_MAX_ITERATIONS = 12

EDGE_ERROR_LIMIT_REL = 1e-3
PASSBAND_SHAPE_ERROR_LIMIT_DB = 0.30
CHEBYSHEV_RIPPLE_ALLOWANCE_DB = 0.20
STOPBAND_SAMPLE_ERROR_LIMIT_DB = 8.0
THREE_DB_DOWN = 10.0 * math.log10(2.0)

# A tapped end supplies this fraction of its end node's capacitance (the divider rule's phi,
# spec section 7 and its open question 1).
TAP_FRACTION = 0.5
