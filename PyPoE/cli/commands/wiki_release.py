"""One release run from an exact PoE 2 build to verified wiki revisions."""

import argparse
import sys
from itertools import chain
from pathlib import Path

from PyPoE.cli.arguments import output_directory
from PyPoE.cli.data_paths import parse_patch
from PyPoE.game.source.builds import DEFAULT_BUILD, DEFAULT_CACHE_POE2
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.diagnostics import console
from PyPoE.wiki.poe2.publishing.release.contracts import TOPICS
from PyPoE.wiki.poe2.publishing.release.log import Change, ReleaseLog
from PyPoE.wiki.poe2.publishing.release.writer import ReleaseWriter
from PyPoE.wiki.poe2.site import DATA_ASSETS, GEM_ASSETS, Asset, inspect_site


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--patch",
        type=parse_patch,
        default=DEFAULT_BUILD,
        metavar="BUILD",
        help=f"Exact client build (default: {DEFAULT_BUILD.value})",
    )
    parser.add_argument(
        "--data-dir", metavar="DIR", help="Use an existing client cache instead of downloading"
    )
    parser.add_argument(
        "--snapshot",
        type=Path,
        metavar="FILE",
        help="Preview against pages.jsonl.gz from update audit without contacting the wiki",
    )
    parser.add_argument(
        "--only",
        nargs="+",
        choices=TOPICS,
        metavar="TOPIC",
        help="Limit the run to " + ", ".join(TOPICS),
    )
    parser.add_argument(
        "--create",
        action="store_true",
        help="Include new articles and data pages, using create-only edits",
    )
    parser.add_argument(
        "--install-site",
        action="store_true",
        help="Include missing readers and known upstream upgrades for the selected topics",
    )
    parser.add_argument(
        "-o",
        "--output",
        type=output_directory,
        default=DEFAULT_CACHE_POE2 / "releases",
        metavar="DIR",
        help="Reports, plans and logs (default: %(default)s)",
    )
    publishing = parser.add_argument_group("Publishing")
    publishing.add_argument(
        "--publish", action="store_true", help="Apply eligible changes to the live wiki as a bot"
    )
    publishing.add_argument(
        "--limit",
        type=int,
        metavar="N",
        help="Cap the number of submitted edits, including site changes",
    )
    publishing.add_argument(
        "--batch-size",
        type=int,
        default=25,
        metavar="N",
        help="Verify every N saves (1-50, default: 25)",
    )
    publishing.add_argument(
        "--no-input", action="store_true", help="Require bot credentials from the environment"
    )
    parser.set_defaults(func=run, needs_config=True)


def _site(writer: ReleaseWriter, install: bool, assets: tuple[Asset, ...] = GEM_ASSETS) -> bool:
    log = writer.log
    ready = True
    for asset, page, status in inspect_site(writer.api, assets):
        if status in {"current", "keep wrapper"}:
            log.note("site", "current", asset.title, status)
            continue
        if status == "site edits" and page is not None:
            log.note(
                "site",
                "review",
                asset.title,
                "Site-specific edits retained. Compare with 'pypoe update site --check'.",
            )
            # Customized modules can support the contract. The live render probe decides.
            if (
                asset in GEM_ASSETS
                and asset.model == "Scribunto"
                and "decorate_gem" not in page.text
            ):
                ready = False
            continue
        if page is not None and status in {"create", "upgrade"} and install and ready:
            change = Change("site", page, asset.text)
            if log.propose(change):
                writer.apply([change])
                if not log.publish or (log.last.get(asset.title) or {}).get("saved"):
                    continue
        log.note(
            "site", "review", asset.title, f"{status}. Check the site kit or use --install-site."
        )
        ready = False
    return ready


