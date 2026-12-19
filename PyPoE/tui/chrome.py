"""Compact styling shared by the terminal shell and its screens."""

from __future__ import annotations

import weakref
from contextvars import ContextVar
from dataclasses import replace
from typing import TYPE_CHECKING, Protocol, final

from rich.cells import cell_len
from textual.containers import Horizontal
from textual.content import Content
from textual.geometry import Spacing
from textual.strip import Strip
from textual.theme import Theme
from textual.visual import Padding, RenderOptions
from textual.widgets import Static
from typing_extensions import override

from PyPoE.tui.icons import ALIASES, icon_slot

if TYPE_CHECKING:
    from textual.app import ComposeResult
    from textual.css.styles import RulesMap
    from textual.style import Style

    class _ThemeApp(Protocol):
        @property
        def theme(self) -> str: ...


_THEME_APP: ContextVar[weakref.ref[_ThemeApp] | None] = ContextVar("pypoe_theme_app", default=None)


def use_theme_app(app: _ThemeApp) -> None:
    """Remember the active app so colours follow its selected theme.

    Raises:
        RuntimeError: Raised when the app reference is not retained.
    """
    token = _THEME_APP.set(weakref.ref(app))
    if token.var.get() != weakref.ref(app):
        msg = "The theme app was not retained"
        raise RuntimeError(msg)


# PoE2Wiki MediaWiki:Common.css --poe-color-{gemitem,whiteitem,uniqueitem,magicitem}.
RESOURCE_COLORS = {
    "gem": "#50e0c3",
    "item": "#e1e4eb",
    "unique": "#ffa45d",
    "monster": "#ff9eaa",
    "table": "#b8b4ff",
    "mod": "#f299ce",
    "passive": "#a4db82",
    "area": "#81caff",
    "ascendancy": "#f5cb78",
    "module": "#cba6ff",
}

POE_THEME = Theme(
    name="wraeclast",
    primary="#e5c07b",
    secondary="#acb8ca",
    accent="#67d8ef",
    foreground="#e6e8eb",
    background="#101114",
    surface="#191c22",
    panel="#222731",
    success="#7bd88f",
    warning="#f2c866",
    error="#ff8585",
)


CONTRAST_THEME = replace(
    POE_THEME,
    name="contrast",
    background="#000000",
    foreground="#ffffff",
    panel="#192635",
    surface="#10161c",
    accent="#88ffff",
    primary="#ffdc80",
    secondary="#dce4ef",
    error="#ffaaaa",
    warning="#ffe189",
    success="#9dffb0",
)


_LABEL_PARTS = 2


def resource_label(key: str, label: str, suffix: str = "", *, prefix: str = "") -> Content:
    color = RESOURCE_COLORS.get(key, POE_THEME.primary)
    return Content.assemble(prefix, (label, color), (suffix, "#acb8ca"))


_KIND_ALIASES = {
    "skill": "gem",
    "mastery": "passive",
    "map": "area",
    "map-series": "area",
    "atlas": "area",
    "incursion": "area",
}


# Wiki exports call game tables "data"; Home uses "data" for game setup.
def topic_kind(topic: str) -> str:
    from PyPoE.export.catalog import SCOPES

    if topic in SCOPES:
        return SCOPES[topic].resource
    return "table" if topic == "data" else _KIND_ALIASES.get(topic, topic)


def command_kind(family: str) -> str:
    if family in RESOURCE_COLORS:
        return family
    return {
        "build": "data",
        "config": "settings",
        "schema": "table",
        "wiki": "wiki",
        "release": "compare",
        "site": "wiki",
        "batch": "draft",
        **_KIND_ALIASES,
    }.get(family, "help")


def destination_kind(key: str) -> str:
    group, _, name = key.partition(":")
    if group == "setting":
        return name
    return topic_kind(name) if name and group in {"compare", "draft"} else group


def _theme_palette(theme: Theme) -> dict[str, str]:
    return {
        "run": theme.primary or "#e5c07b",
        **dict.fromkeys(
            ("pending", "off", "secondary", "back"),
            theme.secondary or "#acb8ca",
        ),
        **dict.fromkeys(
            ("focus", "on", "active", "open", "retry", "toggle"),
            theme.accent or "#67d8ef",
        ),
        "success": theme.success or "#7bd88f",
        **dict.fromkeys(
            ("warning", "live", "issues", "missing"),
            theme.warning or "#f2c866",
        ),
        **dict.fromkeys(("error", "delete"), theme.error or "#ff8585"),
    }


def semantic_color(key: str) -> str:
    """Reserve success and failure for outcomes, not proposed actions.

    Returns:
        The computed value.
    """
    ref = _THEME_APP.get()
    app = ref() if ref is not None else None
    theme = CONTRAST_THEME if app is not None and app.theme == CONTRAST_THEME.name else POE_THEME
    key = ALIASES.get(key, key)
    if key == "external":
        return "#c9abff"
    color = RESOURCE_COLORS.get(key) or _theme_palette(theme).get(key)
    if color is not None:
        return color
    return "#b3daff" if theme is CONTRAST_THEME else "#89bcff"


