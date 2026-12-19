"""Compare live or captured pages. Rebuild an approved selection before any write."""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from functools import partial
from itertools import chain
from pathlib import Path
from typing import TYPE_CHECKING, TypedDict, TypeGuard, Unpack, cast

from pypoe.export.catalog import ARTWORK_TOPICS, SCOPES
from pypoe.game.source.builds import PatchVersion
from pypoe.support.diagnostics import console
from pypoe.support.progress import report_progress
from pypoe.wiki.job_api import JobAPI
from pypoe.wiki.poe2.site import DATA_ASSETS, GEM_ASSETS, Asset, inspect_site
from pypoe.wiki.release import Comparison
from pypoe.wiki.release.approval import Approval, read_approval
from pypoe.wiki.release.artwork import ReleaseArtwork
from pypoe.wiki.release.diagnostics import is_object_dict, object_row
from pypoe.wiki.release.log import Change, ReleaseLog
from pypoe.wiki.release.selection import Selection
from pypoe.wiki.release.verify import preview_readers
from pypoe.wiki.release.writer import ReleaseWriter, recover
from pypoe.wiki.sites import POE2, SITES, Site

if TYPE_CHECKING:
    from collections.abc import Iterable

    from pypoe.export.context import DataContext
    from pypoe.wiki.api import Snapshot, WikiAPI
    from pypoe.wiki.inventory import Inventory
    from pypoe.wiki.release.client_index import GameItems
    from pypoe.wiki.snapshot import SnapshotWiki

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
    from pypoe.game.source import fetch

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


def _publish_groups(
    changes: dict[str, list[Change]], game: int
) -> tuple[dict[str, list[Change]], list[Change]]:
    groups = {key: [c for c in group if c.edits_text] for key, group in changes.items()}
    gems = groups.pop("gems", []) if game == POE2.game else []
    return groups, gems


def _preview_readers(writer: ReleaseWriter, groups: dict[str, list[Change]]) -> None:
    from pypoe.wiki.poe2.site import preview_modifiers

    if writer.log.site.game == 1:
        preview_readers(writer.api, writer.prepared.values())
        return
    if mods := groups.get("mods"):
        preview_modifiers(
            writer.api, [_PreviewArticle(change.title, change.text) for change in mods]
        )


def _gem_samples(gems: list[Change]) -> dict[tuple[object, bool, bool], Change]:
    from pypoe.wiki.poe2.article import article_fields

    samples: dict[tuple[object, bool, bool], Change] = {}
    for change in gems:
        fields = article_fields(change.text)
        shape = (
            fields["class_id"],
            "skill_section2_text" in fields,
            "skill_section1_name" in fields,
        )
        if shape not in samples:
            samples[shape] = change
    return samples


def _preview_publication(
    writer: ReleaseWriter,
    changes: dict[str, list[Change]],
    data: list[Change],
    gems: list[Change],
    groups: dict[str, list[Change]],
) -> dict[tuple[object, bool, bool], Change] | None:
    from pypoe.wiki.poe2.site import preview_gem

    writer.prepare(chain.from_iterable([*changes.values(), data]))
    _preview_readers(writer, groups)
    samples = _gem_samples(gems)
    try:
        for sample in samples.values():
            preview_gem(writer.api, sample.title, sample.text)
    except ValueError as exc:
        for change in gems:
            writer.log.note("gems", "blocked", change.title, str(exc))
        return None
    return samples


def _apply_publication(
    writer: ReleaseWriter,
    groups: dict[str, list[Change]],
    gems: list[Change],
    samples: dict[tuple[object, bool, bool], Change],
    data: list[Change],
) -> None:
    from pypoe.wiki.release.publish_catalog import activate

    pilots = {sample.title for sample in samples.values()}
    writer.apply(list(samples.values()))
    writer.apply([change for change in gems if change.title not in pilots])
    for group in groups.values():
        writer.apply(group)
    activate(writer, data)


