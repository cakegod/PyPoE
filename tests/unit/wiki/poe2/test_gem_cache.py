import ast
import json
from pathlib import Path

import pytest

from pypoe.game.storage.bundle import Index
from pypoe.wiki.poe2.gems import cache as gem_cache

from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text


def test_fingerprint_tracks_client_and_exporter(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    version = "1.0.0.1"
    source = tmp_path / "source"
    source.mkdir()
    monkeypatch.setattr(gem_cache, "DIR", str(source))
    index = tmp_path / Index.PATH
    index.parent.mkdir()
    _write_bytes(index, b"index")

    def fingerprint() -> str | None:
        return gem_cache.fingerprint(tmp_path, version, "English")

    assert fingerprint() is None
    _write_text(
        tmp_path / "manifest.json",
        json.dumps(
            {"patch": version, "tables": {}, "files": {Index.PATH: {"size": 5, "sha256": "0" * 64}}}
        ),
        encoding="utf-8",
    )
    initial = fingerprint()
    assert initial
    assert initial != gem_cache.fingerprint(tmp_path, version, "French")
    for relative in (
        "unrelated.py",
        "wiki/unrelated.py",
        "game/unrelated.py",
        "resources/unrelated.txt",
        "wiki/poe2/gems/unrelated.py",
    ):
        unrelated = source / relative
        unrelated.parent.mkdir(parents=True, exist_ok=True)
        _write_text(unrelated, relative, encoding="utf-8")
    assert fingerprint() == initial
    critical = source / "wiki/poe2/gem_projection.py"
    critical.parent.mkdir(parents=True, exist_ok=True)
    _write_text(critical, "first", encoding="utf-8")
    changed = fingerprint()
    assert changed
    assert changed != initial
    _write_text(critical, "second", encoding="utf-8")
    edited = fingerprint()
    assert edited
    assert edited != changed
    dependency = source / "resources/poe2/poe2db_uniques.json"
    dependency.parent.mkdir(parents=True)
    _write_text(dependency, "{}", encoding="utf-8")
    with_dependency = fingerprint()
    assert with_dependency
    assert with_dependency != edited
    critical.unlink()
    assert fingerprint() != with_dependency
    critical.symlink_to(tmp_path / "outside.py")
    assert fingerprint() is None
    _write_bytes(index, b"new index")
    assert edited != fingerprint()


def test_exporter_stamp_tracks_preview_dependencies_and_rejects_links(tmp_path: Path) -> None:
    root = tmp_path / "pkg"
    root.mkdir()
    initial = gem_cache.exporter_stamp(root)
    for relative in ("unrelated.py", "wiki/unrelated.py", "game/unrelated.py"):
        unrelated = root / relative
        unrelated.parent.mkdir(parents=True, exist_ok=True)
        _write_text(unrelated, relative, encoding="utf-8")
    assert gem_cache.exporter_stamp(root) == initial
    for relative in (
        "wiki/poe2/gem_projection.py",
        "wiki/poe2/uniques.py",
        "resources/poe2/poe2db_uniques.json",
        "resources/poe2/custom_descriptions.txt",
        "table_export/json.py",
        "game/storage/ggpk.py",
        "tui/gem_reader.py",
    ):
        before = gem_cache.exporter_stamp(root)
        dependency = root / relative
        dependency.parent.mkdir(parents=True, exist_ok=True)
        _write_text(dependency, relative, encoding="utf-8")
        assert gem_cache.exporter_stamp(root) != before
    critical = root / "wiki/poe2/gem_projection.py"
    _write_text(critical, "second", encoding="utf-8")
    changed = gem_cache.exporter_stamp(root)
    _write_text(critical, "third", encoding="utf-8")
    assert gem_cache.exporter_stamp(root) != changed
    _write_text(critical, "fourth", encoding="utf-8")
    critical.unlink()
    critical.symlink_to(tmp_path / "outside.py")
    with pytest.raises(OSError, match="linked"):
        expect_result(gem_cache.exporter_stamp(root))


def test_package_stamp_tracks_bundled_dependencies_only(tmp_path: Path) -> None:
    root = tmp_path / "pkg"
    root.mkdir()
    initial = gem_cache.package_stamp(root)
    unrelated = root / "wiki/poe2/unrelated.py"
    unrelated.parent.mkdir(parents=True)
    _write_text(unrelated, "unrelated", encoding="utf-8")
    assert gem_cache.package_stamp(root) == initial
    dependency = root / "wiki/poe2/uniques.py"
    _write_text(dependency, "first", encoding="utf-8")
    changed = gem_cache.package_stamp(root)
    assert changed != initial
    resource = root / "resources/poe2/poe2db_uniques.json"
    resource.parent.mkdir(parents=True)
    _write_text(resource, "{}", encoding="utf-8")
    assert gem_cache.package_stamp(root) != changed
    resource.unlink()
    resource.symlink_to(tmp_path / "outside.json")
    with pytest.raises(OSError, match="linked"):
        expect_result(gem_cache.package_stamp(root))


def _resolve_module(name: str, modules: dict[str, Path]) -> str | None:
    parts = name.split(".")
    if not parts or parts[0] != "pypoe" or len(parts) == 1:
        return None
    relative = parts[1:]
    for size in range(len(relative), 0, -1):
        prefix = "/".join(relative[:size])
        for suffix in (".py", "/__init__.py"):
            candidate = prefix + suffix
            if candidate in modules:
                return candidate
    return None


def _import_module(node: ast.ImportFrom, package: str) -> str:
    if not node.level:
        return node.module or ""
    parts = package.split(".")
    if node.level > 1:
        parts = parts[: len(parts) - (node.level - 1)]
    if node.module:
        parts += node.module.split(".")
    return ".".join(parts)


def _imported_names(node: ast.AST, package: str) -> list[str]:
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]
    if not isinstance(node, ast.ImportFrom):
        return []
    module = _import_module(node, package)
    if not module:
        return []
    return [module, *(module + "." + alias.name for alias in node.names)]


def _imported_modules(root: Path, entries: tuple[str, ...]) -> set[str]:
    modules = {str(path.relative_to(root)): path for path in root.rglob("*.py")}
    seen: set[str] = set()
    pending = list(entries)
    while pending:
        relative = pending.pop()
        if relative in seen or relative not in modules:
            continue
        seen.add(relative)
        parsed = ast.parse(modules[relative].read_text(encoding="utf-8"))
        package = ("pypoe." + relative.removesuffix(".py").replace("/", ".")).rsplit(".", 1)[0]
        for node in ast.walk(parsed):
            for name in _imported_names(node, package):
                target = _resolve_module(name, modules)
                if target is not None:
                    pending.append(target)
    return seen


def test_gem_dependency_manifests_cover_exporter_imports() -> None:
    root = Path(gem_cache.__file__).resolve().parents[3]
    imported = _imported_modules(
        root,
        ("cli/commands/gem_package.py",),
    )
    gem = gem_cache.gem_dependencies()
    bundled = gem_cache.bundled_dependencies()
    assert imported
    assert imported <= set(gem)
    assert set(bundled) < set(gem)
    assert all((root / path).is_file() for path in bundled)
    assert len(set(gem)) == len(gem)
