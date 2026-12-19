"""The wizard offers the web form's options with the same labels, order, and defaults.

The web templates are the reference for wording; these tests read them as text, so a
label changed on one surface only fails here. A template that shows a shared label as
``labels.<key>`` is resolved through ``filter_lib/web/app.py``, also read as text.
Defaults are compared with the web's ``form_defaults`` (which needs no web extra to
import).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from filter_lib.design import (
    coupler_option_inputs,
    end_coupling_option_inputs,
    inductor_option_inputs,
    inductor_q_option_inputs,
    q_reference_frequency,
    render_options,
)
from filter_lib.design.render_options import BUILD_INDUCTOR_Q_LABEL, BUILD_OPTION_LABEL
from filter_lib.shared import q_labels
from filter_lib.wizard.build_options import (
    BUILD_FIELDS,
    build_field_values,
)
from filter_lib.wizard.design_field_validation import CUTOFF_LABELS
from filter_lib.wizard.screens.bandpass import (
    BANDWIDTH_EXAMPLE,
    CENTER_EXAMPLE,
    END_COUPLING_CHOICES_SHOWN,
    END_COUPLING_HELP,
    END_COUPLING_LABEL,
    F_HIGH_EXAMPLE,
    F_LOW_EXAMPLE,
    RESONATOR_Q_NOTE,
    BandpassScreen,
)
from filter_lib.wizard.screens.output_options import (
    BANDPASS_SECTION,
    BUILD_INDUCTOR_CHOICES,
    BUILD_INDUCTORS_HELP,
    BUILD_INDUCTORS_LABEL,
    COUPLER_CHOICES,
    COUPLER_PARTS_HELP,
    COUPLER_PARTS_LABEL,
    ESERIES_CHOICES,
    FOCUS_FLOW,
    FORMAT_CHOICES,
    INDUCTOR_CHOICES,
    INDUCTOR_DETAIL_HELP,
    INDUCTOR_DETAIL_LABEL,
    INDUCTOR_Q_MODE_CHOICES_SHOWN,
    INDUCTOR_Q_MODE_HELP,
    INDUCTOR_Q_MODE_LABEL,
    RAW_UNITS_HELP,
    RAW_UNITS_LABEL,
    SUB_PF_HELP,
    TEXT_PLOT_HELP,
    TEXT_PLOT_LABEL,
)
from filter_lib.wizard.state import FilterState

WEB = Path(__file__).resolve().parents[1] / "filter_lib" / "web"
TEMPLATES = WEB / "templates" / "partials"


def _template(name: str) -> str:
    return (TEMPLATES / name).read_text(encoding="utf-8")


# The shared modules whose constants the ``labels.<key>`` entries these tests resolve name.
_LABEL_MODULES = (
    q_labels,
    inductor_option_inputs,
    inductor_q_option_inputs,
    coupler_option_inputs,
    end_coupling_option_inputs,
    q_reference_frequency,
    render_options,
)


def _web_label(key: str):
    """``labels.<key>`` in the templates, as ``create_app`` sets it in ``app.py``.

    The entries these tests resolve name constants of the shared ``filter_lib.design``
    modules in ``_LABEL_MODULES``, which the wizard also imports. A module may re-export
    another's constant (``inductor_q_option_inputs`` uses the "Inductor Q" label); it is
    then the same object.
    """
    entry = re.search(rf'^\s*"{key}": (\w+),$', (WEB / "app.py").read_text("utf-8"), re.M)
    assert entry, key
    values = [
        getattr(module, entry.group(1))
        for module in _LABEL_MODULES
        if hasattr(module, entry.group(1))
    ]
    assert values and all(value is values[0] for value in values), key
    return values[0]


def _segmented_choices(template: str, name: str) -> list[tuple[str, str]]:
    """The ``(value, label)`` pairs of a ``segmented("<name>", ...)`` call, in order.

    The choices are a literal list or a ``labels.<key>`` entry.
    """
    call = re.search(
        rf'segmented\("{name}", (?:"[^"]*"|labels\.\w+), (\[.*?\]|labels\.\w+)', template, re.S
    )
    assert call, name
    choices = call.group(1)
    if choices.startswith("labels."):
        return [tuple(pair) for pair in _web_label(choices.removeprefix("labels."))]
    return re.findall(r'\("([^"]+)", "([^"]+)"\)', choices)


def _wizard_choices(choices) -> list[tuple[str, str]]:
    """The wizard's labels without the description after " - " or the default marker."""
    return [(value, label.split(" - ")[0].removesuffix(" (default)")) for value, label in choices]


