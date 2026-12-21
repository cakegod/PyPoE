"""Join a text-only wiki copy to matching, previously captured artwork evidence."""

import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Protocol
lazy from pathlib import Path

from PIL import Image

from pypoe.game.storage.common import ParserError
from pypoe.support.atomic import new_directory
from pypoe.wiki import artwork
from pypoe.wiki.images import Artwork, file_name
from pypoe.wiki.release.artwork import note_difference
from pypoe.wiki.release.artwork_cache import INVALID_PREVIEW, saved_plans
from pypoe.wiki.release.diagnostics import object_list
from pypoe.wiki.release.preview_images import PreviewImages
lazy from pypoe.export.context import DataContext
lazy from pypoe.wiki.snapshot import SnapshotWiki

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

    from pypoe.wiki.release.log import Change, ReleaseLog


class _ArtworkClient(Protocol):
    def artwork(self, text: str) -> Iterable[Artwork] | None: ...


def _text_list(value: object) -> list[str] | None:
    items = object_list(value)
    if items is None or not all(isinstance(item, str) for item in items):
        return None
    return [item for item in items if isinstance(item, str)]


_FILE_NAMESPACE = 6


@dataclass(slots=True)
class _EvidenceState:
    latest: dict[str, object] = field(default_factory=dict)
    seen: set[str] = field(default_factory=set)


def _valid_revision(row: Mapping[str, object]) -> bool:
    revision = row.get("file_revision")
    raw_sources = object_list(row.get("sources"))
    return (
        type(revision) is int
        and revision > 0
        and raw_sources is not None
        and len(raw_sources) == 1
        and _text_list(raw_sources[0]) is not None
    )


def _page_matches(wiki: SnapshotWiki, name: str, revision: object, remote: str) -> bool:
    page = wiki.pages.get("File:" + name)
    if not bool(page) or page.redirect or page.missing or page.namespace != _FILE_NAMESPACE:
        return False
    return getattr(page, "revision", None) == revision and bool(
        re.fullmatch(r"[a-f0-9]{40}", remote)
    )


def _hashes_valid(raw_sha1: object, raw_sha256: object) -> bool:
    return (
        isinstance(raw_sha1, str)
        and re.fullmatch(r"[a-f0-9]{40}", raw_sha1) is not None
        and isinstance(raw_sha256, str)
        and re.fullmatch(r"[a-f0-9]{64}", raw_sha256) is not None
    )


def _row_state(row: Mapping[str, object], remote: str, raw_sha1: str) -> str | None:
    raw_state = row.get("status")
    if not isinstance(raw_state, str):
        return None
    state = "different" if raw_state == "present" and raw_sha1 != remote else raw_state
    if state not in {"different", "pixel_match", "pixel_mismatch", "identical"}:
        return None
    if (state == "identical") != (raw_sha1 == remote):
        return None
    return state


def _target_owners(
    row: Mapping[str, object], articles: Mapping[str, Change], revisions: Mapping[str, object]
) -> set[str]:
    owners_value = _text_list(row.get("owners"))
    targets = _text_list(row.get("targets", owners_value))
    if not bool(owners_value) or targets is None or not set(targets).issubset(owners_value):
        return set()
    return {
        owner
        for owner in targets
        if owner in articles and revisions.get(owner) == articles[owner].base.revision
    }


def _evidence_row(
    row: Mapping[str, object],
    revisions: Mapping[str, object],
    wiki: SnapshotWiki,
    articles: Mapping[str, Change],
    state: _EvidenceState,
) -> tuple[dict[str, object], set[str]] | None:
    raw_name = row.get("name")
    name = file_name(raw_name)
    remote = row.get("remote_sha1")
    if (
        name != raw_name
        or not isinstance(remote, str)
        or state.latest.setdefault(name, remote) != remote
        or name in state.seen
    ):
        return None
    if not _valid_revision(row) or not _page_matches(wiki, name, row.get("file_revision"), remote):
        return None
    raw_sha1 = row.get("sha1")
    raw_sha256 = row.get("sha256")
    if not isinstance(raw_sha1, str) or not _hashes_valid(raw_sha1, raw_sha256):
        return None
    status = _row_state(row, remote, raw_sha1)
    if status is None:
        return None
    owners = _target_owners(row, articles, revisions)
    if not bool(owners):
        return None
    state.seen.add(name)
    return {**row, "status": status}, owners


def _evidence(
    log: ReleaseLog, wiki: SnapshotWiki, articles: dict[str, Change]
) -> Iterator[tuple[str, Path, Mapping[str, object], set[str]]]:
    state = _EvidenceState()
    for finished, folder, plan in saved_plans(log):
        for row in plan["files"]:
            try:
                parsed = _evidence_row(row, plan["revisions"], wiki, articles, state)
            except INVALID_PREVIEW:
                continue
            if parsed is not None:
                updated, owners = parsed
                yield finished, folder, updated, owners


