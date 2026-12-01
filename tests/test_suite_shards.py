"""CI's suite shards (``--shard K/N`` in ``tests/conftest.py``) split the tests exactly once.

Each test is placed by a stable hash of its id, so every machine and run agrees, every test
runs in exactly one shard, and the shards are about the same size.
"""

from __future__ import annotations

import pytest

from tests.conftest import parse_shard, shard_of

IDS = [f"tests/test_module_{index % 37}.py::test_case[{index}]" for index in range(20_000)]


@pytest.mark.parametrize("count", [1, 2, 3, 4])
def test_every_test_is_in_exactly_one_shard_of_about_equal_size(count):
    shards = [shard_of(nodeid, count) for nodeid in IDS]

    assert set(shards) == set(range(1, count + 1))
    sizes = [shards.count(index) for index in range(1, count + 1)]
    assert max(sizes) - min(sizes) < 0.05 * len(IDS) / count


@pytest.mark.parametrize(
    ("nodeid", "of_two", "of_three"),
    [
        ("tests/test_cli_help_accuracy.py::test_top_level_help", 1, 2),
        ("a", 2, 1),
        ("b", 2, 3),
        ("d", 1, 1),
    ],
)
def test_a_test_s_shard_is_the_same_on_every_machine(nodeid, of_two, of_three):
    """Fixed values: the hash is CRC-32 of the id, not Python's per-process ``hash()``."""
    assert shard_of(nodeid, 2) == of_two
    assert shard_of(nodeid, 3) == of_three


@pytest.mark.parametrize(
    ("text", "parsed"), [("1/2", (1, 2)), ("2/2", (2, 2)), ("3/4", (3, 4)), ("1/1", (1, 1))]
)
def test_a_shard_is_written_k_of_n(text, parsed):
    assert parse_shard(text) == parsed


@pytest.mark.parametrize("text", ["0/2", "3/2", "1", "a/b", "1/0", "-1/2", ""])
def test_anything_else_is_refused(text):
    with pytest.raises(ValueError, match="--shard must be K/N"):
        parse_shard(text)
