"""Compare live or captured pages. Rebuild an approved selection before any write."""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from itertools import chain
from pathlib import Path
from typing import TypeGuard, cast

from PyPoE.export.catalog import ARTWORK_TOPICS, SCOPES
from PyPoE.game.source.builds import PatchVersion
from PyPoE.support.diagnostics import console
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import WikiAPI
from PyPoE.wiki.job_api import JobAPI
from PyPoE.wiki.poe2.site import DATA_ASSETS, GEM_ASSETS, Asset, inspect_site
from PyPoE.wiki.release import Comparison
from PyPoE.wiki.release.approval import Approval, read_approval
from PyPoE.wiki.release.artwork import ReleaseArtwork
from PyPoE.wiki.release.diagnostics import is_object_dict, object_row
from PyPoE.wiki.release.log import Change, ReleaseLog
from PyPoE.wiki.release.selection import Selection
from PyPoE.wiki.release.verify import preview_readers
from PyPoE.wiki.release.writer import ReleaseWriter, recover
from PyPoE.wiki.sites import POE2, SITES, Site

Credentials = Callable[[Site], tuple[str, str]]
TITLE_BATCH_LIMIT = 500


@dataclass(slots=True)
class _PreviewArticle:
    title: str
    text: str


def _is_str_sequence(value: object) -> TypeGuard[Sequence[str]]:
    return isinstance(value, (list, tuple)) and all(
        isinstance(item, str) for item in cast("Sequence[object]", value)
    )


def _artwork_sources(value: object) -> dict[str, dict[str, object]] | None:
    if value is None:
        return None
    sources = object_row(value)
    result: dict[str, dict[str, object]] = {}
    for name, source in sources.items():
        result[name] = object_row(source)
    return result


