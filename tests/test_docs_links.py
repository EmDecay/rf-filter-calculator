"""Every relative Markdown link in the README, CLAUDE.md and the docs lands on a real heading.

Every relative link must name an existing file or folder (a page, a test, a source file), and
an ``#anchor`` of a ``.md`` page (or a same-page ``#anchor``) must match a heading of the target file under GitHub's slug rule: lowercase, drop
every character other than letters, digits, spaces, hyphens and underscores, turn spaces into
hyphens, and add ``-1``, ``-2`` … to a repeated slug. Links inside fenced code blocks and
external URLs are skipped.
"""

import re
from functools import cache
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_DOCUMENTS = [_ROOT / "README.md", _ROOT / "CLAUDE.md", *sorted((_ROOT / "docs").glob("*.md"))]
_FENCE = re.compile(r"^[ \t]*(```|~~~)")
_HEADING = re.compile(r"^#{1,6}[ \t]+(?P<text>.*?)(?:[ \t]+#+)?[ \t]*$")
_LINK = re.compile(r"\]\((?P<target>[^()\s]+)\)")
_EXTERNAL = re.compile(r"^[a-z][a-z0-9+.-]*:", re.I)


def _prose_lines(path: Path) -> list[tuple[int, str]]:
    """Return (line number, text) for each line outside a fenced code block."""
    lines = []
    fenced = False
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if _FENCE.match(line):
            fenced = not fenced
            continue
        if not fenced:
            lines.append((number, line))
    return lines


def _slug(text: str) -> str:
    kept = "".join(ch for ch in text.strip().lower() if ch.isalnum() or ch in " -_")
    return kept.replace(" ", "-")


@cache
def _anchors(path: Path) -> frozenset[str]:
    seen: dict[str, int] = {}
    anchors = set()
    for _number, line in _prose_lines(path):
        heading = _HEADING.match(line)
        if heading is None:
            continue
        slug = _slug(heading["text"])
        count = seen.get(slug, 0)
        seen[slug] = count + 1
        anchors.add(slug if count == 0 else f"{slug}-{count}")
    return frozenset(anchors)


def _links() -> list[tuple[Path, int, str]]:
    links = []
    for document in _DOCUMENTS:
        for number, line in _prose_lines(document):
            for match in _LINK.finditer(line):
                target = match["target"]
                if _EXTERNAL.match(target):
                    continue
                path, _hash, anchor = target.partition("#")
                if path or anchor:
                    links.append((document, number, target))
    return links


_DOC_LINKS = _links()


def test_the_documents_have_links_to_check():
    linked = {document.name for document, _number, _target in _DOC_LINKS}
    assert {"README.md", "user-guide.md", "sample-output.md"} <= linked


@pytest.mark.parametrize(
    ("document", "line", "target"),
    _DOC_LINKS,
    ids=[f"{d.relative_to(_ROOT)}:{n}:{t}" for d, n, t in _DOC_LINKS],
)
def test_relative_link_names_an_existing_file_and_heading(document, line, target):
    path, _hash, anchor = target.partition("#")
    destination = (document.parent / path).resolve() if path else document
    where = f"{document.relative_to(_ROOT)}:{line}"
    # Any local target must exist (a page, a test or source file, a folder); a heading is
    # checked in a Markdown page.
    assert destination.exists(), f"{where}: {path} does not exist"
    if anchor and destination.suffix == ".md":
        assert anchor in _anchors(destination), f"{where}: no heading #{anchor} in {path or 'it'}"
