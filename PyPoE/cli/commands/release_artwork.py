"""One artwork check for all matched articles in a release comparison."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import replace
from pathlib import Path

from PyPoE.cli.commands.wiki_assets import apply_assets, stage_assets
from PyPoE.game.source.builds import PatchVersion
from PyPoE.support.progress import report_progress
from PyPoE.wiki.poe2.publishing.release.log import Change
from PyPoE.wiki.poe2.publishing.release.selection import ARTWORK_TOPICS, Upload, unique_uploads
from PyPoE.wiki.poe2.publishing.release.shared_icons import icon_filename, link_icon
from PyPoE.wiki.poe2.publishing.release.writer import ReleaseWriter


class ReleaseArtwork:
    """Stage local pixels once per file, including for articles with no text diff."""

    def __init__(
        self, writer: ReleaseWriter, root: Path, patch: PatchVersion, *, allow_download: bool
    ) -> None:
        self.writer = writer
        self.root, self.patch = root, patch
        self.allow_download = allow_download
        self.folder = writer.log.directory / "artwork"
        self.digest = ""
        self.present: set[str] = set()

    def check(self, candidates: list[Change]) -> Iterable[Change]:
        log = self.writer.log
        # A publish may only recheck files named by the reviewed article rows.
        articles = [
            c
            for c in candidates
            if c.topic in ARTWORK_TOPICS and (not log.publish or c.uploads or c.reuse_icon)
        ]
        if not articles:
            yield from candidates
            return
        report_progress("Checking article artwork", 0, len(articles), "articles")
        # High-limit readers can list thousands of files per request. Never
        # reuse this preview index for publication or across comparisons.
        image_index = {} if not log.publish and self.writer.api.list_limit == 5000 else None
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
            image_index=image_index,
            allow_download=self.allow_download,
            log=lambda _: None,
        )
        files = plan["files"]
        log.metadata["artwork"] = {
            "articles": len(articles),
            "files": len(files),
            "missing": sum(row["remote_sha1"] is None for row in files),
            "plan_sha256": self.digest,
        }
        by_article: dict[str, dict[str, dict]] = defaultdict(dict)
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
            if change.topic not in ARTWORK_TOPICS:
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
            notes = []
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
                                    raise ValueError("Check the existing wiki filename")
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
                elif row["remote_sha1"] is None:
                    reason = row.get("error") or {
                        "conflict": "Multiple client sources",
                        "unmapped": "No matching client texture",
                    }.get(row["status"], "Client texture unavailable")
                    notes.append(f"{name} · {reason}")
            yield replace(change, uploads=tuple(uploads), artwork_notes=tuple(notes))

    def publish(self, articles: Iterable[Change]) -> None:
        """Verify approved files before committing any dependent text change."""
        writer = self.writer
        batch = list(articles)
        files = unique_uploads(file for change in batch for file in change.uploads)
        if not files:
            return

        def verified(name: str) -> None:
            writer.log.note("artwork", "verified", name, sha256=files[name].sha256)
            writer.log.coverage.flush()

        for name in sorted(files.keys() & self.present):
            verified(name)
        pending = files.keys() - self.present
        if pending:
            if not self.digest or writer.remaining is None or writer.remaining < len(pending):
                raise ValueError("The reviewed artwork exceeds the confirmed limit.")
            writer.remaining -= len(pending)
            apply_assets(
                writer.api,
                self.folder,
                pending,
                authorize=writer.authenticate,
                digest=self.digest,
                verified=verified,
                pace=writer.pace,
                batch_size=writer.batch_size,
                log=lambda _: None,
            )
        for change in batch:
            if not change.edits_text:
                writer.log.note(
                    change.topic, "current", change.title, revision=change.base.revision
                )
