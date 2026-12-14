"""Compact styling shared by the terminal shell and its screens."""

from dataclasses import replace

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.content import Content
from textual.theme import Theme
from textual.widgets import Static

from PyPoE.tui.feedback import icon

# PoE2Wiki MediaWiki:Common.css --poe-color-{gemitem,whiteitem,uniqueitem,magicitem}.
RESOURCE_COLORS = {
    "gem": "#50e0c3",
    "item": "#e1e4eb",
    "unique": "#ffa45d",
    "table": "#b8b4ff",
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
)


def resource_label(key: str, label: str, suffix: str = "", *, prefix: str = "") -> Content:
    color = RESOURCE_COLORS.get(key, POE_THEME.primary)
    return Content.assemble(prefix, (label, color), (suffix, "#acb8ca"))


def navigation_label(key: str, label: str, hint: str = "", *, warning: bool = False) -> Content:
    color = RESOURCE_COLORS.get(key, "#89bcff")
    return Content.assemble(
        (f"{icon(key)} ", color),
        (label, color if key in RESOURCE_COLORS else "bold"),
        (hint, "#f2c866" if warning else "#acb8ca"),
    )


class HeaderLine(Horizontal):
    """Two small labels with source context aligned to the far edge."""

    DEFAULT_CSS = """
HeaderLine { height: 1; margin: 0 0 1 0; }
HeaderLine .brand, HeaderLine .view { width: auto; text-style: bold; color: $background; }
HeaderLine .brand { background: $primary; }
HeaderLine .view { background: $panel; color: $accent; margin-left: 1; max-width: 75%; text-overflow: ellipsis; text-wrap: nowrap; }
HeaderLine .meta { width: 1fr; text-align: right; color: $secondary; height: 1; text-wrap: nowrap; text-overflow: ellipsis; }
    """

    def __init__(self, view: str, kind: str = "") -> None:
        super().__init__()
        self.view = resource_label(kind, f" {view} ")
        self.context = Static(markup=False, classes="meta")

    def compose(self) -> ComposeResult:
        yield Static(" PyPoE ", classes="brand")
        yield Static(self.view, classes="view", markup=False)
        yield self.context


SHELL_CSS = """
$line: #485466;
$bronze: #66758a;
Screen, ModalScreen, TaskBrowser {
    background: $background; color: $foreground; padding: 0 1;
    scrollbar-size: 1 1; scrollbar-background: $background; scrollbar-color: $line;
}
#source, #task-heading, #task-label { background: $background; color: $accent; text-style: bold; padding: 0 1; }
#source, #task-heading { margin: 1 0; }
#info, #recent { padding: 0 1; color: $secondary; }
#recent { height: 1; }
#warning, #status.warning { color: $warning; }
#status.error { color: $error; }
#status.success { color: $success; }
#status.working { color: #c9abff; }
#warning { max-height: 2; }
#status { color: #89bcff; padding: 0 1; max-height: 3; }
#keys, #task-keys { color: $foreground; background: $panel; padding: 0 1; }
OptionList, OptionList:focus {
    border: none; background: $background; background-tint: transparent;
    padding: 0; color: $foreground; scrollbar-size: 1 1;
}
OptionList > .option-list--option { padding: 0 1 0 2; }
OptionList > .option-list--option-hover { background: #303947; }
OptionList > .option-list--option-highlighted { color: $foreground; background: #292f3b; }
OptionList:focus > .option-list--option-highlighted {
    color: #ffffff; background: #19415a; text-style: bold;
}
#home:focus, #actions:focus, #commands:focus, #results:focus, #messages:focus, #reference:focus {
    border: solid $accent; border-title-color: $accent;
}
#home, #actions, #commands, #results, #messages, #reference {
    height: 1fr; border: solid $bronze; border-title-color: $primary;
    border-title-style: bold; background: $background; padding: 0;
}
#messages { padding: 0 1; }
#matches, #details, #messages { scrollbar-size: 1 1; scrollbar-background: $background; scrollbar-color: $line; }
#matches { width: 36%; height: 1fr; }
#details, #task-details { width: 1fr; border-left: solid $line; padding: 0 1; }
#details:focus { border-left: solid $accent; }
#details.wiki-card { align-horizontal: center; }
#published-card { width: auto; height: auto; max-width: 100%; background: #000000; }
#details.wiki-card > Static { max-width: 72; text-align: center; }
Browser.narrow #matches { width: 1fr; }
Browser.narrow #details { border: none; }
Input, Input:focus {
    height: 3; background: $background; padding: 0 1; color: $foreground;
    border: round $line; border-title-color: $secondary;
}
Input:focus { border: round $accent; border-title-color: $foreground; }
Input > .input--placeholder { color: $secondary; }
Input > .input--cursor { color: $background; background: $accent; }
Input > .input--selection { background: #294861; color: $foreground; }
Screen.compact HeaderLine, Screen.compact #source, Screen.compact #task-heading { margin: 0; }
Screen.compact Input { border: none; border-left: solid $line; height: 1; }
Screen.compact Input:focus { border-left: solid $accent; background: $panel; }
Screen.compact #recent { text-wrap: nowrap; text-overflow: ellipsis; }
"""
