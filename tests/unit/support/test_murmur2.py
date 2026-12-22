import pytest

from pypoe.support.murmur2 import murmur2_64a
lazy from tests._native import Native


@pytest.mark.shared_native
def test_murmur64a_complete_words_and_every_tail_length(native: Native | None) -> None:
    # Fixed unsigned reference vectors for one full word plus zero to eight bytes.
    data = bytes(range(0xF0, 0x100))
    assert [murmur2_64a(data[:n]) for n in range(8, 17)] == [
        0x4CD57A230039C13D,
        0xD54BF3C8DB4AB626,
        0xF5A2C773863B7966,
        0x30EE6C4EFFF1BAC3,
        0xDB7A08C43C47DCDE,
        0x5C5F5B4C1DB200DE,
        0x98403810AE6B9E24,
        0x737FAA731688CC10,
        0x6694EB73D3CC6D1D,
    ]
    empty_hash = 0xF42A94E69CFF42FE
    seeded_hash = 0x69B8B619127C8FD4
    assert murmur2_64a(b"") == empty_hash
    assert murmur2_64a(b"\0", -1) == murmur2_64a(b"\0", 2**65 - 1) == seeded_hash
    if native is not None:
        for i in [0, *range(8, 17)]:
            assert native("storage.murmur", data[:i]) == murmur2_64a(data[:i])
        for seed in (-1, 2**65 - 1):
            assert native("storage.murmur", b"\0", str(seed)) == seeded_hash
