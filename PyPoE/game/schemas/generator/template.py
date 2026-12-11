# template for data/stable.py
"""
Description
===============================================================================

Contains the specification for the stable version of the game.
This file is generated automatically based on
https://github.com/poe-tool-dev/dat-schema. Do not modify it manually.

Please see the following for more details:
    :py:mod:`PyPoE.game.schemas.fields`
        Information about the Field classes
    :py:mod:`PyPoE.game.schemas`
        Specification loader
    :py:mod:`PyPoE.game.schemas.generator`
        Automatic generation

Agreement
===============================================================================

See PyPoE/LICENSE
"""

# flake8: noqa

from PyPoE.game.schemas.fields import Field, TableSpec, Specification, VirtualField


__all__ = [
    "specification",
]

specification = Specification(
    0,  # <version>
    {
        # <specification>
    },
)
