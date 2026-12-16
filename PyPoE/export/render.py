"""Render once at the record boundary. A failed record cannot become an edit."""

from collections.abc import Iterable, Mapping, Sequence
from types import MappingProxyType

from PyPoE.export.catalog import RESOURCES
from PyPoE.export.draft import Draft, ItemKey
from PyPoE.export.options import BuilderOptions
from PyPoE.wiki.lua_tokens import format_template_module
from PyPoE.wiki.wikitext import format_template


def render(game: int, kind: str, fields: Mapping[str, object], format: str) -> str:
    if format == "module":
        return format_template_module(fields)
    if format != "template":
        raise ValueError(f'Unknown output format "{format}"')
    resource = RESOURCES[kind]
    if game == 2 and resource.template == "Item":
        from PyPoE.wiki.poe2.item_infobox import format_item_infobox

        return format_item_infobox(fields)
    return format_template(fields, resource.template, resource.indent[game - 1])


class ExporterResult(list[Draft]):
    def __init__(self, pages: Iterable[Draft] = ()) -> None:
        super().__init__(pages)
        self.skipped: list[tuple[str, str]] = []
        self.failures: list[tuple[str, str]] = []

    def add_template(
        self,
        game: int,
        kind: str,
        fields: Mapping[str, object],
        options: BuilderOptions,
        *,
        title: str,
        out_file: str,
        alternatives: Sequence[str] = (),
        internal_name: str | None = None,
        match_only: bool = False,
        local_only: str = "",
        hold: str = "",
        cleared: frozenset[str] = frozenset(),
    ) -> None:
        try:
            text = render(game, kind, fields, options.format)
        except (ValueError, LookupError, TypeError) as exc:
            self.failures.append((title, f"{type(exc).__name__}: {exc}"))
            return
        key = None
        if kind in {"item", "gem"}:
            metadata = fields.get("metadata_id") or fields.get("base_item_id")
            if metadata:
                key = ItemKey(
                    str(metadata),
                    str(fields.get("skill_id") or ""),
                    str(fields.get("gem_effect_id") or ""),
                )
        if not internal_name:
            identity = fields.get("id") or fields.get("metadata_id") or fields.get("skill_id")
            internal_name = str(identity) if identity else None
        self.append(
            Draft(
                RESOURCES[kind].topic,
                title,
                text,
                key=key,
                internal_name=internal_name,
                game=game,
                out_file=out_file,
                alternatives=tuple(alternatives),
                match_only=match_only,
                local_only=local_only,
                hold=hold,
                cleared=cleared,
                fields=MappingProxyType(dict(fields)) if kind in {"item", "gem", "map"} else None,
            )
        )
