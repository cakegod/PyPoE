# PyPoE

PyPoE reads Path of Exile game data for wiki editors and developers.

## Language

**Game**:
Path of Exile 1 or Path of Exile 2.
_Avoid_: Sequel, version.

**Game build**:
A specific release of a **Game** and the game data belonging to that release.
_Avoid_: Schema version.

**Game data source**:
The origin of the data used for an **Item lookup** or **Wikitext export**: a local installation, a download located through the **Patch service**, or data retained from an earlier download.

**Schema**:
The description of how to interpret a **Game**'s data tables. A **Game build** may change the table layout and require a different **Schema**.

**Patch service**:
The game publisher's service that locates downloadable data for a **Game**.

**Item lookup**:
A read-only request for an item from a **Game**'s data.

**Base item**:
An item type with its own name and properties in game data, distinct from an individual rolled item or a **Named unique** that uses it.

**Named unique**:
An item with a unique identity and definition distinct from its **Base item**.

**Granted skill**:
A skill supplied by an item or passive. An inherent skill belongs to the **Base item**; a **Named unique** can grant its own skill.

**Export manifest**:
The record of which game data an export used, which records it covered, and which records it could not export.

**Wikitext export**:
Wiki markup produced from game data for review, copying, or saving.
_Avoid_: Publishing.

**Wiki publishing**:
Applying edits to a live wiki.
