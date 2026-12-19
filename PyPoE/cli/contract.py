"""Typed, shell-independent requests for PyPoE commands.

Building a request does not read settings, access a snapshot, or run the task.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from PyPoE.export.catalog import (
    ARTWORK_TOPICS,
    MAP_KINDS,
    MODULES,
    RESOURCES,
    SERIES_TOPICS,
    comparisons,
)
from PyPoE.game.source.builds import PatchVersion
from PyPoE.support.names import is_local_label, is_local_literal

__all__ = ["is_local_label", "is_local_literal"]


def _options(**values: str | Path | int | tuple[str | Path, ...] | None) -> tuple[str, ...]:
    """Keep repeated options ordered and dash-prefixed values literal.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    args = []
    for key, value in values.items():
        flag = "--" + key.replace("_", "-")
        if value is None or value is False:
            continue
        if value is True:
            args.append(flag)
            continue
        for item in value if isinstance(value, tuple) else (value,):
            text = str(item)
            if "\0" in text:
                msg = "Command arguments cannot contain NUL."
                raise ValueError(msg)
            if text.startswith("-"):
                args.append(f"{flag}={text}")
            else:
                args.extend((flag, text))
    return tuple(args)


def _operand(value: str) -> tuple[str, ...]:
    if not value:
        return ()
    return ("--", value) if value.startswith("-") else (value,)


def validate_unique_name(name: str) -> None:
    if not name.strip():
        msg = "Choose one unique name to export."
        raise ValueError(msg)


@dataclass(frozen=True, slots=True)
class UniqueInvocation:
    """One unique lookup or single-draft export. None means bundled / stdout."""

    action: Literal["find", "export"]
    operand: str
    snapshot: Path | None = None
    output: Path | None = None

    def __post_init__(self) -> None:
        if self.output == Path("-"):
            object.__setattr__(self, "output", None)
        if self.action == "find":
            if self.output is not None:
                msg = "A unique search prints names to stdout."
                raise ValueError(msg)
        elif self.action == "export":
            validate_unique_name(self.operand)
        else:
            msg = "Expected a unique search or export."
            raise ValueError(msg)
        if any("\x00" in str(value) for value in (self.operand, self.snapshot, self.output)):
            msg = "Command arguments cannot contain NUL."
            raise ValueError(msg)

    @property
    def argv(self) -> tuple[str, ...]:
        """Canonical arguments without an executable or any shell quoting."""
        return (
            "unique",
            self.action,
            *_options(unique_snapshot=self.snapshot, output=self.output),
            *_operand(self.operand),
        )


def unique_find(query: str, *, snapshot: Path | None = None) -> UniqueInvocation:
    """An empty query lists canonical names, not aliases.

    Returns:
        The computed value.
    """
    return UniqueInvocation("find", query, snapshot)


def unique_export(
    name: str, *, snapshot: Path | None = None, output: Path | None = None
) -> UniqueInvocation:
    """Export one exact unique name; a dash and an omitted output both print.

    Returns:
        The computed value.
    """
    return UniqueInvocation("export", name, snapshot, output)


@dataclass(frozen=True, slots=True)
class TableInvocation:
    """One local schema lookup or a single-table JSON export."""

    argv: tuple[str, ...]

    def __post_init__(self) -> None:
        if any("\x00" in token for token in self.argv):
            msg = "Command arguments cannot contain NUL."
            raise ValueError(msg)


def _game(game: int) -> None:
    if type(game) is not int or game not in {1, 2}:
        msg = "Choose game 1 or 2."
        raise ValueError(msg)


def _exact_patch(patch: str | None) -> None:
    if not isinstance(patch, str):
        msg = "Choose an exact patch."
        raise ValueError(msg)
    if not PatchVersion(patch).value:
        msg = "Choose an exact patch."
        raise ValueError(msg)


def _absolute(path: Path, label: str) -> Path:
    try:
        return path.expanduser().absolute()
    except (OSError, RuntimeError) as exc:
        msg = f"Could not resolve the {label}. Use an absolute path."
        raise ValueError(msg) from exc


def local_path(value: str | Path, label: str) -> Path:
    text = str(value) if isinstance(value, (str, Path)) else ""
    if (
        not text.strip()
        or "://" in text
        or text.replace("\\", "/").startswith("//")
        or not is_local_literal(text)
        or text == "-"
    ):
        msg = f"Choose a local {label}."
        raise ValueError(msg)
    return _absolute(Path(value), label)


