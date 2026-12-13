"""Adapt table commands to a shared export plan and a format writer."""

from __future__ import annotations

import sys
from argparse import Namespace
from pathlib import Path
from shutil import copyfileobj
from tempfile import SpooledTemporaryFile, TemporaryDirectory

from PyPoE.cli.arguments import json_needs_ascii
from PyPoE.game import schemas
from PyPoE.game.formats.identity import Language
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.atomic import atomic_output
from PyPoE.support.diagnostics import console
from PyPoE.support.names import matching_names
from PyPoE.support.settings import LANGUAGES, config, validate
from PyPoE.table_export.plan import DatExportError, ExportPlan, iter_dat_files


def _search_schema(args: Namespace) -> Specification:
    if args.game == 2:
        return schemas.load_for_poe2_patch(args.patch or DEFAULT_BUILD)
    return schemas.load()


def list_tables(args: Namespace) -> int:
    if args.patch and args.game != 2:
        raise DatExportError("Table names vary by patch only for PoE 2.")
    specification = _search_schema(args)
    print("\n".join(matching_names(specification, args.query, "table")))
    return 0


def _loose_language(root: Path, game: int, name: str) -> bool:
    """Preserve exact local folder names, including custom translations."""
    if name == ".." or Path(name).name != name:
        return False
    data = root / "Data"
    return (data / name).is_dir() or (game == 2 and (data / "Balance" / name).is_dir())


def _plan(args: Namespace) -> tuple[ExportPlan, Path]:
    language: object = config.get("language") if args.language is None else args.language
    names: object = args.files
    if not isinstance(language, str) or not language:
        raise DatExportError("Invalid language")
    if names is not None and (
        not isinstance(names, list) or not all(isinstance(n, str) for n in names)
    ):
        raise DatExportError("Expected a list of DAT table names")
    # Older configurations stored PoE 2 installations under ggpk_path.
    legacy_path: object = config.option.get("ggpk_path")
    try:
        root = resolve_data_root(
            poe2=args.game == 2,
            base_path=legacy_path if isinstance(legacy_path, str) else None,
            data_dir=args.data_dir,
            patch=args.patch,
        )
    except FileNotFoundError:
        # Give a spelling correction before asking for a potentially large download.
        if names:
            ExportPlan.select(_search_schema(args), names, Language(language))
        raise
    if language not in LANGUAGES and not _loose_language(root, args.game, language):
        language = validate("language", language)
    if args.game == 2:
        from PyPoE.game.source.manifest import poe2_build

        patch = poe2_build(root, args.patch)
        spec = schemas.load_for_poe2_patch(patch)
        layout = patch.value if patch else "base layout, use --patch BUILD to specify a version"
        console(f"DAT schema: PoE 2 {layout} ({language})")
    else:
        spec = schemas.load()
        console(f"DAT schema: PoE 1 ({language})")
    return ExportPlan.select(spec, names, Language(language)), root


def export_json(args: Namespace) -> int:
    from PyPoE.table_export.json import JsonOptions, can_stream_directly, write_tables

    plan, root = _plan(args)
    options = JsonOptions(
        compact=args.compact,
        ascii=args.ascii or json_needs_ascii(args.target),
        objects=args.objects,
        virtual_fields=args.virtual_fields,
        record_length=args.record_length,
    )
    tables = iter_dat_files(plan, root)
    if args.target is None:
        if can_stream_directly(plan):
            write_tables(sys.stdout.write, tables, options)
        else:
            with SpooledTemporaryFile(mode="w+", encoding="utf-8", max_size=2**20) as buffer:
                write_tables(buffer.write, tables, options)
                buffer.seek(0)
                copyfileobj(buffer, sys.stdout)
        print()
    else:
        target: Path = args.target.expanduser()
        target.parent.mkdir(parents=True, exist_ok=True)
        with atomic_output(target) as temporary, temporary.open("w", encoding="utf-8") as file:
            count = write_tables(file.write, tables, options)
        console(f'Wrote {count} table(s) to "{target}"')
    return 0


def export_parquet(args: Namespace) -> int:
    try:
        import pyarrow.parquet  # noqa: F401 - Check the optional dependency before loading data.
    except ModuleNotFoundError as exc:
        if exc.name != "pyarrow":
            raise
        raise DatExportError(
            "Parquet needs PyArrow. From the PyPoE project folder, choose your install method:\n"
            '  uv tool: uv tool install --force ".[parquet]"\n'
            '  pip (active virtual environment): python -m pip install ".[parquet]"\n'
            "  From source: replace pypoe with uv run --locked --no-dev --extra parquet pypoe"
        ) from exc

    from PyPoE.table_export.parquet import write_table

    plan, root = _plan(args)
    target_dir: Path = args.target.expanduser()
    # Stream to the destination filesystem, but don't publish early tables if a later
    # table is missing, malformed or fails to write.
    existing = target_dir.is_dir()
    parent = target_dir if existing else target_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    targets = []
    with TemporaryDirectory(prefix=".pypoe-", dir=parent) as temp:
        staged = Path(temp) / "tables"
        staged.mkdir()
        for table in iter_dat_files(plan, root):
            target = target_dir / Path(table.request.key).with_suffix(".parquet").name
            if target.is_dir():
                raise DatExportError(f"Expected an output file, found a directory: {target}")
            write_table(staged / target.name, table.reader)
            # Rows point back to their table. Drop them before decoding the next one.
            table.reader.table_data.clear()
            targets.append(target)

        if existing:
            for target in targets:
                (staged / target.name).replace(target)
        else:
            staged.rename(target_dir)
    print(f'Wrote {len(targets)} Parquet file(s) to "{target_dir}"')
    return 0
