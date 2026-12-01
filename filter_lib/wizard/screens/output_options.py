"""Output options screen: the web form's Output and Build simulation sections.

Fields, labels, defaults, and order follow the web form. A control the shared rule
(``filter_lib.design.option_applicability``) says cannot apply to the chosen output is
disabled live, with the rule's one-line reason under it; the result then leaves it out,
as the CLI does without the flag. Its visible value is kept for the saved files that can
use it (see ``FilterState``). Build fields the result does not use (the build unticked or
disabled) are not checked here; a saved JSON that uses them reports any problem. "Coupler
parts" shows only for a band-pass design, as on the web: only band-pass filters have
couplers between resonators.
"""

from __future__ import annotations

from textual import on
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import Screen
from textual.widgets import Button, Checkbox, Footer, Input, RadioButton, RadioSet, Static

from ...design.capacitor_policy_inputs import (
    CAPACITOR_GRADE_LABEL,
    GRADE_CHOICES,
    GRADE_HELP,
    STRAY_FIELD_HELP,
    STRAY_FIELD_LABEL,
    SUB_PF_HELP,
    TOLERANCE_FIELD_HELP,
    TOLERANCE_FIELD_LABEL,
    parse_stray_field,
    parse_tolerance_field,
)
from ...design.coupler_option_inputs import (
    COUPLER_PARTS_HELP,
    COUPLER_PARTS_LABEL,
    COUPLER_PARTS_OPTION_CHOICES,
)
from ...design.inductor_option_inputs import (
    BUILD_INDUCTORS_CHOICES,
    BUILD_INDUCTORS_HELP,
    BUILD_INDUCTORS_LABEL,
    INDUCTOR_DETAIL_HELP,
    INDUCTOR_DETAIL_LABEL,
)
from ...design.inductor_q_option_inputs import (
    DEFAULT_INDUCTOR_Q_MODE,
    INDUCTOR_Q_MODE_CHOICES,
    INDUCTOR_Q_MODE_HELP,
    INDUCTOR_Q_MODE_LABEL,
    INDUCTOR_Q_MODE_VALUES,
)
from ...design.option_applicability import (
    ALLOW_SUB_PF,
    BUILD,
    BUILD_INDUCTORS,
    CAPACITOR_GRADE,
    CAPACITOR_TOLERANCE,
    COUPLER_PARTS,
    ESERIES,
    INDUCTOR_DETAIL,
    LOSS_Q,
    RAW_UNITS,
    STRAY_CAPACITANCE,
    TEXT_PLOT,
)
from ...design.render_options import (
    BUILD_OPTION_LABEL,
    ESERIES_OPTION_LABEL,
    FORMAT_OPTION_LABEL,
    RAW_UNITS_LABEL,
)
from ...shared.cli_aliases import DEFAULT_ESERIES
from ...shared.coupler_tee import COUPLER_PARTS_CHOICES as COUPLER_PARTS_VALUES
from ...shared.coupler_tee import DEFAULT_COUPLER_PARTS
from ...shared.eseries import DEFAULT_STRAY_CAPACITANCE_F, SUB_PF_OPTION_LABEL
from ...shared.inductor_suggestion import BUILD_INDUCTOR_CHOICES as BUILD_INDUCTOR_VALUES
from ...shared.inductor_suggestion import (
    DEFAULT_BUILD_INDUCTORS,
    DEFAULT_INDUCTOR_DETAIL,
    INDUCTOR_DETAILS,
    INDUCTOR_KINDS,
)
from ..build_options import (
    BUILD_FIELDS,
    BUILD_INPUT_FLOW,
    BUILD_OPTION_HELP,
    BUILD_OPTION_PREFIX,
    INDUCTOR_Q_INPUT,
    INDUCTOR_Q_MODE_INPUT,
    BuildOptionError,
    BuildOptionValues,
    apply_build_config,
    build_field_values,
    parse_build_config,
)
from ..radio_button_helpers import EnabledRadioSet, get_selected_radio
from ..state import FilterState

