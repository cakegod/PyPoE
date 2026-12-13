"""Compact styling shared by the terminal shell and its screens."""

from textual.app import ComposeResult
from textual.containers import Horizontal
from textual.content import Content
from textual.theme import Theme
from textual.widgets import Static

# PoE2Wiki MediaWiki:Common.css --poe-color-{gemitem,whiteitem,uniqueitem,magicitem}.
RESOURCE_COLORS = {
    "gem": "#1ba29b",
    "item": "#c8c8c8",
    "unique": "#af6025",
    "table": "#8888ff",
}

POE_THEME = Theme(
    name="wraeclast",
    primary="#ebd6a3",
    secondary="#d6cebe",
    accent="#f5d899",
    foreground="#f3ead8",
    background="#100f0e",
    surface="#171512",
    panel="#241f19",
    success="#99e6a3",
    warning="#ffd700",
    error="#ffbfb4",
)


def resource_label(key: str, label: str, suffix: str = "", *, prefix: str = "") -> Content:
    color = RESOURCE_COLORS.get(key, POE_THEME.primary)
    return Content.assemble(prefix, (label, color), suffix)


class HeaderLine(Horizontal):
    """Two small labels with source context aligned to the far edge."""

    def __init__(self, view: str, kind: str = "") -> None:
        super().__init__()
        self.view = resource_label(kind, f" {view} ")
        self.context = Static(markup=False, classes="meta")

    def compose(self) -> ComposeResult:
        yield Static(" PyPoE ", classes="brand")
        yield Static(self.view, classes="view", markup=False)
        yield self.context


SHELL_CSS = """
$line: #62513a;
$bronze: #917446;
Screen, ModalScreen, TaskBrowser {
    background: $background; color: $foreground; padding: 0 1;
    scrollbar-size: 1 1; scrollbar-background: $background; scrollbar-color: $line;
}
HeaderLine { height: 1; margin: 1 0; }
HeaderLine .brand, HeaderLine .view { width: auto; text-style: bold; color: $background; }
HeaderLine .brand { background: $primary; }
HeaderLine .view { background: $panel; color: $accent; margin-left: 1; }
HeaderLine .meta { width: 1fr; text-align: right; color: $secondary; height: 1; }
#source, #task-heading, #task-label { background: $background; color: $accent; text-style: bold; padding: 0 1; }
#source, #task-heading { margin: 1 0; }
#info, #recent { padding: 0 1; color: $secondary; }
#recent { height: 1; }
#warning, #status.error { color: $error; }
#warning { max-height: 2; }
#status { color: $accent; padding: 0 1; max-height: 2; }
#keys, #task-keys { color: $secondary; background: $background; padding: 0 1; }
OptionList, OptionList:focus {
    border: none; background: $background; background-tint: transparent;
    padding: 0; color: $foreground; scrollbar-size: 1 1;
}
OptionList > .option-list--option { padding: 0 1; }
OptionList > .option-list--option-hover { background: #2e261b; }
OptionList > .option-list--option-highlighted, OptionList:focus > .option-list--option-highlighted {
    color: #fff1ce; background: #282520; text-style: bold;
}
#home, #actions, #commands, #results, #messages, #reference {
    height: 1fr; border: solid $bronze; border-title-color: $accent;
    border-title-style: bold; background: $background; padding: 0;
}
#messages { padding: 0 1; }
#matches, #details, #messages { scrollbar-size: 1 1; scrollbar-background: $background; scrollbar-color: $line; }
#matches { width: 36%; height: 1fr; }
#details, #task-details { width: 1fr; border-left: solid $line; padding: 0 1; }
#details:focus { border-left: solid $primary; }
#details.wiki-card { align-horizontal: center; }
#published-card { width: auto; height: auto; max-width: 100%; background: #000000; }
#details.wiki-card > Static { max-width: 72; text-align: center; }
Browser.narrow #matches { width: 1fr; }
Browser.narrow #details { border: none; }
Input, Input:focus {
    height: 3; background: $background; padding: 0 1; color: $foreground;
    border: round $line; border-title-color: $secondary;
}
Input:focus { border: round $primary; border-title-color: $foreground; }
Input > .input--placeholder { color: $secondary; }
Input > .input--cursor { color: $background; background: $accent; }
Input > .input--selection { background: #403422; color: $foreground; }
Screen.compact HeaderLine, Screen.compact #source, Screen.compact #task-heading { margin: 0; }
Screen.compact Input { border: none; border-left: solid $primary; height: 1; }
Screen.compact #recent { display: none; }
"""
