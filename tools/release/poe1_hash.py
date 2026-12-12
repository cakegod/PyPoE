"""Hash the rendered text of a full PoE 1 wiki dry run.

The gate runs every PoE 1 page builder and every PoE 1 Lua module with
``--all``-style selection, then hashes the same length-prefixed stream as the
PoE 2 gate. The page list records one ``sha256<TAB>title`` line per page and
is written next to the cached build, not committed.

Usage::

    python tools/release/poe1_hash.py --patch 3.30.0.9

Use ``--only items,skills`` to run a subset while debugging. The command never
writes to a wiki and never extracts images.
"""

from __future__ import annotations

import argparse
import hashlib
from argparse import Namespace
from collections.abc import Sequence
from pathlib import Path

from PyPoE.cli.data_paths import DEFAULT_CACHE_POE1, PatchVersion, resolve_data_root
from PyPoE.cli.fetch import FetchGame, latest_build
from PyPoE.cli.settings import config
from PyPoE.table_export.command import schema_version
from PyPoE.wiki.page_stream import PageDigest, encode_page, write_page_list

JOBS: tuple[tuple[str, str, str, str], ...] = (
    ("items", "items", "ItemsParser", "by_rowid"),
    ("skills", "skills", "SkillParser", "by_rowid"),
    ("mods", "mods", "ModParser", "by_rowid"),
    ("passives", "passives", "PassiveSkillParser", "by_rowid"),
    ("alt-passives", "passives", "AlternatePassiveSkillParser", "by_rowid"),
    ("areas", "areas", "AreaParser", "by_rowid"),
    ("monsters", "monsters", "MonsterParser", "by_rowid"),
    ("masteries", "masteries", "MasteryParser", "by_rowid"),
    ("incursion", "incursion", "IncursionRoomParser", "by_rowid"),
    ("maps", "maps", "MapsParser", "export_maps"),
    ("map-series", "maps", "MapsParser", "export_map_series"),
    ("atlas-nodes", "maps", "MapsParser", "export_atlas_nodes"),
)

LUA_JOBS = (
    "ot",
    "minimap",
    "monster",
    "packs",
    "bestiary",
    "blight",
    "crafting-bench",
    "delve",
    "harvest",
    "heist",
    "pantheon",
    "synthesis",
    "mercenaries",
)


def _arguments(patch: PatchVersion, root: Path, version: object) -> Namespace:
    return Namespace(
        format="template",
        start=0,
        end=None,
        store_images=False,
        convert_images=None,
        include_gems=True,
        exclude_gems=False,
        english_file_link=True,
        dat_version=version,
        data_root=str(root),
        quiet=True,
        name=[],
        all=True,
        rows=None,
        id=None,
        re_id=None,
        re_name=None,
        item_class=None,
        item_class_id=None,
        domain=None,
        generation_type=None,
        game_mode=None,
        alternate=False,
        map_series=None,
        map_series_id=None,
        map_kind="item",
        game=1,
        patch=patch,
    )


def _builders() -> list[tuple[str, tuple[type, str]]]:
    from importlib import import_module

    jobs: list[tuple[str, tuple[type, str]]] = []
    for name, module, cls, action in JOBS:
        parser: type = getattr(import_module(f"PyPoE.wiki.poe1.{module}"), cls)
        jobs.append((name, (parser, action)))
    for module in LUA_JOBS:
        parser: type = getattr(import_module("PyPoE.wiki.poe1.lua"), _lua_class(module))
        jobs.append((f"lua-{module}", (parser, "main")))
    return jobs


def _lua_class(module: str) -> str:
    from PyPoE.cli.export import LUA_POE1

    return LUA_POE1[module]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--patch", type=PatchVersion.parse, help="Exact PoE 1 build")
    parser.add_argument("--data-dir", type=Path, help="Read a local patch directory")
    parser.add_argument(
        "--schema",
        choices=("stable", "generated", "alpha", "beta"),
        default="generated",
        help="DAT schema (default: generated)",
    )
    parser.add_argument("--only", help="Comma-separated job names")
    args = parser.parse_args(argv)

    config.load(None)
    version = schema_version(1, args.schema)
    patch = args.patch or latest_build(FetchGame.POE1)
    root = resolve_data_root(
        poe2=False, data_dir=str(args.data_dir) if args.data_dir else None, patch=patch
    )
    jobs = _builders()
    if args.only:
        selected = {name.strip() for name in args.only.split(",")}
        jobs = [job for job in jobs if job[0] in selected]
        if not jobs:
            parser.error(f"no job matches {args.only!r}")

    digest = PageDigest()
    rows: list[tuple[str, str]] = []
    failed = 0
    for name, (parser_class, action) in jobs:
        parsed = _arguments(patch, root, version)
        try:
            source = parser_class(base_path=root, parsed_args=parsed)
            result = getattr(source, action)(parsed)
        except Exception as exc:
            failed += 1
            print(f"FAILED {name}: {type(exc).__name__}: {exc}", flush=True)
            continue
        count = 0
        for entry in result:
            text = entry.get("text") or ""
            if callable(text):
                text = text()
            pages = entry.get("wiki_page") or [{"page": entry.get("out_file")}]
            for page in pages:
                title = page.get("page") or entry.get("out_file") or name
                frame = encode_page(title, text.encode())
                digest.update(frame)
                rows.append((hashlib.sha256(text.encode()).hexdigest(), title))
                count += 1
        print(f"BUILT {name} {count}", flush=True)

    print(
        f"PAGE_HASH {digest.sha256} BYTES {digest.byte_count} PAGES {digest.pages} "
        f"FAILURES {failed}",
        flush=True,
    )
    directory = DEFAULT_CACHE_POE1 / patch.value
    if failed == 0 and directory.is_dir():
        summary = write_page_list(directory, rows)
        if summary:
            print(summary, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
