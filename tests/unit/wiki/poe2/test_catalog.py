import struct
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

from pypoe.export.context import DataContext
from pypoe.game.formats.dat import DAT_FILE_MAGIC_NUMBER, DatRecord, Table
from pypoe.game.formats.identity import Language
from pypoe.game.formats.languages import LANGUAGE_SPEC
from pypoe.game.formats.mat_table import MAT_SPEC
from pypoe.game.formats.table_paths import TableFile
from pypoe.game.schemas.fields import Field, Specification, TableSpec
from pypoe.game.storage.bundle import HashAlgorithm, Index
from pypoe.support.guards import is_string_dict
from pypoe.support.strict_json import loads as strict_loads
from pypoe.wiki.poe2 import catalog_builder
from pypoe.wiki.poe2.catalog import (
    Catalog,
    CatalogRelease,
    Dataset,
    TableIssue,
    literal,
    read_manifest,
    referenced_shards,
)
from pypoe.wiki.wikitext import content_digest
from tests._process import run_process

from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text

if TYPE_CHECKING:
    from collections.abc import Iterator

    from pypoe.game.formats.dat import DatCell


SIX = 6
TWO = 2
PAGE_BYTES = 1600
ROW_COUNT = 120


def table(fields: list[Field], rows: list[list[DatCell]]) -> Table:
    schema = Specification(2, {"Test.dat": TableSpec(fields), "Lookup.dat": TableSpec()})
    result = Table("Test.dat", specification=schema, use_dat_value=False)
    result.table_record_length = result.cast_size
    result.table_rows = len(rows)
    result.table_data.extend(DatRecord(result, i, row) for i, row in enumerate(rows))
    return result


def records(override: int = 0) -> Table:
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
    tags: dict[int, list[DatCell]] = {
        11: [None, 1, None, 0, 1],
        12: [],
        13: [None, None],
        14: [0, 99, 1],
    }
    rows: list[list[DatCell]] = [
        [
            f"Row{n:03}",
            n - 2 + (override if n == 0 else 0),
            None,
            examples.get(n, "x"),
            False,
            0,
            tags.get(n, [0, 1]),
        ]
        for n in range(ROW_COUNT)
    ]
    return table(fields, rows)


def test_lua_query_uses_real_shards_and_preserves_null_zero_and_false(
    tmp_path: Path, lua: str
) -> None:
    catalog = Catalog(tmp_path, "1.2.3.4", page_bytes=PAGE_BYTES)
    expect_result(catalog.add("Records", records()))
    expect_result(
        catalog.add(
            "Lookup",
            table(
                [Field(name=k, type="ref|string") for k in ("Id", "Name")],
                [["duplicate", "Flame"], ["duplicate", "Water"], ["", "Earth"]],
            ),
        )
    )
    expect_result(catalog.add("Anonymous", table([Field(name="Cost", type="int")], [[0], [7]])))
    assert len(catalog.shards) > SIX
    _write_text(tmp_path / "catalog.lua", catalog.manifest(), encoding="utf-8")
    module = Path(__file__).resolve().parents[4] / "pypoe/wiki/poe2/site/PyPoE.lua"
    fixture = Path(__file__).with_name("fixtures") / "catalog.lua"
    expect_result(
        run_process([lua, str(fixture), str(module), str(tmp_path)], check=True, timeout=10)
    )


def test_patch_changes_only_one_shard_and_its_directory(tmp_path: Path) -> None:
    first = Catalog(tmp_path / "old", "1.0", 1600)
    expect_result(first.add("Records", records()))
    other = Catalog(tmp_path / "new", "1.1", PAGE_BYTES)
    expect_result(other.add("Records", records(1)))
    assert len(other.shards.keys() - first.shards.keys()) == TWO
    assert first.shards.keys() & other.shards.keys()
    for digest, path in other.shards.items():
        assert path.stat().st_size <= PAGE_BYTES
        assert content_digest(path.read_text(encoding="utf-8")) == digest


def test_catalog_retains_failed_table_with_actual_build(tmp_path: Path) -> None:
    first = Catalog(tmp_path, "1.0")
    expect_result(first.add("Records", records()))
    old = read_manifest(first.manifest())
    assert old == first.tables
    second = Catalog(tmp_path, "1.1")
    second.record("records", TableIssue.ERROR)
    assert read_manifest(second.manifest(old))["Records"].build == "1.0"
    with pytest.raises(ValueError, match="edited"):
        expect_result(read_manifest(first.manifest() + " -- changed"))