# (value, label) per choice, in the web form's order.
FORMAT_CHOICES = (
    ("table", "Table - formatted for reading"),
    ("quiet", "Values only - calculated values, no table"),
    ("json", "JSON - machine readable"),
    ("csv", "CSV - spreadsheet compatible"),
)
ESERIES_CHOICES = (
    ("E12", "E12 - 12 standard values per decade"),
    ("E24", "E24 - 24 standard values per decade (default)"),
    ("E96", "E96 - 96 standard values per decade"),
    ("none", "None - show calculated values only"),
)
INDUCTOR_CHOICES = (
    ("best", "Best, detailed - the part the build uses, with its details (default)"),
    ("full", "Up to 3 per kind, detailed - and why a kind has none"),
    ("compact", "Best, one line"),
    ("none", "None - no inductor suggestions in any output"),
)


def _default_marked(
    choices: tuple[tuple[str, str], ...], default: str
) -> tuple[tuple[str, str], ...]:
    """The web's ``(value, label)`` choices with the CLI default marked "(default)"."""
    return tuple(
        (value, f"{label} (default)" if value == default else label) for value, label in choices
    )


# The web's labels; Auto is the default of both, as in the CLI.
BUILD_INDUCTOR_CHOICES = _default_marked(BUILD_INDUCTORS_CHOICES, DEFAULT_BUILD_INDUCTORS)
# "Inductor Q from": the "Inductor Q" field by default, as without --inductor-q stated.
INDUCTOR_Q_MODE_CHOICES_SHOWN = _default_marked(INDUCTOR_Q_MODE_CHOICES, DEFAULT_INDUCTOR_Q_MODE)
INDUCTOR_Q_MODE_PREFIX = f"{INDUCTOR_Q_MODE_INPUT}-"
COUPLER_CHOICES = _default_marked(COUPLER_PARTS_OPTION_CHOICES, DEFAULT_COUPLER_PARTS)
RESPONSE_CHOICES = (
    ("no-export", None, "None"),
    ("export-json", "json", "JSON - also saved when you export the results"),
    ("export-csv", "csv", "CSV - also saved when you export the results"),
)
TEXT_PLOT_LABEL = "Text plot in the table"
TEXT_PLOT_HELP = (
    "Adds a text chart of the ideal response and the −3, −10 and −20 dB frequencies to "
    "the table. Table format only."
)
RAW_UNITS_HELP = (
    "Unrounded values in farads and henries (scientific notation) instead of pF and µH. "
    "The table then leaves out the standard capacitor values."
)

# The widgets each option disables; the inductor detail disables only its two table-only
# choices and the build inductors only the three forced kinds.
OPTION_WIDGETS = {
    ESERIES: ("#eseries",),
    ALLOW_SUB_PF: ("#allow-sub-pf",),
    CAPACITOR_GRADE: ("#capacitor-grade",),
    CAPACITOR_TOLERANCE: ("#capacitor-tolerance",),
    STRAY_CAPACITANCE: ("#stray-capacitance",),
    COUPLER_PARTS: ("#coupler-parts",),
    INDUCTOR_DETAIL: ("#inductor-full", "#inductor-compact"),
    TEXT_PLOT: ("#plot",),
    RAW_UNITS: ("#raw",),
    BUILD: ("#build-analysis-enabled",),
    # Only the forced kinds conflict with Inductor suggestions None.
    BUILD_INDUCTORS: tuple(f"#build-inductors-{kind}" for kind in INDUCTOR_KINDS),
}
# The build section's controls in the web form's order: its text fields, with the
# "Inductor Q from" choice right after "Inductor Q", then "Inductors in the build".
_AFTER_INDUCTOR_Q = BUILD_INPUT_FLOW.index(INDUCTOR_Q_INPUT) + 1
BUILD_CHOICES = (f"#{INDUCTOR_Q_MODE_INPUT}", "#build-inductors")
BUILD_CONTROL_FLOW = (
    *(f"#{input_id}" for input_id in BUILD_INPUT_FLOW[:_AFTER_INDUCTOR_Q]),
    BUILD_CHOICES[0],
    *(f"#{input_id}" for input_id in BUILD_INPUT_FLOW[_AFTER_INDUCTOR_Q:]),
    BUILD_CHOICES[1],
)
# Enter moves through the controls in the web form's order, skipping any that are
# disabled or hidden (the build fields show only while the build applies).
FOCUS_FLOW = (
    "#format",
    "#eseries",
    "#allow-sub-pf",
    "#capacitor-grade",
    "#capacitor-tolerance",
    "#stray-capacitance",
    "#coupler-parts",
    "#inductor-detail",
    "#plot",
    "#raw",
    "#export",
    "#build-analysis-enabled",
    *BUILD_CONTROL_FLOW,
    "#results-btn",
)
BUILD_SECTION = frozenset(BUILD_CONTROL_FLOW)
# Controls of the band-pass section, hidden for other designs (only band-pass has couplers).
BANDPASS_SECTION = frozenset({"#coupler-parts"})
# The capacitor text fields advance on Enter like the build fields (Input.Submitted).
POLICY_INPUTS = ("#capacitor-tolerance", "#stray-capacitance")
# Choices advance on Enter (on_key); the build section's choices do too.
ENTER_ADVANCES = (
    frozenset(FOCUS_FLOW) - BUILD_SECTION - set(POLICY_INPUTS) - {"#results-btn"}
) | set(BUILD_CHOICES)


