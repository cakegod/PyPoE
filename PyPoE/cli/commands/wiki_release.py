"""One release run from an exact PoE 2 build to verified wiki revisions."""

import argparse
import sys
from itertools import chain
from pathlib import Path

from PyPoE.cli.arguments import add_wiki_cache, add_wiki_reader, nonblank, output_directory
from PyPoE.cli.commands.release_artwork import ReleaseArtwork
from PyPoE.cli.data_paths import parse_patch
from PyPoE.game.source.builds import DEFAULT_BUILD, DEFAULT_CACHE_POE2
from PyPoE.game.source.discovery import resolve_data_root
from PyPoE.support.diagnostics import console
from PyPoE.support.progress import report_progress
from PyPoE.wiki.poe2.publishing.release import TOPICS, run_name
from PyPoE.wiki.poe2.publishing.release.log import Change, ReleaseLog
from PyPoE.wiki.poe2.publishing.release.selection import ARTWORK_TOPICS, Selection
from PyPoE.wiki.poe2.publishing.release.writer import ReleaseWriter
from PyPoE.wiki.poe2.site import DATA_ASSETS, GEM_ASSETS, Asset, inspect_site


def _positive(value: str) -> int:
    result = int(value)
    if result < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return result


def add_arguments(parser: argparse.ArgumentParser, *, publish: bool) -> None:
    parser.add_argument(
        "--patch",
        type=parse_patch,
        default=None if publish else DEFAULT_BUILD,
        required=publish,
        metavar="BUILD",
        help="Exact local build" + ("" if publish else f" (default: {DEFAULT_BUILD.value})"),
    )
    parser.add_argument(
        "--data-dir", type=nonblank, metavar="DIR", help="Use this local game directory"
    )
    if publish:
        parser.add_argument(
            "--limit",
            type=_positive,
            required=True,
            metavar="N",
            help="Maximum wiki writes, including reviewed PNG uploads and site changes",
        )
        parser.add_argument(
            "--batch-size",
            type=_positive,
            choices=range(1, 51),
            default=25,
            metavar="N",
            help="Verify every N saves (1-50, default: 25)",
        )
        parser.add_argument(
            "--no-input", action="store_true", help="Require bot credentials from the environment"
        )
        parser.set_defaults(live=True, snapshot=None)
    else:
        source = parser.add_mutually_exclusive_group(required=True)
        source.add_argument(
            "--live", action="store_true", help="Compare against live wiki revisions"
        )
        source.add_argument(
            "--wiki-snapshot",
            dest="snapshot",
            type=Path,
            metavar="FILE",
            help="Compare with pages.jsonl.gz from wiki audit without contacting the wiki",
        )
        add_wiki_reader(parser)
        parser.add_argument(
            "--discovery",
            choices=("smart", "quick", "exhaustive"),
            help="Live gem/item discovery: smart (default), quick (titles only), or exhaustive",
        )
        parser.add_argument(
            "--seed-dump",
            type=Path,
            metavar="FILE",
            help="Seed the live preview cache with trusted PoE2Wiki XML (.gz/.bz2 supported)",
        )
        parser.set_defaults(no_input=True, limit=None, batch_size=25)
    parser.add_argument(
        "--run-id",
        type=run_name,
        metavar="NAME",
        help="New report folder under STATE_DIR/BUILD (default: automatic)",
    )
    scope = parser.add_mutually_exclusive_group(required=publish)
    scope.add_argument(
        "--topic",
        action="append",
        choices=tuple(TOPICS),
        metavar="TOPIC",
        help="Repeat to select topics: "
        + ", ".join(TOPICS)
        + ". Use implicit alone for missing base item modifiers.",
    )
    scope.add_argument(
        "--all", action="store_true", help="Include every topic" + ("" if publish else " (default)")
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
        "--allow-download",
        action="store_true",
        help="Download missing artwork bundles from the matching game CDN",
    )
    parser.add_argument(
        "--reviewed",
        type=Path,
        metavar="FILE",
        help="Recheck only reviewed plan.jsonl rows, including their listed PNG uploads",
    )
    parser.add_argument(
        "--reviewed-sha256",
        metavar="DIGEST",
        help="Require the exact reviewed file confirmed by the editor",
    )
    parser.add_argument(
        "--state-dir",
        dest="output",
        type=output_directory,
        default=DEFAULT_CACHE_POE2 / "releases",
        metavar="DIR",
        help="Reports, baselines and logs (default: %(default)s)",
    )
    add_wiki_cache(parser)
    parser.set_defaults(func=run, publish=publish)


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
                "Site-specific edits retained. Compare with 'pypoe site export --live'.",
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


