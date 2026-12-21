"""One artwork check for all matched articles in a release comparison."""

import hashlib
import json
from collections import defaultdict
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, cast
lazy from pathlib import Path

from pypoe.export.catalog import ARTWORK_TOPICS, LUA_TOPICS
from pypoe.support.atomic import atomic_output
from pypoe.support.progress import report_progress
from pypoe.wiki.api import Snapshot, WikiAPI
from pypoe.wiki.artwork import AssetPlan, check_uploads, read_image, stage_assets
from pypoe.wiki.images import Artwork
from pypoe.wiki.release._errors import invalid_value
from pypoe.wiki.release.artwork_cache import PreviewPixels
from pypoe.wiki.release.diagnostics import (
    IMAGE_CHANGES,
    object_row,
    string_list,
)
from pypoe.wiki.release.log import Change, ReleaseLog
from pypoe.wiki.release.shared_icons import Upload, icon_filename, link_icon, unique_uploads
lazy from pypoe.game.source.builds import PatchVersion
lazy from pypoe.wiki.release.writer import ReleaseWriter

if TYPE_CHECKING:
    from collections.abc import Collection, Iterable, Mapping, Sequence

_FILE_NAMESPACE = 6
_IMAGE_LIST_LIMIT = 5000
_PAIR_SIZE = 2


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


_CHECK_REASONS = {
    "conflict": "Multiple client sources",
    "unavailable": "Client texture unavailable",
}
_REVIEW_REASONS = {
    **_CHECK_REASONS,
    "reserved": "Reserved file name or redirect; verify manually",
    "unmapped": "No matching client texture",
}
_EVIDENCE_STATUSES = {"different", "pixel_match", "pixel_mismatch", "identical", "present"}


def _has_file_evidence(row: Mapping[str, object]) -> bool:
    return bool(
        _text(row, "name")
        and _text(row, "remote_sha1")
        and _text(row, "sha1")
        and _text(row, "sha256")
        and _text(row, "status") in _EVIDENCE_STATUSES
    )


def _plan_rows(plan: AssetPlan) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    files: list[dict[str, object]] = []
    rows: list[dict[str, object]] = []
    for raw in plan.get("files", ()):
        row = dict(raw)
        files.append(row)
        if _has_file_evidence(row):
            rows.append(row)
    return files, rows


def _file_page_revisions(api: WikiAPI, names: list[str]) -> dict[str, int]:
    try:
        pages = api.snapshots(["File:" + name for name in names])
    except OSError, ValueError, TypeError, KeyError, RecursionError:
        return {}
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
    return revisions


def _write_revision_plan(folder: Path, plan: AssetPlan, files: list[dict[str, object]]) -> str:
    plan["files"] = files
    raw = (json.dumps(plan, ensure_ascii=False, indent=2) + "\n").encode()
    with atomic_output(folder / "plan.json") as temporary:
        written = temporary.write_bytes(raw)
        if written != len(raw):
            raise OSError("Incomplete artwork plan write.")
    return hashlib.sha256(raw).hexdigest()


def _record_file_revisions(api: WikiAPI, folder: Path, plan: AssetPlan, digest: str) -> str:
    """Pin the File page revision that proved each saved pixel result.

    Returns:
        The computed value."""
    files, rows = _plan_rows(plan)
    names = sorted({_text(row, "name") for row in rows})
    if not bool(names):
        return digest
    revisions = _file_page_revisions(api, names)
    if not bool(revisions):
        return digest
    changed = False
    for row in rows:
        revision = revisions.get(_text(row, "name"))
        if revision is not None:
            row["file_revision"] = revision
            changed = True
    if not changed:
        return digest
    return _write_revision_plan(folder, plan, files)


def _artwork_articles(
    candidates: list[Change], topics: Collection[str], log: ReleaseLog
) -> list[Change]:
    return [
        change
        for change in candidates
        if bool(
            change.topic in topics
            and (
                bool(
                    change.topic not in LUA_TOPICS or (bool(change.source) and change.source.files)
                )
            )
            and (not log.publish or bool(change.uploads) or change.reuse_icon)
        )
    ]


