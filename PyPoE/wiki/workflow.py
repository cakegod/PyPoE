"""Compare live or captured pages. Rebuild an approved selection before any write."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from itertools import chain
from pathlib import Path

from PyPoE.export.catalog import SCOPES, comparisons
from PyPoE.game.source.builds import DEFAULT_BUILD, DEFAULT_CACHE_POE2, PatchVersion
from PyPoE.support.diagnostics import console
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import WikiAPI
from PyPoE.wiki.job_api import JobAPI
from PyPoE.wiki.poe2.site import DATA_ASSETS, GEM_ASSETS, Asset, inspect_site
from PyPoE.wiki.release.approval import Approval, read_approval
from PyPoE.wiki.release.log import Change, ReleaseLog
from PyPoE.wiki.release.selection import ARTWORK_TOPICS, Selection
from PyPoE.wiki.release.writer import ReleaseWriter, recover
from PyPoE.wiki.sites import SITES, Site

Credentials = Callable[[Site], tuple[str, str]]


@dataclass(frozen=True, slots=True)
class Comparison:
    game: int = 2
    patch: PatchVersion = DEFAULT_BUILD
    data_dir: str | None = None
    topics: tuple[str, ...] = ()
    output: Path = DEFAULT_CACHE_POE2 / "releases"
    cache: Path = DEFAULT_CACHE_POE2 / "wiki-pages.sqlite3"
    run_id: str | None = None
    snapshot: Path | None = None
    create: bool = False
    login_reader: bool = False
    discovery: str | None = None
    seed_dump: Path | None = None
    allow_download: bool = False
    titles: tuple[str, ...] = ()
    fields: tuple[str, ...] = ()
    drafts: tuple[Path, ...] = ()
    mappings: tuple[Path, ...] = ()
    check_existing: bool = False
    marks: Path | None = None
    marks_digest: str | None = None
    debug: bool = False


def _cached_patch(patch: PatchVersion, game: int = 2) -> Path:
    from PyPoE.game.source import fetch

    client = fetch.FetchGame(game)
    request = fetch.FetchRequest(
        client, patch, client.cache_root.absolute(), None, fetch.FetchMode.CHECK
    )
    if fetch.fetch(request, report=console) != 0:
        raise ValueError(f"Game data could not be verified for build {patch.value}.")
    return request.cache


def _site(writer: ReleaseWriter, assets: tuple[Asset, ...] = GEM_ASSETS) -> bool:
    ready = True
    for asset, page, status in inspect_site(writer.api, assets):
        if status in {"current", "keep wrapper"}:
            writer.log.note("site", "current", asset.title, status)
            continue
        writer.log.note(
            "site",
            "review",
            asset.title,
            f"{status}. Compare manually with 'pypoe site export --live'.",
        )
        # A site fork may satisfy the same contract. The live render probe decides.
        if (
            status != "site edits"
            or page is None
            or (
                asset in GEM_ASSETS
                and asset.model == "Scribunto"
                and "decorate_gem" not in page.text
            )
        ):
            ready = False
    return ready


def _publish(
    writer: ReleaseWriter, changes: dict[str, list[Change]], data: list[Change], artwork
) -> None:
    from PyPoE.wiki.poe2.article import article_fields
    from PyPoE.wiki.poe2.site import preview_gem, preview_modifiers
    from PyPoE.wiki.release.publish_catalog import activate

    log = writer.log
    groups = {key: [c for c in group if c.edits_text] for key, group in changes.items()}
    gems = groups.pop("gems", [])
    ready = not gems or _site(writer)
    if not log.publish:
        return
    if not ready:
        for change in gems:
            log.note("gems", "blocked", change.title, "Site readers require a manual merge.")
    if any(v["conflict"] or v["error"] or v["blocked"] for v in log.counts.values()):
        return
    writer.prepare(chain.from_iterable([*changes.values(), data]))
    if mods := groups.get("mods"):
        preview_modifiers(writer.api, mods)
    samples = {}
    for change in gems:
        fields = article_fields(change.text)
        shape = fields["class_id"], "skill_section2_text" in fields, "skill_section1_name" in fields
        samples.setdefault(shape, change)
    try:
        for sample in samples.values():
            preview_gem(writer.api, sample.title, sample.text)
    except ValueError as exc:
        for change in gems:
            log.note("gems", "blocked", change.title, str(exc))
        return
    if artwork:
        artwork.publish(c for group in changes.values() for c in group if c.uploads)
    # Verify a representative of every card shape before the bulk of the queue.
    writer.apply(list(samples.values()))
    pilots = {s.title for s in samples.values()}
    writer.apply([c for c in gems if c.title not in pilots])
    for group in groups.values():
        writer.apply(group)
    activate(writer, data)


def _connect(log: ReleaseLog, *, login_reader: bool = False) -> WikiAPI:
    from PyPoE.wiki.api import WikiAPI, sign_in_reader

    job = JobAPI.inherited() if login_reader or log.publish else None
    api = job or WikiAPI(log.site.game)
    if api.site != log.site:
        raise ValueError("This session is for a different wiki. Sign in to the selected site.")
    if not job and hasattr(api, "session"):
        log.callback(api.session.close)
    log.metadata["wiki_requests"] = api.request_stats
    if login_reader:
        try:
            if not job:
                sign_in_reader(api)
        except ValueError:
            log.metadata["reader_login_failed"] = True
            raise
        log.metadata["read_batch_limit"] = api.title_limit
        console(f"Authenticated reads · up to {api.title_limit} pages per batch")
    return api


def _compare(
    opts: Comparison,
    log: ReleaseLog,
    topics: set[str],
    scope: str | None,
    approval: Approval | None,
    credentials: Credentials | None,
    limit: int | None,
    batch_size: int,
) -> None:
    from PyPoE.export.context import DataContext
    from PyPoE.export.inventory import build_inventory
    from PyPoE.game.formats.identity import Language
    from PyPoE.game.source.discovery import resolve_data_root
    from PyPoE.game.source.manifest import pinned_index_sha256
    from PyPoE.wiki.release.artwork import ReleaseArtwork
    from PyPoE.wiki.release.compare import compare_wiki
    from PyPoE.wiki.snapshot import NAMESPACES, NamespacePreview, SnapshotWiki, import_wiki

    live = opts.snapshot is None
    site = log.site
    cache = opts.cache.expanduser().absolute()
    log.metadata.update(
        topics=sorted(topics),
        create=opts.create,
        language="English",
        cache_file=str(cache),
        allow_download=opts.allow_download,
        fields=opts.fields,
    )
    if scope:
        log.metadata["scope"] = scope
    root, digest = Path("."), ""
    if topics - {"uniques", "todos"}:
        root = (
            resolve_data_root(poe2=site.game == 2, data_dir=opts.data_dir)
            if opts.data_dir
            else _cached_patch(opts.patch, site.game)
        )
        digest = pinned_index_sha256(root, opts.patch)
        log.metadata.update(data_dir=str(root.absolute()), bundle_index_sha256=digest)
        if approval and digest != approval.report["bundle_index_sha256"]:
            raise ValueError("The client build changed. Compare again before publishing.")
    selection = None
    if opts.marks:
        selection = Selection.read(opts.marks.expanduser(), topics, create=opts.create)
        if not opts.marks_digest or selection.digest != opts.marks_digest:
            raise ValueError("The saved marks changed. Review again.")
        if (
            scope
            and SCOPES[scope].create_only
            and any(row.page_id for row in selection.pending.values())
        ):
            raise ValueError("This scope only accepts missing pages.")
        topics = {row.topic for row in selection.pending.values()}
        log.metadata["topics"] = sorted(topics)
    if approval:
        log.metadata["reviewed"] = {
            "path": str(approval.path),
            "sha256": approval.digest,
            "count": len(approval.selection.pending),
        }
        log.report(False)
    if opts.snapshot:
        log.metadata["snapshot"] = str(opts.snapshot)
        api = SnapshotWiki.open(opts.snapshot, site)
    else:
        api = _connect(log, login_reader=opts.login_reader)

    def login():
        if not credentials:
            raise ValueError("Publisher credentials required.")
        return credentials(site)

    writer = ReleaseWriter(api, log, login, approval=approval, batch_size=batch_size, limit=limit)
    if approval:
        selection = writer.selection
        if not selection or not selection.pending:
            return
        topics = {e.topic for e in selection.pending.values()}
    if topics == {"artwork"}:
        artwork = ReleaseArtwork(writer, root, opts.patch, allow_download=opts.allow_download)
        files = artwork.standalone(
            pages=opts.titles,
            drafts=opts.drafts,
            mappings=opts.mappings,
            check_existing=opts.check_existing,
            sources=approval.report["artwork_sources"] if approval else None,
        )
        _publish(writer, {"artwork": files}, [], artwork)
        return
    reader = api
    high = (
        opts.login_reader and api.title_limit == 500 and selection is None and "todos" not in topics
    )
    if high:
        from PyPoE.wiki.preview_cache import PreviewCache

        api.preview_cache = PreviewCache(site.state(cache.parent) / cache.name, api.reader_name)
        log.metadata["reused_indexes"] = api.preview_cache.reused
    if opts.seed_dump:
        from PyPoE.wiki.poe2.publishing.wiki_dump import seed_dump

        log.metadata["seed_pages"] = seed_dump(opts.seed_dump.expanduser(), cache)
    if live and "todos" in topics:
        reader = SnapshotWiki(
            import_wiki(api, cache, NAMESPACES, preview=True), site=site, complete=NAMESPACES
        )
    targets = None
    if selection:
        targets = {}
        for edit in selection.pending.values():
            if not edit.identity:
                # Earlier comparison files lack IDs. Re-discover the local candidates,
                # then check the exact marked titles and content against live revisions.
                targets = None
                break
            targets.setdefault(edit.topic, set()).add(edit.identity)
    context = DataContext(str(root), Language("English"), opts.patch, game=site.game)
    inventory = build_inventory(
        context, {scope} if scope else topics, log.directory, digest, opts.debug, targets=targets
    )
    del context
    topic = next(iter(topics)) if len(topics) == 1 else None
    if (
        high
        and topic in {"mods", "passives", "areas"}
        and len(inventory.pages.get(topic, ())) > api.title_limit
    ):
        from PyPoE.wiki.release.contracts import FAMILIES

        namespace = FAMILIES[topic].namespace
        stats = {}
        log.metadata["namespace_index"] = stats
        reader = NamespacePreview(
            api, import_wiki(api, cache, [namespace], stats=stats, preview=True), namespace
        )
    item_pages = None
    if live and "todos" not in topics and topics & {"items", "gems"}:
        from PyPoE.wiki.release.discovery import item_exclusions

        mode = "reviewed" if selection else opts.discovery or "smart"
        log.metadata["discovery"] = mode
        if mode == "quick":
            console("Quick preview: title lookups can miss renamed or duplicate articles.")
            item_pages = ()
        else:
            # Cargo alone cannot rule out competing identities. Check live revision IDs
            # and reuse unchanged cached articles, then fetch the selected edit bases.
            exclude = set()
            if mode == "smart":
                sources = [s for t in ("gems", "items") for s in inventory.pages.get(t, ())]
                exclude = item_exclusions(api, sources, topics, log.metadata)
            stats = {}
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
    log.metadata.update(
        sources=inventory.sources, generated={k: len(v) for k, v in inventory.pages.items()}
    )
    if selection is None:
        for group, title, reason in inventory.skipped:
            log.note(group, "review", title, reason)
    for group, title, reason in inventory.failures:
        if group != "data" or not log.publish:
            log.note(group, "error", title, reason)
    console("Matching wiki pages to game data…")
    check_files = (
        live
        and bool(topics & ARTWORK_TOPICS)
        and (
            not approval
            or (selection and any(e.uploads or e.reuse_icon for e in selection.pending.values()))
        )
    )
    artwork = (
        ReleaseArtwork(writer, root, opts.patch, allow_download=opts.allow_download)
        if check_files
        else None
    )
    changes = compare_wiki(
        reader,
        log,
        chain.from_iterable(inventory.pages.values()),
        topics,
        create=opts.create,
        create_only=bool(scope and SCOPES[scope].create_only),
        selection=selection,
        titles_filter=opts.titles,
        fields=opts.fields,
        item_pages=item_pages,
        live_api=api if live else None,
        check_artwork=artwork.check if artwork else None,
    )
    data = []
    if inventory.catalog:
        from PyPoE.wiki.release.publish_catalog import plan_catalog

        report_progress("Checking game table readers")
        data = plan_catalog(
            writer, inventory.catalog, create=opts.create, ready=_site(writer, DATA_ASSETS)
        )
    _publish(writer, changes, data, artwork)


def compare(opts: Comparison) -> int:
    available = comparisons(opts.game)
    keys = set(opts.topics) or (available.keys() - SCOPES.keys() - {"artwork"})
    if not keys or not keys <= available.keys():
        raise ValueError(f"Choose a supported PoE {opts.game} wiki topic.")
    scopes = keys & SCOPES.keys()
    if (scopes or "artwork" in keys) and len(keys) > 1:
        raise ValueError("Use a comparison scope or artwork on its own.")
    topics = {available[k] for k in keys}
    live = not opts.snapshot
    if opts.login_reader and not live:
        raise ValueError("--login-reader requires --live")
    if opts.allow_download and not (live and topics & (ARTWORK_TOPICS | {"artwork"})):
        raise ValueError("--allow-download requires a live comparison with artwork.")
    live_items = live and "todos" not in topics and bool(topics & {"items", "gems"})
    if opts.discovery and not live_items:
        raise ValueError("--discovery requires a live gem or item comparison without todos.")
    if opts.seed_dump and (
        not live or opts.discovery == "quick" or not (live_items or "todos" in topics)
    ):
        raise ValueError("--seed-dump requires live item, gem or todo discovery.")
    if opts.fields and (not opts.titles or not topics <= {"items", "gems"} or opts.create):
        raise ValueError("Select fields on existing item or gem pages with --page.")
    if opts.titles and topics & {"data", "todos"}:
        raise ValueError("Choose an article topic with --page.")
    if (opts.drafts or opts.mappings or opts.check_existing) and topics != {"artwork"}:
        raise ValueError("Choose --topic artwork for draft or mapped images.")
    if topics == {"artwork"} and (not live or not (opts.titles or opts.drafts or opts.mappings)):
        raise ValueError(
            "Compare artwork with --live and at least one --page, --draft or --mapping."
        )
    if bool(opts.marks) != bool(opts.marks_digest) or (opts.marks and topics & {"artwork", "data"}):
        raise ValueError("Choose saved article marks and their SHA-256 together.")
    return _run(opts, topics, next(iter(scopes), None))


def publish(
    path: Path,
    digest: str,
    credentials: Credentials,
    *,
    limit: int | None = None,
    batch_size: int = 25,
    run_id: str | None = None,
    debug: bool = False,
) -> int:
    approval = read_approval(path, digest)
    report = approval.report
    if limit is not None and (limit < 1 or (approval.selection.uploads and limit < approval.limit)):
        raise ValueError("Set --limit high enough for all selected article edits and PNG uploads.")
    opts = Comparison(
        game=report["game"],
        patch=PatchVersion(report["build"]),
        data_dir=report["data_dir"],
        output=approval.path.parents[2],
        cache=Path(report["cache_file"]),
        run_id=run_id,
        create=report["create"],
        allow_download=report.get("allow_download", False),
        fields=tuple(report.get("fields", ())),
        debug=debug,
    )
    topics = {e.topic for e in approval.selection.pending.values()}
    return _run(opts, topics, report.get("scope"), approval, credentials, limit, batch_size)


def _run(
    opts: Comparison,
    topics: set[str],
    scope: str | None,
    approval: Approval | None = None,
    credentials: Credentials | None = None,
    limit: int | None = None,
    batch_size: int = 25,
) -> int:
    site = SITES[opts.game]
    root = opts.output.expanduser() if approval else site.state(opts.output.expanduser())
    with ReleaseLog(
        root,
        opts.patch.value,
        bool(approval),
        site=site,
        run_id=opts.run_id,
        approval=approval.digest if approval else "",
    ) as log:
        complete = False
        try:
            console(f"PoE {site.game} {log.build} · {log.metadata['mode']} · {log.directory}")
            _compare(opts, log, topics, scope, approval, credentials, limit, batch_size)
            complete = True
        except Exception as exc:
            log.note("run", "error", "Run interrupted", str(exc))
            raise
        finally:
            result = log.finish(complete)
        return result


def verify(directory: Path, *, login_reader: bool = False, run_id: str | None = None) -> int:
    """Recheck journaled revisions and files, without an edit token or client install."""
    directory = directory.expanduser().resolve()
    report = json.loads((directory / "report.json").read_bytes())
    if (
        not isinstance(report, dict)
        or report.get("mode") != "publish"
        or report.get("run_id") != directory.name
    ):
        raise ValueError("Choose a publishing run to verify.")
    reviewed = report.get("reviewed", {})
    approval = read_approval(Path(reviewed["path"]), reviewed["sha256"])
    site = approval.selection.site
    if (
        report.get("site") != site.api
        or report.get("build") != approval.report["build"]
        or directory.parent != approval.path.parent.parent
    ):
        raise ValueError("This publication does not match the approval site or build.")
    with ReleaseLog(
        directory.parents[1],
        report["build"],
        True,
        run_id=run_id,
        site=site,
        approval=approval.digest,
        verify=True,
    ) as log:
        complete = False
        try:
            log.metadata.update(reviewed=reviewed, publication=directory.name)
            if not log.attempts:
                raise ValueError("No attempted writes for this approval.")
            recover(_connect(log, login_reader=login_reader), log, approval, retry=False)
            complete = True
        except Exception as exc:
            log.note("run", "error", "Verification interrupted", str(exc))
            raise
        finally:
            result = log.finish(complete)
        return result
