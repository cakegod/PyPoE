"""Replay terminal input against a headless native session.

Only application settings, explicitly mounted test screens, user input and
fake service *replies* travel to the child. Screen transitions, selections,
marked rows and command lines are observations made independently on each side.
"""

import asyncio
import inspect
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING, cast

from textual.pilot import Pilot
from textual.widgets import Input, OptionList

from pypoe.tui.shell import Shell
from tests._native import _transport

if TYPE_CHECKING:
    from collections.abc import AsyncIterator, Awaitable, Callable, Iterator

    import pytest

    from pypoe.tui.runner import Result
    from tests._native import Native


def _source(app: Shell) -> dict[str, object]:
    state = app.session
    return {
        "source": state.source,
        "offline": state.offline,
        "profile": state.path,
        "theme": state.theme,
        "icons": state.icons,
        "recent": list(state.recent),
        "reports": state.reports,
        "copy": state.wiki_copy,
        "initial": app.initial,
    }


def _screen(screen: object) -> dict[str, object]:
    values = vars(screen)
    inputs = {
        k: values[k]
        for k in (
            "topic",
            "kind",
            "history",
            "error",
            "exit_code",
            "export",
            "outcomes",
            "preview",
            "data",
            "title",
        )
        if k in values and not callable(values[k])
    }
    if review := values.get("review"):
        inputs["review"] = {
            key: getattr(review, key)
            for key in ("directory", "report", "changes", "problems", "errors")
        }
    return {"screen": type(screen).__name__, "values": inputs}


def _frame(app: Shell) -> object:
    screen = app.screen
    focused = app.focused
    focus = focused.id or type(focused).__name__ if focused is not None else None
    selected = None
    if isinstance(focused, OptionList) and focused.highlighted is not None:
        selected = focused.get_option_at_index(focused.highlighted).id
    fields = {
        k: vars(screen)[k]
        for k in ("mode", "current", "query_text", "index", "ready", "preview_failed")
        if k in vars(screen) and isinstance(vars(screen)[k], (int, str, bool, tuple))
    }
    fields["chosen"] = sorted(str(entry.title) for entry in getattr(screen, "chosen", ()))
    return [type(screen).__name__, focus, selected, fields, app.session.theme, app.session.icons]


def _in_test() -> bool:
    frame = inspect.currentframe()
    parent = frame.f_back.f_back if frame and frame.f_back else None
    return bool(parent and parent.f_globals.get("__name__", "").startswith("tests."))


def replay(driver: Native, patch: pytest.MonkeyPatch) -> Iterator[None]:
    run = Shell.run_test
    push = Shell.push_screen
    suites: list[object] = []
    actions: list[object] = []
    outputs: list[object] = []
    commands: list[object] = []
    replies: list[object] = []
    previous: dict[int, str] = {}

    def mounted(app: Shell, screen: object, *args: object, **kwargs: object) -> object:
        if _in_test():
            actions.append(["mount", _transport(_screen(screen))])
        return cast("Callable[...,object]", push)(app, screen, *args, **kwargs)

    def bind(name: str) -> None:
        original = cast("Callable[...,Awaitable[object]]", getattr(Pilot, name))

        async def interact(pilot: Pilot[None], *args: object, **kwargs: object) -> object:
            if not _in_test():
                return await original(pilot, *args, **kwargs)
            app = cast("Shell", pilot.app)
            # Direct programmatic paste bypasses Textual's keyboard events.
            for field in app.screen.query(Input):
                if field.value != previous.get(id(field), ""):
                    actions.append(["input", field.id, field.value])
            params = [
                v if isinstance(v, (int, str, tuple, float)) else getattr(v, "id", None)
                for v in args
            ]
            actions.append([name, params, kwargs])
            result = await original(pilot, *args, **kwargs)
            if app.is_running:
                for field in app.screen.query(Input):
                    previous[id(field)] = field.value
                outputs.append([len(actions), _transport(_frame(app))])
            return result

        patch.setattr(Pilot, name, interact)

    @asynccontextmanager
    async def session(app: Shell, *args: object, **kwargs: object) -> AsyncIterator[Pilot[None]]:
        actions.clear()
        outputs.clear()
        commands.clear()
        replies.clear()
        previous.clear()
        start = _transport([_source(app), kwargs.get("size")])
        runner = app.runner

        async def execute(argv: tuple[str, ...], *, durable: bool = False) -> Result:
            commands.append([argv, durable])
            result = await runner(argv, durable=durable)
            replies.append([result.returncode, result.stdout, result.stderr])
            return result

        patch.setattr(app, "runner", execute)
        async with run(app, *args, **kwargs) as pilot:
            yield pilot
            if app.is_running:
                outputs.append([len(actions), _transport(_frame(app))])
        actual = await asyncio.to_thread(driver, "terminal.session", start, actions, replies)
        assert actual == _transport([outputs, commands])
        suites.append(start)

    patch.setattr(Shell, "run_test", session)
    patch.setattr(Shell, "push_screen", mounted)
    for event in ("press", "resize_terminal", "click", "pause", "mouse_down", "mouse_up", "hover"):
        bind(event)
    yield
    assert suites, "No native terminal session"