@pytest.mark.parametrize(
    "template, name, wizard",
    [
        ("output_options.html", "output_format", FORMAT_CHOICES),
        ("output_options.html", "eseries", ESERIES_CHOICES),
        ("output_options.html", "inductor_suggestions", INDUCTOR_CHOICES),
        ("output_options.html", "coupler_parts", COUPLER_CHOICES),
        ("build_options.html", "build_inductor_q_mode", INDUCTOR_Q_MODE_CHOICES_SHOWN),
        ("build_options.html", "build_inductors", BUILD_INDUCTOR_CHOICES),
        ("bandpass_fields.html", "end_coupling", END_COUPLING_CHOICES_SHOWN),
    ],
)
def test_output_choices_have_the_web_values_labels_and_order(template, name, wizard):
    web = _segmented_choices(_template(template), name)

    assert _wizard_choices(wizard) == web


@pytest.mark.parametrize(
    "template, name, label, help_text",
    [
        (
            "output_options.html",
            "inductor_suggestions",
            INDUCTOR_DETAIL_LABEL,
            INDUCTOR_DETAIL_HELP,
        ),
        (
            "build_options.html",
            "build_inductor_q_mode",
            INDUCTOR_Q_MODE_LABEL,
            INDUCTOR_Q_MODE_HELP,
        ),
        ("build_options.html", "build_inductors", BUILD_INDUCTORS_LABEL, BUILD_INDUCTORS_HELP),
        ("output_options.html", "coupler_parts", COUPLER_PARTS_LABEL, COUPLER_PARTS_HELP),
        ("bandpass_fields.html", "end_coupling", END_COUPLING_LABEL, END_COUPLING_HELP),
    ],
)
def test_shared_choice_controls_have_the_web_label_and_help(template, name, label, help_text):
    text = _template(template)
    call = re.search(rf'segmented\("{name}", labels\.(\w+), ', text)

    assert call, name
    key = call.group(1)
    assert _web_label(key) == label
    assert f"{{{{ labels.{key}_help }}}}" in text
    assert _web_label(f"{key}_help") == help_text


@pytest.mark.parametrize(
    ("help_text", "choices"),
    [
        (COUPLER_PARTS_HELP, COUPLER_CHOICES),
        (END_COUPLING_HELP, END_COUPLING_CHOICES_SHOWN),
    ],
    ids=["coupler-parts", "end-coupling"],
)
def test_each_choice_is_explained_and_the_adjustable_one_points_to_the_alignment_guide(
    help_text, choices
):
    """The wizard and web help names every choice, and the adjustable one says where the
    alignment guide is, as the CLI help does."""
    from filter_lib.shared.coupling_tuning import ALIGNMENT_GUIDE

    for value, label in choices:
        if value != "auto":
            assert label in help_text, label
    assert ALIGNMENT_GUIDE in help_text


def test_inductor_q_from_follows_the_inductor_q_field_on_both_interfaces():
    """The CLI's one --inductor-q option is the number field and, right after it, the
    choice of where the Q comes from; the choice names the field by its shared label."""
    template = _template("build_options.html")
    number = template.index('text_field("build_inductor_q", labels.build_inductor_q,')
    control = template.index('segmented("build_inductor_q_mode"')

    assert number < control < template.index('text_field("build_capacitor_q"')
    assert _web_label("build_inductor_q") is BUILD_INDUCTOR_Q_LABEL
    assert f'"{BUILD_INDUCTOR_Q_LABEL}"' in dict(INDUCTOR_Q_MODE_CHOICES_SHOWN)["entered"]
    flow = list(FOCUS_FLOW)
    assert flow[flow.index("#build-inductor-q") + 1] == "#build-inductor-q-mode"
    assert flow[flow.index("#build-inductor-q-mode") + 1] == "#build-capacitor-q"


