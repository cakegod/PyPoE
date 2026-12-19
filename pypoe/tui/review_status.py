"""Header, status and evidence text for one review screen."""

from __future__ import annotations

from collections import Counter
from typing import TYPE_CHECKING, cast

from pypoe.tui.chrome import HeaderLine
from pypoe.tui.readout import plain_text
from pypoe.tui.review_presentation import (
    count_text,
    int_value,
    is_object_dict,
    publication_summary,
)
from pypoe.wiki.release.review import VERIFIED_STATUSES

if TYPE_CHECKING:
    from pypoe.tui.review_host import ReviewHost


class ReviewStatusMixin:
    """Cohesive summary behavior extracted from ReviewScreen."""

    @property
    def help_text(self) -> str:
        owner = cast("ReviewHost", cast("object", self))
        if owner.publication:
            return (
                "Enter opens a recorded result. Verify saved changes checks the live revisions, "
                "rendering, indexing and uploads for this approval. It never writes to the wiki."
            )
        if owner.artwork:
            return (
                "Enter opens the local PNG and its sources. Filter by filename, article or status. "
                + (
                    "Mark missing files with Space. For duplicate images, choose one name. Existing files are kept."
                    if owner.selectable
                    else "This saved preview is read-only. Compare online before uploading."
                )
            )
        report = owner.review.report
        art = report.get("artwork", {})
        network = ""
        if "snapshot" in report:
            network = "Downloaded copy · No wiki requests.\n\n"
        elif is_object_dict(stats := report.get("wiki_requests")):
            artwork_stats = ""
            if is_object_dict(art) and "cached" in art and "image_requests" in art:
                cached = int_value(art.get("cached"))
                requests = int_value(art.get("image_requests"))
                artwork_stats = f" · {cached:,} image checks reused · {requests:,} image requests"
            reads = int_value(stats.get("reads"))
            network = (
                f"Comparison · {reads:,} API reads"
                + artwork_stats
                + ". Reopening this report makes no requests.\n\n"
            )
        if owner.cached_age is not None:
            network = (
                "Reopened without any requests. F5 runs a fresh comparison. "
                "Live previews can be reused for five minutes. Publishing always rechecks the wiki.\n\n"
            )
        text = network + (
            "Filter by title, status, field or warning. Enter opens the evidence and next step.\n\n"
            "Search includes current articles. Text OK only covers the article fields. "
            "Art differs means the pixels changed. Check art means the file differs and the "
            "pixels need a visual check. Enter opens the preview.\n\n"
            "Review means PyPoE needs more evidence to verify an article or field. "
            "Conflict means a proposed edit would overwrite a change or use a different page "
            "or revision than expected. Both stay out of the marked changes."
        )
        if not owner.selectable:
            return text + " This report is read-only."
        text += " Mark all applies to matching changes across pages. Save review keeps your marks locally."
        if owner.app.session.offline:
            return text + " Publishing is disabled offline."
        if owner.can_resume:
            text += " Compare marked changes online before publishing."
        return text + (
            " Marking an article includes its missing PNGs. Shared inventory icons use one filename for the marked articles."
            " Review the filenames and edits together before confirming."
        )

    def compose_header(self, report: dict[str, object]) -> HeaderLine:
        owner = cast("ReviewHost", cast("object", self))
        mode = (
            "Offline copy"
            if "snapshot" in report
            else owner.app.session.source.site.live
            if report
            else "Comparison"
        )
        if owner.history and "snapshot" not in report:
            mode = "Not refreshed"
        if owner.cached_age is not None:
            mode = "Cached wiki" if owner.preview and owner.preview.live else "Cached copy"
        title = (
            "Verification results"
            if owner.run_mode == "verify"
            else "Publication results"
            if owner.publication
            else "Saved comparison"
            if owner.history
            else "Comparison results"
        )
        owner.header = HeaderLine(title, "history" if owner.history else "wiki")
        owner.header.context.update(
            plain_text(f"{mode} · {report['build']}" if report.get("build") else mode)
        )
        return owner.header

    def publication_status(self) -> tuple[str, str]:
        owner = cast("ReviewHost", cast("object", self))
        count = len(owner.review.references)
        if not owner.review.completed or owner.exit_code:
            return "Incomplete · Check the recorded results", "error"
        if owner.problems or any(r.status == "deferred" for r in owner.review.references):
            return "Some results need review", "warning"
        if not count:
            return "No saved revisions or files were recorded.", "info"
        if owner.run_mode == "verify":
            return f"Verified {count_text(count, 'write')}", "success"
        return count_text(count, "recorded result"), "info"

    def comparison_incomplete(self) -> bool:
        owner = cast("ReviewHost", cast("object", self))
        return not owner.review.completed or (
            bool(owner.exit_code)
            and (
                owner.exit_code != 1
                or not any(r.status == "conflict" for r in owner.problems)
                or any(r.status in {"blocked", "error", "pending"} for r in owner.problems)
            )
        )

    def conflict_status(self) -> tuple[str, str]:
        owner = cast("ReviewHost", cast("object", self))
        counts = Counter(r.status for r in owner.problems)
        counts["review"] -= len(owner.art_changes)
        info = "\n".join(
            f"{count_text(counts[kind], kind)} · {description}"
            for kind, description in (
                ("conflict", "Blocked by a change to the article or its target"),
                ("review", "Check the article or game data"),
            )
            if counts[kind]
        )
        return info, "warning"

    def current_status(self) -> tuple[str, str]:
        owner = cast("ReviewHost", cast("object", self))
        report = owner.review.report
        counts = report.get("counts")
        current = 0
        if is_object_dict(counts):
            current = sum(int_value(c.get("current")) for c in counts.values() if is_object_dict(c))
        if current == 1:
            info = f"1 {owner.noun} is up to date."
        elif current:
            info = f"All {current:,} {owner.noun}s are up to date."
        else:
            info = "No changes needed."
        return info, "success"

    def status_summary(self) -> tuple[str, str]:
        owner = cast("ReviewHost", cast("object", self))
        if owner.outcomes is not None:
            result = publication_summary(owner.outcomes)
        elif owner.publication:
            result = owner.publication_status()
        elif owner.comparison_incomplete():
            result = ("Comparison incomplete · Check the errors", "error")
        elif any(r.status in {"conflict", "review"} for r in owner.problems) and not owner.artwork:
            result = owner.conflict_status()
        elif owner.artwork and owner.problems:
            result = (
                f"{count_text(len(owner.problems), owner.noun)} · Check the artwork",
                "warning",
            )
        elif (
            owner.artwork and owner.review.references and not owner.remaining and not owner.problems
        ):
            info = (
                "Local files · Enter to view a PNG."
                if owner.history
                else "All files are present. Enter to inspect a PNG."
            )
            result = (info, "info")
        elif not owner.remaining and not owner.problems:
            result = owner.current_status()
        else:
            result = ("", "info")
        return result

    @staticmethod
    def retired_note(info: str, report: dict[str, object]) -> str:
        counts_value = report.get("counts")
        retired = 0
        if is_object_dict(counts_value) and is_object_dict(items := counts_value.get("items")):
            retired = int_value(items.get("historical"))
        if retired and not info:
            return info + (
                f"\n{retired:,} historical base items matched the client and their removal history."
            )
        return info

    def artwork_info(self, info: str, report: dict[str, object]) -> str:
        owner = cast("ReviewHost", cast("object", self))
        art = report.get("artwork")
        if owner.publication or not is_object_dict(art):
            return info
        if owner.art_changes:
            details = " · ".join(
                f"{owner.art_counts[kind]:,} {label}"
                for kind, label in (
                    ("unverified", "unverified"),
                    ("size", "size"),
                    ("outline", "outline"),
                    ("opacity", "opacity"),
                    ("color", "color only"),
                    ("pixels", "pixels"),
                )
                if owner.art_counts[kind]
            )
            return f"Artwork · {details}" + (f"\n{info}" if info else "")
        if not owner.artwork and "checked" in art:
            checked = int_value(art.get("checked"))
            if art.get("source") == "saved":
                info += "\n" + (
                    count_text(checked, "saved artwork check")
                    if checked
                    else "Artwork unchecked · No matching saved images in this copy"
                )
            else:
                info += f"\n{checked:,} existing images checked"
        if not owner.artwork:
            if unavailable := int_value(art.get("unavailable")):
                info += f" · {unavailable:,} unavailable"
            if owner.cached_age is None and "image_requests" in art and "cached" in art:
                cached = int_value(art.get("cached"))
                requests = int_value(art.get("image_requests"))
                info += f"\nImages · {cached:,} checks reused · {requests:,} requested"
        return info

    def location_notes(self, info: str, report: dict[str, object]) -> str:
        owner = cast("ReviewHost", cast("object", self))
        if report.get("discovery") == "quick":
            info += "\nQuick: renamed or duplicate pages may be missed."
        elif (
            owner.cached_age is None and is_object_dict(index := report.get("item_index")) and index
        ):
            info += "\n" + plain_text(
                f"{report.get('discovery')} · {index.get('candidates')} candidates · {index.get('cached')} cached · {index.get('downloads')} fetched"
            )
        if "snapshot" in report:
            info += "\nCopies may omit pages."
        if owner.cached_age is not None:
            info = (
                f"Cached · {owner.cached_age}s old when opened · 0 requests · F5 Refresh\n" + info
            )
        return info

    def issue_text(self) -> str:
        owner = cast("ReviewHost", cast("object", self))
        if owner.outcomes and owner.error and owner.review.errors:
            return owner.error
        if owner.review.errors:
            return owner.review.errors[0]
        if owner.error and owner.exit_code and not owner.problems:
            return owner.error
        if owner.outcomes and owner.outcomes[0].status not in VERIFIED_STATUSES:
            return owner.outcomes[0].outcome.split("\n", 1)[0]
        return ""
