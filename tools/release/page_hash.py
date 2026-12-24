"""Verify the native batch's actual page stream; no Python builders or record adapters."""

import argparse
import hashlib
import json
import struct
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

from pypoe.export.page_stream import write_page_list
from pypoe.game.source import native

if TYPE_CHECKING:
    from collections.abc import Generator, Sequence

CACHE_ROOT = Path(".cache/pypoe2")
SCRATCH = Path(__file__).resolve().parents[2] / ".cache/goose/tmp"
_CHUNK = 1 << 20
_LENGTH = struct.Struct("<I")


@dataclass(frozen=True, slots=True)
class PageHash:
    sha256: str
    byte_count: int
    pages: int


@contextmanager
def batch_output(args: Sequence[str]) -> Generator[tuple[Path, list[str], str | None]]:
    """Use the caller's explicit destination, otherwise remove our local scratch on exit.

    Yields:
        Output directory, unmodified native CLI options plus its destination, and build.
    """
    parser = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    parser.add_argument("--output-dir", type=Path)
    parser.add_argument("--patch")
    options, _ = parser.parse_known_args(args)
    if options.output_dir is not None:
        yield options.output_dir.expanduser(), list(args), options.patch
    else:
        SCRATCH.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix="release-batch-", dir=SCRATCH) as tmp:
            yield Path(tmp), [*args, "--output-dir", tmp], options.patch


def read_output(
    directory: Path, *, list_pages: bool = False
) -> tuple[PageHash, list[tuple[str, str]]]:
    """Independently hash a finalized stream, validating boundaries and the reported count.

    Returns:
        Full-stream digest and, when requested, individual page body hashes and titles.

    Raises:
        ValueError: If the run failed, the stream is truncated, or the count is wrong.
    """
    report = json.loads((directory / "report.json").read_bytes())
    if report["execution_complete"] is not True:
        raise ValueError("Batch did not complete successfully.")
    expected = sum(job["counts"]["pages"] for job in report["jobs"])
    digest = hashlib.sha256()
    rows: list[tuple[str, str]] = []
    count = 0
    with (directory / "pages.stream").open("rb") as stream:
        while title_header := stream.read(_LENGTH.size):
            if len(title_header) != _LENGTH.size:
                raise ValueError("Incomplete title length in batch stream.")
            title_size = _LENGTH.unpack(title_header)[0]
            title = stream.read(title_size)
            body_header = stream.read(_LENGTH.size)
            if len(title) != title_size or len(body_header) != _LENGTH.size:
                raise ValueError("Incomplete page header in batch stream.")
            digest.update(title_header)
            digest.update(title)
            digest.update(body_header)
            body_size = _LENGTH.unpack(body_header)[0]
            body_digest = hashlib.sha256() if list_pages else None
            while body_size:
                chunk = stream.read(min(_CHUNK, body_size))
                if not chunk:
                    raise ValueError("Incomplete page body in batch stream.")
                body_size -= len(chunk)
                digest.update(chunk)
                if body_digest is not None:
                    body_digest.update(chunk)
            if body_digest is not None:
                rows.append((body_digest.hexdigest(), title.decode()))
            count += 1
        size = stream.tell()
    if count != expected:
        raise ValueError(f"Report claims {expected} pages but the stream contains {count}.")
    return PageHash(digest.hexdigest(), size, count), rows


def _export(args: Sequence[str]) -> int:
    with batch_output(args) as (directory, options, patch):
        result = native.run("batch", "export", *options, report=True)
        if result.returncode:
            return result.returncode
        target = CACHE_ROOT / patch if patch and Path(patch).name == patch else None
        listing = target is not None and target.is_dir()
        digest, rows = read_output(directory, list_pages=listing)
        print(
            f"PAGE_HASH {digest.sha256} BYTES {digest.byte_count} PAGES {digest.pages}",
            flush=True,
        )
        if listing and target is not None:
            summary = write_page_list(target, rows)
            if summary:
                print(summary, flush=True)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run the native batch and report the digest of its completed output.

    Returns:
        A nonzero status on export or verification failure.
    """
    try:
        return _export(sys.argv[1:] if argv is None else argv)
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        print(f"Cannot verify batch: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
