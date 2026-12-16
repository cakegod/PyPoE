"""Match and publish a complete release against a recorded baseline."""

import re
from datetime import UTC, datetime
from uuid import uuid4

TOPICS = {
    "gem": "gems",
    "item": "items",
    "mod": "mods",
    "implicit": "mods",
    "passive": "passives",
    "area": "areas",
    "ascendancy": "ascendancies",
    "unique": "uniques",
    "module": "modules",
    "todo": "todos",
    "data": "data",
}


def run_name(name: str) -> str:
    """A portable, single-use directory name below the selected build."""
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,79}", name) or re.fullmatch(
        r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", name, re.I
    ):
        raise ValueError("Choose a run name with letters, digits, hyphens or underscores.")
    return name


def new_run_name() -> str:
    return datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ-") + uuid4().hex[:8]
