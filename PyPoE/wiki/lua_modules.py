"""One traversal for both Lua module layouts, preserving client order."""

from dataclasses import dataclass

from PyPoE.export.draft import Draft
from PyPoE.export.render import ExporterResult
from PyPoE.wiki.lua_tokens import module_key, module_string


@dataclass(frozen=True, slots=True)
class LuaModules:
    game: int
    quote: str
    multiline_lists: bool
    file_prefix: str = ""

    def format_module(self, data, *, indent=0, newline=True, br=True):
        value = self.format_value(data, indent + 1, br=br, newline=newline)
        return f"local data = {value}\nreturn data"

    def format_key(self, key):
        return module_key(key, self.quote)

    def format_value(self, value, indent=2, *, newline=True, br=True, parent=""):
        pad = "\t" * (indent - 1) if newline else ""
        prefix = pad if self.multiline_lists and parent == "list" else ""
        if isinstance(value, (int, float)):
            return prefix + str(value).lower()
        if isinstance(value, str):
            return prefix + module_string(value, self.quote, br=br)
        if isinstance(value, (tuple, set, list)):
            separator = ",\n" if newline else ", "
            body = separator.join(
                self.format_value(v, indent + 1, newline=newline, br=br, parent="list")
                for v in value
            )
            return f"{prefix}{{\n{body}\n{pad}}}" if self.multiline_lists else f"{{{body}}}"
        if not isinstance(value, dict):
            return f'"{value}"'
        if self.multiline_lists and not value:
            return "{}"
        fields = []
        for key, item in value.items():
            text = self.format_value(item, indent + 1, newline=newline, br=br, parent="dict")
            fields.append(f"{self.format_key(key)} = {text}")
        if not newline:
            return "{" + "".join(fields) + "}"
        prefix = "" if self.multiline_lists and parent == "dict" else pad
        suffix = "," if self.multiline_lists else ", "
        body = "\n".join(f"{pad}\t{field}{suffix}" for field in fields)
        return f"{prefix}{{\n{body}\n{pad}}}"

    def module(
        self, name, title, data, *, topic="modules", related=(), files=(), br=True, grouped=False
    ):
        if grouped:
            lines = [f"data.{key} = {self.format_value(value, 1)}" for key, value in data.items()]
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

    def modules(self, data, page, *, file_prefix="", extra_pages=(), files=None):
        return ExporterResult(
            self.module(
                file_prefix + key,
                f"{page}/{key}",
                table,
                related=(item % key for item in extra_pages),
                files=files.get(key, ()) if files else (),
            )
            for key, table in data.items()
        )