def test_zero_is_an_id_and_never_the_blank_group(tmp_path: Path) -> None:
    catalog = Catalog(tmp_path, "1.0")
    spec = TableSpec([Field(name="Id", type="int")])
    entry = catalog.add_rows("Numbers", spec, [[0], [None]])
    assert catalog.unindexed == {"Numbers": {"": [1]}}
    assert '["ids"]={["0"]=1}' in catalog.shards[entry.digest].read_text()
    expect_result(catalog.add_rows("Repeated", spec, [[0], [0]]))
    assert catalog.unindexed["Repeated"] == {"0": [0, 1]}


def test_missing_and_duplicate_ids_report_exact_rows_without_changing_lua_keys(
    tmp_path: Path,
) -> None:
    catalog = Catalog(tmp_path, "1.0")
    data = table([Field(name="Id", type="ref|string")], [["dup"], [""], ["dup"], [None], ["dup"]])
    entry = catalog.add("Lookup", data)
    assert catalog.unindexed == {"Lookup": {"dup": [0, 2, 4], "": [1, 3]}}
    assert '["ids"]={["dup"]=0}' in catalog.shards[entry.digest].read_text()


def test_shards_flush_at_fixed_boundaries_without_losing_duplicate_ids(tmp_path: Path) -> None:
    catalog = Catalog(tmp_path, "1.0", page_bytes=16384)
    spec = TableSpec([Field(name="Id", type="ref|string")])
    block = 2048

    def rows() -> Iterator[list[str]]:
        for i in range(2 * block + 1):
            if i == block:
                assert catalog.shards
            yield ["duplicate" if i % block == 0 else f"Entry{i:04}"]

    dataset = catalog.add_rows("Lookup", spec, rows())
    assert dataset.count == 2 * block + 1
    assert catalog.unindexed["Lookup"]["duplicate"] == [0, block, 2 * block]


def test_utf8_rows_flush_as_soon_as_a_block_exceeds_the_byte_budget(tmp_path: Path) -> None:
    catalog = Catalog(tmp_path, "1.0", page_bytes=16384)
    spec = TableSpec([Field(name="Text", type="ref|string")])
    block = 2048

    def rows() -> Iterator[list[str]]:
        for _ in range(block):
            yield ["火"]
        # This block fits as characters but exceeds the budget in UTF-8.
        assert catalog.shards
        yield ["end"]

    dataset = catalog.add_rows("Text", spec, rows())
    assert dataset.count == block + 1
    directory = catalog.shards[dataset.digest].read_text()
    assert referenced_shards(directory, dataset.count) == catalog.shards.keys() - {dataset.digest}


def test_shards_split_only_above_the_exact_encoded_limit(tmp_path: Path) -> None:
    text = "é" * 250
    line = literal([text])
    pair = f"return {{{line},\n{line}}}"
    catalog = Catalog(tmp_path, "1.0", page_bytes=len(pair.encode()))
    spec = TableSpec([Field(name="Text", type="ref|string")])
    dataset = catalog.add_rows("Text", spec, [[text], [text], [text], [text + "!"]])
    directory = catalog.shards[dataset.digest].read_text()
    expected = [
        (2, content_digest(pair)),
        (3, content_digest("return " + literal([[text]]))),
        (4, content_digest("return " + literal([[text + "!"]]))),
    ]
    assert '["parts"]=' + literal(expected) in directory
    assert referenced_shards(directory, dataset.count) == {digest for _, digest in expected}


def test_sorted_key_shards_retain_the_original_row_numbers_across_blocks(tmp_path: Path) -> None:
    block = 2048
    catalog = Catalog(tmp_path, "1.0", page_bytes=65536)
    spec = TableSpec([Field(name="Id", type="ref|string"), Field(name="Text", type="ref|string")])
    rows = ([f"Key{i:04}", "x" * 24] for i in range(block, -1, -1))
    dataset = catalog.add_rows("Lookup", spec, rows)
    directory = catalog.shards[dataset.digest].read_text()
    first = ",\n".join(f'["Key{i:04}"]={block + 1 - i}' for i in range(block))
    expected = [
        ("Key2047", content_digest("return {" + first + "}")),
        ("Key2048", content_digest('return {["Key2048"]=1}')),
    ]
    assert '["keyParts"]=' + literal(expected) in directory
    assert all(digest in catalog.shards for _, digest in expected)