def _cached_patch(patch: PatchVersion, game: int = 2) -> Path:
    from PyPoE.game.source import fetch

    client = fetch.FetchGame(game)
    request = fetch.FetchRequest(
        client, patch, client.cache_root.absolute(), None, fetch.FetchMode.CHECK
    )
    if fetch.fetch(request, report=console) != 0:
        msg = f"Game data could not be verified for build {patch.value}."
        raise ValueError(msg)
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
    writer: ReleaseWriter,
    changes: dict[str, list[Change]],
    data: list[Change],
    artwork: ReleaseArtwork | None,
) -> None:
    from PyPoE.wiki.poe2.article import article_fields
    from PyPoE.wiki.poe2.site import preview_gem, preview_modifiers
    from PyPoE.wiki.release.publish_catalog import activate

    log = writer.log
    groups = {key: [c for c in group if c.edits_text] for key, group in changes.items()}
    gems = groups.pop("gems", []) if log.site.game == POE2.game else []
    ready = not gems or _site(writer)
    if not log.publish:
        return
    if not ready:
        for change in gems:
            log.note("gems", "blocked", change.title, "Site readers require a manual merge.")
    if any(v["conflict"] or v["error"] or v["blocked"] for v in log.counts.values()):
        return
    writer.prepare(chain.from_iterable([*changes.values(), data]))
    if log.site.game == 1:
        preview_readers(writer.api, writer.prepared.values())
    elif mods := groups.get("mods"):
        preview_modifiers(
            writer.api, [_PreviewArticle(change.title, change.text) for change in mods]
        )
    samples: dict[tuple[object, bool, bool], Change] = {}
    for change in gems:
        fields = article_fields(change.text)
        shape = fields["class_id"], "skill_section2_text" in fields, "skill_section1_name" in fields
        if shape not in samples:
            samples[shape] = change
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
        msg = "This session is for a different wiki. Sign in to the selected site."
        raise ValueError(msg)
    if not job and hasattr(api, "session"):
        restore_session = log.callback(api.session.close)
        del restore_session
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
    from PyPoE.game.formats.identity import Language
    from PyPoE.game.source.discovery import resolve_data_root
    from PyPoE.game.source.manifest import pinned_index_sha256
    from PyPoE.wiki.inventory import Inventory, build_inventory
    from PyPoE.wiki.release.artwork import ReleaseArtwork
    from PyPoE.wiki.release.client_index import client_key, read_items, store_items
    from PyPoE.wiki.release.compare import compare_wiki
    from PyPoE.wiki.snapshot import NamespacePreview, SnapshotWiki, import_wiki

    live = opts.snapshot is None
    site = log.site
    cache = site.cache_path(opts.cache.expanduser().absolute())
    log.metadata.update(
        topics=sorted(topics),
        create=opts.create,
        language="English",
        cache_file=str(cache),
        allow_download=opts.allow_download,
        fields=opts.fields,
        modules=opts.modules,
        series_id=opts.series_id,
    )
    if scope:
        log.metadata["scope"] = scope
    prepared = None
    if opts.snapshot and topics in ({"items"}, {"gems"}) and not (opts.marks or approval):
        from PyPoE.wiki.release.prepare import start_snapshot

        prepared = start_snapshot(log, opts.snapshot, site)
    root, digest = Path(), ""
    item_key = client = None
    if topics - {"uniques", "todos"}:
        root = (
            resolve_data_root(poe2=site.game == POE2.game, data_dir=opts.data_dir)
            if opts.data_dir
            else _cached_patch(opts.build, site.game)
        )
        if (
            site.game == POE2.game
            and topics == {"items"}
            and not (
                log.publish
                or opts.marks
                or opts.debug
                or approval
                or scope
                or opts.titles
                or opts.fields
            )
        ):
            item_key = client_key(root, opts.build)
            if item_key:
                client = read_items(opts.build, item_key)
        digest = client.digest if client else pinned_index_sha256(root, opts.build)
        if client:
            log.metadata["indexed_items"] = len(client.drafts)
        log.metadata.update(data_dir=str(root.absolute()), bundle_index_sha256=digest)
        if approval and digest != approval.report["bundle_index_sha256"]:
            msg = "The client build changed. Compare again before publishing."
            raise ValueError(msg)
    selection = None
    if opts.marks:
        selection = Selection.read(opts.marks.expanduser(), topics, create=opts.create, site=site)
        if not opts.marks_digest or selection.digest != opts.marks_digest:
            msg = "The saved marks changed. Review again."
            raise ValueError(msg)
        if (
            scope
            and SCOPES[scope].create_only
            and any(row.page_id for row in selection.pending.values())
        ):
            msg = "This scope only accepts missing pages."
            raise ValueError(msg)
        topics = {row.topic for row in selection.pending.values()}
        log.metadata["topics"] = sorted(topics)
    if approval:
        log.metadata["reviewed"] = approval.reference
        log.report(False)
    context = DataContext(str(root), Language("English"), opts.build, game=site.game)

    def generate(data: DataContext, targets: dict[str, set[str]] | None = None) -> Inventory:
        if client:
            return client.inventory(log)
        result = build_inventory(
            data,
            {scope} if scope else topics,
            log.directory,
            digest,
            debug=opts.debug,
            targets=targets,
            series_id=opts.series_id,
            modules=opts.modules,
        )
        if item_key and item_key[1] == digest:
            store_items(data, opts.build, item_key, result)
        return result

    inventory = None
    if opts.snapshot:
        log.metadata["snapshot"] = str(opts.snapshot)
        if prepared:
            inventory = generate(context)
            api = prepared()
        else:
            api = SnapshotWiki.open(opts.snapshot, site)
    else:
        api = _connect(log, login_reader=opts.login_reader)

    def login() -> tuple[str, str]:
        if not credentials:
            msg = "Publisher credentials required."
            raise ValueError(msg)
        return credentials(site)

    writer = ReleaseWriter(api, log, login, approval=approval, batch_size=batch_size, limit=limit)
    if approval:
        selection = writer.selection
        if not selection or not selection.pending:
            return
        topics = {e.topic for e in selection.pending.values()}
    if topics == {"artwork"}:
        artwork = ReleaseArtwork(writer, root, opts.build, allow_download=opts.allow_download)
        files = artwork.standalone(
            pages=opts.titles,
            drafts=opts.drafts,
            mappings=opts.mappings,
            check_existing=opts.check_existing,
            sources=_artwork_sources(approval.report.get("artwork_sources")) if approval else None,
        )
        _publish(writer, {"artwork": files}, [], artwork)
        return
    reader = api
    high = (
        opts.login_reader
        and api.title_limit == TITLE_BATCH_LIMIT
        and selection is None
        and "todos" not in topics
    )
    if high:
        from PyPoE.wiki.preview_cache import PreviewCache

        api.preview_cache = PreviewCache(cache, api.reader_name)
        log.metadata["reused_indexes"] = api.preview_cache.reused
    if opts.seed_dump:
        from PyPoE.wiki.poe2.publishing.wiki_dump import seed_dump

        log.metadata["seed_pages"] = seed_dump(opts.seed_dump.expanduser(), cache)
    if live and "todos" in topics:
        reader = SnapshotWiki(
            import_wiki(api, cache, site.namespaces, preview=True),
            site=site,
            complete=site.namespaces,
        )
    targets: dict[str, set[str]] | None = None
    if selection:
        targets = {}
        for edit in selection.pending.values():
            if not edit.identity:
                # Earlier comparison files lack IDs. Re-discover the local candidates,
                # then check the exact marked titles and content against live revisions.
                targets = None
                break
            targets.setdefault(edit.topic, set()).add(edit.identity)
    if inventory is None:
        inventory = generate(context, targets)
    saved_artwork = None
    if isinstance(api, SnapshotWiki) and topics & ARTWORK_TOPICS[site.game]:
        from PyPoE.wiki.release.snapshot_artwork import check_saved_artwork

        saved_artwork = partial(check_saved_artwork, log, api, context, client=client)
    del context
    topic = next(iter(topics)) if len(topics) == 1 else None
    if (
        high
        and topic in {"mods", "passives", "areas", "skills", "masteries", "monsters"}
        and len(inventory.pages.get(topic, ())) > api.title_limit
    ):
        from PyPoE.wiki.release.contracts import family_for

        namespace = family_for(site.game, topic).namespace
        namespace_stats: dict[str, int] = {}
        log.metadata["namespace_index"] = namespace_stats
        reader = NamespacePreview(
            api,
            import_wiki(api, cache, [namespace], stats=namespace_stats, preview=True),
            namespace,
        )
    item_pages = None
    if live and "todos" not in topics and topics & {"items", "gems"}:
        from PyPoE.wiki.release.discovery import item_exclusions

        mode = "reviewed" if selection else opts.discovery or "smart"
        if site.game == 1 and mode == "smart":
            # The Cargo exclusions describe PoE 2 item classes only.
            mode = "exhaustive"
        log.metadata["discovery"] = mode
        if mode == "quick":
            console("Quick preview: title lookups can miss renamed or duplicate articles.")
            item_pages = ()
        else:
            # Cargo alone cannot rule out competing identities. Check live revision IDs
            # and reuse unchanged cached articles, then fetch the selected edit bases.
            exclude: set[int] = set()
            if mode == "smart":
                sources = [s for t in ("gems", "items") for s in inventory.pages.get(t, ())]
                exclude = item_exclusions(api, sources, topics, log.metadata)
            item_stats: dict[str, int] = {}
            log.metadata["item_index"] = item_stats
            item_pages = import_wiki(
                api,
                cache,
                [0],
                items_only=True,
                exclude=exclude,
                stats=item_stats,
                preview=selection is None,
            )
    log.metadata.update(
        sources=inventory.sources, generated={k: len(v) for k, v in inventory.pages.items()}
    )
    if inventory.audit:
        log.metadata["item_audit"] = inventory.audit
    if selection is None:
        for group, title, reason in inventory.skipped:
            log.note(group, "review", title, reason)
    for group, title, reason in inventory.failures:
        if group != "data" or not log.publish:
            log.note(group, "error", title, reason)
    console("Matching wiki pages to game data…")
    check_files = (
        live
        and bool(topics & ARTWORK_TOPICS[opts.game])
        and (
            not approval
            or (selection and any(e.uploads or e.reuse_icon for e in selection.pending.values()))
        )
    )
    artwork = (
        ReleaseArtwork(
            writer,
            root,
            opts.build,
            allow_download=opts.allow_download,
            check_existing=opts.check_existing,
        )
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
        check_artwork=artwork.check if artwork else saved_artwork,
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
    topics, scope = opts.targets()
    if opts.data_dir and not opts.patch:
        from PyPoE.game.source.discovery import resolve_data_root
        from PyPoE.game.source.manifest import client_build

        root = resolve_data_root(poe2=opts.game == POE2.game, data_dir=opts.data_dir)
        opts = replace(opts, patch=client_build(root))
    return _run(opts, topics, scope)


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
        msg = "Set --limit high enough for all selected article edits and PNG uploads."
        raise ValueError(msg)
    game = report.get("game")
    build = report.get("build")
    data_dir = report.get("data_dir")
    cache_file = report.get("cache_file")
    create = report.get("create")
    allow_download = report.get("allow_download", False)
    raw_fields = report.get("fields", ())
    raw_modules = report.get("modules", ())
    series_id = report.get("series_id")
    scope_value = report.get("scope")
    if (
        type(game) is not int
        or not isinstance(build, str)
        or not isinstance(data_dir, str)
        or not isinstance(cache_file, str)
        or type(create) is not bool
        or type(allow_download) is not bool
        or not _is_str_sequence(raw_fields)
        or not _is_str_sequence(raw_modules)
        or (series_id is not None and not isinstance(series_id, str))
        or (scope_value is not None and not isinstance(scope_value, str))
    ):
        msg = "Approval report has invalid comparison settings."
        raise ValueError(msg)
    fields = tuple(raw_fields)
    modules = tuple(raw_modules)
    opts = Comparison(
        game=game,
        patch=PatchVersion(build),
        data_dir=data_dir,
        output=approval.path.parents[2],
        cache=Path(cache_file),
        run_id=run_id,
        create=create,
        allow_download=allow_download,
        fields=fields,
        modules=modules,
        series_id=series_id,
        debug=debug,
    )
    topics = {e.topic for e in approval.selection.pending.values()}
    return _run(opts, topics, scope_value, approval, credentials, limit, batch_size)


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
        opts.build.value,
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
    """Recheck journaled revisions and files, without an edit token or client install.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    directory = directory.expanduser().resolve()
    raw_report = cast("object", json.loads((directory / "report.json").read_bytes()))
    if not is_object_dict(raw_report):
        msg = "Choose a publishing run to verify."
        raise ValueError(msg)
    report = object_row(raw_report)
    if report.get("mode") != "publish" or report.get("run_id") != directory.name:
        msg = "Choose a publishing run to verify."
        raise ValueError(msg)
    raw_reviewed = report.get("reviewed")
    if not is_object_dict(raw_reviewed):
        msg = "This publication has no recorded approval."
        raise ValueError(msg)
    reviewed = object_row(raw_reviewed)
    reviewed_path = reviewed.get("path")
    reviewed_sha = reviewed.get("sha256", "")
    if not isinstance(reviewed_path, str) or not isinstance(reviewed_sha, str):
        msg = "This publication has no recorded approval."
        raise ValueError(msg)
    approval = read_approval(Path(reviewed_path), reviewed_sha)
    site = approval.selection.site
    if not approval.matches(report) or directory.parent != approval.path.parent.parent:
        msg = "This publication does not match the approval site or build."
        raise ValueError(msg)
    build = report.get("build")
    if not isinstance(build, str):
        msg = "This publication does not match the approval site or build."
        raise ValueError(msg)
    with ReleaseLog(
        directory.parents[1],
        build,
        True,
        run_id=run_id,
        site=site,
        approval=approval.digest,
        verify=True,
    ) as log:
        complete = False
        try:
            log.metadata.update(
                reviewed=reviewed,
                publication=directory.name,
                topics=sorted({e.topic for e in approval.selection.pending.values()}),
            )
            if not log.attempts:
                msg = "No attempted writes for this approval."
                raise ValueError(msg)
            selection_state = recover(
                _connect(log, login_reader=login_reader), log, approval, retry=False
            )
            del selection_state
            complete = True
        except Exception as exc:
            log.note("run", "error", "Verification interrupted", str(exc))
            raise
        finally:
            result = log.finish(complete)
        return result