def _apply(
    writer: ReleaseWriter,
    changes: dict[str, list[Change]],
    install: bool,
    artwork: ReleaseArtwork | None = None,
) -> None:
    from PyPoE.wiki.poe2.article import article_fields
    from PyPoE.wiki.poe2.site import preview_gem, preview_modifiers

    reviewed = [c for group in changes.values() for c in group if c.uploads]
    changes = {key: [c for c in group if c.edits_text] for key, group in changes.items()}
    gems = changes.pop("gems", [])
    ready = _site(writer, install) if gems or install else True
    if not writer.log.publish:
        return
    if mods := changes.get("mods"):
        preview_modifiers(writer.api, mods[: writer.remaining])
    samples: dict[tuple[str, bool, bool], Change] = {}
    if gems and writer.remaining != 0:
        problem = "Site readers need installation or a manual merge"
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
            if reviewed:
                return
    if reviewed:
        if artwork is None:
            raise ValueError("Reviewed files require a live artwork check.")
        artwork.publish(reviewed)
    if gems and writer.remaining != 0:
        if ready:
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
    from PyPoE.wiki.poe2.publishing.job_api import JobAPI
    from PyPoE.wiki.poe2.publishing.release.compare import compare_wiki
    from PyPoE.wiki.poe2.publishing.update_api import WikiAPI, sign_in_reader
    from PyPoE.wiki.poe2.publishing.wiki_snapshot import (
        NAMESPACES,
        NamespacePreview,
        SnapshotWiki,
        import_wiki,
        read_snapshot,
    )

    login_reader = not args.publish and args.login_reader
    if login_reader and args.snapshot:
        raise ValueError("--login-reader requires --live")
    if args.snapshot and args.publish:
        raise ValueError(
            "--wiki-snapshot is for previews. Publishing requires fresh wiki revisions."
        )
    if args.limit is not None and args.limit < 1:
        raise ValueError("--limit must be a positive number of edits")
    if not 1 <= args.batch_size <= 50:
        raise ValueError("--batch-size must be between 1 and 50")
    topics = {TOPICS[topic] for topic in args.topic} if args.topic else set(TOPICS.values())
    implicit = bool(args.topic and "implicit" in args.topic)
    if implicit and set(args.topic) != {"implicit"}:
        raise ValueError("Use --topic implicit alone to check missing base item modifiers.")
    selection = None
    if args.reviewed is not None:
        if args.install_site:
            raise ValueError("Review and install site readers separately from --reviewed articles.")
        selection = Selection.read(args.reviewed.expanduser(), topics, create=args.create)
        if implicit and any(row.page_id for row in selection.pending.values()):
            raise ValueError("--topic implicit can only create missing modifier pages.")
        topics = {row.topic for row in selection.pending.values()}
    if args.reviewed_sha256 is not None and (
        selection is None or args.reviewed_sha256 != selection.digest
    ):
        raise ValueError(
            "The reviewed file does not match the confirmed selection. Review it again."
        )
    uploads = selection.uploads if selection else {}
    if args.publish and selection and uploads and args.limit < selection.edit_count + len(uploads):
        raise ValueError("Set --limit high enough for all selected article edits and PNG uploads.")
    uses_existing = selection and any(row.reuse_icon for row in selection.pending.values())
    check_files = (
        args.live
        and bool(topics & ARTWORK_TOPICS)
        and (not args.publish or bool(uploads) or uses_existing)
    )
    if args.allow_download and not (
        args.live and topics & ARTWORK_TOPICS and (not args.publish or selection)
    ):
        raise ValueError("--allow-download requires a live comparison or reviewed artwork.")
    live_items = args.live and "todos" not in topics and bool(topics & {"gems", "items"})
    if not args.publish and args.discovery and not live_items:
        raise ValueError("--discovery requires a live gem or item preview without todos")
    if (
        not args.publish
        and args.seed_dump
        and (not args.live or args.discovery == "quick" or not (live_items or "todos" in topics))
    ):
        raise ValueError("--seed-dump requires live item, gem or todo discovery, not Quick")
    interactive = not args.no_input and sys.stdin.isatty() and sys.stdout.isatty()
    with ReleaseLog(
        args.output.expanduser(),
        args.patch.value,
        args.publish,
        run_id=getattr(args, "run_id", None),
    ) as log:
        log.metadata["topics"] = sorted(topics)
        if implicit:
            log.metadata["scope"] = "implicit"
        log.metadata["language"] = "English"
        if selection is not None:
            log.metadata["reviewed"] = {
                "path": str(args.reviewed),
                "sha256": selection.digest,
                "count": len(selection.pending),
            }
        if args.snapshot:
            log.metadata["snapshot"] = str(args.snapshot)
        if args.data_dir:
            log.metadata["data_dir"] = str(args.data_dir)
        complete = False
        try:
            console(f"PoE 2 {args.patch.value} · {log.metadata['mode']} · {log.directory}")
            root, digest = Path("."), ""
            if topics - {"uniques", "todos"}:
                root = (
                    resolve_data_root(poe2=True, patch=args.patch, data_dir=args.data_dir)
                    if args.data_dir
                    else _cached_patch(args.patch)
                )
                log.metadata["data_dir"] = str(root)
                digest = pinned_index_sha256(root, args.patch)
                log.metadata["bundle_index_sha256"] = digest
            item_pages = None
            if args.snapshot:
                reader = api = SnapshotWiki(read_snapshot(args.snapshot))
            else:
                job = (
                    JobAPI.inherited()
                    if login_reader or (args.publish and selection is not None)
                    else None
                )
                reader = api = job or WikiAPI()
                log.metadata["wiki_requests"] = api.request_stats
                if login_reader:
                    try:
                        if job is None:
                            sign_in_reader(api)
                    except ValueError:
                        log.metadata["reader_login_failed"] = True
                        raise
                    log.metadata["read_batch_limit"] = api.title_limit
                    console(f"Authenticated reads · up to {api.title_limit} pages per batch")
                cache = args.cache.expanduser()
                if (
                    login_reader
                    and api.title_limit == 500
                    and selection is None
                    and "todos" not in topics
                ):
                    from PyPoE.wiki.poe2.publishing.preview_cache import PreviewCache

                    api.preview_cache = PreviewCache(cache, api.reader_name)
                    log.metadata["reused_indexes"] = api.preview_cache.reused
                if not args.publish and args.seed_dump:
                    from PyPoE.wiki.poe2.publishing.wiki_dump import seed_dump

                    log.metadata["seed_pages"] = seed_dump(args.seed_dump.expanduser(), cache)
                if "todos" in topics:
                    reader = SnapshotWiki(
                        import_wiki(api, cache, NAMESPACES, preview=not args.publish)
                    )
            context = DataContext(str(root), Language("English"), args.patch)
            inventory = build_inventory(
                context, {"implicit"} if implicit else topics, log.directory, digest, args.debug
            )
            del context
            topic = next(iter(topics)) if len(topics) == 1 else None
            if (
                login_reader
                and api.title_limit == 500
                and selection is None
                and topic in {"mods", "passives", "areas"}
                and len(inventory.pages.get(topic, ())) > api.title_limit
            ):
                from PyPoE.wiki.poe2.publishing.release.contracts import FAMILIES

                namespace = FAMILIES[topic].namespace
                namespace_stats: dict[str, int] = {}
                log.metadata["namespace_index"] = namespace_stats
                reader = NamespacePreview(
                    api,
                    import_wiki(api, cache, [namespace], stats=namespace_stats, preview=True),
                    namespace,
                )
            writer = ReleaseWriter(
                api,
                log,
                lambda: _credentials(interactive),
                batch_size=args.batch_size,
                limit=args.limit,
            )
            if args.publish and selection is not None:
                writer.sign_in_for_checks(upload=bool(uploads))
            if live_items and (selection or not args.publish):
                from PyPoE.wiki.poe2.publishing.release.discovery import item_exclusions

                mode = "reviewed" if selection else args.discovery or "smart"
                log.metadata["discovery"] = mode
                if mode == "quick":
                    console("Quick preview: title lookups can miss renamed or duplicate articles.")
                    item_pages = ()
                else:
                    # Cargo can lag behind a move or a changed game ID. Never
                    # let its classification hide a competitor during preflight.
                    exclude = set()
                    if mode == "smart":
                        sources = [
                            page for t in ("gems", "items") for page in inventory.pages.get(t, ())
                        ]
                        exclude = item_exclusions(api, sources, topics, log.metadata)
                    stats: dict[str, int] = {}
                    log.metadata["item_index"] = stats
                    item_pages = import_wiki(
                        api,
                        cache,
                        [0],
                        items_only=True,
                        exclude=exclude,
                        stats=stats,
                        preview=selection is None,
                    )
            log.metadata["sources"] = inventory.sources
            log.metadata["generated"] = {k: len(v) for k, v in inventory.pages.items()}
            # Skipped records have no proposed edit. A missing selected
            # projection is reported by the batch preflight as a conflict.
            if selection is None:
                for group, title, reason in inventory.skipped:
                    log.note(group, "review", title, reason)
            for group, title, reason in inventory.failures:
                log.note(group, "error", title, reason)
            console("Matching wiki pages to game data…")
            artwork = (
                ReleaseArtwork(writer, root, args.patch, allow_download=args.allow_download)
                if check_files
                else None
            )
            changes = compare_wiki(
                reader,
                log,
                chain.from_iterable(inventory.pages.values()),
                topics,
                create=args.create,
                missing_implicit=implicit,
                selection=selection,
                item_pages=item_pages,
                dependency_api=api if args.live else None,
                check_artwork=artwork.check if artwork else None,
            )
            _apply(writer, changes, args.install_site and "gems" in topics, artwork)
            if inventory.catalog:
                from PyPoE.wiki.poe2.publishing.release.publish_catalog import publish_catalog

                report_progress("Checking game table readers")
                ready = _site(writer, args.install_site, DATA_ASSETS)
                publish_catalog(writer, inventory.catalog, create=args.create, ready=ready)
            complete = True
        except Exception as exc:
            log.note("run", "error", "Release interrupted", str(exc))
            raise
        finally:
            result = log.finish(complete)
        return result
