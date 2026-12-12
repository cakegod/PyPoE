import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest

from PyPoE.game.formats.dat import Table
from PyPoE.game.schemas.fields import Field, TableSpec
from PyPoE.wiki.poe2.catalog import Catalog, literal, read_manifest
from PyPoE.wiki.poe2.gem_review import content_digest


def table(fields, rows):
    return cast(
        Table,
        SimpleNamespace(
            specification=TableSpec(fields),
            table_rows=len(rows),
            cast_size=1,
            table_record_length=1,
            table_data=rows,
        ),
    )


def records(override=0):
    fields = [
        Field(name="Id", type="ref|string"),
        Field(name="Value", type="int"),
        Field(name="Nullable", type="int"),
        Field(name="Text", type="ref|string"),
        Field(name="Visible", type="bool"),
        Field(name="Target", type="ref|out", key="Lookup.dat"),
        Field(name="Tags", type="ref|list|ref|out", key="Lookup.dat"),
    ]
    examples = {111: 'a\nb\t"x"\\y ç 😀', 112: '"; error("x"); --'}
    rows = [
        [
            f"Row{n:03}",
            n - 2 + (override if n == 0 else 0),
            None,
            examples.get(n, "x"),
            False,
            0,
            [0, 1],
        ]
        for n in range(120)
    ]
    return table(fields, rows)


def test_lua_query_uses_real_shards_and_preserves_null_zero_and_false(tmp_path):
    lua = shutil.which("luajit") or shutil.which("lua") or shutil.which("texlua")
    if lua is None:
        pytest.skip("Lua not installed")
    catalog = Catalog(tmp_path, "1.2.3.4", page_bytes=1600)
    catalog.add("Records", records())
    catalog.add(
        "Lookup",
        table(
            [Field(name=k, type="ref|string") for k in ("Id", "Name")],
            [["duplicate", "Flame"], ["duplicate", "Water"]],
        ),
    )
    catalog.add("Anonymous", table([Field(name="Cost", type="int")], [[0], [7]]))
    assert len(catalog.shards) > 6
    (tmp_path / "catalog.lua").write_text(catalog.manifest(), encoding="utf-8")
    module = Path(__file__).resolve().parents[4] / "PyPoE/wiki/poe2/site/PyPoE.lua"
    fixture = Path(__file__).with_name("fixtures") / "catalog.lua"
    subprocess.run([lua, str(fixture), str(module), str(tmp_path)], check=True, timeout=10)


def test_patch_changes_only_one_shard_and_its_directory(tmp_path):
    first = Catalog(tmp_path / "old", "1.0", 1600)
    first.add("Records", records())
    other = Catalog(tmp_path / "new", "1.1", 1600)
    other.add("Records", records(1))
    assert len(other.shards.keys() - first.shards.keys()) == 2
    assert first.shards.keys() & other.shards.keys()
    for digest, path in other.shards.items():
        assert path.stat().st_size <= 1600
        assert content_digest(path.read_text(encoding="utf-8")) == digest


def test_catalog_retains_failed_table_with_actual_build(tmp_path):
    first = Catalog(tmp_path, "1.0")
    first.add("Records", records())
    old = read_manifest(first.manifest())
    assert old == first.tables
    second = Catalog(tmp_path, "1.1")
    second.failures.add("Records")
    assert read_manifest(second.manifest(old))["Records"].build == "1.0"
    with pytest.raises(ValueError, match="edited"):
        read_manifest(first.manifest() + " -- changed")


def test_lua_literals_are_data_and_large_ids_are_exact():
    assert literal(2**64 - 1) == '"18446744073709551615"'
    assert literal([0, False, None, "\x00"]) == '{0,false,nil,"\\000"}'
    assert literal({'quote"': "\\x"}) == '{["quote\\""]="\\\\x"}'
    with pytest.raises(ValueError, match="Unrepresentable"):
        literal(float("nan"))
