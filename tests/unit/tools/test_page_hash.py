"""Tests for the release page hash tool."""

from typing import TYPE_CHECKING, cast
lazy from pathlib import Path

if TYPE_CHECKING:
    from collections.abc import Callable

import pytest

from pypoe.export import batch
from pypoe.export.draft import Draft
from pypoe.export.page_stream import write_page_list
from tools.release import page_hash
from tools.release.page_hash import PageHash, encode_pages, hash_pages
lazy from tests._native import Native


def _render_result(handler: batch.Batch, drafts: list[Draft], value: object) -> object:
    method = cast(
        "Callable[[batch.Batch, list[Draft], object], object]",
        vars(type(handler))["_render_result"],
    )
    return method(handler, drafts, value)


@pytest.mark.shared_native("pages.encode_pages")
@pytest.mark.usefixtures("check_native_calls")
def test_encode_pages_uses_little_endian_byte_lengths() -> None:
    stream = encode_pages([("A", "B")])

    assert stream == b"\x01\x00\x00\x00A\x01\x00\x00\x00B"
    header_bytes = 10
    assert len(stream) == header_bytes


@pytest.mark.shared_native("pages.encode_pages")
@pytest.mark.usefixtures("check_native_calls")
def test_encode_pages_counts_utf8_bytes_not_characters() -> None:
    title = "é"
    text = "ü"

    stream = encode_pages([(title, text)])

    expected = b"\x02\x00\x00\x00\xc3\xa9\x02\x00\x00\x00\xc3\xbc"
    assert stream == expected


@pytest.mark.shared_native("pages.hash_pages")
@pytest.mark.usefixtures("check_native_calls")
def test_hash_pages_returns_the_known_stream_hash() -> None:
    result = hash_pages([("A", "B")])

    assert result == PageHash(
        sha256="e061995ce9414d4e4c8bdf885b6ec806835f51eab286a6bad348e602bf7df0b1",
        byte_count=10,
        pages=1,
    )


@pytest.mark.shared_native
def test_main_restores_the_renderer_and_starts_with_no_pages(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    original = cast("object", vars(batch.Batch)["_render_result"])

    def fake_export_main(argv: list[str]) -> int:
        del argv
        handler = object.__new__(batch.Batch)
        assert (
            _render_result(
                handler,
                [Draft("items", "Title", "body")],
                None,
            )
            is not None
        )
        return 0

    monkeypatch.setattr(page_hash, "main_cli", fake_export_main)

    assert page_hash.main(["--patch", "test"]) == 0
    assert page_hash.main(["--patch", "test"]) == 0

    output = capsys.readouterr().out
    exports = 2
    assert output.count("PAGES 1") == exports
    assert cast("object", vars(batch.Batch)["_render_result"]) is original
    if native is not None:
        assert native("pages.runs", [[["Title", "body"]]] * 2) == [1, 1]


@pytest.mark.shared_native
def test_write_page_list_sorts_titles(native: Native | None, tmp_path: Path) -> None:
    summary = write_page_list(tmp_path, [("b", "Zebra"), ("a", "Alpha")])

    assert summary is not None
    assert "PAGES 2" in summary
    assert (tmp_path / "pages.jsonl").read_text().splitlines() == ["a\tAlpha", "b\tZebra"]
    if native is not None:
        folder = tmp_path / "native"
        folder.mkdir()
        assert native("pages.list", str(folder), [["b", "Zebra"], ["a", "Alpha"]]) == summary
        assert (folder / "pages.jsonl").read_bytes() == (tmp_path / "pages.jsonl").read_bytes()


@pytest.mark.shared_native
def test_main_skips_the_page_list_on_failure(
    native: Native | None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    cache = tmp_path / "cache" / "test"
    cache.mkdir(parents=True)
    monkeypatch.setattr(page_hash, "CACHE_ROOT", tmp_path / "cache")

    def fail(argv: list[str]) -> int:
        del argv
        return 1

    monkeypatch.setattr(page_hash, "main_cli", fail)

    assert page_hash.main(["--patch", "test"]) == 1
    assert not (cache / "pages.jsonl").exists()
    if native is not None:
        assert native("pages.finish", str(cache), 1, []) == 1
        assert not (cache / "pages.jsonl").exists()


@pytest.mark.shared_native
def test_main_writes_a_sorted_page_list(
    native: Native | None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "cache" / "test").mkdir(parents=True)
    monkeypatch.setattr(page_hash, "CACHE_ROOT", tmp_path / "cache")

    def fake_export_main(argv: list[str]) -> int:
        del argv
        handler = object.__new__(batch.Batch)
        for title in ("Zebra", "Alpha"):
            assert (
                _render_result(
                    handler,
                    [Draft("items", title, "body")],
                    None,
                )
                is not None
            )
        return 0

    monkeypatch.setattr(page_hash, "main_cli", fake_export_main)

    assert page_hash.main(["--patch", "test"]) == 0
    lines = (tmp_path / "cache" / "test" / "pages.jsonl").read_text().splitlines()
    assert [line.split("\t")[1] for line in lines] == ["Alpha", "Zebra"]
    assert "PAGE_LIST" in capsys.readouterr().out
    if native is not None:
        out = tmp_path / "native"
        out.mkdir()
        assert native("pages.finish", str(out), 0, [["Zebra", "body"], ["Alpha", "body"]]) == 0
        assert (out / "pages.jsonl").read_text().splitlines() == lines


@pytest.mark.obsolete(
    "Only checks that Python restores a monkeypatched Batch class attribute after RuntimeError"
)
def test_main_restores_the_renderer_after_a_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    original = cast("object", vars(batch.Batch)["_render_result"])

    def fake_export_main(argv: list[str]) -> int:
        del argv
        raise RuntimeError("stop")

    monkeypatch.setattr(page_hash, "main_cli", fake_export_main)

    with pytest.raises(RuntimeError, match="stop"):
        pytest.fail(str(page_hash.main([])))

    assert cast("object", vars(batch.Batch)["_render_result"]) is original
