"""Rendered draft collection shared by exporters and wiki builders."""

from collections import UserList
lazy from collections.abc import Iterable

from pypoe.export.draft import Draft


class ExporterResult(UserList[Draft]):
    def __init__(self, pages: Iterable[Draft] = ()) -> None:
        super().__init__(pages)
        self.skipped: list[tuple[str, str]] = []
        self.failures: list[tuple[str, str]] = []
