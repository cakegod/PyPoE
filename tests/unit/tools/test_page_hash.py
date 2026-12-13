"""Tests for the release page hash tool."""

import pytest

from PyPoE.wiki.page_stream import write_page_list
from PyPoE.wiki.poe2 import batch
from PyPoE.wiki.poe2.page_results import PageCandidate, PageResult
from tools.release import page_hash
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
        byte_count=10,
        pages=1,
    )


def test_main_restores_the_renderer_and_starts_with_no_pages(monkeypatch, capsys):
    original = batch.AllCommandHandler._render_result

    def fake_export_main(argv):
        handler = object.__new__(batch.AllCommandHandler)
        handler._render_result(
            [PageResult("body", candidates=(PageCandidate("Title"),))],
            None,
        )
        return 0

    monkeypatch.setattr(page_hash, "main_cli", fake_export_main)

    assert page_hash.main(["--patch", "test"]) == 0
    assert page_hash.main(["--patch", "test"]) == 0

    output = capsys.readouterr().out
    assert output.count("PAGES 1") == 2
    assert batch.AllCommandHandler._render_result is original


def test_write_page_list_sorts_titles(tmp_path):
    summary = write_page_list(tmp_path, [("b", "Zebra"), ("a", "Alpha")])

    assert summary is not None and "PAGES 2" in summary
    assert (tmp_path / "pages.jsonl").read_text().splitlines() == ["a\tAlpha", "b\tZebra"]


def test_main_skips_the_page_list_on_failure(monkeypatch, tmp_path):
    cache = tmp_path / "cache" / "test"
    cache.mkdir(parents=True)
    monkeypatch.setattr(page_hash, "CACHE_ROOT", tmp_path / "cache")
    monkeypatch.setattr(page_hash, "main_cli", lambda argv: 1)

    assert page_hash.main(["--patch", "test"]) == 1
    assert not (cache / "pages.jsonl").exists()


def test_main_writes_a_sorted_page_list(monkeypatch, tmp_path, capsys):
    (tmp_path / "cache" / "test").mkdir(parents=True)
    monkeypatch.setattr(page_hash, "CACHE_ROOT", tmp_path / "cache")

    def fake_export_main(argv):
        handler = object.__new__(batch.AllCommandHandler)
        for title in ("Zebra", "Alpha"):
            handler._render_result(
                [PageResult("body", candidates=(PageCandidate(title),))],
                None,
            )
        return 0

    monkeypatch.setattr(page_hash, "main_cli", fake_export_main)

    assert page_hash.main(["--patch", "test"]) == 0
    lines = (tmp_path / "cache" / "test" / "pages.jsonl").read_text().splitlines()
    assert [line.split("\t")[1] for line in lines] == ["Alpha", "Zebra"]
    assert "PAGE_LIST" in capsys.readouterr().out


def test_main_restores_the_renderer_after_a_failure(monkeypatch):
    original = batch.AllCommandHandler._render_result

    def fake_export_main(argv):
        raise RuntimeError("stop")

    monkeypatch.setattr(page_hash, "main_cli", fake_export_main)

    with pytest.raises(RuntimeError, match="stop"):
        page_hash.main([])

    assert batch.AllCommandHandler._render_result is original
