"""Descriptive task directory, independent of Textual and CLI implementation imports.

A route can have several modes. A native preview does not imply support for
other inputs, downloads or even saving the same document. These descriptions
are not execution permissions: screens must use their own validated requests.
"""

from dataclasses import dataclass, replace
from enum import StrEnum


class Capability(StrEnum):
    """Pending means a planned screen, not an available action."""

    NATIVE = "Native"
    VALIDATED_FORM = "Validated form"
    CLI_ONLY = "CLI only"
    PENDING = "Pending"


class Effect(StrEnum):
    """What running this mode can do, including persistent caches and reports."""

    LOCAL_READ = "Local read"
    LOCAL_WRITE = "Local write"
    CDN = "Game CDN read + local write"
    REMOTE_READ = "Remote read"
    REMOTE_SAVE = "Remote read + local write"
    PUBLISH = "Publish wiki edits"
    PUBLISH_LOG = "Publish wiki edits + local logs"


@dataclass(frozen=True, slots=True)
class Mode:
    id: str
    scope: str
    effect: Effect
    capability: Capability = Capability.CLI_ONLY


@dataclass(frozen=True, slots=True)
class Task:
    route: tuple[str, ...]
    label: str
    purpose: str
    modes: tuple[Mode, ...]

    @property
    def id(self) -> str:
        """Stable across filtering, reordering and label changes."""
        return "-".join(self.route)

    @property
    def help_command(self) -> str:
        """Even for publishing tasks this only asks the CLI for help."""
        return "pypoe help " + " ".join(self.route)


# The page exporters share output rules. CLI argument choices, conflicts and
# defaults stay in the CLI; these are the distinctions that matter for browsing.
_PAGES = (
    Mode("print", "Print the selected records.", Effect.LOCAL_READ),
    Mode("save", "Save a file or separate drafts.", Effect.LOCAL_WRITE),
)
_WITH_ART = (*_PAGES, Mode("art", "Extract artwork to a new folder.", Effect.LOCAL_WRITE))
_GAME_NAMES = (
    Mode("search", "Search a local PoE 2 folder.", Effect.LOCAL_READ, Capability.VALIDATED_FORM),
)


