"""Utilities for dealing with Mods.dat.

.. warning::
    This module is intended to be used with
    :class:`PyPoE.game.formats.dat.RelationalReader`.

Documentation
===============================================================================

.. autofunction:: get_mod_translation_file
"""

__all__ = ["get_mod_translation_file"]


def get_mod_translation_file(mod, constants) -> str:
    """
    Returns the likely stat translation file for a given mod using
    mapped domains and generation types.

    Parameters
    ----------
    mod : DatRecord

    constants : poe1constants | poe2constants

    Returns
    -------
    str
        name of the stat translation file
    """
    domain = mod["Domain"]
    generation_type = mod["GenerationType"]
    mtmap = constants.MOD_TRANSLATION_MAP
    if domain in mtmap:
        if generation_type in mtmap[domain]:
            return mtmap[domain][generation_type]
        if "default" in mtmap[domain]:
            return mtmap[domain]["default"]
    return "stat_descriptions.csd"