def test_coupler_parts_follow_the_stray_field_for_bandpass_only_on_both_interfaces():
    """The web shows the choice only on the band-pass form; the wizard only for band-pass."""
    template = _template("output_options.html")
    stray = template.index('text_field("stray_capacitance"')
    guard = template.index('{% if category == "bandpass" %}')
    control = template.index('segmented("coupler_parts"')

    assert stray < guard < control < template.index("{% endif %}", control)
    assert template.index("{% endif %}", control) < template.index('"inductor_suggestions"')
    flow = list(FOCUS_FLOW)
    assert flow[flow.index("#stray-capacitance") + 1] == "#coupler-parts"
    assert flow[flow.index("#coupler-parts") + 1] == "#inductor-detail"
    assert BANDPASS_SECTION == {"#coupler-parts"}


def test_end_coupling_follows_the_impedance_for_bandpass_only_on_both_interfaces():
    """A design input: the band-pass design fields show it after the source and load
    impedance it connects, before the optional resonator section, on both interfaces."""
    from filter_lib.wizard.screens.ladder import LadderScreen

    template = _template("bandpass_fields.html")
    impedance = template.index('text_field("impedance"')
    control = template.index('segmented("end_coupling"')

    assert impedance < control < template.index("Resonators and losses")
    assert "end_coupling" not in _template("design_form.html")
    flow = list(BandpassScreen.FOCUS_FLOW)
    assert flow[flow.index("impedance") + 1] == "end-coupling"
    assert flow[flow.index("end-coupling") + 1] == "resonator-impedance"
    assert "end-coupling" not in LadderScreen.FOCUS_FLOW


def test_band_choice_has_the_web_labels():
    web = _segmented_choices(_template("bandpass_fields.html"), "band_spec")

    assert web == [("center", "Center and width"), ("edges", "Band edges")]


@pytest.mark.parametrize("template", ["design_form.html", "bandpass_fields.html"])
def test_the_band_preset_choice_is_the_shared_label_choices_and_help(template):
    """Both interfaces show ``shared/band_presets``' label, "Custom" first, and its help."""
    from filter_lib.shared import band_presets
    from filter_lib.wizard.screens import bandpass, ladder

    app = (WEB / "app.py").read_text("utf-8")
    assert (
        'select_field("band", labels.band_preset, labels.band_preset_choices, '
        "help=labels.band_preset_help)"
    ) in _template(template)
    for key, name in (
        ("band_preset", "BAND_PRESET_LABEL"),
        ("band_preset_choices", "band_choices()"),
        ("band_preset_help", "BAND_OPTION_HELP"),
    ):
        assert re.search(rf'^\s*"{key}": {re.escape(name)},$', app, re.M), key
    for screen in (ladder, bandpass):
        assert screen.band_choices is band_presets.band_choices
        assert screen.BAND_PRESET_LABEL == band_presets.BAND_PRESET_LABEL
        assert screen.BAND_OPTION_HELP == band_presets.BAND_OPTION_HELP
        assert screen.CUSTOM_BAND_VALUE == band_presets.band_choices()[0][0]


def test_the_sub_pf_switch_has_the_shared_help_on_both_interfaces():
    """The web form shows the one help text the wizard shows (``capacitor_policy_inputs``)."""
    from filter_lib.design import capacitor_policy_inputs

    app = (WEB / "app.py").read_text("utf-8")
    assert "labels.allow_sub_pf_help" in _template("output_options.html")
    assert re.search(r'^\s*"allow_sub_pf_help": SUB_PF_HELP,$', app, re.M)
    assert SUB_PF_HELP is capacitor_policy_inputs.SUB_PF_HELP


@pytest.mark.parametrize(
    "text",
    [
        TEXT_PLOT_LABEL,
        TEXT_PLOT_HELP,
        RAW_UNITS_LABEL,
        RAW_UNITS_HELP,
        '"Standard capacitor values"',
    ],
)
def test_output_labels_and_help_are_the_web_text(text):
    assert text in _template("output_options.html")


def _template_label(label: str) -> str:
    """A ``text_field`` label: a literal, or a ``labels.<key>`` shared constant."""
    if label.startswith("labels."):
        return _web_label(label.removeprefix("labels."))
    return label.strip('"')


