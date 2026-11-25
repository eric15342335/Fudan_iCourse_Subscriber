import argparse

import pytest

from scripts.lecture_batch import in_shard, parse_shard


def test_shards_split_every_lecture_once():
    ids = range(700000, 700050)
    lanes = [[s for s in ids if in_shard(s, (i, 2))] for i in range(2)]
    assert sorted(lanes[0] + lanes[1]) == list(ids)
    assert lanes[0] and lanes[1]


def test_parse_shard():
    assert parse_shard("1/2") == (1, 2)
    with pytest.raises(argparse.ArgumentTypeError):
        parse_shard("2/2")
