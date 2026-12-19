"""Keep imports one-way, including imports inside operations and screen transitions."""

from tools.redesign.inventory import inventory


def test_runtime_imports_are_acyclic() -> None:
    graph = inventory(None)
    assert graph["cycles_without_type_guards"] == []
