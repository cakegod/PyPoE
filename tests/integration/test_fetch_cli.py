import json
import struct
from unittest.mock import Mock

import pytest

from PyPoE.cli.frontend import main_cli
from PyPoE.game.formats.dat import DAT_FILE_MAGIC_NUMBER
from PyPoE.game.formats.table_paths import TableFile, poe2_tables
from PyPoE.game.source import fetch
from PyPoE.game.source import manifest as cache_manifest
from PyPoE.game.storage.bundle import ENCODE_TYPES, Index
from PyPoE.game.storage.filesystem import FileSystem

TABLE = "Data/ItemClasses.datc64"  # Fallback from Data/Balance for this PoE 2 cache.
BUNDLE = "test.bundle.bin"
RAW_DAT = struct.pack("<I", 0) + DAT_FILE_MAGIC_NUMBER


def test_table_discovery_reconciles_new_tables_and_missing_schema_entries():
    index = Mock()
    index.get_dir_record.return_value.files = ["new.datc64", "known.datc64", "skip.txt"]

    def get(path):
        if path not in {"Data/known.datc64", "Data/Balance/new.datc64"}:
            raise FileNotFoundError
        return path

    index.get_file_record.side_effect = lambda path: get(path.replace("Known", "known"))
    assert list(poe2_tables(index, ["Known.dat", "Old.dat"])) == [
        TableFile("Known.dat", "Data/Known.datc64", True),
        TableFile("new.dat", "Data/Balance/new.datc64", False),
        TableFile("Old.dat", None, True),
    ]


def _bundle(data):
    # Oodle raw block in a single Kraken chunk. No native encoder is needed.
    raw = b"\x4c\x06" + data
    size = len(data)
    return (
        struct.pack("<III", size, len(raw), 52)
        + struct.pack("<IIQQIIIIII", ENCODE_TYPES.KRAKEN, 0, size, len(raw), 1, 256, 0, 0, 0, 0)
        + struct.pack("<I", len(raw))
        + raw
    )


@pytest.fixture
def fetch_fixture(tmp_path, monkeypatch):
    table_hash = 0xA6871C8FFA4A0449  # FNV-1a of b"data/itemclasses.datc64++".
    index = _bundle(
        struct.pack("<II4sII", 1, 4, b"test", len(RAW_DAT), 1)
        + struct.pack("<QIII", table_hash, 0, 0, len(RAW_DAT))
        + struct.pack("<IQIII", 1, 0x07E47507B4A92E53, 0, 0, 0)
        + _bundle(b"\0")
    )
    downloads = {"_.index.bin": index, BUNDLE: _bundle(RAW_DAT)}
    calls = []

    def download(url, destination):
        name = url.rsplit("/", 1)[-1]
        calls.append(name)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(downloads[name])

    monkeypatch.setattr(fetch, "download", download)

    def run(*extra):
        return main_cli(["data", "download", "0.0.0", "--cache", str(tmp_path), *extra])

    return run, tmp_path / "0.0.0", calls, downloads


def test_fetch_cache_hit_and_refetch(fetch_fixture):
    run, root, calls, _ = fetch_fixture
    assert run("--table", "ItemClasses") == 0
    assert calls == ["_.index.bin", BUNDLE]
    path = root / Index.PATH
    assert path.is_file()
    assert FileSystem(str(root)).get_file(TABLE) == RAW_DAT
    manifest = root / "manifest.json"
    content = json.loads(manifest.read_text())
    assert content["tables"] == {"Data/Balance/ItemClasses.datc64": BUNDLE}

    calls.clear()
    assert run("--table", "ItemClasses", "--check") == 0
    assert run("--table", "ItemClasses") == 0
    assert calls == []

    bundle = root / "Bundles2" / BUNDLE
    for invalidate in (lambda: bundle.unlink(), lambda: bundle.write_bytes(b"corrupt")):
        invalidate()
        assert run("--table", "ItemClasses", "--check") == 1
        assert calls == []
        assert run("--table", "ItemClasses") == 0
        assert calls == [BUNDLE]
        calls.clear()

    assert run("--table", "ItemClasses", "--force") == 0
    assert calls == ["_.index.bin", BUNDLE]


