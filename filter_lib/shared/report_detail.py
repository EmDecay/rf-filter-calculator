"""How much the table shows: the short build summary or the full report.

``design.render_options`` re-exports these for every surface (``RenderOptions.detail``); they
live here so the CLI parser and validators in ``shared`` can name them without importing the
design layer. JSON, CSV, values only, SPICE and response data are the same at both levels.
"""

SUMMARY = "summary"
FULL = "full"
DETAILS = (SUMMARY, FULL)
# The one default every surface reads, so one change moves all of them.
DEFAULT_DETAIL = SUMMARY
DETAIL_FLAG = "--detail"
# The wizard and web name the full report with this label (the CLI with ``--detail full``).
FULL_REPORT_LABEL = "Full report"
# The wizard's button and key lead back to the summary with this label.
SUMMARY_LABEL = "Summary"
DETAIL_HELP = (
    "How much the table shows: summary (the design, its verdict, the topology and every part "
    "to use) or full (the whole report, which adds every check, assumption, rule and part "
    f"detail behind them). Table output only (default: {DEFAULT_DETAIL})"
)