def _note_failed_files(log: ReleaseLog, files: list[dict[str, object]]) -> None:
    for row in files:
        status = _text(row, "status")
        if bool(row.get("remote_sha1")) and status in {"unavailable", "conflict"}:
            reason = _row_reason(row, status, _CHECK_REASONS)
            log.note(
                "artwork",
                "review",
                "File:" + _text(row, "name"),
                f"Existing artwork check failed: {reason}",
                reason_code=status,
            )


def _row_reason(row: Mapping[str, object], status: str, reasons: Mapping[str, str]) -> str:
    return _text(row, "error") or reasons.get(status, "Client texture unavailable")


def _pixel_metadata(files: list[dict[str, object]], pixels: PreviewPixels) -> dict[str, int]:
    return {
        "checked": sum(bool(row.get("sha1") and row.get("remote_sha1")) for row in files),
        "cached": pixels.cached,
        "image_requests": pixels.requests,
        "deferred": pixels.deferred,
        "unavailable": sum(
            bool(row.get("remote_sha1") and _text(row, "status") in {"unavailable", "conflict"})
            for row in files
        ),
    }


def _record_pixel_summary(
    log: ReleaseLog,
    files: list[dict[str, object]],
    pixels: PreviewPixels,
    metadata: dict[str, object],
) -> None:
    metadata.update(_pixel_metadata(files, pixels))
    for row in files:
        if _text(row, "status") in {"pixel_mismatch", "different"}:
            note_difference(log, row)


def _article_rows(
    files: list[dict[str, object]], plan_issues: Iterable[Sequence[object]]
) -> tuple[dict[str, dict[str, dict[str, object]]], dict[str, list[str]]]:
    by_article: dict[str, dict[str, dict[str, object]]] = defaultdict(dict)
    issues: dict[str, list[str]] = defaultdict(list)
    for entry in plan_issues:
        if len(entry) == _PAIR_SIZE:
            issues[str(entry[0])].append(str(entry[1]))
    for row in files:
        name = _text(row, "name")
        for title in string_list(row.get("owners")) or ():
            by_article[title][name] = row
    return by_article, issues


def _indexed_images(
    image_index: dict[str, str] | None, metadata: dict[str, object]
) -> dict[str, str | None]:
    existing: dict[str, str | None] = {}
    if bool(image_index):
        metadata["indexed_images"] = len(image_index)
        for name, digest in image_index.items():
            if digest not in existing:
                existing[digest] = name
    return existing


@dataclass(slots=True)
class _CheckContext:
    log: ReleaseLog
    by_article: dict[str, dict[str, dict[str, object]]]
    issues: dict[str, list[str]]
    existing: dict[str, str | None]
    image_index: dict[str, str] | None


@dataclass(frozen=True, slots=True)
class _StandaloneInputs:
    drafts: tuple[Path, ...]
    mappings: tuple[Path, ...]
    check_existing: bool
    supplied: list[Artwork]
    links: set[tuple[str, str]]
    existing_pages: list[Snapshot]


def _supplied_artwork(
    writer: ReleaseWriter, sources: Mapping[str, Mapping[str, object]] | None
) -> list[Artwork]:
    supplied: list[Artwork] = []
    if sources is None or writer.selection is None:
        return supplied
    owners: dict[str, int] = {}
    for name in writer.selection.uploads:
        source = sources[name]
        texture = _text_values(source.get("texture"))
        if texture is None:
            raise ValueError(f"Invalid texture source for {name}.")
        supplied.append(Artwork(name, *texture))
        for title, revision in object_row(source.get("revisions", {})).items():
            if type(revision) is not int:
                raise ValueError(f"Invalid revision for {title}.")
            owners[title] = revision
    current = writer.api.snapshots(owners) if bool(owners) else {}
    for title, revision in owners.items():
        page = current.get(title)
        if not bool(page) or page.title != title or page.revision != revision or page.redirect:
            raise ValueError(f"{title} changed. Compare artwork again.")
    return supplied


def _existing_artwork_pages(
    writer: ReleaseWriter, pages: tuple[str, ...]
) -> tuple[set[tuple[str, str]], list[Snapshot]]:
    links: set[tuple[str, str]] = set()
    existing_pages: list[Snapshot] = []
    if not bool(pages):
        return links, existing_pages
    found = writer.api.snapshots(pages, images=links)
    for title in pages:
        page = found.get(title)
        if not bool(page) or page.missing or page.redirect:
            raise ValueError(f"Unknown article {title}. Use a local draft instead.")
        existing_pages.append(page)
    return links, existing_pages


