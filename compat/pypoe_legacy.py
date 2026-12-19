"""Lazy import hook for the legacy ``PyPoE`` package name in wheels.

The wheel installs this module with a ``.pth`` file. The hook delays importing
:mod:`pypoe` until an application actually imports the legacy name. The shared
finder implementation lives in :mod:`pypoe.compat` and is loaded by path so that
package initialization stays lazy.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import TYPE_CHECKING, Protocol, cast

if TYPE_CHECKING:
    from types import ModuleType

_ALIAS = "PyPoE"


class _Compat(Protocol):
    def install_lazy(self, alias: str) -> None: ...


def _load_compat() -> ModuleType:
    here = Path(__file__).resolve().parent
    for candidate in (here / "pypoe" / "compat.py", here.parent / "pypoe" / "compat.py"):
        if candidate.is_file():
            spec = importlib.util.spec_from_file_location("_pypoe_compat", candidate)
            if spec is None or spec.loader is None:
                break
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise ImportError("Could not locate pypoe/compat.py")


def install() -> None:
    """Install the lazy legacy alias finder once."""
    compat = cast("_Compat", cast("object", _load_compat()))
    compat.install_lazy(_ALIAS)
