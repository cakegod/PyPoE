"""Resource names shared by find, the draft guide and terminal navigation."""

# Stable search order when two resources contain the same name.
NAMES = {"gem": "Gem", "item": "Base item", "unique": "Unique item", "table": "Table"}
RESOURCES = {key: name + "s" for key, name in NAMES.items()}
ALL_RESOURCES = "All resources"

# The guided first draft starts with the included database, usable without a build.
DRAFT_EXAMPLES = {"unique": "Widowhail", "item": "Crude Bow", "gem": "Ice Nova"}
