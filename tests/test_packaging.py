"""Distribution metadata and archive-content regression tests."""

from __future__ import annotations

import os
import re
import tarfile
import tomllib
import zipfile
from email.parser import Parser
from pathlib import Path

import pytest

from filter_lib import __version__

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VERSION = "3.0.0"
RUNTIME_RESOURCES = (
    "filter_lib/shared/capacitor_grade_data.json",
    "filter_lib/shared/chip_inductor_data.json",
    "filter_lib/shared/toroid_core_data.json",
    "filter_lib/shared/trimmer_data.json",
    "filter_lib/wizard/styles.tcss",
    "filter_lib/web/templates/index.html",
    "filter_lib/web/templates/partials/result.html",
    "filter_lib/web/static/htmx.min.js",
    "filter_lib/web/static/LICENSE-htmx.txt",
    "filter_lib/web/static/tokens.css",
    "filter_lib/web/static/app.css",
    "filter_lib/web/static/app.js",
)


@pytest.fixture(scope="module")
def project_config() -> dict:
    """Return the committed project metadata."""
    with (PROJECT_ROOT / "pyproject.toml").open("rb") as config_file:
        return tomllib.load(config_file)


def test_version_has_one_authoritative_source(project_config: dict) -> None:
    """Setuptools must derive package metadata from the library version literal."""
    project = project_config["project"]

    assert "version" not in project
    assert project["dynamic"] == ["version"]
    assert project_config["tool"]["setuptools"]["dynamic"]["version"] == {
        "attr": "filter_lib.__version__"
    }
    assert __version__ == EXPECTED_VERSION


def test_the_version_is_the_newest_release_in_the_changelog() -> None:
    """The version changes only in a release commit (docs/release-process.md): it is the newest
    dated changelog heading, and changes made since wait above it under ``## Unreleased``."""
    text = (PROJECT_ROOT / "docs" / "project-changelog.md").read_text(encoding="utf-8")
    headings = re.findall(r"^## .*$", text, flags=re.MULTILINE)
    release = re.compile(r"## (\d+\.\d+\.\d+) — \d{4}-\d{2}-\d{2} — \S")
    releases = [
        (index, match.group(1))
        for index, heading in enumerate(headings)
        if (match := release.match(heading))
    ]

    assert releases, "the changelog has no dated release heading"
    newest, version = releases[0]
    assert version == __version__ == EXPECTED_VERSION
    assert headings[:newest] in ([], ["## Unreleased"])


def test_runtime_resources_are_explicit_package_data(project_config: dict) -> None:
    """Runtime-loaded JSON and Textual CSS must not depend on VCS discovery."""
    package_data = project_config["tool"]["setuptools"]["package-data"]

    assert package_data["filter_lib.shared"] == [
        "band_presets.json",
        "capacitor_grade_data.json",
        "chip_inductor_data.json",
        "toroid_core_data.json",
        "trimmer_data.json",
    ]
    assert package_data["filter_lib.wizard"] == ["styles.tcss"]
    assert package_data["filter_lib.web"] == [
        "templates/*.html",
        "templates/partials/*.html",
        "static/*",
    ]


def test_web_dependencies_are_an_optional_extra(project_config: dict) -> None:
    """The core install must not pull in the web server stack."""
    project = project_config["project"]
    web_extra = project["optional-dependencies"]["web"]

    assert project["dependencies"] == ["textual>=0.89.0"]
    assert {requirement.split(">=")[0] for requirement in web_extra} == {
        "fastapi",
        "uvicorn",
        "jinja2",
        "python-multipart",
    }


def test_license_uses_pep639_metadata(project_config: dict) -> None:
    """License metadata must use an SPDX expression without legacy classifiers."""
    project = project_config["project"]

    assert project["license"] == "GPL-3.0-only"
    assert project["license-files"] == ["LICENSE"]
    assert not any(value.startswith("License ::") for value in project["classifiers"])
    assert "setuptools>=77.0.3" in project_config["build-system"]["requires"]


def _minor(version: str) -> int:
    """Return N from a ``3.N`` Python version string."""
    major, minor = version.split(".")
    assert major == "3", version
    return int(minor)