def _publish(
    writer: ReleaseWriter,
    changes: dict[str, list[Change]],
    data: list[Change],
    artwork: ReleaseArtwork | None,
) -> None:
    log = writer.log
    groups, gems = _publish_groups(changes, log.site.game)
    ready = not gems or _site(writer)
    if not log.publish:
        return
    if not ready:
        for change in gems:
            log.note("gems", "blocked", change.title, "Site readers require a manual merge.")
    if any(v["conflict"] or v["error"] or v["blocked"] for v in log.counts.values()):
        return
    samples = _preview_publication(writer, changes, data, gems, groups)
    if samples is None:
        return
    if artwork:
        artwork.publish(c for group in changes.values() for c in group if c.uploads)
    _apply_publication(writer, groups, gems, samples, data)


def _connect(log: ReleaseLog, *, login_reader: bool = False) -> WikiAPI:
    from pypoe.wiki.api import WikiAPI, sign_in_reader

    job = JobAPI.inherited() if login_reader or log.publish else None
    api = job or WikiAPI(log.site.game)
    if api.site != log.site:
        raise ValueError("This session is for a different wiki. Sign in to the selected site.")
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


@dataclass(frozen=True, slots=True)
class _RunInput:
    opts: Comparison
    topics: set[str]
    scope: str | None
    approval: Approval | None = None
    credentials: Credentials | None = None
    limit: int | None = None
    batch_size: int = 25


