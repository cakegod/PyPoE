"""Choose a report file for one saved review."""

from __future__ import annotations

from typing import TYPE_CHECKING

from typing_extensions import override

from pypoe.tui.apptypes import app_of
from pypoe.tui.calls import require_scheduled
from pypoe.tui.choices import ActionMenu
from pypoe.tui.readout import Readout

if TYPE_CHECKING:
    from pathlib import Path


class Reports(ActionMenu):
    paths: list[Path]

    def __init__(self, paths: list[Path]) -> None:
        self.paths = paths
        super().__init__(
            "Reports", [(str(i), path.name, "") for i, path in enumerate(paths)], kind="file"
        )

    @override
    def choose(self, key: str) -> None:
        path = self.paths[int(key)]
        if not path.is_symlink():
            require_scheduled(app_of(self).push_screen(Readout(path.name, path)), "screen change")
