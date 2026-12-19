"""One artwork check for all matched articles in a release comparison."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import cast

from PyPoE.export.catalog import ARTWORK_TOPICS, LUA_TOPICS
from PyPoE.game.source.builds import PatchVersion
from PyPoE.support.atomic import atomic_output
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import Snapshot, WikiAPI
from PyPoE.wiki.artwork import AssetPlan, check_uploads, read_image, stage_assets
from PyPoE.wiki.images import Artwork
from PyPoE.wiki.release._errors import invalid_value
from PyPoE.wiki.release.artwork_cache import PreviewPixels
from PyPoE.wiki.release.diagnostics import (
    IMAGE_CHANGES,
    object_row,
    string_list,
)
from PyPoE.wiki.release.log import Change, ReleaseLog
from PyPoE.wiki.release.shared_icons import Upload, icon_filename, link_icon, unique_uploads
from PyPoE.wiki.release.writer import ReleaseWriter

_FILE_NAMESPACE = 6
_IMAGE_LIST_LIMIT = 5000


def _text(row: Mapping[str, object], key: str, default: str = "") -> str:
    value = row.get(key)
    return value if isinstance(value, str) else default


def _text_values(value: object) -> list[str] | None:
    if not isinstance(value, (list, tuple)):
        return None
    found: list[str] = []
    for item in cast("Sequence[object]", value):
        if not isinstance(item, str):
            return None
        found.append(item)
    return found


def _text_groups(value: object) -> list[list[str]] | None:
    if not isinstance(value, (list, tuple)):
        return None
    groups: list[list[str]] = []
    for item in cast("Sequence[object]", value):
        group = _text_values(item)
        if group is None:
            return None
        groups.append(group)
    return groups


def note_difference(log: ReleaseLog, row: Mapping[str, object], *, saved: bool = False) -> None:
    status = _text(row, "status")
    if status == "pixel_mismatch":
        change = _text(row, "pixel_change")
        reason = IMAGE_CHANGES.get(change, "Pixels or dimensions differ")
        reason = (
            "Pixels differ · "
            + reason
            + ". Compare the wiki and client images before replacing the file."
        )
    else:
        reason = "The wiki and client files have different hashes. " + (
            _text(row, "error") or "Pixels could not be verified."
        )
    log.note(
        "artwork",
        "review",
        "File:" + _text(row, "name"),
        ("Saved artwork check · " if saved else "") + reason,
        reason_code=status,
        pixel_change=_text(row, "pixel_change"),
    )


def _record_file_revisions(api: WikiAPI, folder: Path, plan: AssetPlan, digest: str) -> str:
    """Pin the File page revision that proved each saved pixel result.

    Returns:
        The computed value.

    Raises:
        OSError: Raised for invalid or unsupported input."""
    files: list[dict[str, object]] = []
    rows: list[dict[str, object]] = []
    for raw in plan.get("files", ()):
        row = dict(raw)
        files.append(row)
        status = _text(row, "status")
        if (
            _text(row, "name")
            and _text(row, "remote_sha1")
            and _text(row, "sha1")
            and _text(row, "sha256")
            and status in {"different", "pixel_match", "pixel_mismatch", "identical", "present"}
        ):
            rows.append(row)
    names = sorted({_text(row, "name") for row in rows})
    if not names:
        return digest
    try:
        pages = api.snapshots(["File:" + name for name in names])
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return digest
    revisions: dict[str, int] = {}
    for name in names:
        page = pages.get("File:" + name)
        if (
            page is None
            or page.missing
            or page.redirect
            or page.namespace != _FILE_NAMESPACE
            or page.revision <= 0
        ):
            continue
        revisions[name] = page.revision
    if not revisions:
        return digest
    changed = False
    for row in rows:
        revision = revisions.get(_text(row, "name"))
        if revision is not None:
            row["file_revision"] = revision
            changed = True
    if not changed:
        return digest
    plan["files"] = files
    raw = (json.dumps(plan, ensure_ascii=False, indent=2) + "\n").encode()
    with atomic_output(folder / "plan.json") as temporary:
        written = temporary.write_bytes(raw)
        if written != len(raw):
            msg = "Incomplete artwork plan write."
            raise OSError(msg)
    return hashlib.sha256(raw).hexdigest()


class ReleaseArtwork:
    """Stage local pixels once per file, including for articles with no text diff."""

    writer: ReleaseWriter
    root: Path
    patch: PatchVersion
    allow_download: bool
    check_existing: bool
    folder: Path
    digest: str
    present: set[str]

    def __init__(
        self,
        writer: ReleaseWriter,
        root: Path,
        patch: PatchVersion,
        *,
        allow_download: bool,
        check_existing: bool = False,
    ) -> None:
        self.writer = writer
        self.root, self.patch = root, patch
        self.allow_download = allow_download
        self.check_existing = check_existing and not writer.log.publish
        self.folder = writer.log.directory / "artwork"
        self.digest = ""
        self.present = set()

    def check(self, candidates: list[Change]) -> Iterable[Change]:
        log = self.writer.log
        # A publish may only recheck files named by the reviewed article rows.
        topics = ARTWORK_TOPICS[log.site.game]
        articles = [
            c
            for c in candidates
            if c.topic in topics
            and (c.topic not in LUA_TOPICS or (c.source and c.source.files))
            and (not log.publish or c.uploads or c.reuse_icon)
        ]
        if not articles:
            yield from candidates
            return
        report_progress("Checking article artwork", 0, len(articles), "articles")
        # High-limit readers can list thousands of files per request. Never
        # reuse this preview index for publication or across comparisons.
        image_index: dict[str, str] | None = (
            {} if not log.publish and self.writer.api.list_limit == _IMAGE_LIST_LIMIT else None
        )
        pixels = PreviewPixels(log, bulk=len(articles) > 1) if self.check_existing else None
        plan, self.digest = stage_assets(
            self.writer.api,
            self.root,
            self.patch,
            self.folder,
            [c.base for c in articles if not c.edits_text],
            proposals=((c.title, c.text) for c in articles if c.edits_text),
            shared_icons={
                c.title: c.reuse_icon.name if c.reuse_icon else c.shared_icon
                for c in articles
                if c.shared_icon or c.reuse_icon
            },
            attachments={
                c.title: (c.topic, c.source.files) for c in articles if c.source and c.source.files
            },
            image_index=image_index,
            check_existing=self.check_existing,
            previous=pixels,
            allow_download=self.allow_download,
            report_empty=False,
            log=lambda _: None,
        )
        if self.check_existing:
            self.digest = _record_file_revisions(self.writer.api, self.folder, plan, self.digest)
        files = [dict(row) for row in plan.get("files", ())]
        for row in files:
            status = _text(row, "status")
            if row.get("remote_sha1") and status in {"unavailable", "conflict"}:
                reason = (
                    _text(row, "error")
                    or {
                        "conflict": "Multiple client sources",
                        "unavailable": "Client texture unavailable",
                    }[status]
                )
                log.note(
                    "artwork",
                    "review",
                    "File:" + _text(row, "name"),
                    f"Existing artwork check failed: {reason}",
                    reason_code=status,
                )
        artwork_metadata: dict[str, object] = {
            "articles": len(articles),
            "files": len(files),
            "missing": sum(row.get("remote_sha1") is None for row in files),
            "plan_sha256": self.digest,
        }
        log.metadata["artwork"] = artwork_metadata
        if pixels:
            artwork_metadata.update(
                checked=sum(bool(r.get("sha1") and r.get("remote_sha1")) for r in files),
                cached=pixels.cached,
                image_requests=pixels.requests,
                deferred=pixels.deferred,
                unavailable=sum(
                    bool(r.get("remote_sha1") and _text(r, "status") in {"unavailable", "conflict"})
                    for r in files
                ),
            )
            for row in files:
                if _text(row, "status") in {"pixel_mismatch", "different"}:
                    note_difference(log, row)
        by_article: dict[str, dict[str, dict[str, object]]] = defaultdict(dict)
        issues: dict[str, list[str]] = defaultdict(list)
        for title, reason in plan.get("issues", ()):
            issues[title].append(reason)
        for row in files:
            name = _text(row, "name")
            for title in string_list(row.get("owners")) or ():
                by_article[title][name] = row
        # Multiple articles may have the same default image under different
        # filenames. Look up each missing inventory image just once.
        existing: dict[str, str | None] = {}
        if image_index:
            artwork_metadata["indexed_images"] = len(image_index)
            for name, digest in image_index.items():
                if digest not in existing:
                    existing[digest] = name
        for candidate in candidates:
            change = candidate
            if change.topic not in topics:
                yield change
                continue
            rows = by_article[change.title]
            if change.reuse_icon:
                file = change.reuse_icon
                found = rows.get(file.name)
                if (
                    not found
                    or _text(found, "status") != "identical"
                    or found.get("sha256") != file.sha256
                    or found.get("remote_sha1") != file.sha1
                ):
                    log.note(
                        change.topic,
                        "conflict",
                        change.title,
                        f"Shared icon changed or unavailable: {file.name}. Compare again.",
                    )
                    continue
            if log.publish:
                for file in change.uploads:
                    row = rows.get(file.name)
                    if (
                        row
                        and row.get("remote_sha1") == file.sha1
                        and (file.name != change.shared_icon or row.get("sha256") == file.sha256)
                    ):
                        self.present.add(file.name)
                    elif (
                        not row
                        or _text(row, "status") != "missing"
                        or row.get("sha256") != file.sha256
                        or row.get("sha1") != file.sha1
                    ):
                        log.note(
                            change.topic,
                            "conflict",
                            change.title,
                            f"Artwork changed or unavailable: {file.name}. Compare again.",
                        )
                yield change
                continue
            uploads: list[Upload] = []
            notes = issues.pop(change.title, [])
            for name, row in rows.items():
                status = _text(row, "status")
                sources = _text_groups(row.get("sources")) or []
                if status == "missing":
                    if (
                        change.topic in {"items", "gems"}
                        and sources
                        and len(sources[0]) > 1
                        and sources[0][1] in {"inventory_icon", "flask"}
                    ):
                        digest = _text(row, "sha1")
                        if not image_index and digest not in existing:
                            existing[digest] = self.writer.api.image_for_sha1(digest)
                        if target := existing.get(digest):
                            try:
                                if icon_filename(target) != target or target == name:
                                    msg = "Check the existing wiki filename"
                                    invalid_value(msg)
                                linked = link_icon(change.text, target)
                            except ValueError as exc:
                                notes.append(f"{name} · Identical to {target}. {exc}")
                            else:
                                change = replace(
                                    change,
                                    text=linked,
                                    shared_icon="",
                                    reuse_icon=Upload(target, _text(row, "sha256"), digest),
                                )
                            continue
                    uploads.append(Upload(name, _text(row, "sha256"), _text(row, "sha1")))
                elif row.get("remote_sha1") is None or (status == "reserved" and sources):
                    reason = _text(row, "error") or {
                        "conflict": "Multiple client sources",
                        "reserved": "Reserved file name or redirect; verify manually",
                        "unmapped": "No matching client texture",
                    }.get(status, "Client texture unavailable")
                    notes.append(f"{name} · {reason}")
                elif row.get("remote_sha1") and status in {"unavailable", "conflict"}:
                    reason = (
                        _text(row, "error")
                        or {
                            "conflict": "Multiple client sources",
                            "unavailable": "Client texture unavailable",
                        }[status]
                    )
                    notes.append(f"{name} · {reason}")
            yield replace(change, uploads=tuple(uploads), artwork_notes=tuple(notes))

    def standalone(
        self,
        *,
        pages: tuple[str, ...] = (),
        drafts: tuple[Path, ...] = (),
        mappings: tuple[Path, ...] = (),
        check_existing: bool = False,
        sources: Mapping[str, Mapping[str, object]] | None = None,
    ) -> list[Change]:
        """Use the same review and journal for PNGs without a dependent text edit.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        writer = self.writer
        log = writer.log
        supplied: list[Artwork] = []
        if sources is not None and writer.selection is not None:
            owners: dict[str, int] = {}
            for name in writer.selection.uploads:
                source = sources[name]
                texture = _text_values(source.get("texture"))
                if texture is None:
                    msg = f"Invalid texture source for {name}."
                    raise ValueError(msg)
                supplied.append(Artwork(name, *texture))
                for title, revision in object_row(source.get("revisions", {})).items():
                    if type(revision) is not int:
                        msg = f"Invalid revision for {title}."
                        raise ValueError(msg)
                    owners[title] = revision
            current = writer.api.snapshots(owners) if owners else {}
            for title, revision in owners.items():
                page = current.get(title)
                if not page or page.title != title or page.revision != revision or page.redirect:
                    msg = f"{title} changed. Compare artwork again."
                    raise ValueError(msg)
        links: set[tuple[str, str]] = set()
        existing_pages: list[Snapshot] = []
        if pages:
            found = writer.api.snapshots(pages, images=links)
            for title in pages:
                page = found.get(title)
                if not page or page.missing or page.redirect:
                    msg = f"Unknown article {title}. Use a local draft instead."
                    raise ValueError(msg)
                existing_pages.append(page)
        pixels = (
            PreviewPixels(log, bulk=len(existing_pages) > 1)
            if check_existing and not log.publish
            else None
        )
        plan, self.digest = stage_assets(
            writer.api,
            self.root,
            self.patch,
            self.folder,
            existing_pages,
            drafts=drafts,
            mappings=mappings,
            check_existing=check_existing,
            previous=pixels,
            keep_identical=check_existing,
            links=links,
            supplied=supplied,
            allow_download=self.allow_download,
            log=lambda _: None,
        )
        if check_existing:
            self.digest = _record_file_revisions(writer.api, self.folder, plan, self.digest)
        files = [dict(row) for row in plan.get("files", ())]
        artwork_metadata: dict[str, object] = {
            "plan_sha256": self.digest,
            "files": len(files),
        }
        log.metadata["artwork"] = artwork_metadata
        if pixels:
            artwork_metadata.update(
                cached=pixels.cached, image_requests=pixels.requests, deferred=pixels.deferred
            )
        existing: dict[str, str] = {}
        for file in files:
            remote = _text(file, "remote_sha1")
            if remote and (name := _text(file, "name")):
                existing[remote] = name
                if _text(file, "status") == "pixel_match":
                    existing[_text(file, "sha1")] = name
        revisions: dict[str, int] = {
            owner: value
            for owner, value in object_row(plan.get("revisions", {})).items()
            if type(value) is int
        }
        generated: dict[str, dict[str, object]] = {}
        changes: list[Change] = []
        for title, reason in plan.get("issues", ()):
            log.note("artwork", "review", title, reason)
        for row in files:
            name = _text(row, "name")
            title = "File:" + name
            status = _text(row, "status")
            if status in {"pixel_mismatch", "different"}:
                note_difference(log, row)
                continue
            if status != "missing":
                log.note(
                    "artwork",
                    "present"
                    if status == "present"
                    else "current"
                    if status in {"identical", "pixel_match"}
                    else "review",
                    title,
                    _text(row, "error") or status,
                )
                continue
            if match := existing.get(_text(row, "sha1")):
                log.note(
                    "artwork", "review", title, f"Reuse existing File:{match}. No upload needed."
                )
                continue
            sources_list = _text_groups(row.get("sources")) or []
            texture = sources_list[0] if sources_list else []
            owners_list = _text_values(row.get("owners")) or []
            generated[name] = {
                "texture": texture,
                "revisions": {
                    owner: revisions[owner] for owner in owners_list if owner in revisions
                },
            }
            change = Change(
                "artwork",
                Snapshot(title, 0, 0, "", "", 6),
                "",
                uploads=(Upload(name, _text(row, "sha256"), _text(row, "sha1")),),
            )
            if log.propose(change):
                changes.append(change)
        log.metadata["artwork_sources"] = generated
        return changes

    def publish(self, articles: Iterable[Change]) -> None:
        """Verify approved files before committing any dependent text change.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        writer = self.writer
        batch = list(articles)
        files = unique_uploads(file for change in batch for file in change.uploads)
        if not files:
            return
        if (
            not writer.selection
            or writer.selection.uploads != files
            or any(writer.prepared.get(c.title) is not c for c in batch)
        ):
            msg = "This artwork was not approved."
            raise ValueError(msg)
        pending = check_uploads(
            writer.api, self.folder, files.keys() - self.present, self.digest, writer.log.build
        )
        for name, row in pending.items():
            if row["sha256"] != files[name].sha256 or row["sha1"] != files[name].sha1:
                msg = f"Changed artwork for {name}. Compare again."
                raise ValueError(msg)
        for name in sorted(files.keys() - pending.keys()):
            writer.log.upload(files[name], verified=True)
        if writer.remaining is None or writer.remaining < len(pending):
            msg = "The reviewed artwork exceeds the confirmed limit."
            raise ValueError(msg)
        writer.remaining -= len(pending)
        names = list(pending)
        for start in range(0, len(names), writer.batch_size):
            writer.authenticate()
            saved: list[str] = []
            try:
                for i, name in enumerate(names[start : start + writer.batch_size], start):
                    report_progress("Uploading artwork", i, len(names), "files", detail=name)
                    data = read_image(self.folder, pending[name])
                    writer.log.upload(files[name], verified=False)
                    writer.api.upload_png(name, data, writer.log.build)
                    saved.append(name)
            finally:
                if saved:
                    states = writer.api.file_states(saved)
                    failed: list[str] = []
                    for name in saved:
                        if states.get(name) == files[name].sha1:
                            writer.log.upload(files[name], verified=True)
                        else:
                            failed.append(name)
                    if failed:
                        msg = f"Cannot verify {', '.join(failed)} after upload. Inspect the wiki before retrying."
                        raise ValueError(msg)
        for change in batch:
            if not change.edits_text:
                writer.log.note(
                    change.topic, "current", change.title, revision=change.base.revision
                )
