"""Checked writes for tests that discard the returned byte count."""

lazy from pathlib import Path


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
        raise AssertionError(f"Short text write for {path}")


def write_bytes(path: Path, data: bytes) -> None:
    written = path.write_bytes(data)
    if written != path.stat().st_size:
        raise AssertionError(f"Short binary write for {path}")
