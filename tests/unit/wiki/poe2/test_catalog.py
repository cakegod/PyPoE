import json
from pathlib import Path

import pytest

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

_FIXTURES = Path(__file__).resolve().parents[4] / "goose/release/tests/fixtures"
_SAMPLE_ROWS = 2


def _seed(draft: Catalog, name: str, *, split: bool = False) -> Dataset:
    # Consumer tests only need a complete set of fixed shards, never a DAT reader.
    if split:
        rows = draft.store('{{"a"},{"b"}}')
        keys = draft.store('{["a"]=1,["b"]=2}')
        digest = draft.store(literal({"parts": [[_SAMPLE_ROWS, rows]], "keyParts": [["b", keys]]}))
        dataset = Dataset(name, digest, _SAMPLE_ROWS, "Id", draft.build)
    else:
        body = (_FIXTURES / "catalog-empty.lua").read_text().removeprefix("return ")
        dataset = Dataset(name, draft.store(body), 0, "", draft.build)
    draft.record(name, dataset)
    return dataset


@pytest.mark.ported("catalog.goose")
def test_catalog_retains_failed_table_with_actual_build(tmp_path: Path) -> None:
    first = Catalog(tmp_path, "1.0")
    expect_result(_seed(first, "Records", split=True))
    old = read_manifest(first.manifest())
    assert old == first.tables
    second = Catalog(tmp_path, "1.1")
    second.record("records", TableIssue.ERROR)
    assert read_manifest(second.manifest(old))["Records"].build == "1.0"
    with pytest.raises(ValueError, match="edited"):
        expect_result(read_manifest(first.manifest() + " -- changed"))


def test_catalog_worker_contract(tmp_path: Path) -> None:
    build, index, layout = "0.0.0", "1" * 64, "2" * 64
    identity = (build, index, layout)
    paths: dict[str, str | None] = {"Empty": "Data/Empty.dat", "Missing": "Data/Missing.dat"}
    stage = tmp_path / "stage"
    seed = Catalog(stage / "data", build)
    ds = _seed(seed, "Empty")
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
    expect_result(_seed(catalog, "Records", split=True))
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
    root = _seed(catalog, "Records", split=True)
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
def test_inline_ids_can_share_names_with_shard_directories() -> None:
    text = 'return {["fields"]={"Id"},["rows"]={{"parts"},{"keyParts"}},["ids"]={["parts"]=1,["keyParts"]=2}}'
    assert not referenced_shards(text, _SAMPLE_ROWS)


@pytest.mark.parametrize("separator", ["", ",,", ", ", ";"])
@pytest.mark.ported("catalog.goose")
def test_directory_requires_exact_shard_separators(separator: str) -> None:
    text = "return " + literal({"parts": [[1, "a" * 64], [2, "b" * 64]], "keyParts": []})
    with pytest.raises(ValueError, match="shard"):
        expect_result(referenced_shards(text.replace("},{", "}" + separator + "{"), 2))


@pytest.mark.ported("catalog.goose")
def test_only_exhaustive_single_build_results_can_be_released(tmp_path: Path) -> None:
    draft = Catalog(tmp_path, "1.2", expected=frozenset({"Known", "Absent"}))
    empty = _seed(draft, "Known")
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
    previous = _seed(old, "Old", split=True)
    new = Catalog(tmp_path / "new", "1.1", expected=frozenset({"old", "Empty"}))
    new.record("old", TableIssue.ABSENT)
    expect_result(_seed(new, "Empty"))
    release = CatalogRelease(new, old.tables, "1.1", "a" * 64)
    assert release.retained == {"Old": previous}
    assert read_manifest(release.text)["Old"].count == _SAMPLE_ROWS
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
    expect_result(_seed(catalog, "Stats"))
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
    expect_result(_seed(catalog, "Stats"))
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
    root = _seed(draft, "Records", split=True)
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
