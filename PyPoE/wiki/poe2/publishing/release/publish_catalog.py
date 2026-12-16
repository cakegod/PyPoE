"""Stage immutable Scribunto pages before switching the site's table index."""

from collections.abc import Iterator
from dataclasses import replace
from hashlib import sha256

from PyPoE.support.progress import report_progress
from PyPoE.wiki.poe2.catalog import (
    CATALOG,
    DATA_ROOT,
    FORMAT,
    PAGE_BYTES,
    Catalog,
    Dataset,
    read_manifest,
    referenced_shards,
)
from PyPoE.wiki.poe2.publishing.release.log import Change
from PyPoE.wiki.poe2.publishing.release.writer import ReleaseWriter
from PyPoE.wiki.poe2.publishing.update_api import Snapshot
from PyPoE.wiki.wikitext import content_digest

# Keep the worst-case revision payload below MediaWiki's result byte ceiling.
_BATCH = 20


def _module(title: str, page: Snapshot | None) -> Snapshot:
    if page is None or page.title != title or page.namespace != 828:
        raise ValueError(f"{title} is not a direct module target")
    if page.missing:
        return replace(page, model="Scribunto")
    if page.model != "Scribunto":
        raise ValueError(f"{title} is not a Scribunto module")
    return page


def _verify_retained(writer: ReleaseWriter, retained: dict[str, Dataset]) -> None:
    """Check all unchanged dependencies before staging a new active manifest."""
    roots = {table.digest: table.count for table in retained.values()}
    dependencies = set()
    for directories in (True, False):
        hashes = sorted(roots if directories else dependencies)
        if not hashes:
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
    """Prove absence in a single live preview read, including partially staged catalogs."""
    report_progress("Checking for existing game table modules")
    result = writer.api._request(
        "GET",
        action="query",
        list="allpages",
        apnamespace=828,
        apprefix=DATA_ROOT.removeprefix("Module:"),
        aplimit=1,
        curtimestamp=1,
    )
    query, timestamp = result.get("query"), result.get("curtimestamp")
    if (
        result.get("batchcomplete") is True
        and "continue" not in result
        and "warnings" not in result
        and isinstance(timestamp, str)
        and timestamp
        and isinstance(query, dict)
        and query.get("allpages") == []
    ):
        return timestamp
    return None


def _shard_groups(catalog: Catalog) -> Iterator[list[str]]:
    """Keep the old 20 full-size module budget, packing more small shards."""
    group = []
    size = 0
    for digest, path in catalog.shards.items():
        length = path.stat().st_size
        if group and (len(group) >= 50 or size + length > _BATCH * PAGE_BYTES):
            yield group
            group, size = [], 0
        group.append(DATA_ROOT + digest)
        size += length
    if group:
        yield group


def _stage(writer: ReleaseWriter, catalog: Catalog, *, first: bool) -> bool:
    log = writer.log
    total = len(catalog.shards)
    # A missing manifest alone is not proof: an interrupted publication can
    # leave modules behind. Never infer absence for a write or an offline copy.
    empty_at = None
    if first and not log.publish and "snapshot" not in log.metadata and total > _BATCH:
        empty_at = _empty_data_prefix(writer)
    phase = "Staging game table modules" if log.publish else "Comparing game table modules"
    report_progress(phase, 0, total, "modules")
    completed = 0
    for group in _shard_groups(catalog):
        if writer.remaining == 0 and log.publish:
            return False
        pages = (
            {title: Snapshot(title, 0, 0, "", empty_at, 828) for title in group}
            if empty_at
            else writer.api.snapshots(group)
        )
        changes = []
        for title in group:
            base = _module(title, pages[title])
            digest = title.removeprefix(DATA_ROOT)
            if not base.missing:
                if content_digest(base.text) != digest:
                    raise ValueError(f"Existing data does not match its hash at {title}")
                log.note("data", "current", title, revision=base.revision)
                continue
            # Verify the exact bytes we will propose, before decoding or normalizing newlines.
            payload = catalog.shards[digest].read_bytes()
            if sha256(payload).hexdigest() != digest:
                log.note(
                    "data",
                    "error",
                    title,
                    "Generated module does not match its SHA-256. Regenerate the catalog.",
                )
                return False
            change = Change("data", base, payload.decode("utf-8"))
            if not log.propose(change):
                return False
            changes.append(change)
        writer.apply(changes)
        if log.publish and not all(log.last.get(c.title, {}).get("saved") for c in changes):
            return False
        completed += len(group)
        report_progress(phase, completed, total, "modules")
    return True


def publish_catalog(writer: ReleaseWriter, catalog: Catalog, *, create: bool, ready: bool) -> None:
    log = writer.log
    if not catalog.tables:
        log.note("data", "error", CATALOG, "No readable tables. Keeping the current catalog.")
        return
    try:
        report_progress("Reading game table catalog")
        base = _module(CATALOG, writer.api.snapshots([CATALOG])[CATALOG])
        if base.missing and not create:
            log.note("data", "missing", CATALOG, "Use --create for the first catalog.")
            return
        previous = {} if base.missing else read_manifest(base.text)
        retained = catalog.retained(previous)
        if log.publish:
            # A preview can still show the partial result. Never stage a catalog
            # that silently omits a supported table on a first or later release.
            covered = {name.casefold() for name in retained}
            missing = sorted(
                name
                for name in catalog.failures - catalog.unsupported
                if name.casefold() not in covered
            )
            if missing:
                raise ValueError(
                    "Unreadable supported tables without a prior version: " + ", ".join(missing)
                )
            if writer.remaining == 0:
                log.note("data", "deferred", CATALOG, "Edit limit reached")
                return
            if not ready:
                raise ValueError("Install the Game data reader first with --install-site.")
            response = writer.api._request(
                "GET", action="expandtemplates", text="{{#invoke:PyPoE|version}}", prop="wikitext"
            )
            version = response.get("expandtemplates", {}).get("wikitext", "").strip()
            if version != str(FORMAT):
                raise ValueError("The live PyPoE reader does not support this catalog format")
        text = catalog.manifest(previous)
        _verify_retained(writer, retained)
        for name in sorted(retained):
            log.note("data", "retained", name, f"Still using {previous[name].build}")
        for name in sorted(previous.keys() - catalog.tables.keys() - retained.keys()):
            log.note(
                "data", "unmatched", name, "Table absent from client. Old data pages retained."
            )
        if not _stage(writer, catalog, first=base.missing):
            status = "deferred" if writer.remaining == 0 else "blocked"
            log.note("data", status, CATALOG, "Waiting for all staged data pages to be verified")
            return
        if base.text == text:
            log.note("data", "current", CATALOG, revision=base.revision)
            return
        change = Change("data", base, text)
        if log.propose(change):
            writer.apply([change])
    except ValueError as exc:
        log.note("data", "blocked", CATALOG, str(exc))
