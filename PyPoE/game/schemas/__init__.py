""".. autofunction:: load"""

import importlib
import os
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_file_location

from PyPoE.game import constants
from PyPoE.game.schemas.fields import Specification

__all__ = ["load", "load_for_poe2_patch"]


def load_for_poe2_patch(
    patch: object = None,
) -> Specification:
    """Load the PoE 2 schema that matches ``patch``.

    The generated schema describes 0.5.5.10.  Patch 1.0.0.1 changed three table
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
    """
    Loads a specification from a python module that can be used for the dat
    files.
    The file must implement the classes from
    :py:mod:`PyPoE.game.schemas.fields` and expose the specification
    with a variable "specification" for this to work properly.

    Built-in specifications are cached by Python's import system. Custom
    specifications are read when this function is called.

    Parameters
    ----------
    path :  str
        If specified, read the specified python module as specification
    version : constants.VERSION
        Version of the game to load the specification for; only works if
        path is not specified.
    reload : bool
        Whether to reload a cached built-in specification.
    validate : bool or None
        Whether additional validation will be run on the Specification.
        By default (None), this will only occur when custom specifications are
        loaded and not when default specifications are loaded.

    Returns
    -------
    :class:`.fields.Specification`
        The specification defined by the module.


    Raises
    ------
    ValueError
        if version passed is not valid
    SpecificationError
        if validation is enabled and any issues occur
    """
    if path is None:
        if validate is None:
            validate = False

        if version in (
            constants.VERSION.STABLE,
            constants.VERSION.BETA,
            constants.VERSION.ALPHA,
            constants.VERSION.GENERATED,
            constants.VERSION.POE2,
        ):
            schema_name = (
                "poe2" if version == constants.VERSION.POE2 else f"poe1.{version.name.lower()}"
            )
            module = importlib.import_module(f"{__package__}.{schema_name}")
        else:
            raise ValueError("Unknown version or version currently not supported: %s" % version)
        if reload:
            module = importlib.reload(module)
    else:
        if validate is None:
            validate = True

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