def _standalone_indexes(
    files: list[dict[str, object]], plan: AssetPlan
) -> tuple[dict[str, str], dict[str, int]]:
    existing: dict[str, str] = {}
    for file in files:
        remote = _text(file, "remote_sha1")
        if bool(bool(remote) and (name := _text(file, "name"))):
            existing[remote] = name
            if _text(file, "status") == "pixel_match":
                existing[_text(file, "sha1")] = name
    revisions: dict[str, int] = {
        owner: value
        for owner, value in object_row(plan.get("revisions", {})).items()
        if type(value) is int
    }
    return existing, revisions


def _note_standalone_file(
    log: ReleaseLog, row: Mapping[str, object], title: str, status: str
) -> None:
    state = (
        "present"
        if status == "present"
        else "current"
        if status in {"identical", "pixel_match"}
        else "review"
    )
    log.note("artwork", state, title, _text(row, "error") or status)


def _standalone_skip(
    log: ReleaseLog,
    row: Mapping[str, object],
    title: str,
    status: str,
    existing: Mapping[str, str],
) -> bool:
    if status in {"pixel_mismatch", "different"}:
        note_difference(log, row)
        return True
    if status != "missing":
        _note_standalone_file(log, row, title, status)
        return True
    if bool(match := existing.get(_text(row, "sha1"))):
        log.note("artwork", "review", title, f"Reuse existing File:{match}. No upload needed.")
        return True
    return False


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

    def _stage_check_assets(
        self,
        articles: list[Change],
        log: ReleaseLog,
        image_index: dict[str, str] | None,
    ) -> tuple[AssetPlan, list[dict[str, object]], PreviewPixels | None]:
        pixels = PreviewPixels(log, bulk=len(articles) > 1) if self.check_existing else None
        plan, self.digest = stage_assets(
            self.writer.api,
            self.root,
            self.patch,
            self.folder,
            [c.base for c in articles if not c.edits_text],
            proposals=((c.title, c.text) for c in articles if c.edits_text),
            shared_icons={
                c.title: c.reuse_icon.name if bool(c.reuse_icon) else c.shared_icon
                for c in articles
                if bool(bool(c.shared_icon) or c.reuse_icon)
            },
            attachments={
                c.title: (c.topic, c.source.files)
                for c in articles
                if bool(bool(c.source) and c.source.files)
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
        return plan, files, pixels

    def _publish_uploads(
        self,
        change: Change,
        rows: dict[str, dict[str, object]],
        context: _CheckContext,
    ) -> None:
        for file in change.uploads:
            row = rows.get(file.name)
            if (
                bool(row)
                and row.get("remote_sha1") == file.sha1
                and (file.name != change.shared_icon or row.get("sha256") == file.sha256)
            ):
                self.present.add(file.name)
            elif (
                not bool(row)
                or _text(row, "status") != "missing"
                or row.get("sha256") != file.sha256
                or row.get("sha1") != file.sha1
            ):
                context.log.note(
                    change.topic,
                    "conflict",
                    change.title,
                    f"Artwork changed or unavailable: {file.name}. Compare again.",
                )

    def _review_missing_row(
        self,
        change: Change,
        name: str,
        row: Mapping[str, object],
        sources: list[list[str]],
        context: _CheckContext,
    ) -> tuple[Change, Upload | None, str | None]:
        is_icon = (
            change.topic in {"items", "gems"}
            and bool(sources)
            and len(sources[0]) > 1
            and sources[0][1] in {"inventory_icon", "flask"}
        )
        if is_icon:
            digest = _text(row, "sha1")
            if not bool(context.image_index) and digest not in context.existing:
                context.existing[digest] = self.writer.api.image_for_sha1(digest)
            if bool(target := context.existing.get(digest)):
                try:
                    if icon_filename(target) != target or target == name:
                        invalid_value("Check the existing wiki filename")
                    linked = link_icon(change.text, target)
                except ValueError as exc:
                    return change, None, f"{name} · Identical to {target}. {exc}"
                updated = replace(
                    change,
                    text=linked,
                    shared_icon="",
                    reuse_icon=Upload(target, _text(row, "sha256"), digest),
                )
                return updated, None, None
        return (
            change,
            Upload(name, _text(row, "sha256"), _text(row, "sha1")),
            None,
        )

    def _review_upload_row(
        self,
        change: Change,
        name: str,
        row: Mapping[str, object],
        context: _CheckContext,
    ) -> tuple[Change, Upload | None, str | None]:
        status = _text(row, "status")
        sources = _text_groups(row.get("sources")) or []
        if status == "missing":
            return self._review_missing_row(change, name, row, sources, context)
        if bool(row.get("remote_sha1") is None or (status == "reserved" and sources)):
            return change, None, f"{name} · {_row_reason(row, status, _REVIEW_REASONS)}"
        if bool(row.get("remote_sha1")) and status in {"unavailable", "conflict"}:
            return change, None, f"{name} · {_row_reason(row, status, _CHECK_REASONS)}"
        return change, None, None

    def _review_candidate(self, candidate: Change, context: _CheckContext) -> Change | None:
        rows = context.by_article[candidate.title]
        if bool(candidate.reuse_icon):
            file = candidate.reuse_icon
            found = rows.get(file.name)
            if (
                not bool(found)
                or _text(found, "status") != "identical"
                or found.get("sha256") != file.sha256
                or found.get("remote_sha1") != file.sha1
            ):
                context.log.note(
                    candidate.topic,
                    "conflict",
                    candidate.title,
                    f"Shared icon changed or unavailable: {file.name}. Compare again.",
                )
                return None
        if context.log.publish:
            self._publish_uploads(candidate, rows, context)
            return candidate
        change = candidate
        uploads: list[Upload] = []
        notes = context.issues.pop(change.title, [])
        for name, row in rows.items():
            change, upload, note = self._review_upload_row(change, name, row, context)
            if upload is not None:
                uploads.append(upload)
            if note is not None:
                notes.append(note)
        return replace(change, uploads=tuple(uploads), artwork_notes=tuple(notes))

    def check(self, candidates: list[Change]) -> Iterable[Change]:
        log = self.writer.log
        # A publish may only recheck files named by the reviewed article rows.
        topics = ARTWORK_TOPICS[log.site.game]
        articles = _artwork_articles(candidates, topics, log)
        if not bool(articles):
            yield from candidates
            return
        report_progress("Checking article artwork", 0, len(articles), "articles")
        # High-limit readers can list thousands of files per request. Never
        # reuse this preview index for publication or across comparisons.
        image_index: dict[str, str] | None = (
            {} if not log.publish and self.writer.api.list_limit == _IMAGE_LIST_LIMIT else None
        )
        plan, files, pixels = self._stage_check_assets(articles, log, image_index)
        _note_failed_files(log, files)
        artwork_metadata: dict[str, object] = {
            "articles": len(articles),
            "files": len(files),
            "missing": sum(row.get("remote_sha1") is None for row in files),
            "plan_sha256": self.digest,
        }
        log.metadata["artwork"] = artwork_metadata
        if bool(pixels):
            _record_pixel_summary(log, files, pixels, artwork_metadata)
        by_article, issues = _article_rows(files, plan["issues"])
        # Multiple articles may have the same default image under different
        # filenames. Look up each missing inventory image just once.
        existing = _indexed_images(image_index, artwork_metadata)
        context = _CheckContext(log, by_article, issues, existing, image_index)
        for candidate in candidates:
            if candidate.topic not in topics:
                yield candidate
                continue
            if (change := self._review_candidate(candidate, context)) is not None:
                yield change

    def _stage_standalone(
        self, inputs: _StandaloneInputs
    ) -> tuple[AssetPlan, list[dict[str, object]]]:
        log = self.writer.log
        pixels = (
            PreviewPixels(log, bulk=len(inputs.existing_pages) > 1)
            if inputs.check_existing and not log.publish
            else None
        )
        plan, self.digest = stage_assets(
            self.writer.api,
            self.root,
            self.patch,
            self.folder,
            inputs.existing_pages,
            drafts=inputs.drafts,
            mappings=inputs.mappings,
            check_existing=inputs.check_existing,
            previous=pixels,
            keep_identical=inputs.check_existing,
            links=inputs.links,
            supplied=inputs.supplied,
            allow_download=self.allow_download,
            log=lambda _: None,
        )
        if inputs.check_existing:
            self.digest = _record_file_revisions(self.writer.api, self.folder, plan, self.digest)
        files = [dict(row) for row in plan.get("files", ())]
        artwork_metadata: dict[str, object] = {
            "plan_sha256": self.digest,
            "files": len(files),
        }
        log.metadata["artwork"] = artwork_metadata
        if bool(pixels):
            artwork_metadata.update(
                cached=pixels.cached, image_requests=pixels.requests, deferred=pixels.deferred
            )
        return plan, files

    @staticmethod
    def _standalone_changes(
        log: ReleaseLog,
        plan: AssetPlan,
        files: list[dict[str, object]],
        existing: Mapping[str, str],
        revisions: Mapping[str, int],
    ) -> tuple[dict[str, dict[str, object]], list[Change]]:
        generated: dict[str, dict[str, object]] = {}
        changes: list[Change] = []
        for entry in plan["issues"]:
            if len(entry) == _PAIR_SIZE:
                log.note("artwork", "review", entry[0], entry[1])
        for row in files:
            name = _text(row, "name")
            title = "File:" + name
            status = _text(row, "status")
            if _standalone_skip(log, row, title, status, existing):
                continue
            sources_list = _text_groups(row.get("sources")) or []
            texture = sources_list[0] if bool(sources_list) else []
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
        return generated, changes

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
            The computed value."""
        writer = self.writer
        log = writer.log
        supplied = _supplied_artwork(writer, sources)
        links, existing_pages = _existing_artwork_pages(writer, pages)
        inputs = _StandaloneInputs(
            drafts, mappings, check_existing, supplied, links, existing_pages
        )
        plan, files = self._stage_standalone(inputs)
        existing, revisions = _standalone_indexes(files, plan)
        generated, changes = self._standalone_changes(log, plan, files, existing, revisions)
        log.metadata["artwork_sources"] = generated
        return changes

    def _verified_pending(self, files: dict[str, Upload]) -> dict[str, Mapping[str, object]]:
        writer = self.writer
        pending = check_uploads(
            writer.api, self.folder, files.keys() - self.present, self.digest, writer.log.build
        )
        for name, row in pending.items():
            if row["sha256"] != files[name].sha256 or row["sha1"] != files[name].sha1:
                raise ValueError(f"Changed artwork for {name}. Compare again.")
        for name in sorted(files.keys() - pending.keys()):
            writer.log.upload(files[name], verified=True)
        if writer.remaining is None or writer.remaining < len(pending):
            raise ValueError("The reviewed artwork exceeds the confirmed limit.")
        writer.remaining -= len(pending)
        return pending

    def _verify_saved(self, saved: list[str], files: dict[str, Upload]) -> None:
        writer = self.writer
        states = writer.api.file_states(saved)
        failed: list[str] = []
        for name in saved:
            if states.get(name) == files[name].sha1:
                writer.log.upload(files[name], verified=True)
            else:
                failed.append(name)
        if bool(failed):
            raise ValueError(
                f"Cannot verify {', '.join(failed)} after upload. Inspect the wiki before retrying."
            )

    def _upload_batch(
        self,
        names: list[str],
        start: int,
        pending: Mapping[str, Mapping[str, object]],
        files: dict[str, Upload],
    ) -> None:
        writer = self.writer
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
            if bool(saved):
                self._verify_saved(saved, files)

    def publish(self, articles: Iterable[Change]) -> None:
        """Verify approved files before committing any dependent text change.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        writer = self.writer
        batch = list(articles)
        files = unique_uploads(file for change in batch for file in change.uploads)
        if not bool(files):
            return
        if (
            not bool(writer.selection)
            or writer.selection.uploads != files
            or any(writer.prepared.get(c.title) is not c for c in batch)
        ):
            raise ValueError("This artwork was not approved.")
        pending = self._verified_pending(files)
        names = list(pending)
        for start in range(0, len(names), writer.batch_size):
            self._upload_batch(names, start, pending, files)
        for change in batch:
            if not change.edits_text:
                writer.log.note(
                    change.topic, "current", change.title, revision=change.base.revision
                )