def test_late_decode_failure_discards_only_the_incomplete_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    context = DataContext(str(tmp_path), Language("English"), "1.0.0.4.3")
    index = context.file_system.index = Index()
    index.hash_algorithm = HashAlgorithm.FNV1A64
    entries = [
        TableFile("Empty.dat", "Empty.dat", known=False),
        TableFile("mat_table.dat", "Data/mat_table.dat", known=False),
    ]

    def discovered(*_: object) -> Iterator[TableFile]:
        return iter(entries)

    monkeypatch.setattr(catalog_builder, "poe2_tables", discovered)
    _write_bytes(tmp_path / "Empty.dat", bytes(4) + DAT_FILE_MAGIC_NUMBER)
    (tmp_path / "Data").mkdir()
    count = 16384
    pairs = b"".join(struct.pack("<QQ", i, i) for i in range(count))
    # The repeated final key is invalid after multiple shards have been written.
    raw = struct.pack("<II", 2, count + 1) + pairs + pairs[-16:] + bytes(8)
    _write_bytes(tmp_path / "Data/mat_table.dat", raw)

    catalog, report = catalog_builder.build_catalog(context, tmp_path)
    assert catalog.failures == {"mat_table"}
    failed = report["mat_table"]
    assert isinstance(failed, catalog_builder.FailedTable)
    assert "Unordered mat_table pair keys" in failed.reason
    assert set(catalog.shards) == {catalog.tables["Empty"].digest}
    assert set(catalog.directory.iterdir()) == set(catalog.shards.values())


def test_catalog_serializes_inline_language_and_mat_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    context = DataContext(str(tmp_path), Language("English"), "1.0.0.4.3")
    index = context.file_system.index = Index()
    index.hash_algorithm = HashAlgorithm.FNV1A64
    entries = [
        TableFile("languages.dat", "Data/Balance/languages.dat", known=False),
        TableFile("mat_table.dat", "Data/mat_table.dat", known=False),
    ]

    def discovered(*_: object) -> Iterator[TableFile]:
        return iter(entries)

    monkeypatch.setattr(catalog_builder, "poe2_tables", discovered)
    texts = ("English", "English", "en_GB", "en")
    language_row = struct.pack("<I", 0)
    language_row += b"".join(text.encode("utf-16-le") + b"\x00\x00" for text in texts)
    language_row += struct.pack("<III", 1, 0, 0)
    (tmp_path / "Data/Balance").mkdir(parents=True)
    _write_bytes(tmp_path / "Data/Balance/languages.dat", struct.pack("<I", 1) + language_row)
    mat_raw = (
        struct.pack("<I", 2)
        + struct.pack("<IQQ", 1, 1, 2)
        + struct.pack("<IQIH", 1, 3, 0, 2)
        + struct.pack("<IHH", 2, 4, 5)
    )
    _write_bytes(tmp_path / "Data/mat_table.dat", mat_raw)

    catalog, report = catalog_builder.build_catalog(context, tmp_path)
    languages, mat_table = report["languages"], report["mat_table"]
    assert isinstance(languages, catalog_builder.ReadyTable)
    assert isinstance(mat_table, catalog_builder.ReadyTable)
    assert languages.layout is catalog_builder.TableLayout.LANGUAGES
    assert mat_table.layout is catalog_builder.TableLayout.MAT_TABLE
    assert languages.fields == tuple(LANGUAGE_SPEC.fields)
    assert mat_table.fields == tuple(MAT_SPEC.fields)
    assert catalog.tables["languages"].count == 1
    assert catalog.tables["mat_table"].count == TWO
    tables = strict_loads((tmp_path / "tables.json").read_text(encoding="utf-8"))
    language_json, mat_json = tables["languages"], tables["mat_table"]
    assert is_string_dict(language_json)
    assert language_json.get("layout") == "languages"
    assert is_string_dict(mat_json)
    assert mat_json.get("layout") == "mat_table"