def test_failed_verification_never_marks_cache_complete(fetch_fixture, capsys):
    run, root, calls, downloads = fetch_fixture
    downloads[BUNDLE] = _bundle(b"too short")
    assert run("--table", TABLE) == 1
    assert "is short" in capsys.readouterr().err
    assert not (root / "manifest.json").exists()
    calls.clear()
    assert run("--table", TABLE, "--check") == 1
    assert calls == []


def test_full_request_reuses_partial_download_then_clears_the_marker(fetch_fixture):
    run, root, calls, _ = fetch_fixture
    assert run("--table", "ItemClasses") == 0
    assert cache_manifest.download_needed(root)
    calls.clear()
    assert run() == 0
    assert not cache_manifest.download_needed(root)
    assert not calls
    assert run("--table", "ItemClasses", "--force") == 0
    assert not cache_manifest.download_needed(root)


def test_discover_tables_then_check_without_downloading(fetch_fixture, monkeypatch, capsys):
    run, root, calls, _ = fetch_fixture
    assert run("--check") == 1
    assert "cache incomplete:" in capsys.readouterr().err
    assert calls == []

    assert run() == 0
    assert calls == ["_.index.bin", BUNDLE]
    content = json.loads((root / "manifest.json").read_text())
    assert content["tables"] == {TABLE: BUNDLE}
    capsys.readouterr()

    index_reads = []
    read_index = fetch.read_index

    def track_index(path):
        index_reads.append(path)
        return read_index(path)

    monkeypatch.setattr(fetch, "read_index", track_index)
    calls.clear()
    assert run("--table", TABLE, "--check") == 0
    assert index_reads == []  # Explicit requests can use the manifest alone.
    assert "cache complete:" in capsys.readouterr().out
    assert run("--check") == 0
    assert index_reads == [root / Index.PATH]
    assert "cache complete:" in capsys.readouterr().out
    assert calls == []


def test_discovery_check_can_see_a_bundle_completed_during_validation(
    fetch_fixture, monkeypatch, capsys
):
    run, root, calls, downloads = fetch_fixture
    assert run() == 0
    capsys.readouterr()
    bundle = root / "Bundles2" / BUNDLE
    bundle.unlink()
    cache_is_valid = fetch.cache_is_valid
    attempts = []

    def finish_bundle_after_check(*args):
        valid = cache_is_valid(*args)
        attempts.append(valid)
        if not valid:
            bundle.write_bytes(downloads[BUNDLE])
        return valid

    monkeypatch.setattr(fetch, "cache_is_valid", finish_bundle_after_check)
    calls.clear()
    assert run("--check") == 0
    assert attempts == [False, True]
    assert calls == []
    assert capsys.readouterr().out == f"cache complete: {root} (2 files)\n"


def test_manifest_keeps_valid_entries_when_others_are_malformed(tmp_path):
    path = tmp_path / "manifest.json"
    entry = {"size": 20, "sha256": "a" * 64}
    path.write_text(
        json.dumps(
            {
                "patch": "0.0.0",
                "files": {"valid": entry, "bad_size": {"size": True, "sha256": "abcd"}},
                "tables": {"valid": "test.bundle.bin", "bad_bundle": 5},
            }
        )
    )
    assert cache_manifest.load_manifest(path) == cache_manifest.CacheManifest(
        fetch.PatchVersion("0.0.0"),
        {"valid": cache_manifest.FileDigest(20, "a" * 64)},
        {"valid": "test.bundle.bin"},
    )


def test_invalid_patch_is_rejected_before_fetching(fetch_fixture, capsys):
    _, _, calls, _ = fetch_fixture
    with pytest.raises(SystemExit) as exc:
        main_cli(["data", "download", "../invalid", "--table", TABLE])
    assert exc.value.code == 2
    assert calls == []
    assert "Invalid patch version" in capsys.readouterr().err