class NavigationLabel(Padding):
    """Keep the badge in its own column, even when the text wraps."""

    badge: Content
    text: Content
    trailing: Content | None

    def __init__(self, badge: Content, text: Content, trailing: Content | None = None) -> None:
        self.badge = badge
        self.text = text
        self.trailing = trailing
        right = trailing.cell_length + 1 if trailing else 0
        super().__init__(text, Spacing(0, right, 0, badge.cell_length + 1))

    @override
    def __str__(self) -> str:
        return f"{self.badge} {self.text}"

    @override
    def get_height(self, rules: RulesMap, width: int) -> int:
        # A tiny terminal can leave no cells between the two badges. Rich
        # cannot wrap a word at width zero, even for an off-screen option.
        return super().get_height(rules, max(width, self._spacing.width + 1))

    @override
    def render_strips(
        self, width: int, height: int | None, style: Style, options: RenderOptions
    ) -> list[Strip]:
        rows = super().render_strips(width, height, style, options)
        if rows:
            badge = self.badge.render_strips(self.badge.cell_length, 1, style, options)[0]
            rows[0] = Strip.join([badge, rows[0].crop(badge.cell_length)])
            if self.trailing:
                cells = self.trailing.cell_length
                end = self.trailing.render_strips(cells, 1, style, options)[0]
                rows[0] = Strip.join([rows[0].crop(0, width - cells), end])
        return rows


def navigation_label(
    key: str, label: str, hint: str = "", *, warning: bool = False
) -> NavigationLabel:
    color = semantic_color(key)
    # Let the row own its background and the foreground of ordinary actions.
    # Semantic resource colors stay stable, even under the cursor.
    label_style = f"bold {color}" if key in RESOURCE_COLORS else "bold"
    hint_style = semantic_color("warning" if warning else "secondary")
    return NavigationLabel(
        Content.styled(icon_slot(key), f"not bold {color}"),
        Content.assemble(
            (label, label_style),
            (hint, f"not bold {hint_style}"),
        ),
    )


@final
class CommandLabel(NavigationLabel):
    """An executable choice, visually distinct from fields even without color."""

    def __init__(self, kind: str, label: str, *, hint: str = "") -> None:
        self.label = label.strip()
        color = semantic_color(kind)
        text = Content.styled(label, f"bold {color}")
        if hint:
            text = Content.assemble(
                (label, f"bold {color}"),
                (hint, f"not bold {semantic_color('secondary')}"),
            )
        super().__init__(Content.styled(icon_slot(kind), f"not bold {color}"), text)


@final
class SourceLabel(Static):
    """Drop whole fields on small terminals. A partial build looks like a different build."""

    @override
    def render(self) -> Content:
        parts = str(self.content).split(" · ")
        while parts:
            label = " · ".join(parts)
            if cell_len(label) <= self.size.width:
                return Content(label)
            if len(parts) == _LABEL_PARTS and cell_len(label) - 2 <= self.size.width:
                return Content(" ".join(parts))
            parts = parts[:-1]
        return Content("")


@final
class HeaderLine(Horizontal):
    """Two small labels with source context aligned to the far edge."""

    DEFAULT_CSS = """
HeaderLine { height: 1; margin: 0 0 1 0; }
HeaderLine .brand, HeaderLine .view { width: auto; text-style: bold; color: $background; }
HeaderLine .brand { background: $primary; }
HeaderLine .view { background: $panel; color: $accent; margin-left: 1; max-width: 100%; text-overflow: ellipsis; text-wrap: nowrap; }
HeaderLine .meta { width: 1fr; text-align: right; color: $secondary; height: 1; text-wrap: nowrap; text-overflow: ellipsis; }
    """

    def __init__(self, view: str, kind: str = "") -> None:
        super().__init__()
        self.kind, self.title_text = kind, view
        self.view = navigation_label(kind, view + " ") if kind else Content(f" {view} ")
        self.context = SourceLabel(markup=False, classes="meta")

    def refresh_icon(self) -> None:
        if self.kind:
            self.view = navigation_label(self.kind, self.title_text + " ")
            self.query_one(".view", Static).update(self.view)

    @override
    def compose(self) -> ComposeResult:
        yield Static(" PyPoE ", classes="brand")
        yield Static(self.view, classes="view", markup=False)
        yield self.context


