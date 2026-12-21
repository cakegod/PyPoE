"""Resource names shared by find, the draft guide and terminal navigation."""

from pypoe.export.catalog import RESOURCES as CATALOG

# Stable search order when two resources contain the same name.
NAMES = {key: r.browse for key, r in CATALOG.items() if bool(r.browse)}
RESOURCES = {key: name + "s" for key, name in NAMES.items()}
ALL_RESOURCES = "All resources"

# The guided first draft starts with the included database, usable without a build.
DRAFT_EXAMPLES = {k: r.example for k, r in reversed(CATALOG.items()) if bool(r.example)}
