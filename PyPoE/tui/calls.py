"""Checked helpers for Textual calls and file writes with meaningful results."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:
    from collections.abc import Awaitable
    from pathlib import Path

    from textual.dom import DOMNode
    from textual.message import Message
    from textual.widget import Widget


class _WorkerManager(Protocol):
    def cancel_group(self, node: DOMNode, group: str) -> list[object]: ...


async def gather_tasks(*awaitables: Awaitable[object]) -> None:
    """Await tasks and verify asyncio returned one result for every task.

    Raises:
        RuntimeError: asyncio omitted a task result.
    """
    results = await asyncio.gather(*awaitables, return_exceptions=True)
    if len(results) != len(awaitables):
        msg = "asyncio.gather returned a different number of task results."
        raise RuntimeError(msg)


async def wait_process(process: asyncio.subprocess.Process) -> None:
    """Wait for a process and confirm its return code was recorded.

    Raises:
        RuntimeError: The process did not record the waited return code.
    """
    returncode = await process.wait()
    if process.returncode != returncode:
        msg = "The process did not record its waited return code."
        raise RuntimeError(msg)


def require_scheduled(handle: object, action: str) -> None:
    """Confirm that Textual accepted a scheduled UI operation.

    Raises:
        RuntimeError: Textual returned no handle for the operation.
    """
    if not handle:
        msg = f"Textual did not schedule {action}."
        raise RuntimeError(msg)


def stop_event(event: Message) -> None:
    """Stop event propagation and confirm Textual returned the message.

    Raises:
        RuntimeError: Textual did not return a message for the event.
    """
    message = event.stop()
    if not message:
        msg = "Textual did not stop event propagation."
        raise RuntimeError(msg)


def prevent_event(event: Message) -> None:
    """Prevent the default event action and confirm Textual accepted it.

    Raises:
        RuntimeError: Textual did not return a message for the event.
    """
    message = event.prevent_default()
    if not message:
        msg = "Textual did not prevent the default event action."
        raise RuntimeError(msg)


def set_border_title(widget: Widget, title: str) -> None:
    """Set a widget border title through Textual's descriptor."""
    widget.border_title = title


def cancel_workers(node: DOMNode, group: str) -> None:
    """Cancel one worker group and drop its returned handles."""
    workers = cast("_WorkerManager", cast("object", node.workers))
    workers.cancel_group(node, group).clear()


def refresh_widget(widget: Widget) -> None:
    """Refresh a widget and confirm Textual returned the same widget.

    Raises:
        RuntimeError: Textual returned a different widget from refresh().
    """
    refreshed = widget.refresh()
    if refreshed is not widget:
        msg = "Textual returned a different widget from refresh()."
        raise RuntimeError(msg)


def focus_widget(widget: Widget) -> None:
    """Focus a widget and confirm Textual returned the focused widget.

    Raises:
        RuntimeError: Textual returned a different widget from focus().
    """
    focused = widget.focus()
    if focused is not widget:
        msg = "Textual did not focus the requested widget."
        raise RuntimeError(msg)


def write_text(path: Path, data: str, *, encoding: str = "utf-8") -> None:
    """Write text and verify that every character reached the file.

    Raises:
        OSError: The file write reported a different character count.
    """
    written = path.write_text(data, encoding=encoding)
    if written != len(data):
        msg = f"Short write to {path}: {written} of {len(data)} characters."
        raise OSError(msg)


def write_bytes(path: Path, data: bytes) -> None:
    """Write bytes and verify that every byte reached the file.

    Raises:
        OSError: The file write reported a different byte count.
    """
    written = path.write_bytes(data)
    if written != len(data):
        msg = f"Short write to {path}: {written} of {len(data)} bytes."
        raise OSError(msg)