class _CompareRunner:
    request: _RunInput
    opts: Comparison
    log: ReleaseLog
    topics: set[str]
    scope: str | None
    approval: Approval | None
    credentials: Credentials | None
    limit: int | None
    batch_size: int
    live: bool
    site: Site
    cache: Path
    prepared: Callable[[], SnapshotWiki] | None = None
    root: Path = Path()
    digest: str = ""
    item_key: tuple[str, str] | None = None
    client: GameItems | None = None
    selection: Selection | None = None
    context: DataContext | None = None
    inventory: Inventory | None = None
    item_pages: Iterable[Snapshot] | None = None
    saved_artwork: Callable[[list[Change]], Iterable[Change]] | None = None
    high: bool = False

    def __init__(self, request: _RunInput, log: ReleaseLog) -> None:
        self.request = request
        self.opts = request.opts
        self.log = log
        self.topics = request.topics
        self.scope = request.scope
        self.approval = request.approval
        self.credentials = request.credentials
        self.limit = request.limit
        self.batch_size = request.batch_size
        self.live = self.opts.snapshot is None
        self.site = log.site
        self.cache = self.site.cache_path(self.opts.cache.expanduser().absolute())

    def run(self) -> None:
        self._metadata()
        self._resolve_data()
        self._prepare_selection()
        from pypoe.export.context import DataContext
        from pypoe.game.formats.identity import Language

        self.context = DataContext(
            str(self.root), Language("English"), self.opts.build, game=self.site.game
        )
        api = self._open_api()
        writer = self._writer(api)
        if writer is None:
            return
        if self.topics == {"artwork"}:
            self._run_artwork(writer)
            return
        reader = self._reader(api)
        self._load_inventory(api)
        reader = self._namespace_reader(api, reader)
        self.item_pages = self._item_pages(api)
        self._report_inventory()
        self._finish(writer, reader, api)

    def _metadata(self) -> None:
        opts, log = self.opts, self.log
        log.metadata.update(
            topics=sorted(self.topics),
            create=opts.create,
            language="English",
            cache_file=str(self.cache),
            allow_download=opts.allow_download,
            fields=opts.fields,
            modules=opts.modules,
            series_id=opts.series_id,
        )
        if self.scope:
            log.metadata["scope"] = self.scope
        snapshot = opts.snapshot
        if (
            snapshot is None
            or self.topics not in ({"items"}, {"gems"})
            or opts.marks
            or self.approval
        ):
            return
        from pypoe.wiki.release.prepare import start_snapshot

        self.prepared = start_snapshot(log, snapshot, self.site)

    def _resolve_data(self) -> None:
        if not (self.topics - {"uniques", "todos"}):
            return
        from pypoe.game.source.discovery import resolve_data_root
        from pypoe.game.source.manifest import pinned_index_sha256
        from pypoe.wiki.release.client_index import client_key, read_items

        opts, site = self.opts, self.site
        self.root = (
            resolve_data_root(poe2=site.game == POE2.game, data_dir=opts.data_dir)
            if opts.data_dir
            else _cached_patch(opts.build, site.game)
        )
        if self._can_use_client():
            self.item_key = client_key(self.root, opts.build)
            if self.item_key:
                self.client = read_items(opts.build, self.item_key)
        self.digest = (
            self.client.digest if self.client else pinned_index_sha256(self.root, opts.build)
        )
        if self.client:
            self.log.metadata["indexed_items"] = len(self.client.drafts)
        self.log.metadata.update(
            data_dir=str(self.root.absolute()), bundle_index_sha256=self.digest
        )
        if self.approval and self.digest != self.approval.report["bundle_index_sha256"]:
            raise ValueError("The client build changed. Compare again before publishing.")

    def _can_use_client(self) -> bool:
        opts = self.opts
        if self.site.game != POE2.game or self.topics != {"items"} or self.log.publish:
            return False
        if opts.marks or opts.debug or self.approval or self.scope:
            return False
        return not (opts.titles or opts.fields)

    def _prepare_selection(self) -> None:
        opts = self.opts
        if opts.marks:
            self.selection = Selection.read(
                opts.marks.expanduser(), self.topics, create=opts.create, site=self.site
            )
            if not opts.marks_digest or self.selection.digest != opts.marks_digest:
                raise ValueError("The saved marks changed. Review again.")
            if self._invalid_scope_selection():
                raise ValueError("This scope only accepts missing pages.")
            self.topics = {row.topic for row in self.selection.pending.values()}
            self.log.metadata["topics"] = sorted(self.topics)
        if self.approval:
            self.log.metadata["reviewed"] = self.approval.reference
            self.log.report(completed=False)

    def _invalid_scope_selection(self) -> bool:
        if not self.scope or not SCOPES[self.scope].create_only:
            return False
        selection = self.selection
        if selection is None:
            return False
        return any(row.page_id for row in selection.pending.values())

    def _open_api(self) -> WikiAPI:
        snapshot = self.opts.snapshot
        if snapshot is None:
            return _connect(self.log, login_reader=self.opts.login_reader)
        self.log.metadata["snapshot"] = str(snapshot)
        if self.prepared is not None:
            self.inventory = self._generate()
            return self.prepared()
        from pypoe.wiki.snapshot import SnapshotWiki

        return SnapshotWiki.open(snapshot, self.site)

    def _writer(self, api: WikiAPI) -> ReleaseWriter | None:
        credentials = self.credentials

        def login() -> tuple[str, str]:
            if not credentials:
                raise ValueError("Publisher credentials required.")
            return credentials(self.site)

        writer = ReleaseWriter(
            api,
            self.log,
            login,
            approval=self.approval,
            batch_size=self.batch_size,
            limit=self.limit,
        )
        if self.approval:
            self.selection = writer.selection
            if not self.selection or not self.selection.pending:
                return None
            self.topics = {edit.topic for edit in self.selection.pending.values()}
        return writer

    def _generate(self, targets: dict[str, set[str]] | None = None) -> Inventory:
        if self.client:
            return self.client.inventory(self.log)
        from pypoe.wiki.inventory import build_inventory
        from pypoe.wiki.release.client_index import store_items

        context = cast("DataContext", self.context)
        inventory = build_inventory(
            context,
            {self.scope} if self.scope else self.topics,
            self.log.directory,
            self.digest,
            debug=self.opts.debug,
            targets=targets,
            series_id=self.opts.series_id,
            modules=self.opts.modules,
        )
        if self.item_key and self.item_key[1] == self.digest:
            store_items(context, self.opts.build, self.item_key, inventory)
        return inventory

    def _targets(self) -> dict[str, set[str]] | None:
        selection = self.selection
        if selection is None:
            return None
        targets: dict[str, set[str]] = {}
        for edit in selection.pending.values():
            if not edit.identity:
                return None
            targets.setdefault(edit.topic, set()).add(edit.identity)
        return targets

    def _load_inventory(self, api: WikiAPI) -> None:
        if self.inventory is None:
            self.inventory = self._generate(self._targets())
        from pypoe.wiki.snapshot import SnapshotWiki

        if isinstance(api, SnapshotWiki) and self.topics & ARTWORK_TOPICS[self.site.game]:
            from pypoe.wiki.release.snapshot_artwork import check_saved_artwork

            self.saved_artwork = cast(
                "Callable[[list[Change]], Iterable[Change]]",
                partial(
                    check_saved_artwork,
                    self.log,
                    api,
                    cast("DataContext", self.context),
                    client=self.client,
                ),
            )

    def _reader(self, api: WikiAPI) -> WikiAPI:
        opts = self.opts
        high = (
            opts.login_reader
            and api.title_limit == TITLE_BATCH_LIMIT
            and self.selection is None
            and "todos" not in self.topics
        )
        self.high = high
        if high:
            from pypoe.wiki.preview_cache import PreviewCache

            api.preview_cache = PreviewCache(self.cache, api.reader_name)
            self.log.metadata["reused_indexes"] = api.preview_cache.reused
        if opts.seed_dump:
            from pypoe.wiki.poe2.publishing.wiki_dump import seed_dump

            self.log.metadata["seed_pages"] = seed_dump(opts.seed_dump.expanduser(), self.cache)
        if self.live and "todos" in self.topics:
            from pypoe.wiki.snapshot import SnapshotWiki, import_wiki

            return SnapshotWiki(
                import_wiki(api, self.cache, self.site.namespaces, preview=True),
                site=self.site,
                complete=self.site.namespaces,
            )
        return api

    def _namespace_reader(self, api: WikiAPI, reader: WikiAPI) -> WikiAPI:
        if len(self.topics) != 1:
            return reader
        topic = next(iter(self.topics))
        if not self.high or topic not in {
            "mods",
            "passives",
            "areas",
            "skills",
            "masteries",
            "monsters",
        }:
            return reader
        inventory = cast("Inventory", self.inventory)
        if len(inventory.pages.get(topic, ())) <= api.title_limit:
            return reader
        from pypoe.wiki.release.contracts import family_for
        from pypoe.wiki.snapshot import NamespacePreview, import_wiki

        namespace = family_for(self.site.game, topic).namespace
        namespace_stats: dict[str, int] = {}
        self.log.metadata["namespace_index"] = namespace_stats
        return NamespacePreview(
            api,
            import_wiki(api, self.cache, [namespace], stats=namespace_stats, preview=True),
            namespace,
        )

    def _item_pages(self, api: WikiAPI) -> Iterable[Snapshot] | None:
        if not self.live or "todos" in self.topics or not (self.topics & {"items", "gems"}):
            return None
        from pypoe.wiki.release.discovery import item_exclusions
        from pypoe.wiki.snapshot import import_wiki

        mode = "reviewed" if self.selection else self.opts.discovery or "smart"
        if self.site.game == 1 and mode == "smart":
            mode = "exhaustive"
        self.log.metadata["discovery"] = mode
        if mode == "quick":
            console("Quick preview: title lookups can miss renamed or duplicate articles.")
            return ()
        exclude: set[int] = set()
        inventory = cast("Inventory", self.inventory)
        if mode == "smart":
            sources = [s for t in ("gems", "items") for s in inventory.pages.get(t, ())]
            exclude = item_exclusions(api, sources, self.topics, self.log.metadata)
        item_stats: dict[str, int] = {}
        self.log.metadata["item_index"] = item_stats
        return import_wiki(
            api,
            self.cache,
            [0],
            items_only=True,
            exclude=exclude,
            stats=item_stats,
            preview=self.selection is None,
        )

    def _report_inventory(self) -> None:
        inventory = cast("Inventory", self.inventory)
        self.log.metadata.update(
            sources=inventory.sources,
            generated={key: len(value) for key, value in inventory.pages.items()},
        )
        if inventory.audit:
            self.log.metadata["item_audit"] = inventory.audit
        if self.selection is None:
            for group, title, reason in inventory.skipped:
                self.log.note(group, "review", title, reason)
        for group, title, reason in inventory.failures:
            if group != "data" or not self.log.publish:
                self.log.note(group, "error", title, reason)
        console("Matching wiki pages to game data…")

    def _needs_artwork(self) -> bool:
        if not self.live or not (self.topics & ARTWORK_TOPICS[self.opts.game]):
            return False
        if not self.approval:
            return True
        selection = self.selection
        if selection is None:
            return False
        return any(edit.uploads or edit.reuse_icon for edit in selection.pending.values())

    def _run_artwork(self, writer: ReleaseWriter) -> None:
        opts = self.opts
        artwork = ReleaseArtwork(writer, self.root, opts.build, allow_download=opts.allow_download)
        approval = self.approval
        files = artwork.standalone(
            pages=opts.titles,
            drafts=opts.drafts,
            mappings=opts.mappings,
            check_existing=opts.check_existing,
            sources=_artwork_sources(approval.report.get("artwork_sources")) if approval else None,
        )
        _publish(writer, {"artwork": files}, [], artwork)

    def _finish(self, writer: ReleaseWriter, reader: WikiAPI, api: WikiAPI) -> None:
        from pypoe.wiki.release.compare import compare_wiki

        opts = self.opts
        artwork: ReleaseArtwork | None = None
        if self._needs_artwork():
            artwork = ReleaseArtwork(
                writer,
                self.root,
                opts.build,
                allow_download=opts.allow_download,
                check_existing=opts.check_existing,
            )
        inventory = cast("Inventory", self.inventory)
        changes = compare_wiki(
            reader,
            self.log,
            chain.from_iterable(inventory.pages.values()),
            self.topics,
            create=opts.create,
            create_only=bool(self.scope and SCOPES[self.scope].create_only),
            selection=self.selection,
            titles_filter=opts.titles,
            fields=opts.fields,
            item_pages=self.item_pages,
            live_api=api if self.live else None,
            check_artwork=artwork.check if artwork else self.saved_artwork,
        )
        data: list[Change] = []
        if inventory.catalog:
            from pypoe.wiki.release.publish_catalog import plan_catalog

            report_progress("Checking game table readers")
            data = plan_catalog(
                writer, inventory.catalog, create=opts.create, ready=_site(writer, DATA_ASSETS)
            )
        _publish(writer, changes, data, artwork)


