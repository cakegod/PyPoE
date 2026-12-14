"""Adapt table commands to a shared export plan and a format writer."""

from __future__ import annotations

import sys
from argparse import Namespace
from pathlib import Path
from shutil import copyfileobj
from tempfile import SpooledTemporaryFile, TemporaryDirectory

from PyPoE.cli.arguments import UsageError, json_needs_ascii
from PyPoE.game import schemas
from PyPoE.game.formats.identity import Language
from PyPoE.game.formats.table_paths import table_candidates
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.source.builds import DEFAULT_BUILD, PatchVersion
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.atomic import atomic_output
from PyPoE.support.diagnostics import console
from PyPoE.support.names import NoNameMatches, matching_names
from PyPoE.support.settings import LANGUAGES, config, validate
from PyPoE.table_export.plan import DatExportError, ExportPlan, iter_dat_files


def search_schema(game: int, patch: PatchVersion | str | None) -> Specification:
    """Bundled names never need a local game installation."""
    if game == 2:
        return schemas.load_for_poe2_patch(patch or DEFAULT_BUILD)
    return schemas.load()


def list_tables(args: Namespace) -> int:
    if args.patch and args.game != 2:
        raise UsageError("Table names vary by patch only for PoE 2.")
    specification = search_schema(args.game, args.patch)
    try:
        names = matching_names(specification, args.query, "table")
    except NoNameMatches:
        return 0
    print("\n".join(names))
    return 0


def _loose_language(root: Path, game: int, name: str) -> bool:
    """Preserve exact local folder names, including custom translations."""
    if name == ".." or Path(name).name != name:
        return False
    data = root / "Data"
    return (data / name).is_dir() or (game == 2 and (data / "Balance" / name).is_dir())


def table_language(root: Path, game: int, name: str) -> str:
    """Resolve the same language for direct exports and explicit terminal previews."""
    if name in LANGUAGES or _loose_language(root, game, name):
        return name
    return validate("language", name)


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
    legacy_path: object = None if args.data_dir else config.option.get("ggpk_path")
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
            ExportPlan.select(search_schema(args.game, args.patch), names, Language(language))
        raise
    language = table_language(root, args.game, language)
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


def _check_destination(target: Path, plan: ExportPlan, root: Path, *, directory: bool) -> None:
    if target.exists() or target.is_symlink():
        kind = "directory" if directory else "file"
        raise DatExportError(f"{target} already exists. Choose a new {kind}.")

    from PyPoE.game.storage.bundle import Index

    # A fresh JSON file can still change what the next lookup reads: for
    # example a missing French table currently falling back to English.
    resolved = target.resolve()

    def protect(name: str) -> None:
        source = (root / name).resolve()
        if resolved.is_relative_to(source) or (not directory and source.is_relative_to(resolved)):
            raise DatExportError(
                f"Output would shadow game data at {name}. Choose a separate destination."
            )

    for name in ("manifest.json", "Content.ggpk", Index.PATH):
        protect(name)
    for table in plan.tables:
        for name in table_candidates(
            table.requested,
            sequel=plan.specification.sequel,
            language=plan.language,
            prefer_x64=True,
        ):
            protect(name)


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
        _check_destination(target, plan, root, directory=False)
        target.parent.mkdir(parents=True, exist_ok=True)
        with (
            atomic_output(target, overwrite=False) as temporary,
            temporary.open("w", encoding="utf-8") as file,
        ):
            count = write_tables(file.write, tables, options)
            file.write("\n")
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
    _check_destination(target_dir, plan, root, directory=True)
    parent = target_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    targets = []
    with TemporaryDirectory(prefix=".pypoe-", dir=parent) as temp:
        staged = Path(temp) / "tables"
        staged.mkdir()
        for table in iter_dat_files(plan, root):
            target = target_dir / Path(table.request.key).with_suffix(".parquet").name
            if (staged / target.name).exists():
                raise DatExportError(f"Multiple tables would write {target.name}")
            write_table(staged / target.name, table.reader)
            # Rows point back to their table. Drop them before decoding the next one.
            table.reader.table_data.clear()
            targets.append(target)

        staged.rename(target_dir)
    console(f'Wrote {len(targets)} Parquet file(s) to "{target_dir}"')
    return 0
