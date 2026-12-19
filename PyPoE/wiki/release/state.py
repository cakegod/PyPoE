"""Cross-build baselines keyed by game identities, independent of wiki titles."""

import json
import sqlite3
from collections import Counter, defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from PyPoE.export.draft import Draft
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.poe2.article import comparison_fields
from PyPoE.wiki.poe2.gems.comparison import projection_fields
from PyPoE.wiki.release._errors import invalid_value
from PyPoE.wiki.release.contracts import family_for
from PyPoE.wiki.release.diagnostics import load_row
from PyPoE.wiki.release.tooltips import TOOLTIPS
from PyPoE.wiki.sites import POE2, Site
from PyPoE.wiki.wikitext import content_digest

_POE2_GAME = 2
_RECORD_COLUMNS = 7


def _fingerprint(source: Draft) -> str:
    # Old comparisons treated withheld fields as current. Re-evaluate those
    # baselines, including when a client zero and missing data render identically.
    if source.topic in {"items", "areas", "passives"}:
        return content_digest(json.dumps([source.text, sorted(source.cleared)]))
    return content_digest(source.text)


def _fields(source: Draft, text: str) -> dict[str, str]:
    family = family_for(source.game, source.topic)
    if not family.template:
        return {"body": content_digest(text)}
    fields = comparison_fields(text, family.template)
    return (
        projection_fields(fields)
        if source.game == _POE2_GAME and source.topic == "gems"
        else fields
    )


@dataclass(frozen=True, slots=True)
class Confirmed:
    build: str
    fingerprint: str
    title: str
    page_id: int
    revision: int

    def current(self, source: Draft, page: Snapshot) -> bool:
        return (page.page_id, page.revision) == (
            self.page_id,
            self.revision,
        ) and self.fingerprint == _fingerprint(source)


def _text_value(value: object, field: str) -> str:
    if not isinstance(value, str):
        msg = f"Invalid stored {field}"
        invalid_value(msg)
    return value


def _stored_fields(raw: object) -> dict[str, str]:
    if not isinstance(raw, str):
        msg = "Invalid stored fields"
        invalid_value(msg)
    loaded = load_row(raw)
    fields: dict[str, str] = {}
    for key, value in loaded.items():
        if not isinstance(value, str):
            msg = f"Invalid stored field {key!r}"
            invalid_value(msg)
        fields[key] = value
    return fields