def _compare(request: _RunInput, log: ReleaseLog) -> None:
    _CompareRunner(request, log).run()


def compare(opts: Comparison) -> int:
    topics, scope = opts.targets()
    if opts.data_dir and not opts.patch:
        from pypoe.game.source.discovery import resolve_data_root
        from pypoe.game.source.manifest import client_build

        root = resolve_data_root(poe2=opts.game == POE2.game, data_dir=opts.data_dir)
        opts = replace(opts, patch=client_build(root))
    return _run(_RunInput(opts, topics, scope))


class _PublishOptions(TypedDict, total=False):
    limit: int | None
    batch_size: int
    run_id: str | None
    debug: bool


_PUBLISH_ALLOWED = frozenset({"limit", "batch_size", "run_id", "debug"})


@dataclass(frozen=True, slots=True)
class _ApprovalReport:
    game: int
    build: str
    data_dir: str
    cache_file: str
    create: bool
    allow_download: bool
    fields: tuple[str, ...]
    modules: tuple[str, ...]
    series_id: str | None
    scope: str | None


def _approval_report(report: dict[str, object]) -> _ApprovalReport:
    error = "Approval report has invalid comparison settings."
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
    if type(create) is not bool or type(allow_download) is not bool:
        raise ValueError(error)
    if (
        type(game) is not int
        or not isinstance(build, str)
        or not isinstance(data_dir, str)
        or not isinstance(cache_file, str)
    ):
        raise ValueError(error)
    if not _is_str_sequence(raw_fields) or not _is_str_sequence(raw_modules):
        raise ValueError(error)
    if (series_id is not None and not isinstance(series_id, str)) or (
        scope_value is not None and not isinstance(scope_value, str)
    ):
        raise ValueError(error)
    return _ApprovalReport(
        game,
        build,
        data_dir,
        cache_file,
        create,
        allow_download,
        tuple(raw_fields),
        tuple(raw_modules),
        series_id,
        scope_value,
    )


