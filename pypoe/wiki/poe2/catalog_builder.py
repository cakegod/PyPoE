"""Load a Goose catalog draft for the remaining Python release workflow."""

import re
from contextlib import ExitStack
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import cast

from pypoe.game.formats.table_paths import poe2_tables
from pypoe.game.source.manifest import pinned_index_sha256
from pypoe.game.source.native import run
from pypoe.support.progress import report_progress
from pypoe.support.strict_json import loads
from pypoe.wiki.poe2.catalog import Catalog, Dataset, TableIssue, read_manifest, verified_shards
lazy from pypoe.export.context import DataContext

_POE2 = 2
_MIN_DUPLICATE = 2


def _unindexed(value: object, count: int) -> dict[str, list[int]]:
    if not isinstance(value, dict):
        raise TypeError("Invalid unindexed table rows")
    groups: dict[str, list[int]] = {}
    seen: set[int] = set()
    for key, raw in cast("dict[str, object]", value).items():
        if not isinstance(raw, list):
            raise TypeError("Invalid unindexed table rows")
        rows: list[int] = []
        for n in cast("list[object]", raw):
            if type(n) is not int or not 0 <= n < count or n in seen or (rows and n <= rows[-1]):
                raise ValueError("Invalid unindexed table rows")
            seen.add(n)
            rows.append(n)
        if not rows or (key and len(rows) < _MIN_DUPLICATE):
            raise ValueError("Empty or incomplete unindexed table rows")
        groups[key] = rows
    if not groups:
        raise ValueError("Empty unindexed report")
    return groups


def _register_shards(stage: Path, draft: Catalog) -> None:
    if stage.is_symlink() or not stage.is_dir():
        raise ValueError("Missing catalog draft")
    names = {p.name for p in stage.iterdir() if not p.is_symlink()}
    if (
        names not in ({"catalog.lua", "tables.json", "data"}, {"catalog.lua", "tables.json"})
        or any(p.is_symlink() for p in stage.iterdir())
        or any(not (stage / n).is_file() for n in ("catalog.lua", "tables.json"))
    ):
        raise ValueError("Unexpected catalog draft files")
    if "data" in names and not draft.directory.is_dir():
        raise ValueError("Invalid catalog shard directory")
    if "data" in names:
        for path in draft.directory.iterdir():
            if (
                not re.fullmatch(r"[a-f0-9]{64}\.lua", path.name)
                or path.is_symlink()
                or not path.is_file()
                or path.stat().st_size > draft.page_bytes
            ):
                raise ValueError("Invalid catalog shard file")
            draft.shards[path.stem] = path


def _record(
    draft: Catalog, datasets: dict[str, Dataset], name: str, path: str | None, raw: object
) -> None:
    if not isinstance(raw, dict):
        raise TypeError(f"Expected a table report for {name}")
    row = cast("dict[str, object]", raw)
    if "path" not in row or row["path"] != path:
        raise ValueError(f"Unmatched catalog path for {name}")
    state = row.get("status")
    if state == "ready":
        ds = datasets.get(name)
        if not path or ds is None:
            raise ValueError(f"Unmatched ready table {name}")
        fields = row.get("fields")
        if (
            type(row.get("count")) is not int
            or tuple(row.get(k) for k in ("name", "digest", "count", "key", "build"))
            != (ds.name, ds.digest, ds.count, ds.key, ds.build)
            or not isinstance(fields, list)
            or not all(isinstance(k, str) for k in cast("list[object]", fields))
            or not re.fullmatch(r"[a-f0-9]{64}", str(row.get("sha256")))
        ):
            raise ValueError(f"Invalid ready table {name}")
        draft.record(name, ds)
        if "unindexed" in row:
            draft.unindexed[name] = _unindexed(row["unindexed"], ds.count)
    else:
        if not isinstance(state, str):
            raise TypeError(f"Invalid table status for {name}")
        issue = TableIssue(state)
        if (
            (path is None) != (issue is TableIssue.ABSENT)
            or name in datasets
            or (
                issue is not TableIssue.ABSENT
                and not (isinstance(row.get("reason"), str) and row["reason"])
            )
        ):
            raise ValueError(f"Invalid table issue for {name}")
        draft.record(name, issue)


def read_draft(
    stage: Path,
    paths: dict[str, str | None],
    identity: tuple[str, str, str],
    status: int,
    evidence: str,
) -> tuple[Catalog, dict[str, dict[str, object]]]:
    build, _, layout = identity
    if evidence != "\t".join(identity) + "\n":
        raise ValueError("Catalog worker identity does not match the pinned client and layout")
    draft = Catalog(stage / "data", build, expected=frozenset(paths), layout_digest=layout)
    _register_shards(stage, draft)
    report = loads((stage / "tables.json").read_bytes())
    if report.keys() != paths.keys():
        raise ValueError("Table report differs from independent client discovery")
    manifest = (stage / "catalog.lua").read_bytes().decode()
    datasets = read_manifest(manifest)
    for name, row in report.items():
        _record(draft, datasets, name, paths[name], row)
    if manifest != draft.manifest():
        raise ValueError("Inconsistent catalog manifest")
    if status != int(bool(draft.failures) or not draft.tables):
        raise ValueError("Unexpected catalog worker exit status")
    _ = verified_shards(draft, draft.tables)
    return draft, cast("dict[str, dict[str, object]]", report)


def install_draft(stage: Path, output: Path, draft: Catalog) -> Catalog:
    installed = replace(draft, directory=output / "data")
    with ExitStack() as undo:
        if draft.directory.exists():
            installed.directory.mkdir()
            _ = undo.callback(installed.directory.rmdir)
        for digest, src in draft.shards.items():
            dest = installed.directory / src.name
            dest.hardlink_to(src)
            _ = undo.callback(dest.unlink)
            installed.shards[digest] = dest
        for name in ("tables.json", "catalog.lua"):
            dest = output / name
            dest.hardlink_to(stage / name)
            _ = undo.callback(dest.unlink)
        for name, result in draft.outcomes.items():
            installed.record(name, result)
        installed.unindexed.update(draft.unindexed)
        _ = undo.pop_all()
    return installed


def build_catalog(
    context: DataContext, output: Path
) -> tuple[Catalog, dict[str, dict[str, object]]]:
    if context.game != _POE2 or context.patch is None or context.language != "English":
        raise ValueError("A pinned English PoE 2 client is required for catalog data")
    report_progress("Finding game tables")
    index = context.file_system.index
    if index is None:
        raise ValueError("An indexed PoE 2 client is required for table discovery")
    root, patch = Path(context.base_path).absolute(), context.patch
    spec = context.specification
    paths = {e.key.removesuffix(".dat"): e.path for e in poe2_tables(index, spec)}
    identity = (patch.value, pinned_index_sha256(root, patch), spec.layout_digest())
    with TemporaryDirectory(prefix=".pypoe-catalog-", dir=output) as temp:
        stage = Path(temp) / "draft"
        result = run("catalog-worker", str(root), patch.value, str(stage))
        if result.returncode not in {0, 1} or not stage.is_dir():
            raise ValueError(result.stderr.strip() or "Catalog worker did not produce a draft")
        draft, report = read_draft(stage, paths, identity, result.returncode, result.stdout)
        return install_draft(stage, output, draft), report
