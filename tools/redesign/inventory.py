"""Measure tracked production source at a Git revision without importing it."""

from __future__ import annotations

import argparse
import ast
import io
import json
import tarfile
from collections import Counter, defaultdict
from importlib.util import resolve_name
from pathlib import Path
from typing import TYPE_CHECKING, TypeAlias

from tools.process import check_output

if TYPE_CHECKING:
    from collections.abc import Iterator, Mapping

GENERATED = {f"PyPoE/game/schemas/{m}.py" for m in ("poe1", "shared")}
FUNCTION = (ast.FunctionDef, ast.AsyncFunctionDef)
_CLONE_MIN_LINES = 4
_DYNAMIC_IMPORTERS = {"import_module", "__import__"}
_SourceRow: TypeAlias = tuple[str, str, bool]
_Detail: TypeAlias = dict[str, object]


def _sources(ref: str | None) -> Iterator[_SourceRow]:
    if ref is None:
        root = Path(__file__).resolve().parents[2]
        for path in sorted((root / "PyPoE").rglob("*.py")):
            if path.relative_to(root).as_posix() not in GENERATED:
                module = ".".join(path.relative_to(root).with_suffix("").parts)
                yield (
                    module.removesuffix(".__init__"),
                    path.read_text(encoding="utf-8"),
                    path.name == "__init__.py",
                )
        return
    data = check_output(["git", "archive", "--", ref, "PyPoE"])
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for entry in archive:
            if entry.isfile() and entry.name.endswith(".py") and entry.name not in GENERATED:
                module = entry.name[:-3].replace("/", ".").removesuffix(".__init__")
                stream = archive.extractfile(entry)
                if stream is None:
                    raise ValueError(entry.name)
                yield module, stream.read().decode(), entry.name.endswith("/__init__.py")


def sources(ref: str | None) -> Iterator[_SourceRow]:
    for module, text, package in _sources(ref):
        if module == "PyPoE.game.schemas.poe2":
            _, marker, patches = text.partition("# Hand-written PoE 2 patch layouts")
            if not marker:  # Older revisions kept the patches in their own file.
                continue
            yield module, marker + patches, package
            continue
        yield module, text, package


def cycles(graph: Mapping[str, set[str]]) -> list[tuple[str, ...]]:
    """Report mutually reachable groups, including deferred and type-only imports.

    Returns:
        Sorted groups of mutually reachable module names.
    """

    def reachable(start: str) -> set[str]:
        seen: set[str] = set()
        stack = [start]
        while stack:
            name = stack.pop()
            if name not in seen:
                seen.add(name)
                stack.extend(graph[name])
        return seen

    paths = {key: reachable(key) for key in graph}
    groups = {
        tuple(sorted(k for k in nodes if start in paths[k])) for start, nodes in paths.items()
    }
    return sorted(g for g in groups if len(g) > 1)


def imports(node: ast.AST, package: str) -> Iterator[str]:
    if isinstance(node, ast.Import):
        yield from (alias.name for alias in node.names)
    if isinstance(node, ast.ImportFrom):
        name = resolve_name("." * node.level + (node.module or ""), package)
        yield name
        yield from (f"{name}.{alias.name}" for alias in node.names)


def inventory(ref: str | None) -> dict[str, object]:
    files = {name: (text, package) for name, text, package in sources(ref)}
    groups: defaultdict[str, Counter[str]] = defaultdict(Counter)
    clones: defaultdict[str, list[tuple[str, str, int, int]]] = defaultdict(list)
    graph: dict[str, set[str]] = {}
    runtime: dict[str, set[str]] = {}
    details: dict[str, _Detail] = {}
    for module, (text, is_package) in files.items():
        package = module if is_package else module.rpartition(".")[0]
        tree = ast.parse(text)
        nodes = list(ast.walk(tree))
        functions = [n for n in nodes if isinstance(n, FUNCTION)]
        classes = [n for n in nodes if isinstance(n, ast.ClassDef)]
        stats: Counter[str] = Counter(
            files=1,
            lines=text.count("\n"),
            functions=len(functions),
            classes=len(classes),
            statements=sum(isinstance(n, ast.stmt) for n in nodes),
            public_names=sum(
                isinstance(n, (*FUNCTION, ast.ClassDef)) and not n.name.startswith("_")
                for n in tree.body
            ),
        )
        groups[module.split(".")[1] if "." in module else "root"].update(stats)
        type_only = {
            child
            for node in nodes
            if isinstance(node, ast.If)
            and ast.unparse(node.test) in {"TYPE_CHECKING", "typing.TYPE_CHECKING"}
            for stmt in node.body
            for child in ast.walk(stmt)
        }
        edges = [
            (n, target)
            for n in nodes
            for target in imports(n, package)
            if target in files and target != module
        ]
        graph[module] = {target for _, target in edges}
        runtime[module] = {target for n, target in edges if n not in type_only}
        calls = [n for n in nodes if isinstance(n, ast.Call)]
        for function in functions:
            if (
                function.end_lineno is not None
                and function.end_lineno - function.lineno >= _CLONE_MIN_LINES
            ):
                clones[ast.dump(ast.Module(body=function.body, type_ignores=[]))].append(
                    (
                        module,
                        function.name,
                        function.lineno,
                        function.end_lineno - function.lineno + 1,
                    )
                )
        details[module] = {
            **stats,
            "imports": sorted(graph[module]),
            "type_only": sorted(graph[module] - runtime[module]),
            "bases": {n.name: [ast.unparse(b) for b in n.bases] for n in classes},
            "functions": {
                f"{n.name}:{n.lineno}": (n.end_lineno or n.lineno) - n.lineno + 1 for n in functions
            },
            "dynamic": [
                ast.unparse(n)
                for n in calls
                if ast.unparse(n.func).split(".")[-1] in _DYNAMIC_IMPORTERS
            ],
            "globals": [
                ast.unparse(n.targets[0] if isinstance(n, ast.Assign) else n.target)
                for n in tree.body
                if isinstance(n, (ast.Assign, ast.AnnAssign))
            ],
            "forwarders": [
                f.name
                for f in functions
                if len(f.body) == 1
                and isinstance(f.body[0], ast.Return)
                and isinstance(f.body[0].value, ast.Call)
            ],
            "caches": [
                n.lineno
                for n in nodes
                if isinstance(n, (ast.Name, ast.Attribute))
                and "cache" in (n.id if isinstance(n, ast.Name) else n.attr).lower()
            ],
        }
    for name in graph:
        details[name]["consumers"] = sorted(key for key, edges in graph.items() if name in edges)
    return {
        "ref": ref,
        "totals": sum(groups.values(), Counter[str]()),
        "groups": groups,
        "cycles": cycles(graph),
        "cycles_without_type_guards": cycles(runtime),
        "repeated_bodies": [group for group in clones.values() if len(group) > 1],
        "modules": details,
    }


class _Options(argparse.Namespace):
    revision: str = "HEAD"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    assert parser.add_argument("revision", nargs="?", default="HEAD") is not None
    options = _Options()
    assert parser.parse_args(namespace=options) is not None
    print(json.dumps(inventory(options.revision), indent=2))
