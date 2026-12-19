"""Join a text-only wiki copy to matching, previously captured artwork evidence."""

import re
from collections.abc import Iterable, Iterator, Mapping
from pathlib import Path
from typing import Protocol

from PIL import Image

from PyPoE.export.context import DataContext
from PyPoE.game.storage.common import ParserError
from PyPoE.support.atomic import new_directory
from PyPoE.wiki import artwork
from PyPoE.wiki.images import Artwork, file_name
from PyPoE.wiki.release.artwork import note_difference
from PyPoE.wiki.release.artwork_cache import INVALID_PREVIEW, saved_plans
from PyPoE.wiki.release.diagnostics import object_list
from PyPoE.wiki.release.log import Change, ReleaseLog
from PyPoE.wiki.release.preview_images import PreviewImages
from PyPoE.wiki.snapshot import SnapshotWiki


class _ArtworkClient(Protocol):
    def artwork(self, text: str) -> Iterable[Artwork] | None: ...


def _text_list(value: object) -> list[str] | None:
    items = object_list(value)
    if items is None or not all(isinstance(item, str) for item in items):
        return None
    return [item for item in items if isinstance(item, str)]


_FILE_NAMESPACE = 6


def _evidence(
    log: ReleaseLog, wiki: SnapshotWiki, articles: dict[str, Change]
) -> Iterator[tuple[str, Path, Mapping[str, object], set[str]]]:
    # A newer file lookup can invalidate an older pixel check even if the new
    # lookup only checked presence. Article revision IDs do not pin file bytes.
    latest: dict[str, object] = {}
    seen: set[str] = set()
    for finished, folder, plan in saved_plans(log):
        plan_files = plan["files"]
        plan_revisions = plan["revisions"]
        for row in plan_files:
            try:
                raw_name = row.get("name")
                name = file_name(raw_name)
                remote = row.get("remote_sha1")
                revision = row.get("file_revision")
                raw_sha1 = row.get("sha1")
                raw_sha256 = row.get("sha256")
                raw_sources = object_list(row.get("sources"))
                if name != raw_name or not isinstance(remote, str):
                    continue
                if latest.setdefault(name, remote) != remote or name in seen:
                    continue
                if (
                    type(revision) is not int
                    or revision <= 0
                    or raw_sources is None
                    or len(raw_sources) != 1
                    or _text_list(raw_sources[0]) is None
                ):
                    continue
                page = wiki.pages.get("File:" + name)
                if not page or page.redirect or page.missing or page.namespace != _FILE_NAMESPACE:
                    continue
                if getattr(page, "revision", None) != revision or not re.fullmatch(
                    r"[a-f0-9]{40}", remote
                ):
                    continue
                if not isinstance(raw_sha1, str) or not re.fullmatch(r"[a-f0-9]{40}", raw_sha1):
                    continue
                if not isinstance(raw_sha256, str) or not re.fullmatch(r"[a-f0-9]{64}", raw_sha256):
                    continue
                state = row.get("status")
                if state == "present" and raw_sha1 != remote:
                    state = "different"  # Earlier previews lost the failed pixel check.
                if state not in {"different", "pixel_match", "pixel_mismatch", "identical"} or (
                    (state == "identical") != (raw_sha1 == remote)
                ):
                    continue
                # The wiki also reports transclusions (e.g. the currency
                # table). Only actual client targets can establish identity.
                owners_value = _text_list(row.get("owners"))
                targets = _text_list(row.get("targets", owners_value))
                if not owners_value or targets is None or not set(targets).issubset(owners_value):
                    continue
                owners = {
                    owner
                    for owner in targets
                    if owner in articles
                    and plan_revisions.get(owner) == articles[owner].base.revision
                }
                if owners:
                    seen.add(name)
                    yield finished, folder, {**row, "status": state}, owners
            except INVALID_PREVIEW:
                continue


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

    Raises:
        ValueError: Raised for invalid or unsupported input.
    """
    articles = {c.title: c for c in candidates if not c.base.missing}
    stats: dict[str, object] = {"source": "saved", "checked": 0, "articles": len(articles)}
    log.metadata["artwork"] = stats
    resolved: dict[str, set[tuple[str, tuple[str, ...]]]] = {}
    files: list[dict[str, object]] = []
    revisions: dict[str, int] = {}
    pixels = PreviewImages(log.directory.parent)
    for finished, folder, row, owners in _evidence(log, wiki, articles):
        raw_name = row.get("name")
        if not isinstance(raw_name, str):
            continue
        name = raw_name
        matching: list[str] = []
        for owner in sorted(owners):
            if owner not in resolved:
                try:
                    text = articles[owner].base.text
                    assets = client.artwork(text) if client else None
                    if assets is None:
                        assets = artwork.article_art(context, text)
                    resolved[owner] = {(file_name(art.name), art.source) for art in assets}
                except (ValueError, LookupError, OSError, ParserError):
                    resolved[owner] = set()
            sources = [src for filename, src in resolved[owner] if filename == name]
            if len(sources) == 1 and [list(sources[0])] == row.get("sources"):
                matching.append(owner)
        if not matching:
            continue
        updated_row: dict[str, object] = dict(row)
        try:
            # An exact file match in an article check normally has no staged
            # PNG. Its two recorded hashes still agree. Never invent a preview.
            has_image = (folder / "images" / name).is_file()
            client_image = (
                pixels.read(folder, row) if has_image or row.get("status") != "identical" else None
            )
            wiki_sha256 = row.get("wiki_sha256")
            if isinstance(wiki_sha256, str) and wiki_sha256:
                original = pixels.read(
                    folder / "wiki",
                    {
                        "name": name,
                        "sha1": row.get("remote_sha1"),
                        "sha256": wiki_sha256,
                    },
                )
                if client_image is None:
                    msg = "Missing client image"
                    raise ValueError(msg)
                change = client_image.difference(original)
                updated_row = {
                    **updated_row,
                    "status": "pixel_mismatch" if change else "pixel_match",
                    "pixel_change": change,
                }
        except (*INVALID_PREVIEW, Image.DecompressionBombError) as exc:
            log.note("artwork", "review", "File:" + name, f"Saved PNG verification failed. {exc}")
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
    if not files:
        return candidates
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
    return candidates
