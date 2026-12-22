"""Reject unchecked nested casts and new production casts without a reason."""

import ast
import os
from collections import Counter
from pathlib import Path

import pytest


def _is_cast(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and ast.unparse(node.func) in {"cast", "typing.cast"}


def _unexplained(source: str, *, enforce: bool = True) -> Counter[str]:
    lines = source.splitlines()
    casts: Counter[str] = Counter()
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not _is_cast(node):
            continue
        start = node.lineno - 1
        if any("# cast: " in line for line in lines[start : (node.end_lineno or node.lineno) + 1]):
            continue
        if enforce:
            assert not any(_is_cast(arg) for arg in node.args), lines[start]
        casts[ast.dump(node)] += 1
    return casts


@pytest.mark.obsolete("The guard checks Python typing.cast calls in the Python AST.")
def test_production_casts() -> None:
    base = os.environ.get("QUALITY_BASE_DIR")
    for path in Path("pypoe").rglob("*.py"):
        current = _unexplained(path.read_text(encoding="utf-8"))
        if base and current:
            old = Path(base) / path
            original = old.read_text(encoding="utf-8") if old.is_file() else ""
            added = current - _unexplained(original, enforce=False)
            assert not added, (path, added)
