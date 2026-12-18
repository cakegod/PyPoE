"""One artwork check for all matched articles in a release comparison."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from PyPoE.export.catalog import LUA_TOPICS
from PyPoE.game.source.builds import PatchVersion
from PyPoE.support.atomic import atomic_output
from PyPoE.support.progress import report_progress
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.artwork import check_uploads, read_image, stage_assets
from PyPoE.wiki.assets import Artwork
from PyPoE.wiki.release.artwork_cache import PreviewPixels
from PyPoE.wiki.release.diagnostics import IMAGE_CHANGES
from PyPoE.wiki.release.log import Change, ReleaseLog
from PyPoE.wiki.release.selection import ARTWORK_TOPICS, Upload, unique_uploads
from PyPoE.wiki.release.shared_icons import icon_filename, link_icon
from PyPoE.wiki.release.writer import ReleaseWriter


def note_difference(log: ReleaseLog, row: dict, *, saved: bool = False) -> None:
    if row["status"] == "pixel_mismatch":
        reason = IMAGE_CHANGES.get(row.get("pixel_change", ""), "Pixels or dimensions differ")
        reason = (
            "Pixels differ · "
            + reason
            + ". Compare the wiki and client images before replacing the file."
        )
    else:
        reason = "The wiki and client files have different hashes. " + (
            row.get("error") or "Pixels could not be verified."
        )
    log.note(
        "artwork",
        "review",
        "File:" + row["name"],
        ("Saved artwork check · " if saved else "") + reason,
        reason_code=row["status"],
        pixel_change=row.get("pixel_change", ""),
    )


def _record_file_revisions(api, folder: Path, plan: dict, digest: str) -> str:
    """Pin the File page revision that proved each saved pixel result."""
    rows = [
        row
        for row in plan["files"]
        if isinstance(row, dict)
        and isinstance(row.get("name"), str)
        and isinstance(row.get("remote_sha1"), str)
        and row["remote_sha1"]
        and isinstance(row.get("sha1"), str)
        and isinstance(row.get("sha256"), str)
        and row.get("status")
        in {"different", "pixel_match", "pixel_mismatch", "identical", "present"}
    ]
    names = sorted({row["name"] for row in rows})
    if not names:
        return digest
    try:
        pages = api.snapshots(["File:" + name for name in names])
    except (OSError, ValueError, TypeError, KeyError, RecursionError):
        return digest
    revisions = {}
    for name in names:
        page = pages.get("File:" + name)
        if (
            page is None
            or page.missing
            or page.redirect
            or page.namespace != 6
            or page.revision <= 0
        ):
            continue
        revisions[name] = page.revision
    if not revisions:
        return digest
    for row in rows:
        if revision := revisions.get(row["name"]):
            row["file_revision"] = revision
    raw = (json.dumps(plan, ensure_ascii=False, indent=2) + "\n").encode()
    with atomic_output(folder / "plan.json") as temporary:
        temporary.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


class ReleaseArtwork:
    """Stage local pixels once per file, including for articles with no text diff."""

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
        self.present: set[str] = set()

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
        image_index = {} if not log.publish and self.writer.api.list_limit == 5000 else None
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
        files = plan["files"]
        for row in files:
            if row.get("remote_sha1") and row["status"] in {"unavailable", "conflict"}:
                reason = (
                    row.get("error")
                    or {
                        "conflict": "Multiple client sources",
                        "unavailable": "Client texture unavailable",
                    }[row["status"]]
                )
                log.note(
                    "artwork",
                    "review",
                    "File:" + row["name"],
                    f"Existing artwork check failed: {reason}",
                    reason_code=row["status"],
                )
        log.metadata["artwork"] = {
            "articles": len(articles),
            "files": len(files),
            "missing": sum(row["remote_sha1"] is None for row in files),
            "plan_sha256": self.digest,
        }
        if pixels:
            log.metadata["artwork"].update(
                checked=sum(bool(r.get("sha1") and r["remote_sha1"]) for r in files),
                cached=pixels.cached,
                image_requests=pixels.requests,
                deferred=pixels.deferred,
                unavailable=sum(
                    bool(r["remote_sha1"] and r["status"] in {"unavailable", "conflict"})
                    for r in files
                ),
            )
            for row in files:
                if row["status"] in {"pixel_mismatch", "different"}:
                    note_difference(log, row)
        by_article: dict[str, dict[str, dict]] = defaultdict(dict)
        issues: dict[str, list[str]] = defaultdict(list)
        for title, reason in plan["issues"]:
            issues[title].append(reason)
        for row in files:
            for title in row["owners"]:
                by_article[title][row["name"]] = row
        # Multiple articles may have the same default image under different
        # filenames. Look up each missing inventory image just once.
        existing: dict[str, str | None] = {}
        if image_index:
            log.metadata["artwork"]["indexed_images"] = len(image_index)
            for name, digest in image_index.items():
                existing.setdefault(digest, name)
        for change in candidates:
            if change.topic not in topics:
                yield change
                continue
            rows = by_article[change.title]
            if change.reuse_icon:
                file = change.reuse_icon
                found = rows.get(file.name)
                if (
                    not found
                    or found["status"] != "identical"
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
                        and row["remote_sha1"] == file.sha1
                        and (file.name != change.shared_icon or row.get("sha256") == file.sha256)
                    ):
                        self.present.add(file.name)
                    elif (
                        not row
                        or row["status"] != "missing"
                        or row["sha256"] != file.sha256
                        or row["sha1"] != file.sha1
                    ):
                        log.note(
                            change.topic,
                            "conflict",
                            change.title,
                            f"Artwork changed or unavailable: {file.name}. Compare again.",
                        )
                yield change
                continue
            uploads = []
            notes = issues.pop(change.title, [])
            for name, row in rows.items():
                if row["status"] == "missing":
                    if change.topic in {"items", "gems"} and row["sources"][0][1] in {
                        "inventory_icon",
                        "flask",
                    }:
                        digest = row["sha1"]
                        if not image_index and digest not in existing:
                            existing[digest] = self.writer.api.image_for_sha1(digest)
                        if target := existing.get(digest):
                            try:
                                if icon_filename(target) != target or target == name:
                                    msg = "Check the existing wiki filename"
                                    raise ValueError(msg)
                                linked = link_icon(change.text, target)
                            except ValueError as exc:
                                notes.append(f"{name} · Identical to {target}. {exc}")
                            else:
                                change = replace(
                                    change,
                                    text=linked,
                                    shared_icon="",
                                    reuse_icon=Upload(target, row["sha256"], digest),
                                )
                            continue
                    uploads.append(Upload(name, row["sha256"], row["sha1"]))
                elif row["remote_sha1"] is None or (row["status"] == "reserved" and row["sources"]):
                    reason = row.get("error") or {
                        "conflict": "Multiple client sources",
                        "reserved": "Reserved file name or redirect; verify manually",
                        "unmapped": "No matching client texture",
                    }.get(row["status"], "Client texture unavailable")
                    notes.append(f"{name} · {reason}")
                elif row.get("remote_sha1") and row["status"] in {"unavailable", "conflict"}:
                    reason = (
                        row.get("error")
                        or {
                            "conflict": "Multiple client sources",
                            "unavailable": "Client texture unavailable",
                        }[row["status"]]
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
        sources: dict | None = None,
    ) -> list[Change]:
        """Use the same review and journal for PNGs without a dependent text edit."""
        writer = self.writer
        log = writer.log
        supplied = []
        if sources is not None and writer.selection is not None:
            owners = {}
            for name in writer.selection.uploads:
                source = sources[name]
                supplied.append(Artwork(name, *source["texture"]))
                owners.update(source["revisions"])
            current = writer.api.snapshots(owners) if owners else {}
            for title, revision in owners.items():
                page = current.get(title)
                if not page or page.title != title or page.revision != revision or page.redirect:
                    msg = f"{title} changed. Compare artwork again."
                    raise ValueError(msg)
        links = set()
        existing = []
        if pages:
            found = writer.api.snapshots(pages, images=links)
            for title in pages:
                page = found.get(title)
                if not page or page.missing or page.redirect:
                    msg = f"Unknown article {title}. Use a local draft instead."
                    raise ValueError(msg)
                existing.append(page)
        pixels = (
            PreviewPixels(log, bulk=len(existing) > 1)
            if check_existing and not log.publish
            else None
        )
        plan, self.digest = stage_assets(
            writer.api,
            self.root,
            self.patch,
            self.folder,
            existing,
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
        log.metadata["artwork"] = {"plan_sha256": self.digest, "files": len(plan["files"])}
        if pixels:
            log.metadata["artwork"].update(
                cached=pixels.cached, image_requests=pixels.requests, deferred=pixels.deferred
            )
        existing = {}
        for file in plan["files"]:
            if remote := file["remote_sha1"]:
                existing[remote] = file["name"]
                if file["status"] == "pixel_match":
                    existing[file["sha1"]] = file["name"]
        generated = {}
        changes = []
        for title, reason in plan["issues"]:
            log.note("artwork", "review", title, reason)
        for row in plan["files"]:
            name = row["name"]
            title = "File:" + name
            if row["status"] in {"pixel_mismatch", "different"}:
                note_difference(log, row)
                continue
            if row["status"] != "missing":
                log.note(
                    "artwork",
                    "present"
                    if row["status"] == "present"
                    else "current"
                    if row["status"] in {"identical", "pixel_match"}
                    else "review",
                    title,
                    row.get("error") or row["status"],
                )
                continue
            if match := existing.get(row["sha1"]):
                log.note(
                    "artwork", "review", title, f"Reuse existing File:{match}. No upload needed."
                )
                continue
            generated[name] = {
                "texture": row["sources"][0],
                "revisions": {
                    owner: plan["revisions"][owner]
                    for owner in row["owners"]
                    if owner in plan["revisions"]
                },
            }
            change = Change(
                "artwork",
                Snapshot(title, 0, 0, "", "", 6),
                "",
                uploads=(Upload(name, row["sha256"], row["sha1"]),),
            )
            if log.propose(change):
                changes.append(change)
        log.metadata["artwork_sources"] = generated
        return changes

    def publish(self, articles: Iterable[Change]) -> None:
        """Verify approved files before committing any dependent text change."""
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
            saved = []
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
                    failed = []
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
