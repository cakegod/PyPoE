"""Terminal interface test helpers."""

from __future__ import annotations

from typing import TYPE_CHECKING, TypeVar

from PyPoE.tui.calls import write_text

_ScreenResult = TypeVar("_ScreenResult")
_ScreenType = TypeVar("_ScreenType")


def screen_of(screen: object, kind: type[_ScreenType]) -> _ScreenType:
    """Narrow a dynamic Textual screen to its concrete test type."""
    assert isinstance(screen, kind)
    return screen


if TYPE_CHECKING:
    from pathlib import Path

    from textual.pilot import Pilot
    from textual.screen import Screen
    from textual.widgets.option_list import Option

    from PyPoE.wiki.contract import ReleasePreview, ReleasePublication
    from PyPoE.tui.controls import Matches
    from PyPoE.tui.shell import Shell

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
    line = next(line for line in screen._compositor.render_strips() if line_text in line.text)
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
