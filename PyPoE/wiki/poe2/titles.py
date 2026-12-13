"""PoE2Wiki title matching for local exports and snapshot lookups."""

NAMESPACES = {
    0: "",
    10: "Template",
    828: "Module",
    10000: "Buff",
    10002: "Passive Skill",
    10004: "Modifier",
    10006: "Monster",
    10008: "Stat",
    10010: "Skill",
    10012: "Area",
    10014: "Guide",
    10016: "Map",
    14: "Category",
    4: "Path of Exile 2 Wiki",
    12: "Help",
    8: "MediaWiki",
    274: "Widget",
    6: "File",
}
_PREFIX = {name.casefold(): ns for ns, name in NAMESPACES.items() if name}


def normalize_title(name: str) -> tuple[str, int]:
    """Return a display title and namespace ID without case-folding the page name."""
    name = " ".join(name.replace("_", " ").strip().lstrip(":").split())
    prefix, sep, rest = name.partition(":")
    ns = _PREFIX.get(prefix.casefold(), 0) if sep else 0
    if ns:
        name = rest.strip()
    name = name[:1].upper() + name[1:]
    return (f"{NAMESPACES[ns]}:{name}" if ns else name), ns
