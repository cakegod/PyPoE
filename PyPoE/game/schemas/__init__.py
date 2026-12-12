"""Load built-in or local DAT schemas."""

import importlib
import os
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location

from PyPoE.game import constants
from PyPoE.game.schemas.fields import Specification

__all__ = ["load", "load_for_poe2_patch"]


def load_for_poe2_patch(patch: object = None) -> Specification:
    """Load the PoE 2 schema that matches ``patch``.

    The generated schema describes 0.5.5.10.  Patch 1.0.0.1 changed several table
    layouts, so it gets a small overlay module.
    """
    value = getattr(patch, "value", patch)
    if isinstance(value, str):
        try:
            version = tuple(int(part) for part in value.split("."))
        except ValueError:
            version = ()
        if version >= (1, 0, 0, 1):
            module = importlib.import_module(f"{__package__}.poe2_1_0")
            return module.specification
    return load(version=constants.VERSION.POE2)


def load(
    path: str | os.PathLike[str] | None = None,
    version: constants.VERSION = constants.VERSION.DEFAULT,
    reload: bool = False,
    validate: bool | None = None,
) -> Specification:
    """Load a module exposing a Specification named specification.

    Built-ins use Python's import cache unless reload is set. Local modules
    are executed on each call and validated by default.
    """
    if validate is None:
        validate = path is not None
    if path is None:
        if version not in (
            constants.VERSION.STABLE,
            constants.VERSION.BETA,
            constants.VERSION.ALPHA,
            constants.VERSION.GENERATED,
            constants.VERSION.POE2,
        ):
            raise ValueError(f"Unknown version or version currently not supported: {version}")
        schema_name = (
            "poe2" if version == constants.VERSION.POE2 else f"poe1.{version.name.lower()}"
        )
        module = importlib.import_module(f"{__package__}.{schema_name}")
        if reload:
            module = importlib.reload(module)
    else:
        name = "_pypoe_custom_schema"
        loader = SourceFileLoader(name, os.fspath(path))
        spec = spec_from_file_location(name, loader.path, loader=loader)
        if spec is None:
            raise ImportError(f"Could not load schema from {path}")
        module = module_from_spec(spec)
        loader.exec_module(module)

    specification: object = getattr(module, "specification", None)
    if not isinstance(specification, Specification):
        raise ValueError(f"Schema module {module.__name__!r} did not define a Specification")
    if validate:
        specification.validate()
    return specification
