"""Store and reapply exactly the Item field changes an editor reviewed."""

import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path

from PyPoE.game.source.builds import PatchVersion
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.publishing.article_review import item_identity, review_article
from PyPoE.wiki.poe2.publishing.update_api import API_URL, Snapshot
from PyPoE.wiki.wikitext import content_digest

# Earlier plans did not check export holds. The saved fields alone cannot prove
# that the client data was complete at preview time.
PLAN_VERSION = 2


@dataclass(frozen=True, slots=True)
class Edit:
    title: str
    page_id: int
    revision: int
    before: str
    after: str
    fields: dict[str, str]

    @classmethod
    def from_review(cls, base: Snapshot, proposed: str, fields: dict[str, str]) -> "Edit":
        return cls(
            base.title,
            base.page_id,
            base.revision,
            content_digest(base.text),
            content_digest(proposed),
            fields,
        )

    def check(self, current: Snapshot) -> str | None:
        """Return the proposed text, or None if that exact edit is already present."""
        if (current.title, current.page_id) != (self.title, self.page_id):
            raise ValueError(
                f"{self.title}: the page moved or its identity changed; review it again"
            )
        digest = content_digest(current.text)
        if digest == self.after:
            return None
        if current.revision != self.revision or digest != self.before:
            raise ValueError(f"{self.title}: changed since preview; no edit to this page was made")
        existing = article_fields(current.text)
        review = review_article(
            current.text,
            existing | self.fields,
            item_identity(existing),
            tuple(sorted(self.fields)),
            gem_only=False,
        )
        if content_digest(review.proposed) != self.after:
            raise ValueError(f"{self.title}: plan no longer reproduces the reviewed text")
        return review.proposed


@dataclass(frozen=True, slots=True)
class Plan:
    patch: PatchVersion
    edits: tuple[Edit, ...]
    version: int = PLAN_VERSION

    def require_current(self) -> None:
        if self.version != PLAN_VERSION:
            raise ValueError("This plan needs a fresh preview. Run 'pypoe wiki preview' again.")

    def write(self, path: Path) -> None:
        payload = {
            "version": self.version,
            "wiki": API_URL,
            "patch": self.patch.value,
            "edits": [asdict(edit) for edit in self.edits],
        }
        # A partial plan is not usable, and an earlier approval is never replaced.
        text = json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8") as handle:
                handle.write(text)
        except FileExistsError as exc:
            raise ValueError(f"Plan already exists: {path}. Choose a new file.") from exc

    @classmethod
    def read(cls, path: Path) -> "Plan":
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path}:{exc.lineno}: invalid plan JSON: {exc.msg}") from exc
        if (
            not isinstance(data, dict)
            or type(data.get("version")) is not int
            or data["version"] not in (1, PLAN_VERSION)
            or data.get("wiki") != API_URL
            or not isinstance(data.get("patch"), str)
            or not isinstance(data.get("edits"), list)
        ):
            raise ValueError("Not a supported PyPoE update plan for PoE2Wiki")
        edits = []
        page_ids = set()
        for number, entry in enumerate(data["edits"], 1):
            try:
                edit = Edit(**entry)
            except TypeError as exc:
                raise ValueError(
                    f"{path}: invalid fields in edit {number}. Review a new preview."
                ) from exc
            if (
                not isinstance(edit.title, str)
                or not edit.title
                or type(edit.page_id) is not int
                or edit.page_id <= 0
                or edit.page_id in page_ids
                or type(edit.revision) is not int
                or edit.revision <= 0
                or not all(
                    isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value)
                    for value in (edit.before, edit.after)
                )
                or not isinstance(edit.fields, dict)
                or not edit.fields
                or not all(
                    isinstance(key, str) and isinstance(value, str)
                    for key, value in edit.fields.items()
                )
            ):
                raise ValueError(
                    f"{path}: invalid or duplicated edit {number}. Review a new preview."
                )
            page_ids.add(edit.page_id)
            edits.append(edit)
        return cls(PatchVersion(data["patch"]), tuple(edits), data["version"])