SHELL_CSS = """
$line: #485466;
$bronze: #66758a;
Screen, ModalScreen {
    background: $background; color: $foreground; padding: 0 1;
    scrollbar-size: 1 1; scrollbar-background: $background; scrollbar-color: $line;
}
#source, #task-heading, #task-label { background: $background; color: $accent; text-style: bold; padding: 0 1; }
#source, #task-heading { margin: 1 0; }
#info, #recent { padding: 0 1; color: $secondary; }
#recent { height: 1; }
#warning, #info.warning, #status.warning { color: $warning; }
#status.error { color: $error; }
#status.success { color: $success; }
#status.working { color: #c9abff; }
StatusLine#status.activity {
    height: 3; max-height: 3; max-width: 96; border-left: thick #c9abff; background: $panel;
    padding: 0 1;
}
#warning, #notice { max-height: 2; }
#status { color: #89bcff; max-height: 3; }
#status, StatusLine#warning, StatusLine#notice { padding: 0 1 0 2; }
#keys, #task-keys { color: $foreground; background: $panel; padding: 0 1; }
OptionList, OptionList:focus {
    border: none; background: $background; background-tint: transparent;
    padding: 0; color: $foreground; scrollbar-size: 1 1;
}
OptionList > .option-list--option { padding: 0 1 0 2; }
/* Allow a stable shortcut column after the longest label, not at screen right. */
Matches.inline-actions { width: auto; min-width: 44; max-width: 88; }
Matches.inline-actions > .option-list--option { padding: 0 19 0 2; }
Browser #resource-actions > .option-list--option, Matches.commands > .option-list--option { padding: 0 10 0 2; }
WikiTask #actions > .option-list--option, ReaderSetup #actions > .option-list--option {
    padding: 0 24 0 2;
}
ReviewScreen #results { width: 1fr; max-width: 100%; }
ReviewActions.inline-actions { width: 100%; max-width: 88; }
Browser KeyBar, ReviewScreen KeyBar { min-height: 2; }
ReviewScreen #results > .option-list--option { padding: 0 32 0 2; }
#home-search, Choices #query { max-width: 66; }
Confirm #messages, Manage.confirming #summary, Manage Input, ReaderSetup Input,
LocalPath Input, SaveNew Input, SaveNew #messages { max-width: 88; }
OptionList > .option-list--option-hover { background: #303947; }
OptionList > .option-list--option-highlighted { color: $foreground; background: $panel; }
Matches.commands, Matches.commands:focus {
    border-top: solid $secondary; border-title-color: $primary;
    border-title-style: bold;
}
Matches.commands:focus { border-top: solid $accent; border-title-color: $accent; }
Matches.commands > .option-list--option-highlighted { background: $background; }
OptionList:focus > .option-list--option-highlighted {
    color: #ffffff; background: #123952; text-style: bold;
}
#actions:focus, #commands:focus, #results:focus {
    border-top: solid $accent; border-title-color: $accent;
}
#actions, #commands, #results {
    height: 1fr; border-top: solid $bronze; border-title-color: $primary;
    border-title-style: bold; padding: 0;
}
#messages:focus, #reference:focus {
    border: solid $accent; border-title-color: $accent;
}
#home { height: 1fr; min-width: 66; padding-top: 1; }
#messages, #reference {
    height: 1fr; border: solid $bronze; border-title-color: $primary;
    border-title-style: bold; background: $background; padding: 0;
}
#messages { padding: 0 1; }
Confirm #messages, SaveNew #messages, PublishBatch Document { height: auto; max-height: 60%; }
Manage.confirming #summary { height: auto; max-height: 60%; }
WikiTask #actions, ReaderSetup #actions, Manage #actions, Choices #actions {
    height: auto; max-height: 55%;
}
CLIReference #actions.inline-actions { width: 100%; max-width: 116; height: 1fr; max-height: 100%; }
#keys { dock: bottom; }
#matches, #details, #messages { scrollbar-size: 1 1; scrollbar-background: $background; scrollbar-color: $line; }
#matches { width: 36%; height: 1fr; }
#details, #task-details { width: 1fr; border-left: solid $line; padding: 0 1; }
#details:focus { border-left: solid $accent; }
#details.wiki-card { align-horizontal: center; }
#published-card { width: auto; height: auto; max-width: 100%; background: #000000; }
#details.wiki-card > Static { max-width: 72; text-align: center; }
Browser #matches, Browser #resource-actions.inline-actions {
    width: 40%; min-width: 41; max-width: 64; height: 1fr;
    border-top: solid $bronze; border-title-color: $primary; border-title-style: bold;
}
Browser #matches:focus, Browser #resource-actions:focus {
    border-top: solid $accent; border-title-color: $accent;
}
Browser #resource-preview { width: 1fr; border-left: solid $bronze; }
Browser #resource-preview:focus-within { border-left: solid $accent; }
Browser #details, Browser #details:focus { border: none; scrollbar-gutter: stable; }
Browser #status { height: 1; text-wrap: nowrap; text-overflow: ellipsis; padding: 0 1; }
Input, Input:focus {
    height: 3; background: $background; padding: 0 1; color: $foreground;
    border: round $line; border-title-color: $secondary;
}
Input:focus { border: round $accent; border-title-color: $foreground; }
Input > .input--placeholder { color: $secondary; }
Input > .input--cursor { color: $background; background: $accent; }
Input > .input--selection { background: #294861; color: $foreground; }
Screen.slim HeaderLine .brand { display: none; }
Screen.slim HeaderLine .view { margin-left: 0; }
Screen.compact HeaderLine, Screen.compact #source, Screen.compact #task-heading { margin: 0; }
Screen.compact Input { border: none; border-left: solid $line; height: 1; }
Screen.compact Input:focus { border-left: solid $accent; background: $panel; }
Screen.compact #recent { text-wrap: nowrap; text-overflow: ellipsis; }
"""
