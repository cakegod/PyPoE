"""Checked writes for tests that discard the returned byte count."""

from pathlib import Path


def write_text(
    path: Path,
    data: str,
    *,
    encoding: str = "utf-8",
    errors: str | None = None,
    newline: str | None = None,
) -> None:
    written = path.write_text(data, encoding=encoding, errors=errors, newline=newline)
    if written != len(data):
        msg = f"Short text write for {path}"
        raise AssertionError(msg)


def write_bytes(path: Path, data: bytes) -> None:
    written = path.write_bytes(data)
    if written != path.stat().st_size:
        msg = f"Short binary write for {path}"
        raise AssertionError(msg)