def _apply(writer: ReleaseWriter, changes: dict[str, list[Change]], install: bool) -> None:
    from PyPoE.wiki.poe2.article import article_fields
    from PyPoE.wiki.poe2.site import preview_gem

    gems = changes.pop("gems", [])
    ready = _site(writer, install) if gems or install else True
    if not writer.log.publish:
        return
    if gems and writer.remaining != 0:
        problem = "Site readers need installation or a manual merge"
        samples: dict[tuple[str, bool, bool], Change] = {}
        if ready:
            for change in gems[: writer.remaining]:
                fields = article_fields(change.text)
                shape = (
                    fields["class_id"],
                    "skill_section2_text" in fields,
                    "skill_section1_name" in fields,
                )
                samples.setdefault(shape, change)
            try:
                for sample in samples.values():
                    preview_gem(writer.api, sample.title, sample.text)
            except ValueError as exc:
                problem, ready = str(exc), False
        if not ready:
            for change in gems:
                writer.log.note("gems", "blocked", change.title, problem)
        else:
            # Verify a representative of every card shape before the bulk of the queue.
            writer.apply(list(samples.values()))
            pilots = {s.title for s in samples.values()}
            rest = [c for c in gems if c.title not in pilots]
            if all(writer.log.last.get(title, {}).get("saved") for title in pilots):
                writer.apply(rest)
            else:
                for change in rest:
                    writer.log.note("gems", "blocked", change.title, "A pilot page was not saved")
    elif gems:
        writer.apply(gems)
    for group in changes.values():
        writer.apply(group)


def run(args: argparse.Namespace) -> int:
    from PyPoE.cli.commands.wiki_update import _cached_patch, _credentials
    from PyPoE.cli.release_inventory import build_inventory
    from PyPoE.game.formats.identity import Language
    from PyPoE.game.source.manifest import pinned_index_sha256
    from PyPoE.wiki.poe2.parser import DataContext
    from PyPoE.wiki.poe2.publishing.release.compare import compare_wiki
    from PyPoE.wiki.poe2.publishing.update_api import WikiAPI
    from PyPoE.wiki.poe2.publishing.wiki_snapshot import (
        NAMESPACES,
        SnapshotWiki,
        import_wiki,
        read_snapshot,
    )

    if args.snapshot and args.publish:
        raise ValueError("--snapshot is for previews. Publishing requires fresh wiki revisions.")
    if args.limit is not None and args.limit < 1:
        raise ValueError("--limit must be a positive number of edits")
    if not 1 <= args.batch_size <= 50:
        raise ValueError("--batch-size must be between 1 and 50")
    topics = set(args.only or TOPICS)
    interactive = not args.no_input and sys.stdin.isatty() and sys.stdout.isatty()
    with ReleaseLog(args.output.expanduser(), args.patch.value, args.publish) as log:
        complete = False
        try:
            console(f"PoE 2 {args.patch.value} · {log.metadata['mode']} · {log.directory}")
            if args.snapshot:
                reader = api = SnapshotWiki(read_snapshot(args.snapshot))
                log.metadata["snapshot"] = str(args.snapshot)
            else:
                reader = api = WikiAPI()
                if "todos" in topics:
                    reader = SnapshotWiki(
                        import_wiki(api, DEFAULT_CACHE_POE2 / "wiki-pages.sqlite3", NAMESPACES)
                    )
            root, digest = Path("."), ""
            if topics - {"uniques", "todos"}:
                root = (
                    resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
                    if args.data_dir
                    else _cached_patch(args.patch)
                )
                digest = pinned_index_sha256(root, args.patch)
                log.metadata["bundle_index_sha256"] = digest
            context = DataContext(str(root), Language("English"), args.patch)
            inventory = build_inventory(context, topics, log.directory, digest, args.debug)
            del context
            log.metadata["sources"] = inventory.sources
            log.metadata["generated"] = {k: len(v) for k, v in inventory.pages.items()}
            for group, title, reason in inventory.failures:
                log.note(group, "error", title, reason)
            console("Matching wiki pages to game data…")
            changes = compare_wiki(
                reader,
                log,
                chain.from_iterable(inventory.pages.values()),
                topics,
                create=args.create,
            )
            writer = ReleaseWriter(
                api,
                log,
                lambda: _credentials(interactive),
                batch_size=args.batch_size,
                limit=args.limit,
            )
            _apply(writer, changes, args.install_site and "gems" in topics)
            if inventory.catalog:
                from PyPoE.wiki.poe2.publishing.release.publish_catalog import publish_catalog

                ready = _site(writer, args.install_site, DATA_ASSETS)
                publish_catalog(writer, inventory.catalog, create=args.create, ready=ready)
            complete = True
        except Exception as exc:
            log.note("run", "error", "Release interrupted", str(exc))
            raise
        finally:
            result = log.finish(complete)
        return result
