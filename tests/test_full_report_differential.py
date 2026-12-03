"""The working tree prints what the pre-feature revision prints, for every manifest command.

Each case runs one command of ``tests/full_report_differential.py``'s manifest with the
baseline revision's ``filter_lib`` and with the working tree's, each in its own process, and
requires equal standard output, standard error and exit status. It first checks, on the
baseline's output, the text that shows the state the command is there for. Temporary: it is
removed once the concise output is the default and documented.
"""

from __future__ import annotations

import pytest

from tests.full_report_differential import (
    DOCUMENTS,
    MANIFEST,
    REPO_ROOT,
    baseline_problem,
    candidate_argv,
    describe_difference,
    extract_baseline,
    run_cli,
    unmet_conditions,
)


@pytest.fixture(scope="session")
def baseline_root(tmp_path_factory):
    """The baseline revision's ``filter_lib``, extracted once per test process."""
    problem = baseline_problem()
    if problem is not None:
        pytest.fail(problem)
    return extract_baseline(tmp_path_factory.mktemp("baseline-revision"))


@pytest.fixture(scope="session")
def pycache_prefix(tmp_path_factory):
    """A new bytecode folder per test process: each tree compiles once, from its source."""
    return tmp_path_factory.mktemp("differential-pycache")


def test_every_manifest_entry_is_well_formed():
    ids = [entry.id for entry in MANIFEST]
    assert len(ids) == len(set(ids)), "two entries run the same command"
    for entry in MANIFEST:
        assert entry.document in DOCUMENTS, entry.id
        assert entry.covers and entry.shows, f"{entry.id}: say what it covers and shows"
    assert {entry.document for entry in MANIFEST} == set(DOCUMENTS)


@pytest.mark.parametrize("entry", MANIFEST, ids=[entry.id for entry in MANIFEST])
def test_the_working_tree_prints_what_the_baseline_prints(baseline_root, pycache_prefix, entry):
    baseline = run_cli(baseline_root, entry.argv, pycache_prefix=pycache_prefix)
    unmet = unmet_conditions(entry, baseline)
    assert not unmet, f"filter-calc {entry.id} no longer reaches {entry.covers}:\n" + "\n".join(
        unmet
    )
    candidate = run_cli(REPO_ROOT, candidate_argv(entry), pycache_prefix=pycache_prefix)
    difference = describe_difference(baseline, candidate)
    assert not difference, f"filter-calc {entry.id}\n{difference}"
