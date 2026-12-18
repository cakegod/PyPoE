"""Join a text-only wiki copy to matching, previously captured artwork evidence."""

import re

from PIL import Image

from PyPoE.export.context import DataContext
from PyPoE.game.formats.common import ParserError
from PyPoE.support.atomic import new_directory
from PyPoE.wiki import artwork
from PyPoE.wiki.release.artwork import note_difference
from PyPoE.wiki.release.artwork_cache import INVALID_PREVIEW, saved_plans
from PyPoE.wiki.release.log import Change, ReleaseLog
from PyPoE.wiki.release.preview_images import PreviewImages
from PyPoE.wiki.snapshot import SnapshotWiki


def _evidence(log: ReleaseLog, wiki: SnapshotWiki, articles: dict[str, Change]):
    # A newer file lookup can invalidate an older pixel check even if the new
    # lookup only checked presence. Article revision IDs do not pin file bytes.
    latest = {}
    seen = set()
    for finished, folder, plan in saved_plans(log):
        for row in plan["files"]:
            try:
                name = artwork.file_name(row["name"])
                remote = row["remote_sha1"]
                revision = row.get("file_revision")
                if (
                    name != row["name"]
                    or latest.setdefault(name, remote) != remote
                    or name in seen
                    or type(revision) is not int
                    or revision <= 0
                ):
                    continue
                page = wiki.pages.get("File:" + name)
                if (
                    not page
                    or page.redirect
                    or page.missing
                    or page.namespace != 6
                    or getattr(page, "revision", None) != revision
                    or not re.fullmatch(r"[a-f0-9]{40}", remote)
                    or not re.fullmatch(r"[a-f0-9]{40}", row.get("sha1", ""))
                    or not re.fullmatch(r"[a-f0-9]{64}", row.get("sha256", ""))
                    or len(row["sources"]) != 1
                    or not isinstance(row["owners"], list)
                ):
                    continue
                state = row["status"]
                if state == "present" and row["sha1"] != remote:
                    state = "different"  # Earlier previews lost the failed pixel check.
                if state not in {"different", "pixel_match", "pixel_mismatch", "identical"} or (
                    (state == "identical") != (row["sha1"] == remote)
                ):
                    continue
                # The wiki also reports transclusions (e.g. the currency
                # table). Only actual client targets can establish identity.
                targets = row.get("targets", row["owners"])
                if not isinstance(targets, list) or not set(targets).issubset(row["owners"]):
                    continue
                owners = {
                    owner
                    for owner in targets
                    if owner in articles
                    and plan["revisions"].get(owner) == articles[owner].base.revision
                }
                if owners:
                    seen.add(name)
                    yield finished, folder, row | {"status": state}, owners
            except INVALID_PREVIEW:
                continue


def check_saved_artwork(
    log: ReleaseLog,
    wiki: SnapshotWiki,
    context: DataContext,
    candidates: list[Change],
    *,
    client=None,
) -> list[Change]:
    """Record read-only image reviews separately from the article edit plan."""
    articles = {c.title: c for c in candidates if not c.base.missing}
    stats = {"source": "saved", "checked": 0, "articles": len(articles)}
    log.metadata["artwork"] = stats
    resolved = {}
    files = []
    revisions = {}
    pixels = PreviewImages(log.directory.parent)
    for finished, folder, row, owners in _evidence(log, wiki, articles):
        name = row["name"]
        matching = []
        for owner in sorted(owners):
            if owner not in resolved:
                try:
                    text = articles[owner].base.text
                    assets = client.artwork(text) if client else None
                    if assets is None:
                        assets = artwork.article_art(context, text)
                    resolved[owner] = {(artwork.file_name(art.name), art.source) for art in assets}
                except (ValueError, LookupError, OSError, ParserError):
                    resolved[owner] = set()
            sources = [src for filename, src in resolved[owner] if filename == name]
            if len(sources) == 1 and [list(sources[0])] == row["sources"]:
                matching.append(owner)
        if not matching:
            continue
        try:
            # An exact file match in an article check normally has no staged
            # PNG. Its two recorded hashes still agree. Never invent a preview.
            has_image = (folder / "images" / name).is_file()
            client_image = (
                pixels.read(folder, row) if has_image or row["status"] != "identical" else None
            )
            if row.get("wiki_sha256"):
                original = pixels.read(
                    folder / "wiki",
                    {
                        "name": name,
                        "sha1": row["remote_sha1"],
                        "sha256": row["wiki_sha256"],
                    },
                )
                if client_image is None:
                    msg = "Missing client image"
                    raise ValueError(msg)
                change = client_image.difference(original)
                row = row | {
                    "status": "pixel_mismatch" if change else "pixel_match",
                    "pixel_change": change,
                }
        except (*INVALID_PREVIEW, Image.DecompressionBombError) as exc:
            log.note("artwork", "review", "File:" + name, f"Saved PNG verification failed. {exc}")
            continue
        row = row | {
            "owners": matching,
            "targets": matching,
            "saved_at": finished,
            "saved_run": folder.parent.name,
        }
        files.append(row)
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
