"""Select stat translations for Mods.dat records from a RelationalReader."""

__all__ = ["get_mod_translation_file"]


def get_mod_translation_file(mod, constants) -> str:
    """Match names because client builds assign different numbers to the same domain."""
    domain = getattr(mod["Domain"], "name", None)
    if (
        domain == "DEEPWATER_CHART"
        and mod["GenerationType"] == constants.MOD_GENERATION_TYPE.DEEPWATER_VOYAGE_PLANNER
    ):
        return "deepwater_implicit_stat_descriptions.csd"
    return constants.MOD_TRANSLATION_MAP.get(domain, "stat_descriptions.csd")