def test_fetch_then_export_from_default_cache(fetch_fixture, tmp_path, monkeypatch):
    _, _, calls, _ = fetch_fixture
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path))
    monkeypatch.delenv("PYPOE2_DATA_DIR", raising=False)
    assert main_cli(["data", "download", "0.0.0", "--table", "ItemClasses"]) == 0
    assert calls == ["_.index.bin", BUNDLE]
    output = tmp_path / "out" / "itemclasses.json"
    assert main_cli(["export", "table", "ItemClasses", "--patch", "0.0.0", "-o", str(output)]) == 0
    assert json.loads(output.read_text())[0]["filename"] == "ItemClasses.dat"
    assert main_cli(["data", "download", "0.0.0", "--table", "ItemClasses", "--check"]) == 0
    assert calls == ["_.index.bin", BUNDLE]
    assert not (tmp_path / ".PyPoE").exists()


@pytest.fixture
def nested_bundle(fetch_fixture, monkeypatch):
    from types import SimpleNamespace

    _, _, _, downloads = fetch_fixture
    nested = "data/statdescriptions/specific_skill_stat_descriptions/example/statset_0.csd"
    translations = "stats.bundle.bin"
    downloads[translations] = _bundle(b"translation")
    read_index = fetch.read_index

    def with_skill_description(path):
        index = read_index(path)
        folder, name = nested.rsplit("/", 1)
        monkeypatch.setitem(index.directories, 123, SimpleNamespace(path=folder, files=[name]))
        get = index.get_file_record
        record = SimpleNamespace(
            bundle=SimpleNamespace(file_name=translations), span=SimpleNamespace(end=11)
        )
        monkeypatch.setattr(
            index, "get_file_record", lambda key: record if key == nested else get(key)
        )
        return index

    monkeypatch.setattr(fetch, "read_index", with_skill_description)
    return translations


def test_full_cache_verifies_nested_stat_descriptions(fetch_fixture, nested_bundle):
    run, root, calls, _ = fetch_fixture
    translations = nested_bundle
    assert run() == 0
    assert translations in calls
    calls.clear()
    assert run("--check") == 0
    (root / "Bundles2" / translations).unlink()
    assert cache_manifest.download_needed(root)
    assert run("--check") == 1
    assert calls == []
    assert run() == 0
    assert calls == [translations]
    assert not cache_manifest.download_needed(root)


def test_pinned_index_rejects_mislabeled_build_and_changed_index(fetch_fixture):
    run, root, _, _ = fetch_fixture
    assert run() == 0
    patch = fetch.PatchVersion("0.0.0")
    assert cache_manifest.pinned_index_sha256(root, patch) == cache_manifest.sha256(
        root / Index.PATH
    )
    with pytest.raises(ValueError, match="Requested build"):
        cache_manifest.pinned_index_sha256(root, fetch.PatchVersion("0.0.1"))
    (root / Index.PATH).write_bytes(b"not the pinned index")
    with pytest.raises(ValueError, match="does not match"):
        cache_manifest.pinned_index_sha256(root, patch)


def test_release_catalog_from_a_real_cache_and_saved_wiki(fetch_fixture, tmp_path):
    run, root, calls, _ = fetch_fixture
    assert run() == 0
    calls.clear()
    saved = tmp_path / "saved.jsonl"
    saved.write_text(
        json.dumps(
            {"title": "Other", "page_id": 1, "revision": 1, "text": "Text", "server_time": "now"}
        )
    )
    output = tmp_path / "release"
    assert (
        main_cli(
            [
                "update",
                "run",
                "--patch",
                "0.0.0",
                "--data-dir",
                str(root),
                "--snapshot",
                str(saved),
                "--only",
                "data",
                "--create",
                "--install-site",
                "-o",
                str(output),
            ]
        )
        == 0
    )
    [report] = output.glob("0.0.0/*/report.json")
    tables = json.loads((report.parent / "tables.json").read_text())
    assert tables["ItemClasses"]["count"] == 0
    assert tables["ItemClasses"]["status"] == "ready"
    assert tables["BaseItemTypes"]["status"] == "absent"
    [path] = (report.parent / "data").glob("*.lua")
    plan = [json.loads(row) for row in (report.parent / "plan.jsonl").read_text().splitlines()]
    assert [r["title"] for r in plan][-2:] == [
        "Module:PyPoE/data/" + path.stem,
        "Module:PyPoE/catalog",
    ]
    assert json.loads(report.read_text())["sources"]["data"]["tables"] == 1
    assert calls == []