def publish(
    path: Path,
    digest: str,
    credentials: Credentials,
    **options: Unpack[_PublishOptions],
) -> int:
    if extra := sorted(options.keys() - _PUBLISH_ALLOWED):
        raise TypeError(f"publish() got an unexpected keyword argument {extra[0]!r}")
    limit = options.get("limit")
    approval = read_approval(path, digest)
    if limit is not None and (limit < 1 or (approval.selection.uploads and limit < approval.limit)):
        raise ValueError("Set --limit high enough for all selected article edits and PNG uploads.")
    report = _approval_report(approval.report)
    opts = Comparison(
        game=report.game,
        patch=PatchVersion(report.build),
        data_dir=report.data_dir,
        output=approval.path.parents[2],
        cache=Path(report.cache_file),
        run_id=options.get("run_id"),
        create=report.create,
        allow_download=report.allow_download,
        fields=report.fields,
        modules=report.modules,
        series_id=report.series_id,
        debug=options.get("debug", False),
    )
    topics = {e.topic for e in approval.selection.pending.values()}
    return _run(
        _RunInput(
            opts,
            topics,
            report.scope,
            approval,
            credentials,
            limit,
            options.get("batch_size", 25),
        )
    )


def _run(request: _RunInput) -> int:
    opts = request.opts
    site = SITES[opts.game]
    approval = request.approval
    root = opts.output.expanduser() if approval else site.state(opts.output.expanduser())
    with ReleaseLog(
        root,
        opts.build.value,
        publish=bool(approval),
        site=site,
        run_id=opts.run_id,
        approval=approval.digest if approval else "",
    ) as log:
        complete = False
        try:
            console(f"PoE {site.game} {log.build} · {log.metadata['mode']} · {log.directory}")
            _compare(request, log)
            complete = True
        except Exception as exc:
            log.note("run", "error", "Run interrupted", str(exc))
            raise
        finally:
            result = log.finish(completed=complete)
        return result


