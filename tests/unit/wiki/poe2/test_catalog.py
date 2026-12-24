import json
from typing import TYPE_CHECKING

import pytest

from pypoe.game.formats.dat import DatRecord, Table
from pypoe.game.schemas.fields import Field, Specification, TableSpec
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

from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from pypoe.game.formats.dat import DatCell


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


@pytest.mark.ported("catalog.goose")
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


@pytest.mark.ported("catalog.goose")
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


@pytest.mark.ported("catalog.goose")
def test_zero_is_an_id_and_never_the_blank_group(tmp_path: Path) -> None:
    catalog = Catalog(tmp_path, "1.0")
    spec = TableSpec([Field(name="Id", type="int")])
    entry = catalog.add_rows("Numbers", spec, [[0], [None]])
    assert catalog.unindexed == {"Numbers": {"": [1]}}
    assert '["ids"]={["0"]=1}' in catalog.shards[entry.digest].read_text()
    expect_result(catalog.add_rows("Repeated", spec, [[0], [0]]))
    assert catalog.unindexed["Repeated"] == {"0": [0, 1]}


@pytest.mark.ported("catalog.goose")
def test_missing_and_duplicate_ids_report_exact_rows_without_changing_lua_keys(
    tmp_path: Path,
) -> None:
    catalog = Catalog(tmp_path, "1.0")
    data = table([Field(name="Id", type="ref|string")], [["dup"], [""], ["dup"], [None], ["dup"]])
    entry = catalog.add("Lookup", data)
    assert catalog.unindexed == {"Lookup": {"dup": [0, 2, 4], "": [1, 3]}}
    assert '["ids"]={["dup"]=0}' in catalog.shards[entry.digest].read_text()


@pytest.mark.ported("catalog.goose")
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


@pytest.mark.ported("catalog.goose")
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


@pytest.mark.ported("catalog.goose")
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


@pytest.mark.ported("catalog.goose")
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


def test_catalog_worker_contract(tmp_path: Path) -> None:
    build, index, layout = "0.0.0", "1" * 64, "2" * 64
    identity = (build, index, layout)
    paths: dict[str, str | None] = {"Empty": "Data/Empty.dat", "Missing": "Data/Missing.dat"}
    stage = tmp_path / "stage"
    seed = Catalog(stage / "data", build)
    ds = seed.add_rows("Empty", TableSpec(), [])
    seed.record("Missing", TableIssue.ERROR)
    report: dict[str, dict[str, object]] = {
        "Empty": {
            "path": paths["Empty"],
            "sha256": index,
            "fields": [],
            "name": ds.name,
            "digest": ds.digest,
            "count": ds.count,
            "key": ds.key,
            "build": build,
            "status": "ready",
        },
        "Missing": {"path": paths["Missing"], "status": "error", "reason": "Missing bundle"},
    }
    _write_text(stage / "catalog.lua", seed.manifest())
    _write_text(stage / "tables.json", json.dumps(report))
    evidence = "\t".join(identity) + "\n"

    def read(status: int = 1, claim: str = evidence) -> Catalog:
        return catalog_builder.read_draft(stage, paths, identity, status, claim)[0]

    assert read().failures == {"Missing"}
    for claim in (
        evidence.replace(index, layout),
        evidence.replace(layout, index),
        evidence.replace(build, "0.0.1"),
        "",
    ):
        with pytest.raises(ValueError, match="identity"):
            _ = read(claim=claim)
    with pytest.raises(ValueError, match="status"):
        _ = read(status=0)
    _write_text(stage / "tables.json", json.dumps({"Empty": report["Empty"]}))
    with pytest.raises(ValueError, match="discovery"):
        _ = read()
    _write_text(stage / "tables.json", json.dumps(report))
    for field, value, error in (
        ("path", "Data/Other.dat", "path"),
        ("count", False, "ready table"),
        ("unindexed", {"bad": [0, 0]}, "unindexed"),
        ("build", "0.1.1", "ready table"),
    ):
        altered = {**report, "Empty": {**report["Empty"], field: value}}
        _write_text(stage / "tables.json", json.dumps(altered))
        with pytest.raises(ValueError, match=error):
            _ = read()
    _write_text(stage / "tables.json", json.dumps(report))
    extra = stage / "data" / ("5" * 64 + ".lua")
    extra.symlink_to(seed.shards[ds.digest])
    with pytest.raises(ValueError, match="shard"):
        _ = read()
    extra.unlink()
    out = tmp_path / "out"
    out.mkdir()
    _write_text(out / "catalog.lua", "do not replace")
    with pytest.raises(FileExistsError):
        _ = catalog_builder.install_draft(stage, out, read())
    assert (out / "catalog.lua").read_text() == "do not replace"
    assert not (out / "tables.json").exists()
    assert not (out / "data").exists()
    out = tmp_path / "good"
    out.mkdir()
    _write_text(out / "other-topic.txt", "keep")
    installed = catalog_builder.install_draft(stage, out, read())
    assert installed.outcomes == seed.outcomes
    assert installed.shards == {ds.digest: out / "data" / (ds.digest + ".lua")}
    assert (out / "other-topic.txt").read_text() == "keep"
    _write_text(seed.shards[ds.digest], "corrupt")
    with pytest.raises(ValueError, match="Corrupt"):
        _ = read()


