import pytest

from PyPoE.support import murmur2

data = [
    ("This is a test".encode("ascii"), 895688205, 0),
    ("This is a test".encode("ascii"), 1204582478, 42),
]


@pytest.mark.parametrize(("data", "result", "seed"), data)
def test_murmur2_32(data, result, seed):
    assert murmur2.murmur2_32(data, seed) == result