def test_manifest_rejects_rehashed_ambiguous_or_foreign_content(tmp_path: Path) -> None:
    catalog = Catalog(tmp_path, "1.0")
    expect_result(catalog.add("Records", records()))
    _, header, entry, end = catalog.manifest().splitlines()
    for lines in (
        [header, entry, entry.replace("Records", "records"), end],
        [header.replace("tables=", "custom="), entry, end],
        [header, entry.replace('"1.0"', '"1..0"'), end],
    ):
        body = "\n".join(lines)
        with pytest.raises(ValueError, match="catalog"):
            expect_result(read_manifest(f"-- PyPoE {content_digest(body)}\n{body}"))


def test_lua_literals_are_data_and_large_ids_are_exact() -> None:
    assert literal(2**64 - 1) == '"18446744073709551615"'
    assert literal([0, False, None, "\x00"]) == '{0,false,nil,"\\000"}'
    assert literal({'quote"': "\\x"}) == '{["quote\\""]="\\\\x"}'
    with pytest.raises(ValueError, match="Unrepresentable"):
        expect_result(literal(float("nan")))


def test_generated_directory_lists_every_physical_dependency(tmp_path: Path) -> None:
    catalog = Catalog(tmp_path, "1.0", 1600)
    root = catalog.add("Records", records())
    data = catalog.shards[root.digest].read_text()
    assert referenced_shards(data, root.count) == catalog.shards.keys() - {root.digest}
    with pytest.raises(ValueError, match="catalog"):
        expect_result(referenced_shards(data, root.count + 1))
    with pytest.raises(ValueError, match="directory"):
        expect_result(referenced_shards(data.replace('["keyParts"]', '["other"]'), root.count))


@pytest.mark.parametrize("bounds", [["z", "a"], ["a", "a"], [""], ["A", "\n"], ["Ω", "A"]])
def test_catalog_release_rejects_unsearchable_key_ranges(tmp_path: Path, bounds: list[str]) -> None:
    draft = Catalog(tmp_path, "1.0", expected=frozenset({"Lookup"}))
    rows = draft.store('{{"a"},{"z"}}')
    keys = [(key, draft.store(literal({key: i}))) for i, key in enumerate(bounds, 1)]
    root = draft.store(literal({"parts": [[2, rows]], "keyParts": keys}))
    draft.record("Lookup", Dataset("Lookup", root, 2, "Id", draft.build))
    with pytest.raises(ValueError, match="key shards"):
        expect_result(CatalogRelease(draft, {}, draft.build, "a" * 64))


def test_directory_orders_decoded_keys_including_escaped_characters() -> None:
    bounds = ["\x00", "\n", '"', "0", "A", "\\", "\\000", "a", "},{", "\x7f", "Ω", "🔥"]
    keys = [(key, content_digest(key)) for key in bounds]
    rows = content_digest("rows")
    text = "return " + literal({"parts": [[1, rows]], "keyParts": keys})
    assert referenced_shards(text, 1) == {rows, *(digest for _, digest in keys)}


@pytest.mark.parametrize("bad_bound", ["0", "1", r'"\n"', r'"\256"', r'"\065"', '"a\nb"'])
def test_directory_rejects_noncanonical_key_bounds(bad_bound: str) -> None:
    text = "return " + literal({"parts": [[1, "a" * 64]], "keyParts": [["key", "b" * 64]]})
    with pytest.raises(ValueError, match="shard"):
        expect_result(referenced_shards(text.replace('"key"', bad_bound), 1))


@pytest.mark.parametrize("bounds", [[1, 1], [2, 1], ["1", "2"]])
def test_directory_rejects_invalid_row_bounds(bounds: list[int | str]) -> None:
    rows = [(bound, "a" * 64) for bound in bounds]
    with pytest.raises(ValueError, match="row shards"):
        expect_result(referenced_shards("return " + literal({"parts": rows, "keyParts": []}), 2))


def test_inline_ids_can_share_names_with_shard_directories(tmp_path: Path) -> None:
    draft = Catalog(tmp_path, "1.0")
    spec = TableSpec([Field(name="Id", type="ref|string")])
    dataset = draft.add_rows("Lookup", spec, [["parts"], ["keyParts"], ["parts"]])
    assert not referenced_shards(draft.shards[dataset.digest].read_text(), dataset.count)


@pytest.mark.parametrize("separator", ["", ",,", ", ", ";"])
def test_directory_requires_exact_shard_separators(separator: str) -> None:
    text = "return " + literal({"parts": [[1, "a" * 64], [2, "b" * 64]], "keyParts": []})
    with pytest.raises(ValueError, match="shard"):
        expect_result(referenced_shards(text.replace("},{", "}" + separator + "{"), 2))


