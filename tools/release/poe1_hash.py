"""Hash rendered PoE 1 pages and Lua modules without editing the wiki.

Run ``python tools/release/poe1_hash.py --patch BUILD`` to write the per-page
digests next to the cached build. Use ``--only items,skills`` to narrow a run.
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
from typing import TYPE_CHECKING

from PyPoE.cli.data_paths import parse_patch
from PyPoE.export.context import DataContext
from PyPoE.export.jobs import release_jobs
from PyPoE.export.options import BuilderOptions
from PyPoE.export.page_stream import PageDigest, encode_page, write_page_list
from PyPoE.game.formats.identity import Language
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.game.source.fetch import FetchGame, latest_build
from PyPoE.support.settings import config

if TYPE_CHECKING:
    from collections.abc import Sequence

    from PyPoE.export.catalog import BuilderCommand
    from PyPoE.export.draft import Draft
    from PyPoE.game.source.builds import PatchVersion


class _Options(argparse.Namespace):
    patch: PatchVersion | None = None
    data_dir: Path | None = None
    only: str | None = None


def _parse_options(argv: Sequence[str] | None) -> tuple[argparse.ArgumentParser, _Options]:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group()
    assert source.add_argument("--patch", type=parse_patch, help="Exact PoE 1 build") is not None
    assert (
        source.add_argument("--data-dir", type=Path, help="Read a local patch directory offline")
        is not None
    )
    assert parser.add_argument("--only", help="Comma-separated job names") is not None
    options = _Options()
    assert parser.parse_args(argv, namespace=options) is not None
    return parser, options


def _builders() -> list[tuple[str, BuilderCommand]]:
    return [(job.name, job.command) for job in release_jobs(game=1)]


def _selected_jobs(
    parser: argparse.ArgumentParser, options: _Options
) -> list[tuple[str, BuilderCommand]]:
    jobs = _builders()
    if options.only:
        selected = {name.strip() for name in options.only.split(",")}
        jobs = [job for job in jobs if job[0] in selected]
        if not jobs:
            parser.error(f"no job matches {options.only!r}")
    return jobs


def _register_draft(
    digest: PageDigest,
    rows: list[tuple[str, str]],
    draft: Draft,
    fallback: str,
) -> int:
    body = draft.text.encode()
    count = 0
    for title in draft.titles or (draft.out_file or fallback,):
        digest.update(encode_page(title, body))
        rows.append((hashlib.sha256(body).hexdigest(), title))
        count += 1
    return count


def main(argv: Sequence[str] | None = None) -> int:
    parser, options = _parse_options(argv)
    config.load(None)
    patch = None if options.data_dir else options.patch or latest_build(FetchGame.POE1)
    root = resolve_data_root(
        poe2=False, data_dir=str(options.data_dir) if options.data_dir else None, patch=patch
    )
    jobs = _selected_jobs(parser, options)
    digest = PageDigest()
    rows: list[tuple[str, str]] = []
    failed = 0
    data = DataContext(str(root), Language("English"), patch, game=1)
    parsed = BuilderOptions(game=1, patch=patch)
    for name, command in jobs:
        try:
            source = command.open(root, parsed, data)
            result = command.build(source, parsed)
        except (LookupError, OSError, TypeError, ValueError) as exc:
            failed += 1
            print(f"FAILED {name}: {type(exc).__name__}: {exc}", flush=True)
            continue
        count = 0
        for title, reason in result.failures:
            failed += 1
            print(f"FAILED {name} {title}: {reason}", flush=True)
        for draft in result:
            count += _register_draft(digest, rows, draft, name)
        print(f"BUILT {name} {count}", flush=True)

    print(
        f"PAGE_HASH {digest.sha256} BYTES {digest.byte_count} PAGES {digest.pages} FAILURES {failed}",
        flush=True,
    )
    if not failed and patch and root.is_dir():
        summary = write_page_list(root, rows)
        if summary:
            print(summary, flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
