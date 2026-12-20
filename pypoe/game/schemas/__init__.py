"""Load built-in or local DAT schemas."""

import importlib
import os
import re
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location
from typing import Protocol, TypeGuard, cast, override
lazy from types import CodeType

from pypoe.game import constants
from pypoe.game.schemas.fields import Specification

__all__ = ["load", "load_for_poe2_patch"]


_MIN_VERSION_PARTS = 2


class _Versioned(Protocol):
    value: object


def _is_version(value: object) -> TypeGuard[tuple[int, ...]]:
    if not isinstance(value, tuple):
        return False
    items = cast("tuple[object, ...]", value)
    return len(items) >= _MIN_VERSION_PARTS and all(
        isinstance(part, int) and not isinstance(part, bool) and part >= 0 for part in items
    )


def load_for_poe2_patch(patch: object = None) -> Specification:
    """Use the newest verified layout for this build, falling back to 0.5.5.10.

    Accepts a build tag with a string ``value``, a dotted version string, a
    numeric version tuple, or None for the legacy layout.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    from .poe2 import for_patch, specification

    value: object = cast("_Versioned", patch).value if hasattr(patch, "value") else patch
    if value is None:
        return for_patch(None)
    if isinstance(value, str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+)+", value):
        version: tuple[int, ...] = tuple(int(part) for part in value.split("."))
    elif _is_version(value):
        version = value
    else:
        msg = f"Invalid patch version {patch!r}; expected dotted numbers"
        raise ValueError(msg)
    if version >= (1, 0, 0, 5, 2):
        return specification
    if version >= (1, 0, 0, 2, 6):
        return for_patch((1, 0, 0, 2, 6))
    if version >= (1, 0, 0, 1):
        return for_patch((1, 0, 0, 1))
    return for_patch(None)


class _LocalSchemaLoader(SourceFileLoader):
    @override
    def get_code(self, fullname: str) -> CodeType:
        del fullname
        # Regenerating a candidate can leave both its size and .pyc timestamp unchanged.
        return self.source_to_code(self.get_data(self.path), self.path)


def load(
    path: str | os.PathLike[str] | None = None,
    version: constants.VERSION = constants.VERSION.DEFAULT,
    *,
    reload: bool = False,
    validate: bool | None = None,
) -> Specification:
    """Load a module exposing a Specification named specification.

    Built-ins use Python's import cache unless reload is set. Local modules
    are executed on each call and validated by default.

    Returns:
        The computed value.

    Raises:
        ImportError: Raised when the operation cannot complete.
        TypeError: Raised when the schema module does not define a Specification.
        ValueError: Raised when the operation cannot complete.
    """
    if validate is None:
        validate = path is not None
    if path is None:
        if version not in {constants.VERSION.GENERATED, constants.VERSION.POE2}:
            raise ValueError(f"Unknown schema version: {version}")
        schema_name = "poe2" if version == constants.VERSION.POE2 else "poe1"
        module = importlib.import_module(f"{__package__}.{schema_name}")
        if reload:
            module = importlib.reload(module)
    else:
        name = "_pypoe_custom_schema"
        loader = _LocalSchemaLoader(name, os.fspath(path))
        spec = spec_from_file_location(name, loader.path, loader=loader)  # ty: ignore[invalid-argument-type] - LoaderProtocol still requires load_module, removed in 3.15.
        if spec is None:
            raise ImportError(f"Could not load schema from {path}")
        module = module_from_spec(spec)
        loader.exec_module(module)

    specification: object = getattr(module, "specification", None)
    if not isinstance(specification, Specification):
        raise TypeError(f"Schema module {module.__name__!r} did not define a Specification")
    if validate:
        specification.validate()
    return specification
