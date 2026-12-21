"""Stage immutable Scribunto pages before switching the site's table index."""

from dataclasses import replace
from hashlib import sha256
from typing import TYPE_CHECKING

from pypoe.support.progress import report_progress
from pypoe.wiki.api import Snapshot
from pypoe.wiki.poe2.catalog import (
    CATALOG,
    DATA_ROOT,
    FORMAT,
    PAGE_BYTES,
    Catalog,
    CatalogRelease,
    Dataset,
    read_manifest,
    referenced_shards,
)
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.diagnostics import is_object_dict, object_row
from pypoe.wiki.release.log import Change, ReleaseLog
from pypoe.wiki.request_api import send_request
from pypoe.wiki.wikitext import content_digest
lazy from pypoe.wiki.release.writer import ReleaseWriter

if TYPE_CHECKING:
    from collections.abc import Collection, Iterator, Mapping

# Keep the worst-case revision payload below MediaWiki's result byte ceiling.
_BATCH = 20


_MODULE_NAMESPACE = 828
_SHARD_LIMIT = 50


def _module(title: str, page: Snapshot | None) -> Snapshot:
    if page is None or page.redirect or page.title != title or page.namespace != _MODULE_NAMESPACE:
        raise ValueError(f"{title} is not a direct module target")
    if page.missing:
        return replace(page, model="Scribunto")
    if page.model != "Scribunto":
        raise ValueError(f"{title} is not a Scribunto module")
    return page


