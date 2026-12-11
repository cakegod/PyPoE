"""Tests for the release page hash tool."""

from tools.release.page_hash import PageHash, encode_pages, hash_pages


def test_encode_pages_uses_little_endian_byte_lengths():
    stream = encode_pages([("A", "B")])

    assert stream == b"\x01\x00\x00\x00A\x01\x00\x00\x00B"
    assert len(stream) == 10


def test_encode_pages_counts_utf8_bytes_not_characters():
    title = "é"
    text = "ü"

    stream = encode_pages([(title, text)])

    assert stream == b"\x02\x00\x00\x00\xc3\xa9\x02\x00\x00\x00\xc3\xbc"


def test_hash_pages_returns_the_known_stream_hash():
    result = hash_pages([("A", "B")])

    assert result == PageHash(
        sha256="e061995ce9414d4e4c8bdf885b6ec806835f51eab286a6bad348e602bf7df0b1",
        bytes=10,
        pages=1,
    )
