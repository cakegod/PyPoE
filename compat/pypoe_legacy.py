"""Lazy import hook for the legacy ``PyPoE`` package name in wheels.

The wheel installs this module with a ``.pth`` file. The hook delays importing
:mod:`pypoe` until an application actually imports the legacy name.
"""

from __future__ import annotations

import importlib
import importlib.abc
import importlib.machinery
import importlib.util
import sys
from typing import TYPE_CHECKING, final

from typing_extensions import override

if TYPE_CHECKING:
    import types
    from collections.abc import Sequence

_ALIAS = "PyPoE"
_REAL = "pypoe"
_MAIN_CODE = "from pypoe.__main__ import main\nraise SystemExit(main())\n"


@final
class _AliasLoader(importlib.abc.Loader):
    _real_name: str
    _alias: str
    _executed: bool = False

    def __init__(self, real_name: str, alias: str) -> None:
        self._real_name = real_name
        self._alias = alias

    @override
    def create_module(self, spec: importlib.machinery.ModuleSpec) -> types.ModuleType:
        del spec
        return importlib.import_module(self._real_name)

    @override
    def exec_module(self, module: types.ModuleType) -> None:
        del module
        self._executed = True

    def get_code(self, fullname: str) -> types.CodeType:
        if fullname not in {self._alias, f"{self._alias}.__main__"}:
            raise ImportError(f"Legacy alias execution is only supported for {self._alias}")
        return compile(_MAIN_CODE, f"<{fullname}>", "exec")


@final
class _AliasFinder(importlib.abc.MetaPathFinder):
    _alias: str

    def __init__(self, alias: str) -> None:
        self._alias = alias

    def handles(self, alias: str) -> bool:
        """Return whether this finder maps the given legacy package name.

        Returns:
            True when this finder owns the alias.
        """
        return self._alias == alias

    @override
    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None = None,
        target: types.ModuleType | None = None,
    ) -> importlib.machinery.ModuleSpec | None:
        del path, target
        if fullname == self._alias:
            real_name = _REAL
        elif fullname.startswith(f"{self._alias}."):
            real_name = _REAL + fullname[len(self._alias) :]
        else:
            return None
        real_spec = importlib.util.find_spec(real_name)
        if real_spec is None:
            return None
        locations = real_spec.submodule_search_locations
        spec = importlib.machinery.ModuleSpec(
            fullname,
            _AliasLoader(real_name, self._alias),
            origin=real_spec.origin,
            is_package=locations is not None,
        )
        if locations is not None:
            spec.submodule_search_locations = list(locations)
        return spec


def install() -> None:
    """Install the lazy legacy alias finder once."""
    if not any(
        isinstance(finder, _AliasFinder) and finder.handles(_ALIAS) for finder in sys.meta_path
    ):
        sys.meta_path.insert(0, _AliasFinder(_ALIAS))