@dataclass(frozen=True, slots=True)
class BulkExport:
    argv: tuple[str, ...]
    directory: Path
    report: Path | None = None


def _draft_command(topic: str, game: int) -> str:
    # PoE 1 projects gems through the item exporter, including transfigured variants.
    return "item" if game == 1 and topic == "gem" else topic


def bulk_formats(topic: str, game: int) -> tuple[str, ...]:
    """The first format is the editor default. No choices means no export.

    Returns:
        The computed value.
    """
    _game(game)
    resource = RESOURCES.get(_draft_command(topic, game))
    if not resource or game not in resource.games:
        return ()
    if not resource.builder and topic not in {"gem", "module", "data", *MAP_KINDS}:
        return ()
    return resource.formats


def module_names(game: int) -> tuple[str, ...]:
    _game(game)
    return tuple(sorted(MODULES[game]))


def bulk_export(
    topic: str,
    *,
    game: int,
    patch: str | None,
    data_dir: str | Path | None,
    output_dir: str | Path,
    language: str,
    format: str = "wikitext",
    module: str | None = None,
    series_id: str | None = None,
    alternate: bool = False,
    config: str | Path | None = None,
) -> BulkExport:
    """Save local drafts independently of a wiki comparison.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    from PyPoE.support.settings import validate

    formats = bulk_formats(topic, game)
    if not formats:
        msg = f"No bulk export for {topic} in PoE {game}."
        raise ValueError(msg)
    if format not in formats:
        msg = f"Choose a supported {topic} format: {', '.join(formats)}."
        raise ValueError(msg)
    if alternate and topic != "passive":
        msg = "Only passive skills have an alternate tree."
        raise ValueError(msg)
    if topic == "module" and module not in module_names(game):
        msg = f"Choose a Lua module available for PoE {game}."
        raise ValueError(msg)
    if topic != "module" and module is not None:
        msg = "Only a module export accepts a module name."
        raise ValueError(msg)
    if series_id is not None and (topic not in SERIES_TOPICS or not series_id.strip()):
        msg = "Choose a map series ID with maps or atlas nodes."
        raise ValueError(msg)
    command = _draft_command(topic, game)
    resource = RESOURCES[command]
    folder = local_path(output_dir, "output directory")
    if topic == "unique":
        args = _options(all=True, format=format, output_dir=folder)
        return BulkExport(("unique", "export", "--offline", *args), folder)
    if game == 2 or patch is not None:
        _exact_patch(patch)
    if data_dir is None:
        msg = "Choose a local game directory."
        raise ValueError(msg)
    root = local_path(data_dir, "game directory")
    if topic == "data":
        args = _options(patch=patch, data_dir=root, output_dir=folder)
        return BulkExport(("table", "catalog", "--offline", *args), folder, folder / "tables.json")
    classes = ()
    if game == 1 and topic == "gem":
        from PyPoE.wiki.poe1 import GEM_CLASSES

        classes = tuple(GEM_CLASSES)
    kind = MAP_KINDS.get(topic) if topic != "map" else None
    args = _options(
        all=not (module or classes or kind),
        class_id=classes,
        kind=kind,
        alternate=alternate,
        series_id=series_id,
        config=local_path(config, "profile") if config is not None else None,
        exclude_gems=game == 1 and topic == "item",
        game=game if len(resource.games) > 1 and command != "gem" else None,
        format=format if len(formats) > 1 else None,
        patch=patch if game == 2 else None,
        data_dir=root,
        language=validate("language", language) if game == 2 and resource.language else None,
        output_dir=folder,
    )
    argv = ("map" if kind else command, "export", "--offline", *args, *_operand(module or ""))
    return BulkExport(argv, folder, folder / "gems.json" if command == "gem" else None)


@dataclass(frozen=True, slots=True)
class ReleasePreview:
    """An exact report location, known before the command starts."""

    argv: tuple[str, ...]
    directory: Path
    topic: str
    patch: str
    data_dir: Path
    live: bool
    create: bool
    game: int = 2

    @property
    def report(self) -> Path:
        return self.directory / "report.json"


@dataclass(frozen=True, slots=True)
class ReleasePublication:
    """The supervisor can check the approval without interpreting command-line flags."""

    approval: Path
    digest: str
    limit: int
    directory: Path
    game: int

    @property
    def report(self) -> Path:
        return self.directory / "report.json"

    @property
    def argv(self) -> tuple[str, ...]:
        args = _options(
            sha256=self.digest, limit=self.limit, run_id=self.directory.name, no_input=True
        )
        return ("wiki", "publish", str(self.approval), *args)


def release_publish(
    preview: ReleasePreview, *, approval: str | Path, digest: str, limit: int, create: bool
) -> ReleasePublication:
    from PyPoE.wiki.release import new_run_name, review_digest
    from PyPoE.wiki.release.selection import WRITE_TOPICS

    if not preview.live or comparisons(preview.game).get(preview.topic) not in WRITE_TOPICS:
        msg = "Choose a live comparison before publishing."
        raise ValueError(msg)
    if type(create) is not bool or (create and not preview.create):
        msg = "New pages require a comparison with creation enabled."
        raise ValueError(msg)
    if type(limit) is not int or limit < 1:
        msg = "Choose a positive edit limit."
        raise ValueError(msg)
    path = local_path(approval, "approval file")
    if path.parent != preview.directory:
        msg = "Choose the approval from this comparison."
        raise ValueError(msg)
    return ReleasePublication(
        path, review_digest(digest), limit, preview.directory.parent / new_run_name(), preview.game
    )


# Repeated CLI options have singular names. Both directions use the same mapping.
COMPARISON_FLAGS = (
    "series_id",
    "discovery",
    "seed_dump",
    "allow_download",
    "login_reader",
    "check_existing",
    "marks",
    "create",
)
COMPARISON_LISTS = {
    "topics": "topic",
    "modules": "module",
    "titles": "page",
    "fields": "field",
    "drafts": "draft",
    "mappings": "mapping",
}


def release_preview(
    topic: str,
    *,
    patch: str,
    data_dir: str | Path,
    state_dir: str | Path,
    snapshot: str | Path | None = None,
    live: bool = False,
    login_reader: bool = False,
    discovery: str | None = None,
    seed_dump: str | Path | None = None,
    game: int = 2,
    create: bool = False,
    reviewed: str | Path | None = None,
    reviewed_sha256: str | None = None,
    cache_file: str | Path | None = None,
    allow_download: bool = False,
    titles: tuple[str, ...] = (),
    fields: tuple[str, ...] = (),
    modules: tuple[str, ...] = (),
    series_id: str | None = None,
    drafts: tuple[Path, ...] = (),
    mappings: tuple[Path, ...] = (),
) -> ReleasePreview:
    """Compare one topic against a snapshot or an explicitly requested live read.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    from PyPoE.wiki.release import Comparison, new_run_name
    from PyPoE.wiki.sites import SITES

    _game(game)
    if not isinstance(topic, str):
        msg = "Choose one release topic."
        raise ValueError(msg)
    _exact_patch(patch)
    if type(live) is not bool or live == (snapshot is not None):
        msg = "Choose a wiki snapshot or explicitly request a live comparison."
        raise ValueError(msg)
    if cache_file is not None and not live:
        msg = "Choose a live comparison to use a wiki revision cache."
        raise ValueError(msg)
    if not all(isinstance(group, tuple) for group in (titles, fields, modules, drafts, mappings)):
        msg = "Choose separate values for repeated options."
        raise ValueError(msg)
    root = local_path(data_dir, "game directory")
    state = local_path(state_dir, "state directory")
    name = new_run_name()
    selection = Comparison(
        game=game,
        topics=(topic,),
        modules=modules,
        series_id=series_id,
        snapshot=local_path(snapshot, "wiki snapshot") if snapshot is not None else None,
        login_reader=login_reader,
        discovery=discovery,
        allow_download=allow_download,
        seed_dump=local_path(seed_dump, "wiki XML dump") if seed_dump is not None else None,
        titles=titles,
        fields=fields,
        drafts=tuple(local_path(path, "draft") for path in drafts),
        mappings=tuple(local_path(path, "image mapping") for path in mappings),
        check_existing=live
        and (topic == "artwork" or comparisons(game).get(topic) in ARTWORK_TOPICS[game]),
        create=create,
        marks=local_path(reviewed, "saved review file") if reviewed is not None else None,
        marks_digest=reviewed_sha256,
    )
    _targets, _scope = selection.targets()
    args = _options(
        live=live,
        offline=not live,
        wiki_snapshot=selection.snapshot,
        game=game,
        patch=patch,
        data_dir=root,
        state_dir=state,
        run_id=name,
        cache_file=local_path(cache_file, "wiki revision cache")
        if cache_file is not None
        else None,
        **{flag: getattr(selection, field) for field, flag in COMPARISON_LISTS.items()},
        **{key: getattr(selection, key) for key in COMPARISON_FLAGS},
        marks_sha256=selection.marks_digest,
    )
    return ReleasePreview(
        ("wiki", "compare", *args),
        SITES[game].state(state) / patch / name,
        topic,
        patch,
        root,
        live,
        create,
        game,
    )


