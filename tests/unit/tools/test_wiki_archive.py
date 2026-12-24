"""Offline archive conversion tests; no network dependency for the bridge."""

import gzip
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import pytest

from tools.wiki_archive import SITE, prepare_archive, strict_object

TWO_SHARDS = 2


def row(
    title: str = "Example", ident: int = 1, revision: int = 2, ns: int = 0, text: str = "[[Cold]] é"
) -> bytes:
    return (
        json.dumps(
            {
                "title": title,
                "page_id": ident,
                "revision": revision,
                "namespace": ns,
                "model": "wikitext",
                "text": text,
                "server_time": "2026-01-01T00:00:00Z",
            },
            ensure_ascii=False,
        )
        + "\n"
    ).encode()


@dataclass(frozen=True, slots=True)
class _Archive:
    audit: Path
    out: Path

    def capture(
        self,
        body: bytes,
        pages: int = 1,
        site: str = SITE,
        *,
        compressed: bytes | None = None,
        pin: str | None = None,
    ) -> None:
        raw = gzip.compress(body, mtime=0) if compressed is None else compressed
        _ = (self.audit / "pages.jsonl.gz").write_bytes(raw)
        _ = (self.audit / "report.json").write_text(
            json.dumps(
                {
                    "wiki": site,
                    "snapshot_sha256": pin or hashlib.sha256(raw).hexdigest(),
                    "pages": pages,
                    "complete_namespaces": [0, 10],
                }
            ),
            encoding="utf-8",
        )

    def rejects(self, body: bytes, pages: int = 1) -> None:
        self.capture(body, pages)
        with pytest.raises((ValueError, EOFError, OSError)):
            _ = prepare_archive(self.audit, self.out, 200)
        assert not self.out.exists()


@pytest.fixture
def archive(tmp_path: Path) -> _Archive:
    audit = tmp_path / "audit"
    audit.mkdir()
    return _Archive(audit, tmp_path / "out")


def test_exact_pinned_shards(archive: _Archive) -> None:
    body = row() + row("Template:Example", 2, 3, 10)
    archive.capture(body, 2)
    spec = strict_object(prepare_archive(archive.audit, archive.out, 200).read_bytes())
    assert spec["site"] == SITE
    assert "inventory" not in spec
    batches = cast("list[dict[str,str]]", spec["batches"])
    assert len(batches) == TWO_SHARDS
    result = b""
    for batch in batches:
        path = Path(batch["path"])
        raw = path.read_bytes()
        assert hashlib.sha256(raw).hexdigest() == batch["sha256"]
        assert batch["format"] == "jsonl"
        assert path.is_absolute()
        result += raw
    assert result == body
    assert (
        strict_object((archive.out / "archive-binding.json").read_bytes())[
            "complete_namespace_claim"
        ]
        is False
    )
    with pytest.raises(FileExistsError):
        _ = prepare_archive(archive.audit, archive.out)


def test_metadata_and_visibility_rejected(archive: _Archive) -> None:
    for body in (
        row("example"),
        row("Template:Example"),
        row("A_B"),
        row(ident=0),
        row(revision=0),
        row()[:-1],
        row()[:-2] + b',"suppressed":false}\n',
        row()[:-2] + b',"title":"Example"}\n',
        row()[:-2] + b',"missing":false}\n',
    ):
        archive.rejects(body)
    archive.rejects(row() + row("Other", 1, 3), 2)
    archive.rejects(row() + row("Other", 2, 2), 2)
    archive.rejects(row() + row("Example", 2, 3), 2)


def test_count_digest_site_and_truncated_stream(archive: _Archive) -> None:
    for n in (1, 3):
        archive.rejects(row() + row("Other", 2, 3), n)
    archive.capture(row(), pin="0" * 64)
    with pytest.raises(ValueError, match="Archive count or compressed SHA-256 mismatch"):
        _ = prepare_archive(archive.audit, archive.out)
    archive.capture(row(), site="https://example.net/api.php")
    with pytest.raises(ValueError, match="Expected PoE2Wiki audit"):
        _ = prepare_archive(archive.audit, archive.out)
    raw = gzip.compress(row(), mtime=0)[:-5]
    archive.capture(row(), compressed=raw)
    with pytest.raises(EOFError):
        _ = prepare_archive(archive.audit, archive.out)
    assert not archive.out.exists()


def test_late_failure_preserves_existing_output_and_no_partial_stage(
    archive: _Archive, tmp_path: Path
) -> None:
    archive.rejects(row() + row("Other", 2, 3) + b"{}\n", 3)
    assert set(tmp_path.iterdir()) == {archive.audit}
    archive.capture(row())
    archive.out.mkdir()
    marker = archive.out / "keep"
    _ = marker.write_bytes(b"untouched")
    with pytest.raises(FileExistsError):
        _ = prepare_archive(archive.audit, archive.out)
    assert marker.read_bytes() == b"untouched"
