"""Terminal interface test helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol, TypeVar, cast

from typing_extensions import override

from PyPoE.tui.calls import write_text

_ScreenResult = TypeVar("_ScreenResult")
_ScreenType = TypeVar("_ScreenType")


class _WorkerManager(Protocol):
    def wait_for_complete(self) -> Awaitable[None]: ...


class _TrueColor(Protocol):
    @property
    def hex(self) -> str: ...
    def __iter__(self) -> Iterator[int]: ...


class _Color(Protocol):
    def get_truecolor(self) -> _TrueColor: ...


class _Style(Protocol):
    color: _Color | None
    bgcolor: _Color | None
    bold: bool | None


class _Segment(Protocol):
    text: str
    style: _Style | None


class _Strip(Protocol):
    text: str

    def __iter__(self) -> Iterator[_Segment]: ...
    def crop(self, start: int, end: int | None = None) -> list[_Segment]: ...


class _Compositor(Protocol):
    def render_strips(self) -> list[_Strip]: ...


class MockCall(Protocol):
    side_effect: object
    return_value: object
    call_count: int
    call_args: MockCall

    def __getattr__(self, name: str) -> MockCall: ...
    def __call__(self, *args: object, **kwargs: object) -> object: ...
    def assert_not_called(self) -> None: ...
    def assert_called(self) -> None: ...
    def assert_called_once(self) -> None: ...
    def assert_called_with(self, *args: object, **kwargs: object) -> None: ...
    def assert_called_once_with(self, *args: object, **kwargs: object) -> None: ...
    def assert_any_call(self, *args: object, **kwargs: object) -> None: ...
    def assert_has_calls(self, *args: object, **kwargs: object) -> None: ...


class MockObject(Protocol):
    def __getattr__(self, name: str) -> MockCall: ...
    def assert_not_called(self) -> None: ...
    def assert_called(self) -> None: ...
    def assert_called_once(self) -> None: ...
    def assert_called_with(self, *args: object, **kwargs: object) -> None: ...
    def assert_called_once_with(self, *args: object, **kwargs: object) -> None: ...
    def assert_any_call(self, *args: object, **kwargs: object) -> None: ...
    def assert_has_calls(self, *args: object, **kwargs: object) -> None: ...

    @override
    def __setattr__(self, name: str, value: object) -> None: ...


def attr(obj: object, name: str) -> object:
    """Read a dynamic attribute without suppressing strict typing.

    Returns:
        The attribute value as an object.
    """
    return cast("object", getattr(obj, name))


def set_attr(obj: object, name: str, value: object) -> None:
    """Set a dynamic attribute without suppressing strict typing."""
    setattr(obj, name, value)


def typed_mock(value: object) -> MockObject:
    """Expose a unittest Mock through a statically typed protocol.

    Returns:
        The mock through its typed protocol.
    """
    return cast("MockObject", value)


async def wait_workers(app: object) -> None:
    """Wait for all Textual workers without exposing unknown member types."""
    workers = cast("_WorkerManager", attr(app, "workers"))
    await workers.wait_for_complete()


def compositor(screen: object) -> _Compositor:
    """Read rendered strips from a Textual screen.

    Returns:
        The screen compositor protocol.
    """
    return cast("_Compositor", attr(screen, "_compositor"))


def screen_of(screen: object, kind: type[_ScreenType]) -> _ScreenType:
    """Narrow a dynamic Textual screen to its concrete test type.

    Returns:
        The narrowed screen.
    """
    assert isinstance(screen, kind)
    return screen


if TYPE_CHECKING:
    from collections.abc import Awaitable, Iterator
    from pathlib import Path

    from textual.pilot import Pilot
    from textual.screen import Screen
    from textual.widgets.option_list import Option

    from PyPoE.tui.controls import Matches
    from PyPoE.tui.shell import Shell
    from PyPoE.wiki.contract import ReleasePreview, ReleasePublication

    ShellT = Shell


def highlighted(actions: Matches) -> Option:
    option = actions.highlighted_option
    assert option is not None
    return option


def highlighted_id(actions: Matches) -> str | None:
    return highlighted(actions).id


def option_id(option: Option) -> str:
    assert option.id is not None
    return option.id


def action_label(actions: Matches, key: str | None = None) -> str:
    from PyPoE.tui.chrome import CommandLabel

    option = actions.get_option(key) if key else highlighted(actions)
    prompt = option.prompt
    assert isinstance(prompt, CommandLabel)
    return prompt.label


def rendered_color(screen: Screen[_ScreenResult], line_text: str, segment_text: str) -> str:
    line = next(line for line in compositor(screen).render_strips() if line_text in line.text)
    segment = next(item for item in line if segment_text in item.text)
    assert segment.style is not None
    assert segment.style.color is not None
    return segment.style.color.get_truecolor().hex


async def pick_setting(app: Shell, pilot: Pilot[None], key: str, value: str) -> None:
    from PyPoE.tui.choices import ActionMenu
    from PyPoE.tui.manage import Manage

    menu = screen_of(app.screen, Manage)
    assert menu.settings
    menu.actions.restore(key)
    await pilot.press("enter")
    await pilot.pause()
    picker = app.screen
    assert isinstance(picker, ActionMenu)
    ids = [option.id for option in picker.actions.options]
    picker.actions.highlighted = ids.index(value)
    await pilot.press("enter")
    await pilot.pause()
    assert app.screen is menu


async def toggle_setting(app: Shell, pilot: Pilot[None], key: str, presses: int = 1) -> None:
    from PyPoE.tui.choices import ActionMenu
    from PyPoE.tui.manage import Manage

    await pilot.press("f2")
    await pilot.pause()
    menu = screen_of(app.screen, Manage)
    assert menu.settings
    menu.actions.restore(key)
    await pilot.press("enter")
    await pilot.pause()
    picker = app.screen
    assert isinstance(picker, ActionMenu)
    count = len(picker.actions.options)
    current = picker.actions.highlighted or 0
    picker.actions.highlighted = (current + presses) % count
    await pilot.press("enter")
    await pilot.pause()
    await pilot.press("end", "enter")
    await pilot.pause()
    assert app.screen is not menu


def review_metadata(root: Path) -> dict[str, object]:
    from PyPoE.wiki.sites import POE2

    return {
        "site": POE2.api,
        "game": 2,
        "bundle_index_sha256": "a" * 64,
        "language": "English",
        "create": False,
        "data_dir": str(root),
    }


def approved_request(preview: ReleasePreview, **overrides: object) -> ReleasePublication:
    import json

    from PyPoE.wiki.contract import release_publish
    from PyPoE.wiki.release.approval import approve
    from PyPoE.wiki.release.review import Review

    folder = preview.directory
    folder.mkdir(parents=True)
    metadata: dict[str, object] = {
        **review_metadata(preview.data_dir),
        "run_id": folder.name,
        "mode": "preview",
        "build": preview.patch,
        "topics": ["areas"],
        "counts": {},
        "completed": True,
    }
    write_text(preview.report, json.dumps(metadata), encoding="utf-8")
    (folder / "todos.jsonl").touch()
    write_text(
        folder / "plan.jsonl",
        json.dumps(
            {
                "topic": "areas",
                "title": "Town",
                "identity": "Town",
                "page_id": 42,
                "revision": 7,
                "before": "a",
                "after": "b",
                **overrides,
            }
        )
        + "\n",
        encoding="utf-8",
    )
    review = Review.read(folder)
    approval = approve(review, review.changes)
    return release_publish(
        preview,
        approval=approval.path,
        digest=approval.digest,
        limit=approval.limit,
        create=False,
    )
