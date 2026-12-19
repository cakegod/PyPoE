"""Validate complete CLI responses before showing or saving local data."""

import asyncio
import json
import re
import stat
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import NamedTuple, Protocol, TypeGuard

import msgspec

from PyPoE.cli.contract import LocalRequest
from PyPoE.tui.readout import plain_text
from PyPoE.tui.runner import LIMIT, Result


_MAX_NAME_LENGTH = 256


class Runner(Protocol):
    def __call__(self, argv: tuple[str, ...], /, *, durable: bool = False) -> Awaitable[Result]: ...


def literal(data: bytes) -> str:
    # Bound costly terminal layout separately from the captured CLI streams.
    limit = 16384
    text = data[:limit].decode("utf-8", "backslashreplace").replace("\r\n", "\n")
    clean = plain_text(text)
    truncated = len(data) > limit or len(clean) > limit
    return clean[:limit] + ("\n[Preview truncated]" if truncated else "")


def parse_names(
    data: bytes, limit: int, *, valid: Callable[[str], bool] = str.isprintable
) -> list[str]:
    if len(data) <= LIMIT:
        names = data.decode().replace("\r\n", "\n").removesuffix("\n").split("\n") if data else []
        if len(names) <= limit and all(
            s.strip() and len(s) <= _MAX_NAME_LENGTH and valid(s) for s in names
        ):
            return names
    msg = "Invalid or oversized name list. Try a narrower search."
    raise ValueError(msg)


class Table(NamedTuple):
    columns: list[str]
    rows: list[list[str]]
    sample_total: int | None = None

    def row_text(self, index: int) -> str | None:
        """Formatting can expand compact JSON. Never show only part of a field.

        Returns:
            The computed value.
        """
        fields = zip(self.columns, self.rows[index], strict=True)
        text = "\n".join(f"{key}: {value}" for key, value in fields)
        return text if len(text.encode()) <= LIMIT else None

    @property
    def previewable(self) -> bool:
        # Count the repeated labels once, not once per row. Refuse a whole-table
        # save even when the oversized row isn't the one currently on screen.
        labels = sum(len(key.encode()) + 3 for key in self.columns) - 1  # ': ' and line breaks
        return bool(self.rows) and all(
            labels + sum(len(value.encode()) for value in row) <= LIMIT for row in self.rows
        )


def _is_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = dict(pairs)
    if len(fields) != len(pairs):
        msg = "Duplicate JSON key."
        raise ValueError(msg)
    return fields


def decode_table(name: str, data: bytes) -> Table:
    """Map the CLI's single-table JSON response to literal cells, never a partial row.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input.
    """
    try:
        text = data.decode()
        json.loads(text, object_pairs_hook=_object)
        document = msgspec.json.decode(text, type=object)
        if not _is_list(document) or len(document) != 1:
            raise ValueError
        table = document[0]
        if not _is_dict(table) or table.get("filename") != name:
            raise ValueError
        header, rows = table.get("header"), table.get("data")
        if not _is_list(header) or not header or not _is_list(rows):
            raise ValueError
        columns: list[str] = []
        for index, field_value in enumerate(header):
            if not _is_dict(field_value):
                raise ValueError
            if field_value.get("rowid") != index or type(field_value.get("rowid")) is not int:
                raise ValueError
            key = field_value.get("name")
            if not isinstance(key, str) or not key.strip() or not key.isprintable():
                raise ValueError
            columns.append(key)
        parsed_rows: list[list[str]] = []
        encode = json.JSONEncoder(ensure_ascii=False, allow_nan=False).encode
        for row_value in rows:
            if not _is_list(row_value) or len(row_value) != len(columns):
                raise ValueError
            parsed_rows.append([plain_text(encode(value)) for value in row_value])
        sample_total: int | None = None
        if "preview_total" in table:
            total = table.get("preview_total")
            if type(total) is not int or not 0 < len(rows) < total:
                raise ValueError
            sample_total = total
        return Table(columns, parsed_rows, sample_total)
    except (ValueError, RecursionError) as exc:
        msg = f"Expected one complete JSON table for {name}."
        raise ValueError(msg) from exc


def _invalid_constant(value: str) -> None:
    # Python's JSON decoder also accepts NaN and Infinity. The CLI never emits them.
    raise ValueError(value)


def inspect_report(data: bytes, request: LocalRequest, *, limit: int = LIMIT) -> str:
    """Validate a complete report, then return its original JSON.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input.
    """
    from PyPoE.game.source.builds import PatchVersion

    if len(data) > limit:
        msg = f"Over the {limit // 1024} KiB limit. No partial report shown. See Source."
        raise ValueError(msg)
    try:
        text = data.decode()
        json.loads(text, object_pairs_hook=_object, parse_constant=_invalid_constant)
        raw_report = msgspec.json.decode(text, type=object)
        if not _is_dict(raw_report):
            raise ValueError
        report = raw_report
        patch = report["patch"]
        raw_source = report["source"]
        if not _is_dict(raw_source):
            raise ValueError
        raw_item = raw_source["item"]
        if not _is_dict(raw_item):
            raise ValueError
        item = raw_item["Id"]
        tables = raw_source["tables"]
        hashes = (report["bundle_index_sha256"], report["source_sha256"])
        if (
            type(report["report_version"]) is not int
            or report["report_version"] != 1
            or "article" in report
            or report["language"] != request.language
            or (request.patch is not None and request.patch != patch)
            or not isinstance(patch, str)
            or not isinstance(item, str)
            or not item.isprintable()
            or not item.startswith("Metadata/")
            or (request.metadata_id is not None and item != request.metadata_id)
            or not _is_dict(tables)
            or not tables
            or not all(
                _is_list(rows) and rows and all(_is_dict(row) for row in rows)
                for rows in tables.values()
            )
            or not all(
                isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest)
                for digest in hashes
            )
        ):
            raise ValueError
        parsed_patch = PatchVersion(patch)
        if not parsed_patch.value:
            raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError) as exc:
        msg = "Expected one complete gem source report for this request."
        raise ValueError(msg) from exc
    return text


async def save_result(runner: Runner, target: Path, argv: tuple[str, ...]) -> tuple[str, str]:
    error = "Save interrupted. Check the destination before retrying."
    diagnostics = ""
    try:
        result = await runner(argv, durable=True)
        diagnostics = literal(result.stderr)
        if result.returncode:
            error = f"{diagnostics.strip()}\nCLI exit {result.returncode}.".strip()
        else:
            info = await asyncio.to_thread(target.stat, follow_symlinks=False)
            if result.stdout or not stat.S_ISREG(info.st_mode) or not info.st_size:
                msg = "No new file was verified. Check the destination before retrying."
                raise ValueError(msg)
            error = ""
    except asyncio.CancelledError:
        return error, diagnostics
    except (ValueError, OSError, RuntimeError) as exc:
        error = literal(str(exc).encode(errors="replace")) or "Check the destination."
    return error, diagnostics
