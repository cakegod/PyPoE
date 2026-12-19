"""Shared PoE 2 gem names and item classes."""

GEM_CLASSES = frozenset({"Active Skill Gem", "Meta Skill Gem", "Support Skill Gem"})
UNCUT_GEM_CLASSES = frozenset(
    {"UncutSkillGemStackable", "UncutSupportGemStackable", "UncutReservationGemStackable"}
)
GEM_ITEM_CLASSES = GEM_CLASSES | UNCUT_GEM_CLASSES


def gem_name(name: str) -> str:
    """A bound monster fills the suffix at runtime. An unbound gem has no such name.

    Returns:
        The computed value.
    """
    return name.rstrip().removesuffix(": {0}")
