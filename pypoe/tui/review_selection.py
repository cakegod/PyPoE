"""Open a slow local review selection without blocking the next choice."""

from __future__ import annotations

import asyncio
from functools import partial
from typing import TYPE_CHECKING, TypeVar

if TYPE_CHECKING:
    from collections.abc import Callable

    from pypoe.tui.apptypes import CallbackFlag
    from pypoe.tui.controls import Matches
    from pypoe.tui.feedback import StatusLine

T = TypeVar("T")


class SelectionReader:
    """Open a slow local selection without blocking the next choice."""

    actions: Matches
    status: StatusLine

    def __init__(self, actions: Matches, status: StatusLine) -> None:
        self.actions = actions
        self.status = status
        self.stop: Callable[[], None] | None = None
        actions.watch(actions, "highlighted", self.cancel, init=False)
        actions.watch(actions, "has_focus", self.focus_changed, init=False)
        actions.watch(actions.screen, "stack_updates", self.cancel, init=False)

    def focus_changed(self, focused: CallbackFlag) -> None:
        if not focused:
            self.cancel()

    def cancel(self) -> None:
        if self.stop:
            self.stop()

    def open(
        self,
        label: str,
        read: Callable[[], T],
        show: Callable[[T], object],
        failed: Callable[[str], object],
    ) -> None:
        if self.stop:
            return
        current = self.actions.highlighted_option
        status = self.status
        previous = str(status.content), status.display
        kind = next((name for name in status.kinds if status.has_class(name)), "info")
        status.display = True
        status.show(label, "working")

        def restore() -> None:
            self.stop = None
            if status.has_class("working"):
                status.show(previous[0], kind)
                status.display = previous[1]

        def cancel() -> None:
            worker.cancel()
            restore()

        async def deliver() -> None:
            try:
                result = await asyncio.to_thread(read)
            except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
                callback = partial(failed, str(exc))
            else:
                callback = partial(show, result)
            finally:
                if self.stop is cancel:
                    restore()
            if (
                self.actions.has_focus
                and self.actions.screen.is_active
                and self.actions.highlighted_option is current
            ) and callback() is not None:
                return

        worker = self.actions.run_worker(deliver())
        self.stop = cancel