def test_supported_python_range_is_stated_consistently(project_config: dict) -> None:
    """requires-python, the classifiers, Ruff, and CI's Python versions name one range.

    The policy is in docs/code-standards.md ("Supported Python versions"): the classifiers
    list every supported release, and CI tests only the oldest and the newest of them.
    """
    project = project_config["project"]
    floor = re.fullmatch(r">=(3\.\d+)", project["requires-python"])
    assert floor, project["requires-python"]
    oldest = _minor(floor.group(1))

    prefix = "Programming Language :: Python :: "
    classified = sorted(
        _minor(value.removeprefix(prefix))
        for value in project["classifiers"]
        if re.fullmatch(re.escape(prefix) + r"3\.\d+", value)
    )
    assert classified == list(range(oldest, classified[-1] + 1))
    newest = classified[-1]

    assert project_config["tool"]["ruff"]["target-version"] == f"py3{oldest}"

    workflow = (PROJECT_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    tested = {_minor(version) for version in re.findall(r'python-version: "(3\.\d+)"', workflow)}
    assert tested == {oldest, newest}


def _distribution_directory() -> Path:
    """Resolve the explicit archive directory used by the artifact test job."""
    configured = os.environ.get("RF_FILTER_DIST_DIR")
    if configured is None:
        pytest.skip("set RF_FILTER_DIST_DIR to test built wheel and sdist archives")

    dist_dir = Path(configured).resolve()
    assert dist_dir.is_dir(), f"distribution directory does not exist: {dist_dir}"
    return dist_dir


def _single_artifact(dist_dir: Path, pattern: str) -> Path:
    matches = sorted(dist_dir.glob(pattern))
    assert len(matches) == 1, f"expected one {pattern} artifact, found: {matches}"
    return matches[0]


def _assert_core_metadata(metadata_text: str) -> None:
    metadata = Parser().parsestr(metadata_text)

    assert metadata["Version"] == EXPECTED_VERSION == __version__
    assert metadata["License-Expression"] == "GPL-3.0-only"
    assert "LICENSE" in metadata.get_all("License-File", [])
    assert not any(value.startswith("License ::") for value in metadata.get_all("Classifier", []))


def _source_modules() -> set[str]:
    """Every Python module of the package in this checkout (``filter_lib/...py``)."""
    package = PROJECT_ROOT / "filter_lib"
    return {
        path.relative_to(PROJECT_ROOT).as_posix()
        for path in package.rglob("*.py")
        if "__pycache__" not in path.parts
    }


def test_built_archives_hold_exactly_the_source_modules() -> None:
    """No stale module (a removed one left in a build directory) ships, and none is missing."""
    dist_dir = _distribution_directory()
    wheel = _single_artifact(dist_dir, "*.whl")
    sdist = _single_artifact(dist_dir, "*.tar.gz")
    expected = _source_modules()

    with zipfile.ZipFile(wheel) as wheel_archive:
        wheel_modules = {
            name
            for name in wheel_archive.namelist()
            if name.startswith("filter_lib/") and name.endswith(".py")
        }
    with tarfile.open(sdist, mode="r:gz") as sdist_archive:
        sdist_modules = {
            name.split("/", 1)[1]
            for name in sdist_archive.getnames()
            if name.count("/") >= 2
            and name.split("/", 1)[1].startswith("filter_lib/")
            and name.endswith(".py")
        }

    assert wheel_modules == expected
    assert sdist_modules == expected
    for removed in ("filter_lib/cli/toroid_flags.py", "filter_lib/shared/matched_simulation.py"):
        assert removed not in wheel_modules | sdist_modules


def test_built_archives_contain_metadata_license_and_runtime_resources() -> None:
    """The wheel and sdist must each be self-contained runtime artifacts."""
    dist_dir = _distribution_directory()
    wheel = _single_artifact(dist_dir, "*.whl")
    sdist = _single_artifact(dist_dir, "*.tar.gz")

    with zipfile.ZipFile(wheel) as wheel_archive:
        wheel_names = set(wheel_archive.namelist())
        for resource in RUNTIME_RESOURCES:
            assert resource in wheel_names

        metadata_names = [name for name in wheel_names if name.endswith(".dist-info/METADATA")]
        assert len(metadata_names) == 1
        _assert_core_metadata(wheel_archive.read(metadata_names[0]).decode("utf-8"))
        assert any(name.endswith(".dist-info/licenses/LICENSE") for name in wheel_names)

    with tarfile.open(sdist, mode="r:gz") as sdist_archive:
        sdist_names = set(sdist_archive.getnames())
        for resource in RUNTIME_RESOURCES:
            assert any(name.endswith(f"/{resource}") for name in sdist_names)

        metadata_names = [
            name for name in sdist_names if name.count("/") == 1 and name.endswith("/PKG-INFO")
        ]
        assert len(metadata_names) == 1
        metadata_file = sdist_archive.extractfile(metadata_names[0])
        assert metadata_file is not None
        _assert_core_metadata(metadata_file.read().decode("utf-8"))
        assert any(name.endswith("/LICENSE") for name in sdist_names)
