"""One icon family and one fixed terminal gutter, independent of the label."""

from __future__ import annotations

import weakref
from contextvars import ContextVar
from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:

    class _StyleSession(Protocol):
        @property
        def icons(self) -> str: ...

    class _StyleApp(Protocol):
        @property
        def session(self) -> _StyleSession: ...


_STYLE_APP: ContextVar[weakref.ref[_StyleApp] | None] = ContextVar("pypoe_icon_app", default=None)


def use_icon_app(app: _StyleApp) -> None:
    """Remember the active app so icon rendering follows its session style.

    Raises:
        RuntimeError: Raised when the app reference is not retained.
    """
    token = _STYLE_APP.set(weakref.ref(app))
    if token.var.get() != weakref.ref(app):
        msg = "The icon app was not retained"
        raise RuntimeError(msg)


# Nerd Fonts v3 Material Design glyphs, paired with a single-cell Unicode
# alternative. Prefer similarly proportioned shapes; e.g. the plain plus,
# download and upload glyphs are much smaller than the other menu icons.
ICONS = {
    "home": ("\U000f07d2", "⌂"),
    "browse": ("\U000f018b", "◇"),
    "wiki": ("\U000f168c", "▤"),
    "history": ("\U000f1442", "↶"),
    "copies": ("\U000f00bb", "▥"),
    "data": ("\U000f164b", "≡"),
    "settings": ("\U000f0493", "⚙"),
    "help": ("\U000f02d7", "?"),
    "reference": ("\U000f018d", ">"),
    "reader": ("\U000f0009", "@"),
    "language": ("\U000f059f", "◎"),
    "theme": ("\U000f03d8", "◐"),
    "icons": ("\U000f0570", "□"),
    "gem": ("\U000f0b8a", "◇"),
    "item": ("\U000f0787", "□"),
    "unique": ("\U000f04ce", "◆"),
    "monster": ("\U000f068c", "☠"),
    "table": ("\U000f04f1", "▦"),
    "all": ("\U000f1276", "*"),
    "mod": ("\U000f0993", "±"),
    "passive": ("\U000f0561", "○"),
    "area": ("\U000f034d", "△"),
    "ascendancy": ("\U000f17dc", "↑"),
    "module": ("\U000f08b1", "λ"),
    "compare": ("\U000f018a", "~"),
    "draft": ("\U000f11e7", "✎"),
    "folder": ("\U000f024b", "▸"),
    "file": ("\U000f021a", "≡"),
    "files": ("\U000f014d", "≡"),
    "report": ("\U000f10d6", "#"),
    "tasks": ("\U000f10d4", "≡"),
    "more": ("\U000f07c3", "…"),
    "back": ("\U000f0cdd", "←"),
    "open": ("\U000f0b2a", "→"),
    "import": ("\U000f1462", "↓"),
    "download": ("\U000f1464", "↓"),
    "save": ("\U000f0193", "↓"),
    "live": ("\U000f005f", "↑"),
    "success": ("\U000f05e0", "✓"),
    "error": ("\U000f0159", "✗"),
    "warning": ("\U000f0026", "!"),
    "working": ("\U000f0996", "…"),
    "info": ("\U000f02fc", "i"),
    "active": ("\U000f043e", "●"),
    "pending": ("\U000f043d", "○"),
    "changed": ("\U000f06ff", "~"),
    "new": ("\U000f0417", "+"),
    "edit": ("\U000f03eb", "✎"),
    "on": ("\U000f0132", "☑"),
    "off": ("\U000f0131", "☐"),
    "toggle": ("\U000f0139", "☑"),
    "run": ("\U000f040c", "▷"),
    "switch": ("\U000f0fe1", "↔"),
    "missing": ("\U000f0625", "?"),
    "retry": ("\U000f0450", "↻"),
    "external": ("\U000f03cc", "↗"),
    "delete": ("\U000f01b4", "✕"),
    "action": ("\U000f0cdf", ">"),
}

# Rails are line art in the list padding, not icons in the label gutter.
RAILS = {"focus": "▌", "selected": "┆"}
ALIASES = {
    "export": "draft",
    "artwork": "icons",
    "artwork_bundles": "download",
    "preview": "retry",
    "show": "open",
    "cancel": "back",
    "account": "reader",
    "issues": "warning",
    "warnings": "warning",
    "changes": "changed",
    "guide": "help",
    "diagnostics": "info",
    "source": "info",
    "resume": "compare",
    "publish": "live",
    "verify": "live",
    "images": "icons",
    "modules": "module",
    "advanced": "settings",
}


# Keep state and consequential operations legible without a patched font.
MINIMAL_ICONS = {
    "active",
    "pending",
    "on",
    "off",
    "toggle",
    "changed",
    "new",
    "missing",
    "warning",
    "error",
    "success",
    "working",
    "info",
    "retry",
    "external",
    "save",
    "download",
    "live",
    "delete",
    "edit",
    "more",
}


def icon_style() -> str:
    ref = _STYLE_APP.get()
    app = ref() if ref is not None else None
    return app.session.icons if app is not None else "nerd"


def icon(name: str) -> str:
    if name in RAILS:
        return RAILS[name]
    key = ALIASES.get(name, name)
    style = icon_style()
    if key not in ICONS or (style == "minimal" and key not in MINIMAL_ICONS):
        return " "  # Preserve the gutter for rows with meaningful symbols.
    return ICONS[key][style != "nerd"]


def icon_slot(name: str) -> str:
    # Textual counts a private-use glyph as one cell, but regular Nerd Fonts
    # can paint into the next. Keep that cell blank in the same style run.
    # The gap before the text is separate, never borrowed by a wide glyph.
    return icon(name) + " "
