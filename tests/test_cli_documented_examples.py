"""Every ``filter-calc`` command shown in the README and docs runs cleanly as written.

Commands are collected from lines that start with ``uv run filter-calc`` (joining ``\\``
continuations and dropping shell redirections or pipes). Syntax templates with ``<...>``
or ``[...]`` placeholders, shell variables, and the interactive wizard are not runnable
examples and are skipped.
"""

import json
import re
import shlex
import sys
from pathlib import Path

import pytest

from filter_lib import cli

_ROOT = Path(__file__).resolve().parent.parent
_DOCUMENTS = [_ROOT / "README.md", *sorted((_ROOT / "docs").glob("*.md"))]
_COMMAND = re.compile(r"^[ \t]*uv run filter-calc(?P<arguments>[^\n`|>#]*)", re.M)


def _runnable_commands() -> list[tuple[str, str]]:
    """Return (document path, arguments) for every runnable documented command, in order.

    The path is relative to the repository (``README.md``, ``docs/README.md``), so two
    documents with one name stay apart.
    """
    found = []
    for document in _DOCUMENTS:
        text = re.sub(r"\\\n\s*", " ", document.read_text(encoding="utf-8"))
        for match in _COMMAND.finditer(text):
            arguments = match.group("arguments").strip()
            if not arguments or any(marker in arguments for marker in "<[$"):
                continue
            # Interactive surfaces never return; a documented server launch would block.
            if shlex.split(arguments)[0] in {"wizard", "w", "web"}:
                continue
            found.append((document.relative_to(_ROOT).as_posix(), arguments))
    return found


def _documented_commands() -> list[tuple[str, str]]:
    """Return (first document's name, arguments) for each distinct documented command."""
    commands: dict[str, str] = {}
    for document, arguments in _runnable_commands():
        commands.setdefault(arguments, Path(document).name)
    return [(document, arguments) for arguments, document in commands.items()]


_EXAMPLES = _documented_commands()


def test_documentation_still_contains_runnable_examples():
    documents = {document for document, _arguments in _EXAMPLES}
    assert {"README.md", "user-guide.md", "quick-start.md", "sample-output.md"} <= documents
    assert len(_EXAMPLES) >= 30


# The executed examples each newer feature keeps (spec section 17): a feature, the documents
# that must each show it (any document when None), the command, and its options; an option's
# value is None for a switch, and "auto" also matches the option left out.
REQUIRED_EXAMPLES = [
    ("a low-pass band preset", ("README.md", "docs/quick-start.md"), "lp", {"--band": "*"}),
    ("a high-pass band preset", ("README.md", "docs/quick-start.md"), "hp", {"--band": "*"}),
    ("a band-pass band preset", ("README.md", "docs/quick-start.md"), "bp", {"--band": "*"}),
    (
        "the 80 m band-pass preset",
        ("docs/quick-start.md",),
        "bp",
        {"--band": "80m"},
    ),
    (
        "a 2 m band-pass with coupler parts at auto",
        None,
        "bp",
        {"--band": "2m", "--coupler-parts": "auto"},
    ),
    (
        "a 2 m band-pass with adjustable Ts",
        None,
        "bp",
        {"--band": "2m", "--coupler-parts": "adjustable-tee"},
    ),
    (
        "a 70 cm band-pass with end coupling at auto",
        None,
        "bp",
        {"--band": "70cm", "--end-coupling": "auto"},
    ),
    (
        "a 70 cm band-pass with adjustable tapped ends",
        None,
        "bp",
        {"--band": "70cm", "--end-coupling": "adjustable-tapped"},
    ),
    (
        "a 2 m band-pass built with each inductor's stated Q",
        None,
        "bp",
        {"--band": "2m", "--sim-build": None, "--inductor-q": "stated"},
    ),
    ("the full report of a band-pass", ("README.md",), "bp", {"--detail": "full"}),
]


def _shows(arguments: str, command: str, options: dict[str, str | None]) -> bool:
    """Whether a documented command is ``command`` with every option as given."""
    argv = shlex.split(arguments)
    if argv[:1] != [command]:
        return False
    for flag, value in options.items():
        if flag not in argv:
            if value != "auto":
                return False
            continue
        given = argv[argv.index(flag) + 1] if argv.index(flag) + 1 < len(argv) else None
        if value is not None and value != "*" and given != value:
            return False
    return True


@pytest.mark.parametrize(
    ("feature", "documents", "command", "options"),
    REQUIRED_EXAMPLES,
    ids=[feature for feature, *_rest in REQUIRED_EXAMPLES],
)
def test_each_newer_feature_keeps_its_executed_example(feature, documents, command, options):
    commands = _runnable_commands()
    for document in documents or (None,):
        found = [
            arguments
            for path, arguments in commands
            if (document is None or path == document) and _shows(arguments, command, options)
        ]
        assert found, f"{feature}: no runnable example in {document or 'the docs'}"


@pytest.mark.parametrize(("document", "arguments"), _EXAMPLES, ids=[a for _d, a in _EXAMPLES])
def test_documented_example_runs_cleanly(monkeypatch, capsys, document, arguments):
    argv = shlex.split(arguments)
    monkeypatch.setattr(sys, "argv", ["filter-calc", *argv])
    try:
        cli.main()
    except SystemExit as exc:
        assert exc.code == 0, f"{document}: {capsys.readouterr().err}"
    captured = capsys.readouterr()

    assert captured.out.strip(), document
    assert "Traceback" not in captured.err
    if "--format json" in arguments or "--plot-data json" in arguments:
        json.loads(captured.out, parse_constant=lambda constant: pytest.fail(constant))