def _verify_retained(writer: ReleaseWriter, retained: Mapping[str, Dataset]) -> None:
    """Check all unchanged dependencies before staging a new active manifest.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    roots: dict[str, int] = {table.digest: table.count for table in retained.values()}
    dependencies: set[str] = set()
    for directories in (True, False):
        hashes = sorted(roots if directories else dependencies)
        if not bool(hashes):
            continue
        phase = "Checking retained table indexes" if directories else "Checking retained table data"
        report_progress(phase, 0, len(hashes), "modules")
        for offset in range(0, len(hashes), _BATCH):
            group = [DATA_ROOT + digest for digest in hashes[offset : offset + _BATCH]]
            pages = writer.api.snapshots(group)
            for title in group:
                page = _module(title, pages.get(title))
                digest = title.removeprefix(DATA_ROOT)
                if page.missing or page.redirect or content_digest(page.text) != digest:
                    raise ValueError(f"Missing or changed retained data at {title}")
                if directories:
                    dependencies.update(referenced_shards(page.text, roots[digest]))
            report_progress(phase, offset + len(group), len(hashes), "modules")


def _empty_data_prefix(writer: ReleaseWriter) -> str | None:
    """Prove absence in a single live preview read, including partially staged catalogs.

    Returns:
        The computed value."""
    report_progress("Checking for existing game table modules")
    result = send_request(
        writer.api,
        "GET",
        action="query",
        list="allpages",
        apnamespace=828,
        apprefix=DATA_ROOT.removeprefix("Module:"),
        aplimit=1,
        curtimestamp=1,
    )
    query, timestamp = result.get("query"), result.get("curtimestamp")
    if result.get("batchcomplete") is not True or "continue" in result or "warnings" in result:
        return None
    if not isinstance(timestamp, str) or not bool(timestamp):
        return None
    if is_object_dict(query) and query.get("allpages") == []:
        return timestamp
    return None


def shard_groups(catalog: Catalog | CatalogRelease) -> Iterator[list[str]]:
    """Keep the old 20 full-size module budget, packing more small shards.

    Yields:
        The generated values."""
    group: list[str] = []
    size = 0
    for digest, path in catalog.shards.items():
        length = path.stat().st_size
        if bool(group) and (len(group) >= _SHARD_LIMIT or size + length > _BATCH * PAGE_BYTES):
            yield group
            group, size = [], 0
        group.append(DATA_ROOT + digest)
        size += length
    if bool(group):
        yield group


def _active_group(
    group: list[str], selected: Collection[str] | None, *, activate: bool
) -> list[str]:
    if selected is None or activate:
        return group
    return [title for title in group if title in selected]


def _group_pages(
    writer: ReleaseWriter, group: list[str], empty_at: str | None
) -> dict[str, Snapshot | None]:
    if bool(empty_at):
        return {title: Snapshot(title, 0, 0, "", empty_at, 828) for title in group}
    return writer.api.snapshots(group)


def _new_shard_change(
    log: ReleaseLog, catalog: Catalog | CatalogRelease, base: Snapshot, digest: str
) -> Change:
    title = base.title
    # Verify the exact bytes we will propose, before decoding or normalizing newlines.
    payload = catalog.shards[digest].read_bytes()
    if sha256(payload).hexdigest() != digest:
        log.note(
            "data",
            "error",
            title,
            "Generated module does not match its SHA-256. Regenerate the catalog.",
        )
        raise ValueError(f"Corrupt shard {title}")
    change = Change("data", base, payload.decode("utf-8"))
    if not log.propose(change):
        raise ValueError(f"Could not stage {title}")
    return change


def _stage_titles(
    writer: ReleaseWriter,
    catalog: Catalog | CatalogRelease,
    group: list[str],
    *,
    selected: Collection[str] | None,
    empty_at: str | None,
) -> list[Change]:
    log = writer.log
    pages = _group_pages(writer, group, empty_at)
    changes: list[Change] = []
    for title in group:
        base = _module(title, pages[title])
        digest = title.removeprefix(DATA_ROOT)
        if not base.missing:
            if content_digest(base.text) != digest:
                raise ValueError(f"Existing data does not match its hash at {title}")
            log.note("data", "current", title, revision=base.revision)
            continue
        if selected is not None and title not in selected:
            raise ValueError(
                f"Unapproved missing shard {title}. Review every dependency before activation."
            )
        change = _new_shard_change(log, catalog, base, digest)
        if log.publish:
            changes.append(change)
    return changes


def _stage(
    writer: ReleaseWriter, catalog: Catalog | CatalogRelease, *, first: bool
) -> Iterator[Change]:
    log = writer.log
    if log.publish and not isinstance(catalog, CatalogRelease):
        raise ValueError("Publishing requires a checked catalog")
    total = len(catalog.shards)
    # A missing manifest alone is not proof: an interrupted publication can
    # leave modules behind. Never infer absence for a write or an offline copy.
    empty_at = None
    if first and not log.publish and "snapshot" not in log.metadata and total > _BATCH:
        empty_at = _empty_data_prefix(writer)
    phase = "Comparing game table modules"
    selected = writer.selection.pending if bool(writer.selection) else None
    activate = selected is None or CATALOG in selected
    report_progress(phase, 0, total, "modules")
    completed = 0
    for original_group in shard_groups(catalog):
        group = _active_group(original_group, selected, activate=activate)
        if not bool(group):
            continue
        yield from _stage_titles(writer, catalog, group, selected=selected, empty_at=empty_at)
        completed += len(group)
        report_progress(phase, completed, total, "modules")


def _named_status(
    writer: ReleaseWriter,
    catalog: Catalog,
    previous: dict[str, Dataset],
    base: Snapshot,
    *,
    create: bool,
) -> tuple[Catalog | CatalogRelease, str] | None:
    log = writer.log
    if base.missing and not create:
        log.note("data", "missing", CATALOG, "Use --create for the first catalog.")
        return None
    if not log.publish:
        return catalog, catalog.manifest(previous)
    index_digest = log.metadata.get("bundle_index_sha256")
    if not isinstance(index_digest, str):
        msg = "Catalog release requires a pinned bundle index"
        invalid_value(msg)
    candidate = CatalogRelease(catalog, previous, log.build, index_digest)
    return candidate, candidate.text


def _check_reader_version(writer: ReleaseWriter) -> None:
    response = send_request(
        writer.api,
        "GET",
        action="expandtemplates",
        text="{{#invoke:PyPoE|version}}",
        prop="wikitext",
    )
    expanded = response.get("expandtemplates")
    version = object_row(expanded).get("wikitext", "") if is_object_dict(expanded) else ""
    version = version.strip() if isinstance(version, str) else ""
    if version != str(FORMAT):
        msg = "The live PyPoE reader does not support this catalog format"
        invalid_value(msg)


def _note_retained(
    log: ReleaseLog,
    catalog: Catalog,
    previous: dict[str, Dataset],
    retained: Mapping[str, Dataset],
) -> None:
    for name in sorted(retained):
        log.note("data", "retained", name, f"Still using {previous[name].build}")
    for name in sorted(previous.keys() - catalog.tables.keys() - retained.keys()):
        log.note("data", "unmatched", name, "Table absent from client. Old data pages retained.")


def _plan_catalog_changes(
    writer: ReleaseWriter, catalog: Catalog, *, create: bool, ready: bool
) -> list[Change]:
    log = writer.log
    report_progress("Reading game table catalog")
    base = _module(CATALOG, writer.api.snapshots([CATALOG])[CATALOG])
    previous = {} if base.missing else read_manifest(base.text)
    named = _named_status(writer, catalog, previous, base, create=create)
    if named is None:
        return []
    candidate, text = named
    if log.publish:
        if not ready:
            msg = "A site maintainer must install the Game data reader first."
            invalid_value(msg)
        _check_reader_version(writer)
    retained = (
        candidate.retained if isinstance(candidate, CatalogRelease) else catalog.retained(previous)
    )
    _verify_retained(writer, retained)
    _note_retained(log, catalog, previous, retained)
    changes = list(_stage(writer, candidate, first=base.missing))
    if bool(writer.selection) and CATALOG not in writer.selection.pending:
        return changes
    if base.text == text:
        log.note("data", "current", CATALOG, revision=base.revision)
    else:
        change = Change("data", base, text)
        if log.propose(change) and log.publish:
            changes.append(change)
    return changes


def plan_catalog(
    writer: ReleaseWriter, catalog: Catalog, *, create: bool, ready: bool
) -> list[Change]:
    log = writer.log
    if not bool(catalog.tables):
        log.note("data", "error", CATALOG, "No readable tables. Keeping the current catalog.")
        return []
    try:
        return _plan_catalog_changes(writer, catalog, create=create, ready=ready)
    except ValueError as exc:
        log.note("data", "blocked", CATALOG, str(exc))
        return []


def activate(writer: ReleaseWriter, changes: list[Change]) -> None:
    """The manifest is always last and never shares an unverified batch."""
    if not bool(changes):
        return
    manifest = changes[-1].title == CATALOG
    staged = changes[:-1] if manifest else changes
    writer.apply(staged)
    if manifest:
        if all(
            (entry := writer.log.last.get(c.title)) is not None and entry.status == "verified"
            for c in staged
        ):
            writer.apply([changes[-1]])
        else:
            writer.log.note(
                "data", "deferred", CATALOG, "Waiting for all staged data pages to be verified"
            )