def release_verify(directory: Path, *, login_reader: bool = False) -> tuple[tuple[str, ...], Path]:
    """Read the recorded publication and save a separate verification report.

    Returns:
        The computed value.
    """
    from PyPoE.wiki.release import new_run_name

    run = local_path(directory, "publication directory")
    name = new_run_name()
    argv = ("wiki", "verify", str(run), *_options(run_id=name, login_reader=login_reader))
    return argv, run.parent / name


@dataclass(frozen=True, slots=True)
class BuildVerification:
    """One read-only build check, independent of the child process's cwd."""

    game: int
    patch: str
    cache_dir: Path
    tables: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _game(self.game)
        _exact_patch(self.patch)
        if not isinstance(self.cache_dir, Path) or not str(self.cache_dir).strip():
            msg = "Choose a local cache parent."
            raise ValueError(msg)
        parent = _absolute(self.cache_dir, "cache parent")
        if not str(parent).isprintable():
            msg = "Choose a cache parent without control characters."
            raise ValueError(msg)
        object.__setattr__(self, "cache_dir", parent)
        if not isinstance(self.tables, tuple) or any(
            not isinstance(name, str) or not name.strip() or not name.isprintable()
            for name in self.tables
        ):
            msg = "Give each table name as a separate non-blank value."
            raise ValueError(msg)

    @property
    def argv(self) -> tuple[str, ...]:
        args = _options(
            game=self.game, patch=self.patch, cache_dir=self.cache_dir, table=self.tables
        )
        return ("build", "verify", "--offline", *args)


