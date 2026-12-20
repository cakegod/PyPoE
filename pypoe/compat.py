"""Map explicit legacy imports to the same module objects as lowercase imports."""

import importlib
import sys
from importlib.abc import Loader, MetaPathFinder
from importlib.util import find_spec, spec_from_loader
from typing import TYPE_CHECKING, final, override

if TYPE_CHECKING:
    from collections.abc import Sequence
    from importlib.machinery import ModuleSpec
    from types import ModuleType


@final
class _AliasLoader(Loader):
    @override
    def exec_module(self, module: ModuleType) -> None:
        # Assign after loading to preserve the canonical module's __spec__.
        name = module.__name__
        sys.modules[name] = importlib.import_module("pypoe" + name[len("PyPoE") :])


@final
class _AliasFinder(MetaPathFinder):
    @override
    def find_spec(
        self,
        fullname: str,
        path: Sequence[str] | None = None,
        target: ModuleType | None = None,
    ) -> ModuleSpec | None:
        del path, target
        if not fullname.startswith("PyPoE."):
            return None
        real = find_spec("pypoe" + fullname[len("PyPoE") :])
        if real is None:
            return None
        return spec_from_loader(
            fullname,
            _AliasLoader(),  # ty: ignore[invalid-argument-type] - LoaderProtocol still requires load_module, removed in 3.15.
            is_package=real.submodule_search_locations is not None,
        )


def legacy_package(name: str) -> None:
    if name == "__main__":
        from pypoe.__main__ import main

        raise SystemExit(main())
    sys.modules[name] = sys.modules["pypoe"]
    if not any(isinstance(finder, _AliasFinder) for finder in sys.meta_path):
        sys.meta_path.insert(0, _AliasFinder())