@pytest.mark.ported("catalog.goose")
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


@pytest.mark.ported("catalog.goose")
def test_lua_literals_are_data_and_large_ids_are_exact() -> None:
    assert literal(2**64 - 1) == '"18446744073709551615"'
    assert literal([0, False, None, "\x00"]) == '{0,false,nil,"\\000"}'
    assert literal({'quote"': "\\x"}) == '{["quote\\""]="\\\\x"}'
    with pytest.raises(ValueError, match="Unrepresentable"):
        expect_result(literal(float("nan")))


@pytest.mark.ported("catalog.goose")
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
@pytest.mark.ported("catalog.goose")
def test_catalog_release_rejects_unsearchable_key_ranges(tmp_path: Path, bounds: list[str]) -> None:
    draft = Catalog(tmp_path, "1.0", expected=frozenset({"Lookup"}))
    rows = draft.store('{{"a"},{"z"}}')
    keys = [(key, draft.store(literal({key: i}))) for i, key in enumerate(bounds, 1)]
    root = draft.store(literal({"parts": [[2, rows]], "keyParts": keys}))
    draft.record("Lookup", Dataset("Lookup", root, 2, "Id", draft.build))
    with pytest.raises(ValueError, match="key shards"):
        expect_result(CatalogRelease(draft, {}, draft.build, "a" * 64))


@pytest.mark.ported("catalog.goose")
def test_directory_orders_decoded_keys_including_escaped_characters() -> None:
    bounds = ["\x00", "\n", '"', "0", "A", "\\", "\\000", "a", "},{", "\x7f", "Ω", "🔥"]
    keys = [(key, content_digest(key)) for key in bounds]
    rows = content_digest("rows")
    text = "return " + literal({"parts": [[1, rows]], "keyParts": keys})
    assert referenced_shards(text, 1) == {rows, *(digest for _, digest in keys)}


@pytest.mark.parametrize("bad_bound", ["0", "1", r'"\n"', r'"\256"', r'"\065"', '"a\nb"'])
@pytest.mark.ported("catalog.goose")
def test_directory_rejects_noncanonical_key_bounds(bad_bound: str) -> None:
    text = "return " + literal({"parts": [[1, "a" * 64]], "keyParts": [["key", "b" * 64]]})
    with pytest.raises(ValueError, match="shard"):
        expect_result(referenced_shards(text.replace('"key"', bad_bound), 1))


@pytest.mark.parametrize("bounds", [[1, 1], [2, 1], ["1", "2"]])
@pytest.mark.ported("catalog.goose")
def test_directory_rejects_invalid_row_bounds(bounds: list[int | str]) -> None:
    rows = [(bound, "a" * 64) for bound in bounds]
    with pytest.raises(ValueError, match="row shards"):
        expect_result(referenced_shards("return " + literal({"parts": rows, "keyParts": []}), 2))


@pytest.mark.ported("catalog.goose")
def test_inline_ids_can_share_names_with_shard_directories(tmp_path: Path) -> None:
    draft = Catalog(tmp_path, "1.0")
    spec = TableSpec([Field(name="Id", type="ref|string")])
    dataset = draft.add_rows("Lookup", spec, [["parts"], ["keyParts"], ["parts"]])
    assert not referenced_shards(draft.shards[dataset.digest].read_text(), dataset.count)


@pytest.mark.parametrize("separator", ["", ",,", ", ", ";"])
@pytest.mark.ported("catalog.goose")
def test_directory_requires_exact_shard_separators(separator: str) -> None:
    text = "return " + literal({"parts": [[1, "a" * 64], [2, "b" * 64]], "keyParts": []})
    with pytest.raises(ValueError, match="shard"):
        expect_result(referenced_shards(text.replace("},{", "}" + separator + "{"), 2))


@pytest.mark.ported("catalog.goose")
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


@pytest.mark.ported("catalog.goose")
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


@pytest.mark.ported("catalog.goose")
def test_incomplete_catalog_with_a_valid_current_index_cannot_be_activated(tmp_path: Path) -> None:
    build = "1.0.0.4.3"
    # Use the reviewed historical layout pin paired with the audited index.
    # The current schema loader can evolve independently of this coverage test.
    catalog = Catalog(
        tmp_path,
        build,
        expected=frozenset({"Stats"}),
        layout_digest="55b061030c262a27cb9f810198b6ede05e515ae45fe2905e025f2b0b6d72130a",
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


@pytest.mark.ported("catalog.goose")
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
@pytest.mark.ported("catalog.goose")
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


@pytest.mark.ported("catalog.goose")
def test_partial_table_cannot_claim_a_complete_dataset(tmp_path: Path) -> None:
    source = records()
    expect_result(source.table_data.pop())
    with pytest.raises(ValueError, match="row count"):
        expect_result(Catalog(tmp_path, "1.2").add("Records", source))