def build_verify(
    *, game: int, patch: str, cache_dir: str | Path, tables: tuple[str, ...] = ()
) -> BuildVerification:
    """Check CACHE_DIR/PATCH. Omit table filters to verify the whole build.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    if isinstance(cache_dir, str):
        # Path("") would silently turn a blank form field into the current directory.
        if not cache_dir.strip() or "://" in cache_dir:
            msg = "Choose a local cache parent."
            raise ValueError(msg)
        cache_dir = Path(cache_dir)
    return BuildVerification(game, patch, cache_dir, tables)


@dataclass(frozen=True, slots=True)
class LocalRequest:
    """One explicit offline PoE 2 source and its canonical command."""

    data_dir: Path
    language: str
    patch: str | None
    argv: tuple[str, ...]
    metadata_id: str | None = None


def local_request(
    resource: Literal["item", "gem"],
    action: Literal["find", "inspect", "export"],
    name: str | None,
    data_dir: str | Path,
    language: str,
    patch: str | None,
    *,
    metadata_id: str | None = None,
    effect: str | None = None,
    output: Path | None = None,
) -> LocalRequest:
    from PyPoE.support.settings import validate

    if resource not in {"item", "gem"} or action not in {"find", "inspect", "export"}:
        msg = "Choose a local base item or gem operation."
        raise ValueError(msg)
    if action == "inspect" and resource != "gem":
        msg = "Only gems support source inspection."
        raise ValueError(msg)
    if action == "find" and (metadata_id is not None or output is not None):
        msg = "A local search accepts a query and prints names to stdout."
        raise ValueError(msg)
    if effect is not None and (
        (resource, action) != ("gem", "export")
        or not isinstance(effect, str)
        or not effect.strip()
        or not effect.isprintable()
    ):
        msg = "Give a non-blank granted-effect ID or omit the effect filter."
        raise ValueError(msg)
    value = name if action == "find" else selector(resource, name, metadata_id)
    valid_operand = str.isprintable if metadata_id else is_local_literal
    if (
        not isinstance(value, str)
        or not valid_operand(value)
        or not is_local_literal(str(data_dir))
    ):
        msg = "Names and directories cannot contain control characters."
        raise ValueError(msg)
    root = local_path(data_dir, "data directory")
    language = validate("language", language)
    if patch is not None:
        _exact_patch(patch)
    item = resource == "item" and action == "export"
    args = _options(
        data_dir=root,
        language=language,
        patch=patch,
        game=2 if item else None,
        format="wikitext" if item else None,
        effect=effect,
        output=output,
        id=metadata_id,
    )
    argv = (resource, action, "--offline", *args, *_operand("" if metadata_id else value))
    return LocalRequest(root, language, patch, argv, metadata_id)


def item_find(
    query: str, *, data_dir: str | Path, language: str, patch: str | None = None
) -> LocalRequest:
    return local_request("item", "find", query, data_dir, language, patch)


def gem_find(
    query: str, *, data_dir: str | Path, language: str, patch: str | None = None
) -> LocalRequest:
    return local_request("gem", "find", query, data_dir, language, patch)


def selector(kind: str, name: str | None, metadata_id: str | None) -> str:
    """The local forms accept one exact name or an explicit metadata ID.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    if name is None and metadata_id is not None:
        if (
            not isinstance(metadata_id, str)
            or not metadata_id.startswith("Metadata/")
            or not metadata_id.removeprefix("Metadata/").strip()
        ):
            msg = "--id needs the exact Metadata/... identifier."
            raise ValueError(msg)
        return metadata_id
    if (
        metadata_id is not None
        or not isinstance(name, str)
        or not name.strip()
        or name.casefold().startswith("metadata/")
    ):
        msg = f"Give one {kind} name or use --id Metadata/… for an exact game ID."
        raise ValueError(msg)
    return name