def reason_id(option: str) -> str:
    """The id of the Static that shows why ``option`` is disabled."""
    return f"#reason-{option}"


def _reason(option: str) -> Static:
    static = Static("", id=reason_id(option)[1:], classes="option-reason")
    static.display = False
    return static


def _radio_set(set_id: str, choices, selected: str, prefix: str = "") -> RadioSet:
    return EnabledRadioSet(
        *(
            RadioButton(label, value=value == selected, id=f"{prefix}{value}")
            for value, label in choices
        ),
        id=set_id,
    )


def _selected_value(screen: Screen, set_id: str, prefix: str) -> str:
    """The value of the button selected in a ``_radio_set`` made with ``prefix``."""
    return (get_selected_radio(screen, set_id) or "").removeprefix(prefix)


class OutputOptionsScreen(Screen):
    """Configure the output and the optional build simulation."""

    BINDINGS = [
        ("escape", "back", "Back"),
    ]

    def compose(self) -> ComposeResult:
        state: FilterState = self.app.filter_state
        values = build_field_values(state)
        yield Static("Output options", classes="header")
        yield Static("Enter: next · ↑/↓: choose · Space: tick · Esc: back", classes="nav-hint")
        with VerticalScroll(classes="content"):
            with Vertical(classes="form-section"):
                yield Static("Output", classes="form-section-title")
                yield Static(FORMAT_OPTION_LABEL, classes="field-label")
                yield _radio_set("format", FORMAT_CHOICES, state.shown_format)
                yield _reason(LOSS_Q)

                yield Static(ESERIES_OPTION_LABEL, classes="field-label")
                yield _radio_set("eseries", ESERIES_CHOICES, state.eseries)
                yield _reason(ESERIES)
                yield Checkbox(SUB_PF_OPTION_LABEL, state.allow_sub_pf, id="allow-sub-pf")
                yield Static(SUB_PF_HELP, classes="field-help")
                yield _reason(ALLOW_SUB_PF)

                yield Static(CAPACITOR_GRADE_LABEL, classes="field-label")
                yield _radio_set("capacitor-grade", GRADE_CHOICES, state.capacitor_grade, "grade-")
                yield Static(GRADE_HELP, classes="field-help")
                yield _reason(CAPACITOR_GRADE)
                yield Static(TOLERANCE_FIELD_LABEL, classes="field-label")
                yield Input(state.capacitor_tolerance_text, id="capacitor-tolerance")
                yield Static(TOLERANCE_FIELD_HELP, classes="field-help")
                yield _reason(CAPACITOR_TOLERANCE)
                yield Static(STRAY_FIELD_LABEL, classes="field-label")
                yield Input(state.stray_capacitance_text, id="stray-capacitance")
                yield Static(STRAY_FIELD_HELP, classes="field-help")
                yield _reason(STRAY_CAPACITANCE)
                with Vertical(id="coupler-parts-section") as coupler_section:
                    coupler_section.display = state.category == "bandpass"
                    yield Static(COUPLER_PARTS_LABEL, classes="field-label")
                    yield _radio_set(
                        "coupler-parts", COUPLER_CHOICES, state.coupler_parts, "coupler-"
                    )
                    yield Static(COUPLER_PARTS_HELP, classes="field-help")
                    yield _reason(COUPLER_PARTS)

                yield Static(INDUCTOR_DETAIL_LABEL, classes="field-label")
                yield _radio_set(
                    "inductor-detail", INDUCTOR_CHOICES, state.inductor_detail, "inductor-"
                )
                yield Static(INDUCTOR_DETAIL_HELP, classes="field-help")
                yield _reason(INDUCTOR_DETAIL)

                yield Checkbox(TEXT_PLOT_LABEL, state.show_plot, id="plot")
                yield Static(TEXT_PLOT_HELP, classes="field-help")
                yield _reason(TEXT_PLOT)
                yield Checkbox(RAW_UNITS_LABEL, state.raw_units, id="raw")
                yield Static(RAW_UNITS_HELP, classes="field-help")
                yield _reason(RAW_UNITS)

            with Vertical(classes="form-section"):
                yield Static("Response data file", classes="form-section-title")
                yield EnabledRadioSet(
                    *(
                        RadioButton(label, value=value == state.export_format, id=button_id)
                        for button_id, value, label in RESPONSE_CHOICES
                    ),
                    id="export",
                )

            with Vertical(classes="form-section"):
                yield Static("Build simulation (optional)", classes="form-section-title")
                yield Checkbox(
                    BUILD_OPTION_LABEL, state.build_analysis_enabled, id="build-analysis-enabled"
                )
                yield Static(BUILD_OPTION_HELP, classes="field-help")
                yield _reason(BUILD)
                with Vertical(id="build-analysis-options"):
                    for build_field in BUILD_FIELDS:
                        yield Static(build_field.label, classes="field-label")
                        yield Input(values[build_field.input_id], id=build_field.input_id)
                        yield Static(build_field.help, classes="field-help")
                        if build_field.input_id == INDUCTOR_Q_INPUT:
                            yield Static(INDUCTOR_Q_MODE_LABEL, classes="field-label")
                            yield _radio_set(
                                INDUCTOR_Q_MODE_INPUT,
                                INDUCTOR_Q_MODE_CHOICES_SHOWN,
                                state.build_inductor_q_mode,
                                INDUCTOR_Q_MODE_PREFIX,
                            )
                            yield Static(INDUCTOR_Q_MODE_HELP, classes="field-help")
                    yield Static(BUILD_INDUCTORS_LABEL, classes="field-label")
                    yield _radio_set(
                        "build-inductors",
                        BUILD_INDUCTOR_CHOICES,
                        state.build_inductors,
                        "build-inductors-",
                    )
                    yield Static(BUILD_INDUCTORS_HELP, classes="field-help")
                    yield _reason(BUILD_INDUCTORS)

            with Horizontal(classes="button-row"):
                yield Button("Show results", id="results-btn", variant="primary")
                yield Button("Back", id="back-btn")

        yield Footer()

    def on_mount(self) -> None:
        """Apply the shared rule to the initial choices and focus the first control."""
        for radio_set in self.query(RadioSet):
            # Start the arrow-key highlight on the chosen button, not the first one
            # (Textual highlights the first; the choices here come from the state).
            if radio_set.pressed_index >= 0 and hasattr(radio_set, "_selected"):
                radio_set._selected = radio_set.pressed_index
        self._refresh_options()
        self.query_one("#format", RadioSet).focus()

    # -- Live applicability -------------------------------------------------------

    def _store_choices(self, state: FilterState) -> None:
        """Copy the visible output choices into ``state`` (build fields are parsed later)."""
        output_format = get_selected_radio(self, "format") or "table"
        state.output_format = output_format
        state.quiet = output_format == "quiet"
        state.eseries = get_selected_radio(self, "eseries") or DEFAULT_ESERIES
        state.allow_sub_pf = self.query_one("#allow-sub-pf", Checkbox).value
        grade = _selected_value(self, "capacitor-grade", "grade-")
        state.capacitor_grade = grade if grade == "tight" else "standard"
        state.capacitor_tolerance_text = self.query_one("#capacitor-tolerance", Input).value
        state.stray_capacitance_text = self.query_one("#stray-capacitance", Input).value
        coupler_parts = _selected_value(self, "coupler-parts", "coupler-")
        state.coupler_parts = (
            coupler_parts if coupler_parts in COUPLER_PARTS_VALUES else DEFAULT_COUPLER_PARTS
        )
        detail = _selected_value(self, "inductor-detail", "inductor-")
        state.inductor_detail = detail if detail in INDUCTOR_DETAILS else DEFAULT_INDUCTOR_DETAIL
        state.show_plot = self.query_one("#plot", Checkbox).value
        state.raw_units = self.query_one("#raw", Checkbox).value
        # None (not a string) means "no response-data file".
        export = get_selected_radio(self, "export")
        state.export_format = {"export-json": "json", "export-csv": "csv"}.get(export)
        state.build_analysis_enabled = self.query_one("#build-analysis-enabled", Checkbox).value
        state.build_inductor_q_mode = self._inductor_q_mode()
        build_inductors = _selected_value(self, "build-inductors", "build-inductors-")
        state.build_inductors = (
            build_inductors if build_inductors in BUILD_INDUCTOR_VALUES else DEFAULT_BUILD_INDUCTORS
        )

    def _inductor_q_mode(self) -> str:
        """The "Inductor Q from" choice shown (the default if none is pressed)."""
        mode = _selected_value(self, INDUCTOR_Q_MODE_INPUT, INDUCTOR_Q_MODE_PREFIX)
        return mode if mode in INDUCTOR_Q_MODE_VALUES else DEFAULT_INDUCTOR_Q_MODE

    def _show_reason(self, selector: str, reason: str | None) -> None:
        static = self.query_one(selector, Static)
        static.update(reason or "")
        static.display = reason is not None

    def _refresh_options(self) -> None:
        """Disable each control the shared rule says cannot apply, and say why."""
        state: FilterState = self.app.filter_state
        self._store_choices(state)
        reasons = state.option_reasons()
        for option, selectors in OPTION_WIDGETS.items():
            for selector in selectors:
                self.query_one(selector).disabled = option in reasons
            self._show_reason(reason_id(option), reasons.get(option))
        # Resonator Q is entered on the band-pass screen; say here when it is left out.
        self._show_reason(reason_id(LOSS_Q), reasons.get(LOSS_Q) if state.has_resonator_q else None)
        # As on the web, the build fields show only while the build applies.
        self.query_one("#build-analysis-options").display = (
            state.build_analysis_enabled and BUILD not in reasons
        )

    @on(RadioSet.Changed)
    @on(Checkbox.Changed)
    def _on_choice_changed(self, event) -> None:
        """Re-apply the rule after any choice; reveal the build fields when ticked."""
        self._refresh_options()
        control = getattr(event, "checkbox", None)
        if control is not None and control.id == "build-analysis-enabled" and event.value:
            if self.query_one("#build-analysis-options").display:
                self.query_one(f"#{BUILD_INPUT_FLOW[0]}", Input).focus()

    # -- Keyboard flow --------------------------------------------------------------

    def _available(self, selector: str) -> bool:
        if self.query_one(selector).disabled is True:
            return False
        if selector in BUILD_SECTION:
            return bool(self.query_one("#build-analysis-options").display)
        if selector in BANDPASS_SECTION:
            return bool(self.query_one("#coupler-parts-section").display)
        return True

    def _focus_after(self, selector: str) -> None:
        """Focus the next control in the web form's order that can take focus."""
        for candidate in FOCUS_FLOW[FOCUS_FLOW.index(selector) + 1 :]:
            if self._available(candidate):
                self.query_one(candidate).focus()
                return

    @on(Input.Submitted)
    def _on_build_input_submitted(self, event: Input.Submitted) -> None:
        """Advance through the text fields without trapping keyboard users."""
        if event.input.id in BUILD_INPUT_FLOW or f"#{event.input.id}" in POLICY_INPUTS:
            self._focus_after(f"#{event.input.id}")

    def on_key(self, event) -> None:
        """Enter on a choice or box advances to the next control; Space still ticks."""
        if event.key != "enter":
            return
        try:
            for selector in ENTER_ADVANCES:
                if self.query_one(selector).has_focus is True:
                    self._focus_after(selector)
                    event.prevent_default()
                    event.stop()
                    return
        except (AttributeError, LookupError):
            # Widget not yet mounted during init; safe to ignore
            pass

    # -- Buttons ------------------------------------------------------------------

    def action_back(self) -> None:
        """Go back to filter input screen."""
        self.app.pop_screen()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        """Handle button presses."""
        if event.button.id == "results-btn":
            self._show_results()
        elif event.button.id == "back-btn":
            self.app.pop_screen()

    def _show_results(self) -> None:
        """Save the choices and open the results.

        Nothing here refuses a combination of choices: the shared rule has already
        disabled what cannot apply. Only the build fields' own values can be refused,
        and only when the result uses the build (its fields are then on screen).
        """
        state: FilterState = self.app.filter_state
        state.invalidate_calculation()
        self._store_choices(state)
        if not self._store_capacitor_fields(state):
            return

        values = self._build_values()
        state.build_field_text = {
            input_id: self.query_one(f"#{input_id}", Input).value for input_id in BUILD_INPUT_FLOW
        }
        try:
            build_config = parse_build_config(
                values,
                design_impedance=state.impedance,
                resonator_q_supplied=state.has_resonator_q,
            )
        except BuildOptionError as error:
            if state.runs_build:
                self.notify(f"{BUILD_OPTION_PREFIX}{error}", severity="error")
                if error.field_id is not None:
                    # A text field, or the "Inductor Q from" choice.
                    self.query_one(f"#{error.field_id}").focus()
                return
            # Not used by the result: a saved JSON that uses the build reports it.
            state.build_input_error = f"{BUILD_OPTION_PREFIX}{error}"
        else:
            state.build_input_error = None
            apply_build_config(state, state.build_analysis_enabled, build_config)

        from .results import ResultsScreen

        self.app.push_screen(ResultsScreen())

    def _store_capacitor_fields(self, state: FilterState) -> bool:
        """Read the capacitor tolerance and stray fields; False when one is refused.

        A field the result uses is refused, focused, with the CLI's message. A field it
        does not use (its control is disabled) is kept as typed, and a saved file that
        uses it reports the problem.
        """
        reasons = state.option_reasons()
        state.capacitor_input_error = None
        for selector, option, parse, text, name, default in (
            (
                "#capacitor-tolerance",
                CAPACITOR_TOLERANCE,
                parse_tolerance_field,
                state.capacitor_tolerance_text,
                "capacitor_tolerance_pct",
                None,
            ),
            (
                "#stray-capacitance",
                STRAY_CAPACITANCE,
                parse_stray_field,
                state.stray_capacitance_text,
                "stray_capacitance_f",
                DEFAULT_STRAY_CAPACITANCE_F,
            ),
        ):
            try:
                value = parse(text)
            except ValueError as error:
                if option not in reasons:
                    self.notify(str(error), severity="error")
                    self.query_one(selector, Input).focus()
                    return False
                state.capacitor_input_error = str(error)
                value = default
            setattr(state, name, value)
        return True

    def _build_values(self) -> BuildOptionValues:
        """The build fields as typed and the "Inductor Q from" choice, in form order."""

        def text(input_id: str) -> str:
            return self.query_one(f"#{input_id}", Input).value.strip()

        return BuildOptionValues(
            inductor_tolerance=text("build-inductor-tolerance"),
            inductor_q=text(INDUCTOR_Q_INPUT),
            inductor_q_mode=self._inductor_q_mode(),
            capacitor_q=text("build-capacitor-q"),
            reference_frequency=text("build-reference-frequency"),
            source_resistance=text("build-source-resistance"),
            load_resistance=text("build-load-resistance"),
            sample_count=text("build-sample-count"),
            seed=text("build-seed"),
            grid_points=text("build-grid-points"),
        )
