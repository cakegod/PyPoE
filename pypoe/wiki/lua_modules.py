"""One traversal for both Lua module layouts, preserving client order."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import TypedDict, TypeGuard, Unpack

from pypoe.export.draft import Draft
from pypoe.export.render import ExporterResult
from pypoe.support.options import validate_options
from pypoe.wiki.lua_tokens import module_key, module_string


def _is_mapping(value: object) -> TypeGuard[Mapping[object, object]]:
    return isinstance(value, Mapping)


def _is_sequence(value: object) -> TypeGuard[list[object] | tuple[object, ...] | set[object]]:
    return isinstance(value, (tuple, set, list))


class _ModuleOptions(TypedDict, total=False):
    topic: str
    related: Iterable[str]
    files: Iterable[tuple[str, str]]
    br: bool
    grouped: bool


@dataclass(frozen=True, slots=True)
class LuaModules:
    game: int
    quote: str
    multiline_lists: bool
    file_prefix: str = ""

    def format_module(
        self, data: object, *, indent: int = 0, newline: bool = True, br: bool = True
    ) -> str:
        value = self.format_value(data, indent + 1, br=br, newline=newline)
        return f"local data = {value}\nreturn data"

    def format_key(self, key: object) -> str:
        return module_key(key, self.quote)

    def _scalar(self, value: object, *, br: bool) -> str | None:
        if isinstance(value, (int, float)):
            return str(value).lower()
        if isinstance(value, str):
            return module_string(value, self.quote, br=br)
        return None

    def format_value(
        self,
        value: object,
        indent: int = 2,
        *,
        newline: bool = True,
        br: bool = True,
        parent: str = "",
    ) -> str:
        pad = "\t" * (indent - 1) if newline else ""
        prefix = pad if self.multiline_lists and parent == "list" else ""
        scalar = self._scalar(value, br=br)
        if scalar is not None:
            return prefix + scalar
        if _is_sequence(value):
            separator = ",\n" if newline else ", "
            body = separator.join(
                self.format_value(v, indent + 1, newline=newline, br=br, parent="list")
                for v in value
            )
            return f"{prefix}{{\n{body}\n{pad}}}" if self.multiline_lists else f"{{{body}}}"
        if not _is_mapping(value):
            return f'"{value}"'
        if self.multiline_lists and not bool(value):
            return "{}"
        rendered_fields: list[str] = []
        for key, item in value.items():
            text = self.format_value(item, indent + 1, newline=newline, br=br, parent="dict")
            rendered_fields.append(f"{self.format_key(key)} = {text}")
        if not newline:
            return "{" + "".join(rendered_fields) + "}"
        prefix = "" if self.multiline_lists and parent == "dict" else pad
        suffix = "," if self.multiline_lists else ", "
        body = "\n".join(f"{pad}\t{field}{suffix}" for field in rendered_fields)
        return f"{prefix}{{\n{body}\n{pad}}}"

    def module(
        self, name: str, title: str, data: object, **options: Unpack[_ModuleOptions]
    ) -> Draft:
        validate_options("LuaModules.module", options, _ModuleOptions)
        topic = options.get("topic", "modules")
        related = options.get("related", ())
        files = options.get("files", ())
        br = options.get("br", True)
        grouped = options.get("grouped", False)
        if grouped:
            if not _is_mapping(data):
                raise TypeError("Grouped Lua module data must be a mapping")
            lines = [f"data.{key} = {self.format_value(item, 1)}" for key, item in data.items()]
            text = "\n".join(["local data = {}", *lines, "return data"])
        else:
            text = self.format_module(data, br=br)
        return Draft(
            topic,
            f"Module:{title}",
            text,
            game=self.game,
            out_file=f"{self.file_prefix}{name}.lua",
            related=tuple(related),
            files=tuple(files),
        )

    def modules(
        self,
        data: Mapping[str, object],
        page: str,
        *,
        file_prefix: str = "",
        extra_pages: Iterable[str] = (),
        files: Mapping[str, Iterable[tuple[str, str]]] | None = None,
    ) -> ExporterResult:
        return ExporterResult(
            self.module(
                file_prefix + key,
                f"{page}/{key}",
                table,
                related=(item % key for item in extra_pages),
                files=files.get(key, ()) if bool(files) else (),
            )
            for key, table in data.items()
        )
