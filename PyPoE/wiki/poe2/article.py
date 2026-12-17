"""Merge generated template arguments without reserializing an editor's article."""

from dataclasses import dataclass

from mwparserfromhell import parse
from mwparserfromhell.nodes import Template
from mwparserfromhell.nodes.extras import Parameter
from mwparserfromhell.wikicode import Wikicode


@dataclass(slots=True)
class ArticleTemplate:
    code: Wikicode
    template: Template
    params: dict[str, Parameter]

    @classmethod
    def read(cls, text: str, name: str = "Item") -> "ArticleTemplate":
        code = parse(text)
        nodes = [
            node
            for node in code.filter_templates()
            if node.name.matches((name, f"Template:{name}"))
        ]
        if len(nodes) != 1 or not any(node is nodes[0] for node in code.nodes):
            raise ValueError(f"Expected exactly one top-level {name} template")
        params = {}
        for param in nodes[0].params:
            key = str(param.name).strip()
            if not param.showkey or not key or key in params:
                raise ValueError(f"Ambiguous {name} parameter {key!r}")
            params[key] = param
        return cls(code, nodes[0], params)

    @classmethod
    def generated(cls, text: str, name: str = "Item") -> "ArticleTemplate":
        """An export owns exactly one infobox. Surrounding text belongs to the article."""
        block = cls.read(text, name)
        if str(block.template) != text.strip():
            raise ValueError("Generated page is not a single infobox")
        return block

    @property
    def fields(self) -> dict[str, str]:
        return {key: str(param.value).strip() for key, param in self.params.items()}

    def merge(self, source: "ArticleTemplate", owned: set[str], *, regroup: bool = False) -> str:
        """Replace one complete group, including stale keys, in generated order."""
        before, after = self.fields, source.fields
        changed = {key for key in owned if before.get(key) != after.get(key)}
        if not changed:
            return str(self.code)
        for key in changed & self.params.keys():
            value = self.params[key].value
            if not value.filter_comments():
                continue
            # A commented-out parameter on the following line belongs to the
            # preceding value in the syntax tree. Leave the entire node intact
            # only if the generated value already matches exactly.
            if not regroup and after.get(key):
                content = before[key]
                for comment in reversed(value.filter_comments(recursive=False)):
                    content = content.removesuffix(str(comment)).rstrip()
                if content == after[key]:
                    changed.remove(key)
                    continue
            raise ValueError(f"Field {key} contains an editor comment")
        if not regroup:
            for key in changed & self.params.keys() & source.params.keys():
                replace_value(self.params[key], after[key])
            self.template.params[:] = [
                param for key, param in self.params.items() if key not in owned or key in after
            ] + [
                param for key, param in source.params.items() if key in owned and key not in before
            ]
            return str(self.code)
        group = [param for key, param in source.params.items() if key in owned]
        kept = []
        for key, param in self.params.items():
            if key not in owned:
                kept.append(param)
            elif group:
                kept.extend(group)
                group = []
        self.template.params[:] = kept + group
        return str(self.code)


def replace_value(param: Parameter, value: str) -> None:
    original = str(param.value)
    leading = original[: len(original) - len(original.lstrip())]
    trailing = original[len(original.rstrip()) :] if original.strip() else ""
    param.value = leading + value + trailing


def article_fields(text: str) -> dict[str, str]:
    return ArticleTemplate.read(text).fields