def test_build_fields_have_the_web_labels_help_and_order():
    template = _template("build_options.html")
    web = re.findall(r'text_field\("(build_\w+)", ([^,]+), help="([^"]*)"', template)
    web_names = [name for name, _label, _help_text in web]
    web_labels = [_template_label(label) for _name, label, _help_text in web]
    web_help = {name: help_text for name, _label, help_text in web}
    expected_web_names = [
        "build_inductor_tolerance_pct",
        *(field.input_id.replace("-", "_") for field in BUILD_FIELDS[1:]),
    ]
    wizard_help = {
        name: field.help for name, field in zip(expected_web_names, BUILD_FIELDS, strict=True)
    }

    assert web_names == expected_web_names
    assert web_labels == [field.label for field in BUILD_FIELDS]
    assert {
        name: help_text
        for name, help_text in web_help.items()
        if name not in {"build_sample_count", "build_grid_points"}
    } == {
        name: help_text
        for name, help_text in wizard_help.items()
        if name not in {"build_sample_count", "build_grid_points"}
    }

    sample_intro = "Random part values within tolerance, added to the fixed tolerance cases."
    assert sample_intro in wizard_help["build_sample_count"]
    assert sample_intro in web_help["build_sample_count"]
    assert "0 to 10000; blank = 0." in wizard_help["build_sample_count"]
    assert "0 to 1,000; blank = 0." in web_help["build_sample_count"]

    grid_intro = "Points in the simulated frequency sweep"
    grid_detail = "refined automatically between points. Blank = 601."
    assert grid_intro in wizard_help["build_grid_points"]
    assert grid_intro in web_help["build_grid_points"]
    assert "51 to 5001" in wizard_help["build_grid_points"]
    assert "51 to 2,001" in web_help["build_grid_points"]
    assert grid_detail in wizard_help["build_grid_points"]
    assert grid_detail in web_help["build_grid_points"]

    assert "times the frequency points cannot exceed 500,000" in web_help["build_sample_count"]
    assert "times these points cannot exceed 500,000" in web_help["build_grid_points"]
    assert BUILD_OPTION_LABEL in template


def test_resonator_q_note_is_the_web_text():
    assert RESONATOR_Q_NOTE in _template("bandpass_fields.html")


@pytest.mark.parametrize("category", ["lowpass", "highpass", "bandpass"])
def test_defaults_are_the_web_form_defaults(category):
    from filter_lib.web.form_parsing import form_defaults

    web = form_defaults(category)
    state = FilterState()

    assert state.filter_type == web["filter_type"]
    assert f"{state.impedance:g}" == web["impedance"]
    assert f"{state.ripple_db:g}" == web["ripple"]
    assert state.eseries == web["eseries"]
    assert state.inductor_detail == web["inductor_suggestions"]
    assert state.output_format == web["output_format"]
    # Text plot unticked (CLI default); the build simulation off; build inductors Auto.
    assert state.show_plot is ("plot" in web)
    assert state.build_analysis_enabled is ("sim_build" in web)
    assert state.build_inductors == web["build_inductors"]
    # "Inductor Q from": the "Inductor Q" field, as without --inductor-q stated.
    assert state.build_inductor_q_mode == web["build_inductor_q_mode"] == "entered"
    # "Custom": no band preset.
    assert state.band is None and web["band"] == "custom"
    # Coupler parts and end coupling Auto; only the band-pass form has the choices.
    if category == "bandpass":
        assert state.coupler_parts == web["coupler_parts"]
        assert state.end_coupling == web["end_coupling"]
    else:
        assert "coupler_parts" not in web
        assert "end_coupling" not in web
    count = web["resonators" if category == "bandpass" else "components"]
    assert str(state.order) == count
    # Build fields are pre-filled with the CLI defaults, as on the web (D10).
    values = build_field_values(state)
    for name, value in web.items():
        if name.startswith("build_") and name not in {"build_inductors", "build_inductor_q_mode"}:
            input_id = name.replace("_pct", "").replace("_", "-")
            assert values[input_id] == value, name


def test_band_and_cutoff_examples_are_the_web_examples():
    from filter_lib.web.form_parsing import EXAMPLE_FIELDS

    bandpass = EXAMPLE_FIELDS["bandpass"]
    assert (CENTER_EXAMPLE, BANDWIDTH_EXAMPLE) == (bandpass["frequency"], bandpass["bandwidth"])
    assert (F_LOW_EXAMPLE, F_HIGH_EXAMPLE) == (bandpass["f_low"], bandpass["f_high"])
    for category in ("lowpass", "highpass"):
        assert f"blank = {EXAMPLE_FIELDS[category]['frequency']}" in CUTOFF_LABELS[False]