def gem_inspect(
    name: str | None = None,
    *,
    gem_id: str | None = None,
    data_dir: str | Path,
    language: str,
    patch: str | None = None,
) -> LocalRequest:
    """Request source JSON on stdout; the CLI still requires a pinned local index.

    Returns:
        The computed value.
    """
    return local_request("gem", "inspect", name, data_dir, language, patch, metadata_id=gem_id)


def item_export(
    name: str | None = None,
    *,
    item_id: str | None = None,
    output: Path | None = None,
    data_dir: str | Path,
    language: str,
    patch: str | None = None,
) -> LocalRequest:
    """Print or save one PoE 2 base-item draft without exporting images.

    Returns:
        The computed value.
    """
    return local_request(
        "item", "export", name, data_dir, language, patch, metadata_id=item_id, output=output
    )


def gem_export(
    name: str | None = None,
    *,
    gem_id: str | None = None,
    effect: str | None = None,
    output: Path | None = None,
    data_dir: str | Path,
    language: str,
    patch: str | None = None,
) -> LocalRequest:
    """Print or save matching PoE 2 variants, optionally narrowed to a granted-effect ID.

    Returns:
        The computed value.
    """
    return local_request(
        "gem",
        "export",
        name,
        data_dir,
        language,
        patch,
        metadata_id=gem_id,
        effect=effect,
        output=output,
    )


def _table_patch(game: int, patch: str | None, error: str) -> str | None:
    if patch is None:
        return None
    if game != 2:
        raise ValueError(error)
    return PatchVersion(patch).value


def table_find(query: str, *, game: int, patch: str | None = None) -> TableInvocation:
    """Look up bundled schema labels, not the contents of a game installation.

    Returns:
        The computed value.
    """
    layout = _table_patch(game, patch, "Table names vary by patch only for PoE 2.")
    _game(game)
    return TableInvocation(
        ("table", "find", *_options(game=str(game), patch=layout), *_operand(query))
    )


def table_export(
    name: str,
    *,
    game: int,
    data_dir: Path,
    language: str,
    compact: bool = False,
    objects: bool = False,
    patch: str | None = None,
    output: Path | None = None,
) -> TableInvocation:
    """Request JSON for exactly one table without consulting saved preferences.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised when the operation cannot complete.
    """
    if not name.strip() or not language.strip():
        msg = "Choose one table and a language."
        raise ValueError(msg)
    _game(game)
    args = _options(
        game=str(game),
        format="json",
        data_dir=data_dir,
        language=language,
        patch=_table_patch(game, patch, "An explicit layout requires PoE 2."),
        compact=compact,
        objects=objects,
        output=None if output == Path("-") else output,
    )
    return TableInvocation(("table", "export", *args, *_operand(name)))