@dataclass(slots=True)
class _OwnerMatcher:
    articles: Mapping[str, Change]
    context: DataContext
    client: _ArtworkClient | None
    resolved: dict[str, set[tuple[str, tuple[str, ...]]]] = field(default_factory=dict)

    def sources(self, owner: str) -> set[tuple[str, tuple[str, ...]]]:
        if owner in self.resolved:
            return self.resolved[owner]
        value: set[tuple[str, tuple[str, ...]]]
        try:
            text = self.articles[owner].base.text
            assets = self.client.artwork(text) if bool(self.client) else None
            if assets is None:
                assets = artwork.article_art(self.context, text)
            value = {(file_name(art.name), tuple(art.source)) for art in assets}
        except ValueError, LookupError, OSError, ParserError:
            value = set()
        self.resolved[owner] = value
        return value

    def matching(self, name: str, row: Mapping[str, object], owners: set[str]) -> list[str]:
        matching: list[str] = []
        for owner in sorted(owners):
            sources = [src for filename, src in self.sources(owner) if filename == name]
            if len(sources) == 1 and [list(sources[0])] == row.get("sources"):
                matching.append(owner)
        return matching


def _compute_saved_pixel_row(
    folder: Path, name: str, row: Mapping[str, object], pixels: PreviewImages
) -> dict[str, object]:
    # An exact file match in an article check normally has no staged PNG.
    # Its two recorded hashes still agree. Never invent a preview.
    has_image = (folder / "images" / name).is_file()
    client_image = (
        pixels.read(folder, row) if has_image or row.get("status") != "identical" else None
    )
    wiki_sha256 = row.get("wiki_sha256")
    updated_row: dict[str, object] = dict(row)
    if bool(isinstance(wiki_sha256, str) and wiki_sha256):
        original = pixels.read(
            folder / "wiki",
            {"name": name, "sha1": row.get("remote_sha1"), "sha256": wiki_sha256},
        )
        if client_image is None:
            raise ValueError("Missing client image")
        change = client_image.difference(original)
        updated_row = {
            **updated_row,
            "status": "pixel_mismatch" if bool(change) else "pixel_match",
            "pixel_change": change,
        }
    return updated_row


def _saved_pixel_row(
    log: ReleaseLog, folder: Path, name: str, row: Mapping[str, object], pixels: PreviewImages
) -> dict[str, object] | None:
    try:
        return _compute_saved_pixel_row(folder, name, row, pixels)
    except (*INVALID_PREVIEW, Image.DecompressionBombError) as exc:
        log.note("artwork", "review", "File:" + name, f"Saved PNG verification failed. {exc}")
        return None


def _write_saved_plan(
    log: ReleaseLog,
    files: list[dict[str, object]],
    revisions: dict[str, int],
    stats: dict[str, object],
) -> None:
    with new_directory(log.directory / "artwork") as saved:
        # Reopen the original files from their validated comparison. Copying
        # thousands of immutable PNGs obscures provenance and wastes space.
        for row in files:
            if row["status"] in {"different", "pixel_mismatch"}:
                note_difference(log, row, saved=True)
        stats.update(
            checked=len(files),
            files=len(files),
            plan_sha256=artwork.write_plan(
                saved,
                {
                    "format": 1,
                    "wiki": log.site.api,
                    "build": log.build,
                    "index_sha256": log.metadata["bundle_index_sha256"],
                    "revisions": revisions,
                    "issues": [],
                    "files": files,
                },
            ),
        )


def check_saved_artwork(
    log: ReleaseLog,
    wiki: SnapshotWiki,
    context: DataContext,
    candidates: list[Change],
    *,
    client: _ArtworkClient | None = None,
) -> list[Change]:
    """Record read-only image reviews separately from the article edit plan.

    Returns:
        The updated changes.
    """
    articles = {c.title: c for c in candidates if not c.base.missing}
    stats: dict[str, object] = {"source": "saved", "checked": 0, "articles": len(articles)}
    log.metadata["artwork"] = stats
    matcher = _OwnerMatcher(articles, context, client)
    files: list[dict[str, object]] = []
    revisions: dict[str, int] = {}
    pixels = PreviewImages(log.directory.parent)
    for finished, folder, row, owners in _evidence(log, wiki, articles):
        raw_name = row.get("name")
        if not isinstance(raw_name, str):
            continue
        matching = matcher.matching(raw_name, row, owners)
        if not bool(matching):
            continue
        updated_row = _saved_pixel_row(log, folder, raw_name, row, pixels)
        if updated_row is None:
            continue
        updated_row = {
            **updated_row,
            "owners": matching,
            "targets": matching,
            "saved_at": finished,
            "saved_run": folder.parent.name,
        }
        files.append(updated_row)
        revisions.update({title: articles[title].base.revision for title in matching})
    pixels.save()
    if not bool(files):
        return candidates
    _write_saved_plan(log, files, revisions, stats)
    return candidates
