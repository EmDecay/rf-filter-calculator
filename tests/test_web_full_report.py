"""The web result: the summary first, then the full report in a collapsed section.

A table result shows the summary in its output frame and, after the plot and before the
downloads, a closed "Full report" section holding what ``filter-calc --detail full`` prints.
Both texts come from one design in one request and equal the CLI's at their level. Every
other format has one level, so no section.
"""

from __future__ import annotations

from html.parser import HTMLParser

import pytest

pytest.importorskip("fastapi")

import filter_lib.web.routes_design as routes_design  # noqa: E402
from filter_lib.design import FULL_REPORT_LABEL  # noqa: E402
from tests.cli_parity_helpers import cli_stdout  # noqa: E402
from tests.web_helpers import HTMX, full_report_text, output_text, web_client  # noqa: E402

FULL_REPORT_ID = "full-report-text"
_LOWPASS = {
    "filter_type": "butterworth",
    "topology": "pi",
    "frequency": "10MHz",
    "components": "3",
    "eseries": "E24",
}
_LOWPASS_DESIGN = ("lp", "bw", "pi", "10MHz", "-n", "3")
# The form always sends its E-series; the CLI refuses ``-e`` where it has no effect (raw
# units, values only), as the page leaves it unused there.
_LOWPASS_ARGV = (*_LOWPASS_DESIGN, "-e", "E24")
_BANDPASS = {
    "filter_type": "butterworth",
    "frequency": "14.175MHz",
    "bandwidth": "350kHz",
    "resonators": "3",
    "eseries": "E24",
}
_BANDPASS_ARGV = ("bp", "bw", "top", "-f", "14.175MHz", "-b", "350kHz", "-n", "3", "-e", "E24")
_BUILD = {"sim_build": "on", "build_grid_points": "51", "build_sample_count": "2"}
_BUILD_FLAGS = ("--sim-build", "--analysis-points", "51", "--sample-count", "2")

# (id, category, form, CLI arguments of the same table)
TABLES = [
    ("lowpass", "lowpass", _LOWPASS, _LOWPASS_ARGV),
    ("lowpass-build", "lowpass", {**_LOWPASS, **_BUILD}, (*_LOWPASS_ARGV, *_BUILD_FLAGS)),
    ("bandpass-plot", "bandpass", {**_BANDPASS, "plot": "on"}, (*_BANDPASS_ARGV, "--plot")),
    (
        "bandpass-build-full-suggestions",
        "bandpass",
        {**_BANDPASS, **_BUILD, "inductor_suggestions": "full"},
        (*_BANDPASS_ARGV, *_BUILD_FLAGS, "--inductor-suggestions", "full"),
    ),
    ("lowpass-raw", "lowpass", {**_LOWPASS, "raw": "on"}, (*_LOWPASS_DESIGN, "--raw")),
]


@pytest.fixture(scope="module")
def client():
    with web_client() as test_client:
        yield test_client


@pytest.fixture
def design_calls(monkeypatch):
    """Count the designs each request runs."""
    calls = []
    original = routes_design.design

    def counted(*args, **kwargs):
        calls.append(args)
        return original(*args, **kwargs)

    monkeypatch.setattr(routes_design, "design", counted)
    return calls


class _Tree(HTMLParser):
    """Record each element's id, class, attributes and the tags it sits inside."""

    _VOID = {"input", "br", "img", "meta", "link", "hr", "source", "wbr", "col", "area"}

    def __init__(self, page: str) -> None:
        super().__init__()
        self._open: list[str] = []
        self.elements: list[tuple[str, dict, tuple[str, ...]]] = []
        self.feed(page)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs), tuple(self._open)))
        if tag not in self._VOID:
            self._open.append(tag)

    def handle_endtag(self, tag):
        if tag in self._open:
            while self._open.pop() != tag:
                pass

    def find(self, tag: str, **attrs) -> list[tuple[dict, tuple[str, ...]]]:
        return [
            (found, inside)
            for name, found, inside in self.elements
            if name == tag and all(found.get(key) == value for key, value in attrs.items())
        ]


def _post(client, category: str, form: dict, htmx: bool):
    response = client.post(f"/design/{category}", data=form, headers=HTMX if htmx else {})
    assert response.status_code == 200, response.text[:500]
    return response.text


@pytest.mark.parametrize("htmx", [True, False], ids=["htmx", "form-post"])
@pytest.mark.parametrize(
    ("category", "form", "argv"), [t[1:] for t in TABLES], ids=[t[0] for t in TABLES]
)
def test_both_texts_equal_the_cli_at_their_level(
    monkeypatch, capsys, client, design_calls, category, form, argv, htmx
):
    page = _post(client, category, form, htmx)

    assert len(design_calls) == 1
    assert output_text(page) + "\n" == cli_stdout(monkeypatch, capsys, *argv)
    assert full_report_text(page) + "\n" == cli_stdout(
        monkeypatch, capsys, *argv, "--detail", "full"
    )


@pytest.mark.parametrize("htmx", [True, False], ids=["htmx", "form-post"])
def test_the_section_is_closed_outside_both_forms_before_the_downloads(client, htmx):
    page = _post(client, "lowpass", _LOWPASS, htmx)
    tree = _Tree(page)

    ((details, inside),) = tree.find("details", **{"class": "report"})
    assert "open" not in details
    assert "form" not in inside
    ((pre, pre_inside),) = tree.find("pre", id=FULL_REPORT_ID)
    assert pre_inside[-1] == "details"
    assert pre["tabindex"] == "0"
    assert pre["aria-label"] == FULL_REPORT_LABEL
    ((copy, _),) = tree.find("button", **{"data-copy": FULL_REPORT_ID})
    assert copy["type"] == "button"
    assert f">{FULL_REPORT_LABEL}</summary>" in page
    assert "Exactly what filter-calc --detail full prints" in page
    # One result: one set of saved inputs and one set of downloads, after the section.
    assert len(tree.find("form", id="result-inputs")) == 1
    assert sum("data-download" in found for _, found, _ in tree.elements) == 6
    assert page.index('class="report"') < page.index('id="result-inputs"')
    assert page.index('id="output-text"') < page.index('class="report"')


def test_the_section_follows_the_plot(client):
    page = _post(client, "lowpass", {**_LOWPASS, "svg_plot": "on"}, True)

    assert page.index('class="plot"') < page.index('class="report"')


@pytest.mark.parametrize(
    ("output_format", "flags"),
    [("json", ("--format", "json")), ("csv", ("--format", "csv")), ("quiet", ("-q",))],
)
def test_other_formats_have_no_full_report(
    monkeypatch, capsys, client, design_calls, output_format, flags
):
    argv = (*(_LOWPASS_DESIGN if output_format == "quiet" else _LOWPASS_ARGV), *flags)
    page = _post(client, "lowpass", {**_LOWPASS, "output_format": output_format}, True)

    assert len(design_calls) == 1
    assert output_text(page) + "\n" == cli_stdout(monkeypatch, capsys, *argv)
    assert FULL_REPORT_ID not in page
    assert 'class="report"' not in page
