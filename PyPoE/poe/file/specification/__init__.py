"""
Overview
===============================================================================

+----------+------------------------------------------------------------------+
| Path     | PyPoE/poe/file/specification/__init__.py                         |
+----------+------------------------------------------------------------------+
| Version  | 1.0.0a0                                                          |
+----------+------------------------------------------------------------------+
| Revision | $Id$                  |
+----------+------------------------------------------------------------------+
| Author   | Omega_K2                                                         |
+----------+------------------------------------------------------------------+

.. autofunction:: load
"""

# =============================================================================
# Imports
# =============================================================================

# Python
import importlib
from runpy import run_path

# self
from PyPoE.poe import constants

# 3rd-party


# =============================================================================
# Globals
# =============================================================================

__all__ = ["load"]

# =============================================================================
# Globals
# =============================================================================


def load(path=None, version=constants.VERSION.DEFAULT, reload=False, validate=None):
    """
    Loads a specification from a python module that can be used for the dat
    files.
    The file must implement the classes from
    :py:mod:`PyPoE.poe.file.specification.fields` and expose the specification
    with a variable "specification" for this to work properly.

    Bundled specifications use Python's import cache. A custom file is evaluated
    in a fresh namespace on each call, independent of other files with the same name.

    Parameters
    ----------
    path :  str
        If specified, read the specified python module as specification
    version : constants.VERSION
        Version of the game to load the specification for; only works if
        path is not specified.
    reload : bool
        Whether to reload the specified specification.
    validate : bool or None
        Whether additional validation will be run on the Specification.
        By default (None), this will only occur when custom specifications are
        loaded and not when default specifications are loaded.

    Returns
    -------
    :class:`PyPoE.poe.file.specification.fields.Specification`
        The requested table definitions.


    Raises
    ------
    ValueError
        if version passed is not valid
    SpecificationError
        if validation is enabled and any issues occur
    """
    if validate is None:
        validate = path is not None
    if path is not None:
        specification = run_path(str(path))["specification"]
    else:
        if version in (
            constants.VERSION.STABLE,
            constants.VERSION.BETA,
            constants.VERSION.ALPHA,
            constants.VERSION.GENERATED,
            constants.VERSION.POE2,
        ):
            module = importlib.import_module(
                "PyPoE.poe.file.specification.data.%s" % version.name.lower()
            )
        else:
            raise ValueError("Unknown version or version currently not supported: %s" % version)
        if reload:
            importlib.reload(module)
        specification = module.specification

    if validate:
        specification.validate()

    return specification