TASKS = (
    Task(
        ("start",),
        "Guided draft",
        "Choose a PoE 2 unique, base item or gem step by step.",
        (
            Mode("print", "Print a unique or base item draft.", Effect.LOCAL_READ),
            Mode(
                "save",
                "Save a draft. Even printing a gem can update its cache.",
                Effect.LOCAL_WRITE,
            ),
            Mode("download", "Download missing game data after confirmation.", Effect.CDN),
        ),
    ),
    Task(
        ("unique", "find"),
        "Find unique items",
        "Search current PoE 2 names and aliases without a game install.",
        (
            Mode(
                "bundled",
                "Search the included unique item database.",
                Effect.LOCAL_READ,
                Capability.NATIVE,
            ),
            Mode("snapshot", "Search another local unique item database.", Effect.LOCAL_READ),
        ),
    ),
    Task(
        ("unique", "export"),
        "Export unique items",
        "Make wikitext drafts from a PoE 2 unique item database.",
        (
            Mode("draft", "Preview one bundled draft.", Effect.LOCAL_READ, Capability.NATIVE),
            Mode(
                "save",
                "Save one bundled draft from its preview.",
                Effect.LOCAL_WRITE,
                Capability.NATIVE,
            ),
            Mode("print", "Print other selections, databases or Lua.", Effect.LOCAL_READ),
            Mode("files", "Save other exports to a file or folder.", Effect.LOCAL_WRITE),
        ),
    ),
    Task(("item", "find"), "Find base items", "Look up base names and variants.", _GAME_NAMES),
    Task(
        ("item", "export"),
        "Export base items",
        "Select base items by name, ID, row or class.",
        _WITH_ART,
    ),
    Task(("gem", "find"), "Find gems", "Look up gem names and variants.", _GAME_NAMES),
    Task(
        ("gem", "inspect"),
        "Inspect a gem",
        "Read the source records for one PoE 2 gem.",
        (
            Mode("print", "Preview source JSON.", Effect.LOCAL_READ, Capability.VALIDATED_FORM),
            Mode("article", "Compare a local article with --article.", Effect.LOCAL_READ),
            Mode("save", "Save a review file.", Effect.LOCAL_WRITE),
        ),
    ),
    Task(
        ("gem", "export"),
        "Export a gem",
        "Make PoE 2 gem infoboxes for one name or ID.",
        (
            Mode("print", "Print with --data-dir.", Effect.LOCAL_READ, Capability.PENDING),
            Mode(
                "cache", "A cached build may save gem data even when printing.", Effect.LOCAL_WRITE
            ),
            Mode("save", "Save a draft; the gem cache may also change.", Effect.LOCAL_WRITE),
        ),
    ),
    Task(
        ("gem", "package"),
        "Package a gem",
        "Save PoE 2 infoboxes, artwork and a manifest in a new folder.",
        (
            Mode("local", "Use local artwork only.", Effect.LOCAL_WRITE),
            Mode("download", "Fetch missing artwork with --allow-download.", Effect.CDN),
        ),
    ),
    Task(
        ("gem", "check"),
        "Check all gems",
        "Audit PoE 2 gems and optionally compare an earlier report.",
        (
            Mode("print", "Print with --data-dir.", Effect.LOCAL_READ),
            Mode("cache", "Checking a cached build may update its gem cache.", Effect.LOCAL_WRITE),
            Mode("save", "Save a report; the gem cache may also change.", Effect.LOCAL_WRITE),
        ),
    ),
    Task(
        ("table", "find"),
        "Find tables",
        "Search bundled schema names, not installed files.",
        (
            Mode("schema", "Browse default layouts.", Effect.LOCAL_READ, Capability.NATIVE),
            Mode("patch", "Choose a specific PoE 2 build.", Effect.LOCAL_READ),
        ),
    ),
    Task(
        ("table", "export"),
        "Export tables",
        "Read local DAT records from either game.",
        (
            Mode("rows", "Inspect one small table.", Effect.LOCAL_READ, Capability.NATIVE),
            Mode("print", "Print complete JSON for one or more tables.", Effect.LOCAL_READ),
            Mode(
                "save",
                "Save compact JSON after a full, nonempty preview.",
                Effect.LOCAL_WRITE,
                Capability.NATIVE,
            ),
            Mode("json", "Save other JSON exports to a new file.", Effect.LOCAL_WRITE),
            Mode("parquet", "Write Parquet files with PyArrow.", Effect.LOCAL_WRITE),
        ),
    ),
    Task(
        ("table", "catalog"),
        "Export the wiki table catalog",
        "Build Lua game tables and a readability report from a local PoE 2 build.",
        (Mode("save", "Save the catalog to a new directory.", Effect.LOCAL_WRITE),),
    ),
    Task(("skill", "export"), "Export skills", "Select skills and granted effects.", _WITH_ART),
    Task(("mod", "export"), "Export modifiers", "Select modifiers by domain or type.", _PAGES),
    Task(
        ("passive", "export"), "Export passives", "Select passive or alternate skills.", _WITH_ART
    ),
    Task(("area", "export"), "Export areas", "Select areas by name, ID or row.", _PAGES),
    Task(("monster", "export"), "Export monsters", "Select monsters by name, ID or row.", _PAGES),
    Task(("ascendancy", "export"), "Export ascendancies", "Select PoE 2 classes.", _WITH_ART),
    Task(("mastery", "export"), "Export masteries", "Select PoE 1 passive masteries.", _WITH_ART),
    Task(("incursion", "export"), "Export incursion rooms", "Select PoE 1 rooms.", _WITH_ART),
    Task(("map", "export"), "Export maps", "Select PoE 1 maps, series or atlas nodes.", _WITH_ART),
    Task(("module", "export"), "Export Lua modules", "Make a named wiki data module.", _WITH_ART),
    Task(
        ("batch", "export"),
        "Export a batch",
        "Render the PoE 2 release suite offline.",
        (
            Mode("summary", "Print totals and failures.", Effect.LOCAL_READ),
            Mode("save", "Write pages and a manifest to a folder.", Effect.LOCAL_WRITE),
        ),
    ),
    Task(
        ("build", "verify"),
        "Verify a build",
        "Check a game cache for missing or damaged files.",
        (
            Mode(
                "verify",
                "Check a local cache against its manifest.",
                Effect.LOCAL_READ,
                Capability.VALIDATED_FORM,
            ),
        ),
    ),
    Task(
        ("build", "download"),
        "Download game data",
        "Get a game build or the bundles for selected tables.",
        (Mode("download", "Download or replace files in the local cache.", Effect.CDN),),
    ),
    Task(
        ("schema", "generate"),
        "Generate a schema",
        "Turn a JSON schema into a Python module.",
        (
            Mode("print", "Print from a local file.", Effect.LOCAL_READ),
            Mode("save", "Save from a local file.", Effect.LOCAL_WRITE),
            Mode("remote", "Print from an HTTP(S) URL or --upstream.", Effect.REMOTE_READ),
            Mode("remote-save", "Save from an HTTP(S) URL or --upstream.", Effect.REMOTE_SAVE),
        ),
    ),
    Task(
        ("wiki", "audit"),
        "Audit wiki pages",
        "Find missing fields, requested pages and editor notes.",
        (
            Mode("snapshot", "Save reports from an offline wiki copy.", Effect.LOCAL_WRITE),
            Mode("live", "Read live pages and save reports and a cache.", Effect.REMOTE_SAVE),
        ),
    ),
    Task(
        ("wiki", "login"),
        "Manage publishing login",
        "Manage the interactive CLI's saved Bot Password separately from the TUI login.",
        (
            Mode("save", "Verify online and save in the OS keyring.", Effect.REMOTE_SAVE),
            Mode("forget", "Delete from the OS keyring with --forget.", Effect.LOCAL_WRITE),
        ),
    ),
    Task(
        ("wiki", "preview"),
        "Preview item edits",
        "Compare existing live wiki articles with a local build.",
        (
            Mode("diff", "Show differences without editing.", Effect.REMOTE_READ),
            Mode("plan", "Save a new review plan without editing.", Effect.REMOTE_SAVE),
            Mode("download", "Include missing game bundles for artwork.", Effect.CDN),
        ),
    ),
    Task(
        ("wiki", "assets"),
        "Check wiki artwork",
        "Compare client images with live wiki files. Also available in Wiki → Check artwork.",
        (
            Mode("plan", "Save PNGs and a checked plan without editing.", Effect.REMOTE_SAVE),
            Mode("download", "Include missing game bundles with --allow-download.", Effect.CDN),
        ),
    ),
    Task(
        ("wiki", "upload-assets"),
        "Upload reviewed artwork",
        "Publish missing PNGs from a reviewed folder. Also available in Wiki → Check artwork.",
        (Mode("publish", "Upload files without replacing existing artwork.", Effect.PUBLISH),),
    ),
    Task(
        ("wiki", "apply"),
        "Apply an item plan",
        "Recheck the reviewed plan against current revisions.",
        (Mode("publish", "Can edit existing live wiki articles.", Effect.PUBLISH),),
    ),
    Task(
        ("site", "export"),
        "Export the wiki kit",
        "Save templates, Lua readers and CSS in installation order.",
        (
            Mode("local", "Extract the included files.", Effect.LOCAL_WRITE),
            Mode("live", "Include comparisons with live wiki pages.", Effect.REMOTE_SAVE),
        ),
    ),
    Task(
        ("release", "preview"),
        "Preview a release",
        "Save comparison reports, not an approval plan.",
        (
            Mode("snapshot", "Compare with an offline wiki copy.", Effect.LOCAL_WRITE),
            Mode(
                "live",
                "Compare live pages. Editor to-do scans also update the shared wiki cache.",
                Effect.REMOTE_SAVE,
            ),
        ),
    ),
    Task(
        ("release", "publish"),
        "Publish a release",
        "Compare live pages again, not from a saved preview.",
        (Mode("publish", "Can create or edit wiki pages and save logs.", Effect.PUBLISH_LOG),),
    ),
    Task(
        ("config", "show"),
        "Show preferences",
        "See the profile path and saved or default settings.",
        (Mode("show", "Read the local profile.", Effect.LOCAL_READ, Capability.PENDING),),
    ),
    Task(
        ("config", "get"),
        "Read a preference",
        "Look up one setting such as the game language.",
        (Mode("get", "Read one local value.", Effect.LOCAL_READ, Capability.PENDING),),
    ),
    Task(
        ("config", "set"),
        "Set a preference",
        "Change the language, game folder or distributor.",
        (Mode("save", "Update the local profile.", Effect.LOCAL_WRITE),),
    ),
    Task(
        ("config", "unset"),
        "Reset a preference",
        "Restore the default for one setting.",
        (Mode("reset", "Remove a saved value from the local profile.", Effect.LOCAL_WRITE),),
    ),
)


def find_tasks(query: str = "") -> tuple[Task, ...]:
    """Keep only matching modes. Rank exact labels first, then use menu order."""
    words = query.casefold().split()
    if not words:
        return TASKS

    # A pasted route is unambiguous: "item find" should not match "Find unique items".
    route = tuple(words)
    if route[:2] == ("pypoe", "help"):
        route = route[2:]
    elif route[0] == "pypoe":
        route = route[1:]
    for task in TASKS:
        if route == task.route:
            return (task,)

    matches = []
    for task in TASKS:
        # A query such as "Parquet" must not offer to open the JSON viewer.
        heading = f"{task.help_command} {task.label} {task.purpose}".casefold()
        extra = [word for word in words if word not in heading]
        if not extra:
            matches.append(task)
            continue
        modes = []
        for mode in task.modes:
            text = f"{mode.scope} {mode.capability} {mode.effect}".casefold()
            if all(word in text for word in extra):
                modes.append(mode)
        if modes:
            matches.append(replace(task, modes=tuple(modes)))

    exact = " ".join(words)
    return tuple(sorted(matches, key=lambda task: task.label.casefold() != exact))