def _is_text(value: object) -> TypeGuard[str]:
    return isinstance(value, str)


def _verify_run(
    log: ReleaseLog,
    approval: Approval,
    reviewed: dict[str, object],
    directory: Path,
    *,
    login_reader: bool,
) -> None:
    log.metadata.update(
        reviewed=reviewed,
        publication=directory.name,
        topics=sorted({e.topic for e in approval.selection.pending.values()}),
    )
    if not log.attempts:
        raise ValueError("No attempted writes for this approval.")
    selection_state = recover(_connect(log, login_reader=login_reader), log, approval, retry=False)
    del selection_state


def verify(directory: Path, *, login_reader: bool = False, run_id: str | None = None) -> int:
    """Recheck journaled revisions and files, without an edit token or client install.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    directory = directory.expanduser().resolve()
    raw_report = cast("object", json.loads((directory / "report.json").read_bytes()))
    if not is_object_dict(raw_report):
        raise ValueError("Choose a publishing run to verify.")
    report = object_row(raw_report)
    if report.get("mode") != "publish" or report.get("run_id") != directory.name:
        raise ValueError("Choose a publishing run to verify.")
    raw_reviewed = report.get("reviewed")
    if not is_object_dict(raw_reviewed):
        raise ValueError("This publication has no recorded approval.")
    reviewed = object_row(raw_reviewed)
    reviewed_path = reviewed.get("path")
    reviewed_sha = reviewed.get("sha256", "")
    if not _is_text(reviewed_path) or not _is_text(reviewed_sha):
        raise ValueError("This publication has no recorded approval.")
    approval = read_approval(Path(reviewed_path), reviewed_sha)
    site = approval.selection.site
    if not approval.matches(report) or directory.parent != approval.path.parent.parent:
        raise ValueError("This publication does not match the approval site or build.")
    build = report.get("build")
    if not _is_text(build):
        raise ValueError("This publication does not match the approval site or build.")
    with ReleaseLog(
        directory.parents[1],
        build,
        publish=True,
        run_id=run_id,
        site=site,
        approval=approval.digest,
        verify=True,
    ) as log:
        complete = False
        try:
            _verify_run(log, approval, reviewed, directory, login_reader=login_reader)
            complete = True
        except Exception as exc:
            log.note("run", "error", "Verification interrupted", str(exc))
            raise
        finally:
            result = log.finish(completed=complete)
        return result