class Baseline:
    """Only matching live revisions and verified saves advance this record."""

    build: str
    publish: bool
    db: sqlite3.Connection
    has_item_text: bool
    records: dict[tuple[str, str], Confirmed]

    def __init__(self, root: Path, build: str, publish: bool, *, site: Site = POE2) -> None:
        self.build = build
        self.publish = publish
        path = root / ("poe2wiki.sqlite3" if site.game == _POE2_GAME else "poewiki.sqlite3")
        self.db = sqlite3.connect(path if publish or path.exists() else ":memory:")
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS confirmed (
                topic TEXT, game_id TEXT, build TEXT, fingerprint TEXT,
                title TEXT, page_id INTEGER, revision INTEGER, fields TEXT,
                PRIMARY KEY(topic, game_id)
            )
        """).close()
        # A confirmed page can still contain manual fields. Old databases
        # didn't record which values actually came from the generator.
        if publish:
            self.db.execute("""
                CREATE TABLE IF NOT EXISTS generated_item_text (
                    game_id TEXT PRIMARY KEY, revision INTEGER, fields TEXT
                )
            """).close()
        table_row = cast(
            "object",
            self.db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='generated_item_text'"
            ).fetchone(),
        )
        self.has_item_text = table_row is not None
        raw_rows = cast(
            "list[tuple[object, ...]]",
            self.db.execute(
                "SELECT topic, game_id, build, fingerprint, title, page_id, revision FROM confirmed"
            ).fetchall(),
        )
        records: dict[tuple[str, str], Confirmed] = {}
        for raw in raw_rows:
            if len(raw) != _RECORD_COLUMNS:
                msg = "Invalid confirmed record"
                raise ValueError(msg)
            topic, game_id, stored_build, fingerprint, title, page_id, revision = raw
            if not isinstance(page_id, int) or not isinstance(revision, int):
                msg = "Invalid confirmed record"
                invalid_value(msg)
            key = (
                _text_value(topic, "topic"),
                _text_value(game_id, "game identity"),
            )
            records[key] = Confirmed(
                _text_value(stored_build, "build"),
                _text_value(fingerprint, "fingerprint"),
                _text_value(title, "title"),
                page_id,
                revision,
            )
        self.records = records

    def close(self) -> None:
        self.db.close()

    def commit(self) -> None:
        self.db.commit()

    def item_text(self, source: Draft) -> dict[str, str]:
        previous = self.records.get(source.identity)
        if not self.has_item_text or not previous or source.topic != "items":
            return {}
        row = cast(
            "tuple[object, ...] | None",
            self.db.execute(
                "SELECT fields FROM generated_item_text WHERE game_id=? AND revision=?",
                (source.identity[1], previous.revision),
            ).fetchone(),
        )
        if row is None or not row:
            return {}
        return _stored_fields(row[0])

    def compare(
        self, sources: Iterable[Draft], topics: set[str]
    ) -> tuple[dict[str, Counter[str]], list[tuple[str, Confirmed]]]:
        counts: dict[str, Counter[str]] = defaultdict(Counter)
        present: set[tuple[str, str]] = set()
        held: set[tuple[str, str]] = set()
        for source in sources:
            if source.topic == "uniques":
                continue
            if source.hold or source.local_only:
                held.add(source.identity)
                continue
            present.add(source.identity)
            previous = self.records.get(source.identity)
            if previous is None:
                status = "new"
            else:
                status = "same" if previous.fingerprint == _fingerprint(source) else "changed"
            counts[source.topic][status] += 1
        # Counting the first unseen record must not turn a missing category
        # into a usable one for the following records.
        usable = set(counts)
        absent: list[tuple[str, Confirmed]] = []
        for identity, record in self.records.items():
            topic, _ = identity
            if topic not in topics or identity in present:
                continue
            if topic not in usable or identity in held:
                counts[topic]["not_compared"] += 1
            else:
                counts[topic]["unmatched"] += 1
                absent.append((topic, record))
        return counts, absent

    def conflict(
        self, source: Draft, page: Snapshot, proposed: str
    ) -> dict[str, dict[str, str | None]]:
        """Retain the evidence for every field a proposal would overwrite after an edit.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        previous = self.records.get(source.identity)
        if previous is None or previous.revision == page.revision:
            return {}
        live, expected = _fields(source, page.text), _fields(source, proposed)
        row = cast(
            "tuple[object, ...] | None",
            self.db.execute(
                "SELECT fields FROM confirmed WHERE topic=? AND game_id=?", source.identity
            ).fetchone(),
        )
        if row is None or not row:
            msg = "Invalid confirmed record"
            raise ValueError(msg)
        old = _stored_fields(row[0])
        return {
            key: {"confirmed": old.get(key), "wiki": live.get(key), "proposed": expected.get(key)}
            for key in sorted(live.keys() | expected.keys())
            if old.get(key) != live.get(key) and live.get(key) != expected.get(key)
        }

    def confirm(self, source: Draft, page: Snapshot) -> None:
        if not self.publish:
            return
        previous = self.records.get(source.identity)
        if previous and previous.current(source, page) and previous.title == page.title:
            return
        fields = _fields(source, page.text)
        if source.topic == "items":
            generated = _fields(source, source.text)
            verified = {
                key: fields[key]
                for key in TOOLTIPS
                if fields.get(key) and generated.get(key) == fields[key]
            }
            self.db.execute(
                "INSERT OR REPLACE INTO generated_item_text VALUES (?,?,?)",
                (source.identity[1], page.revision, json.dumps(verified, ensure_ascii=False)),
            ).close()
        self.db.execute(
            "INSERT OR REPLACE INTO confirmed VALUES (?,?,?,?,?,?,?,?)",
            (
                *source.identity,
                self.build,
                _fingerprint(source),
                page.title,
                page.page_id,
                page.revision,
                json.dumps(fields, ensure_ascii=False),
            ),
        ).close()
