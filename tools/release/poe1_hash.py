"""Hash rendered PoE 1 pages and Lua modules without editing the wiki.

Run ``python tools/release/poe1_hash.py --patch BUILD`` to write the per-page
digests next to the cached build. Use ``--only items,skills`` to narrow a run."""

from __future__ import annotations

import argparse
import hashlib
from collections.abc import Sequence
from pathlib import Path

from PyPoE.cli.data_paths import parse_patch
from PyPoE.export.context import DataContext
from PyPoE.export.jobs import poe1_jobs
from PyPoE.export.options import BuilderOptions
from PyPoE.game.formats.identity import Language
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.game.source.fetch import FetchGame, latest_build
from PyPoE.support.settings import config
from PyPoE.wiki.page_stream import PageDigest, encode_page, write_page_list


def _builders():
    return [(job.name, job.command) for job in poe1_jobs()]


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--patch", type=parse_patch, help="Exact PoE 1 build")
    source.add_argument("--data-dir", type=Path, help="Read a local patch directory offline")
    parser.add_argument("--only", help="Comma-separated job names")
    args = parser.parse_args(argv)

    config.load(None)
    patch = None if args.data_dir else args.patch or latest_build(FetchGame.POE1)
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
    data = DataContext(str(root), Language("English"), patch, game=1)
    parsed = BuilderOptions(game=1, patch=patch, include_gems=True)
    for name, command in jobs:
        try:
            source = command.open(root, parsed, data)
            result = command.build(source, parsed)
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
    if not failed and patch and root.is_dir():
        summary = write_page_list(root, rows)
        if summary:
            print(summary, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