def test_only_exhaustive_single_build_results_can_be_released(tmp_path: Path) -> None:
    draft = Catalog(tmp_path, "1.2", expected=frozenset({"Known", "Absent"}))
    empty = draft.add_rows("Known", TableSpec(), [])
    assert empty.count == 0
    with pytest.raises(ValueError, match="every discovered table"):
        expect_result(CatalogRelease(draft, {}, "1.2", "a" * 64))
    with pytest.raises(ValueError, match="Duplicate"):
        draft.record("Known", TableIssue.ERROR)
    draft.record("Absent", TableIssue.ABSENT)
    with pytest.raises(ValueError, match="builds differ"):
        expect_result(CatalogRelease(draft, {}, "1.3", "a" * 64))
    result = CatalogRelease(draft, {}, "1.2", "a" * 64)
    assert read_manifest(result.text) == {"Known": empty}
    draft.shards.clear()
    assert empty.digest in result.shards
    with pytest.raises(ValueError, match="directories"):
        expect_result(CatalogRelease(draft, {}, "1.2", "a" * 64))


def test_a_missing_table_never_replaces_prior_data_with_zero_rows(tmp_path: Path) -> None:
    old = Catalog(tmp_path / "old", "1.0")
    previous = old.add("Old", records())
    new = Catalog(tmp_path / "new", "1.1", expected=frozenset({"old", "Empty"}))
    new.record("old", TableIssue.ABSENT)
    expect_result(new.add_rows("Empty", TableSpec(), []))
    release = CatalogRelease(new, old.tables, "1.1", "a" * 64)
    assert release.retained == {"Old": previous}
    assert read_manifest(release.text)["Old"].count == ROW_COUNT
    assert read_manifest(release.text)["Empty"].count == 0


def test_incomplete_catalog_with_a_valid_current_index_cannot_be_activated(tmp_path: Path) -> None:
    from pypoe.game.schemas import load_for_poe2_patch

    build = "1.0.0.4.3"
    catalog = Catalog(
        tmp_path,
        build,
        expected=frozenset({"Stats"}),
        layout_digest=load_for_poe2_patch(build).layout_digest(),
    )
    expect_result(catalog.add_rows("Stats", TableSpec(), []))
    with pytest.raises(ValueError, match="Incomplete catalog"):
        expect_result(
            CatalogRelease(
                catalog,
                {},
                catalog.build,
                "5d467c0d5931f7c1703657437953725f7f6ec0f40a424e2b371f60562202c7a4",
            )
        )


def test_matching_index_cannot_authorize_an_unreviewed_layout(tmp_path: Path) -> None:
    catalog = Catalog(tmp_path, "1.0.0.4.3", expected=frozenset({"Stats"}), layout_digest="0" * 64)
    expect_result(catalog.add_rows("Stats", TableSpec(), []))
    with pytest.raises(ValueError, match="Physical schema"):
        expect_result(
            CatalogRelease(
                catalog,
                {},
                catalog.build,
                "5d467c0d5931f7c1703657437953725f7f6ec0f40a424e2b371f60562202c7a4",
            )
        )


@pytest.mark.parametrize("damage", ["missing", "extra", "modified", "deleted"])
def test_release_requires_exactly_the_reachable_verified_shards(
    tmp_path: Path, damage: str
) -> None:
    draft = Catalog(tmp_path, "1.2", 1600, expected=frozenset({"Records"}))
    root = draft.add("Records", records())
    release = CatalogRelease(draft, {}, draft.build, "a" * 64)
    assert release.shards == draft.shards
    child = next(digest for digest in draft.shards if digest != root.digest)
    if damage == "missing":
        del draft.shards[child]
    elif damage == "extra":
        expect_result(draft.store("42"))
    elif damage == "modified":
        _write_bytes(draft.shards[child], b"return {}")
    else:
        draft.shards[child].unlink()
    with pytest.raises(ValueError, match="shard"):
        expect_result(CatalogRelease(draft, {}, draft.build, "a" * 64))


def test_partial_table_cannot_claim_a_complete_dataset(tmp_path: Path) -> None:
    source = records()
    expect_result(source.table_data.pop())
    with pytest.raises(ValueError, match="row count"):
        expect_result(Catalog(tmp_path, "1.2").add("Records", source))