@pytest.mark.parametrize("interrupt", [False, True])
def test_interrupted_download_resumes_only_verified_files(
    fetch_fixture, nested_bundle, monkeypatch, interrupt
):
    run, root, calls, _ = fetch_fixture
    download = fetch.download

    def stop_after_first(url, destination):
        if url.endswith("/" + BUNDLE):
            if interrupt:
                raise KeyboardInterrupt
            destination.write_bytes(_bundle(b"short"))
        else:
            download(url, destination)

    monkeypatch.setattr(fetch, "download", stop_after_first)
    assert run() == (130 if interrupt else 1)
    manifest = json.loads((root / "manifest.json").read_text())
    assert set(manifest["files"]) == {Index.PATH, "Bundles2/" + nested_bundle}
    assert cache_manifest.download_needed(root)
    assert not manifest["tables"]
    assert not (root / "Bundles2" / BUNDLE).exists()
    assert not list(root.rglob("*.part"))
    assert run("--check") == 1

    monkeypatch.setattr(fetch, "download", download)
    calls.clear()
    assert run() == 0
    assert calls == [BUNDLE]
    assert run("--check") == 0
    assert not cache_manifest.download_needed(root)


@pytest.mark.parametrize("damaged", ["_.index.bin", BUNDLE])
def test_failed_force_keeps_the_last_verified_file(fetch_fixture, damaged):
    run, root, _, downloads = fetch_fixture
    assert run() == 0
    manifest = (root / "manifest.json").read_bytes()
    downloads[damaged] = _bundle(b"short")
    assert run("--force") == 1
    assert (root / "manifest.json").read_bytes() == manifest
    assert not list(root.rglob("*.part"))
    assert run("--check") == 0
    assert FileSystem(str(root)).get_file(TABLE) == RAW_DAT


def test_manifest_drops_stale_tables_for_a_replaced_index(tmp_path):
    path = tmp_path / "manifest.json"
    build = fetch.PatchVersion("1.2.3")
    first = cache_manifest.FileDigest(12, "0" * 64)
    second = cache_manifest.FileDigest(14, "1" * 64)
    cache_manifest.save_manifest(
        path, cache_manifest.CacheManifest(build, {Index.PATH: first}, {"a": BUNDLE})
    )
    new = cache_manifest.CacheManifest(build, {Index.PATH: second}, {"b": BUNDLE})
    assert cache_manifest.save_manifest(path, new) == new
    assert cache_manifest.load_manifest(path) == new


@pytest.mark.parametrize(
    "name", ["../bad.bundle.bin", "/root.bundle.bin", "not-a-bundle", "D:/bad.bundle.bin"]
)
def test_bundle_filenames_must_stay_inside_the_cache(name):
    with pytest.raises(ValueError, match="Invalid bundle path"):
        cache_manifest.bundle_path(name)


def test_download_supports_indexed_names_with_spaces(tmp_path, monkeypatch):
    from io import BytesIO

    def read(url, timeout):
        assert url == "https://example.org/Bundles2/folders/traditional%20chinese.bundle.bin"
        return BytesIO(b"payload")

    monkeypatch.setattr(fetch.urllib.request, "urlopen", read)
    name = cache_manifest.bundle_path("folders/traditional chinese.bundle.bin")
    fetch.download(f"https://example.org/Bundles2/{name}", tmp_path / name)
    assert (tmp_path / name).read_bytes() == b"payload"
