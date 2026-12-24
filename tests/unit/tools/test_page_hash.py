"""The release verifier hashes settled on-disk frames, not Python renderer objects."""

import hashlib
import json
import struct
from pathlib import Path
from subprocess import CompletedProcess  # ruff: ignore[suspicious-subprocess-import] - result stub only

import pytest

from tools.release import page_hash


def _frame(title: str, body: bytes) -> bytes:
    text = title.encode()
    return struct.pack("<I", len(text)) + text + struct.pack("<I", len(body)) + body


def _output(path: Path, data: bytes, pages: int, *, complete: bool = True) -> None:
    path.mkdir(exist_ok=True)
    (path / "pages.stream").write_bytes(data)
    report = {"execution_complete": complete, "jobs": [{"counts": {"pages": pages}}]}
    (path / "report.json").write_text(json.dumps(report), encoding="utf-8")


def test_hashes_ordered_frames_with_utf8_local_and_empty_pages(tmp_path: Path) -> None:
    body = "ü".encode() * (1 << 20)
    frames = _frame("é", body) + _frame("", b"") + _frame("A", b"B")
    _output(tmp_path, frames, 3)
    digest, rows = page_hash.read_output(tmp_path, list_pages=True)
    assert digest == page_hash.PageHash(hashlib.sha256(frames).hexdigest(), len(frames), 3)
    assert rows == [
        (hashlib.sha256(b).hexdigest(), t) for t, b in [("é", body), ("", b""), ("A", b"B")]
    ]


@pytest.mark.parametrize("data", [b"x", b"\x03\0\0\0a", _frame("z", b"abc")[:-1], b""])
def test_never_accepts_truncation_or_overclaimed_count(tmp_path: Path, data: bytes) -> None:
    _output(tmp_path, data, 1)
    with pytest.raises(ValueError, match=r"Incomplete|claims"):
        page_hash.read_output(tmp_path)


@pytest.mark.parametrize("rc", [0, 1])
def test_page_list_uses_only_successful_native_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, rc: int
) -> None:
    cache = tmp_path / "cache" / "test"
    cache.mkdir(parents=True)
    monkeypatch.setattr(page_hash, "CACHE_ROOT", cache.parent)
    monkeypatch.setattr(page_hash, "SCRATCH", tmp_path / "scratch")
    called = []

    def export(*args: str, report: bool) -> CompletedProcess[str]:
        assert args[:2] == ("batch", "export")
        assert report
        destination = Path(args[args.index("--output-dir") + 1])
        called.append(destination)
        _output(
            destination, _frame("Zebra", b"body") + _frame("Alpha", b"body"), 2, complete=not rc
        )
        return CompletedProcess(args, rc, "", "")

    monkeypatch.setattr(page_hash.native, "run", export)
    assert page_hash.main(["--patch", "test"]) == rc
    assert called
    assert not called[0].exists()
    listing = cache / "pages.jsonl"
    if rc:
        assert not listing.exists()
    else:
        assert [x.split("\t")[1] for x in listing.read_text().splitlines()] == ["Alpha", "Zebra"]


def test_rejects_complete_frames_with_failed_report(tmp_path: Path) -> None:
    _output(tmp_path, _frame("A", b"B"), 1, complete=False)
    with pytest.raises(ValueError, match="did not complete"):
        page_hash.read_output(tmp_path)
