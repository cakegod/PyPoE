"""Typed access to durable release journal rows."""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from typing_extensions import override

from pypoe.wiki.release._errors import invalid_value


class JournalEntry(Mapping[str, object]):
    """A validated view over one edits.jsonl row, preserving its stored fields."""

    __slots__: tuple[str, ...] = ("_row",)
    _row: Mapping[str, object]

    def __init__(self, row: Mapping[str, object]) -> None:
        self._row = row

    @override
    def __getitem__(self, key: str) -> object:
        return self._row[key]

    @override
    def __iter__(self) -> Iterator[str]:
        return iter(self._row)

    @override
    def __len__(self) -> int:
        return len(self._row)

    def to_row(self) -> dict[str, object]:
        return dict(self._row)

    def with_values(self, **values: object) -> JournalEntry:
        return JournalEntry({**self._row, **values})

    def without(self, key: str) -> JournalEntry:
        return JournalEntry({k: v for k, v in self._row.items() if k != key})

    def _text(self, key: str) -> str:
        value = self._row.get(key)
        if not isinstance(value, str):
            invalid_value(f"Invalid journal entry {key!r}")
        return value

    def _integer(self, key: str) -> int:
        value = self._row.get(key)
        if type(value) is not int:
            raise ValueError(f"Invalid journal entry {key!r}")
        return value

    @property
    def topic(self) -> str:
        return self._text("topic")

    @property
    def title(self) -> str:
        return self._text("title")

    @property
    def page_id(self) -> int:
        return self._integer("page_id")

    @property
    def revision(self) -> int:
        return self._integer("revision")

    @property
    def model(self) -> str:
        return self._text("model")

    @property
    def before(self) -> str:
        return self._text("before")

    @property
    def after(self) -> str:
        return self._text("after")

    @property
    def status(self) -> str:
        value = self._row.get("status")
        return value if isinstance(value, str) else ""

    @property
    def saved(self) -> int | None:
        value = self._row.get("saved")
        return value if type(value) is int else None

    @property
    def saved_or_submitted(self) -> int | None:
        value = self._row.get("saved") or self._row.get("submitted")
        return value if type(value) is int else None
