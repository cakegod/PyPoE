"""Exercise the complete asset review path without touching the live wiki."""

import hashlib
import json
import time
from contextlib import ExitStack
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING, ClassVar, cast, override
from unittest.mock import Mock

import pytest
from PIL import Image

from pypoe.cli.frontend import main_cli
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.wiki import artwork as assets
from pypoe.wiki.api import Snapshot, WikiAPI
from pypoe.wiki.release.shared_icons import Upload
from pypoe.wiki.sites import POE1, POE2
from tests.conftest import write_bytes, write_text
lazy from tests._native import Native

if TYPE_CHECKING:
    from collections.abc import Callable, Collection, Iterator

ALPHA_OUTLINE_THRESHOLD = 2
DEFERRED_PIXEL_COUNT = 2
RATE_LIMIT_NEXT_QUERY = 130
INTERRUPTED_BATCH_STRIDE = 2
THIRD_UPLOAD = 3
FOURTH_UPLOAD = 4


def load_json(text: str | bytes) -> dict[str, object]:
    value = cast("object", json.loads(text))
    assert isinstance(value, dict)
    return cast("dict[str, object]", cast("object", value))


class _CallArgs:
    kwargs: ClassVar[dict[str, object]] = {}


class _Call:
    return_value: object = None
    side_effect: object = None
    call_count: int = 0
    call_args: _CallArgs = _CallArgs()

    def __call__(self, *args: object, **kwargs: object) -> object:
        del args, kwargs
        raise NotImplementedError

    def assert_not_called(self) -> None: ...
    def assert_called_once(self) -> None: ...
    @staticmethod
    def assert_called_once_with(*args: object, **kwargs: object) -> None:
        del args, kwargs


class _SessionMock(Mock):
    get: _Call


class _ImageResponse:
    status_code: int = 200
    headers: ClassVar[dict[str, str]] = {}

    @staticmethod
    def iter_content(chunk_size: int = 0) -> list[bytes]:
        del chunk_size
        return [b"another file"]


class _FsMock(Mock):
    dds: _Call


class _ApiMock(Mock):
    site: object
    title_limit: int
    login_reader: _Call
    image_for_sha1: _Call
    linked_images: _Call
    snapshots: _Call
    file_states: _Call
    login: _Call
    upload_png: _Call
    enable_edits: _Call
    save: _Call
    image_index: _Call
    image_bytes: _Call
    session: _SessionMock
    next_query: int
    request_stats: dict[str, int]
    list_limit: int

    @override
    def reset_mock(
        self,
        visited: dict[int, int] | None = None,
        *,
        return_value: bool = False,
        side_effect: bool = False,
    ) -> None:
        super().reset_mock(visited, return_value=return_value, side_effect=side_effect)


@pytest.mark.shared_native
def test_only_publish_accepts_approved_writes(native: Native | None) -> None:
    for command in ("upload-assets", "apply", "publish"):
        with pytest.raises(SystemExit):
            pytest.fail(str(main_cli(["wiki", command, "review"])))
    if native is not None:
        for word in ("upload-assets", "apply", "publish"):
            assert native("route.status", ["wiki", word, "review"]) == 2


def publish_files(
    api: _ApiMock,
    folder: Path,
    names: Collection[str] | None = None,
    *,
    batch_size: int = 25,
    verified: list[str] | None = None,
) -> None:
    """Build a real file approval before exercising the post-regeneration checks."""
    from tempfile import TemporaryDirectory

    from pypoe.wiki.release.approval import approve
    from pypoe.wiki.release.artwork import ReleaseArtwork
    from pypoe.wiki.release.log import Change, ReleaseLog
    from pypoe.wiki.release.review import Review
    from pypoe.wiki.release.writer import ReleaseWriter

    plan, digest = assets.load_plan(folder)
    api.site = POE2
    api.title_limit = 500
    api.login_reader.return_value = {"edit", "upload"}
    changes: list[Change] = []
    for row in plan.get("files", []):
        file_name = row.get("name")
        sha256 = row.get("sha256")
        sha1 = row.get("sha1")
        if (
            row.get("status") != "missing"
            or not isinstance(file_name, str)
            or not isinstance(sha256, str)
            or not isinstance(sha1, str)
        ):
            continue
        if names is not None and file_name not in names:
            continue
        upload = Upload(file_name, sha256, sha1)
        changes.append(
            Change(
                "artwork",
                Snapshot("File:" + upload.name, 0, 0, "", "", 6),
                "",
                uploads=(upload,),
            )
        )
    with TemporaryDirectory() as root:
        with ReleaseLog(Path(root), DEFAULT_BUILD.value, publish=False) as preview:
            preview.metadata.update(
                data_dir="client",
                cache_file="cache",
                topics=["artwork"],
                create=False,
                language="English",
                bundle_index_sha256="0" * 64,
            )
            for change in changes:
                assert preview.propose(change)
            assert preview.finish(completed=True) == 0
        review = Review.read(preview.directory)
        approval = approve(review, review.changes)
        with ReleaseLog(
            Path(root), DEFAULT_BUILD.value, publish=True, approval=approval.digest
        ) as log:
            writer = ReleaseWriter(
                api, log, lambda: ("user", "password"), approval=approval, batch_size=batch_size
            )
            writer.prepare(changes)
            art = ReleaseArtwork(writer, folder, DEFAULT_BUILD, allow_download=False)
            art.folder, art.digest = folder, digest
            try:
                art.publish(changes)
            finally:
                if verified is not None:
                    verified.extend(_verified_titles(log.history.read_text().splitlines()))


def _verified_titles(lines: Collection[str]) -> list[str]:
    titles: list[str] = []
    for line in lines:
        event = load_json(line)
        title = event.get("title")
        if event.get("status") == "verified" and isinstance(title, str):
            titles.append(title[5:])
    return titles


def _zero_digest(*_: object) -> str:
    return "0" * 64


@pytest.fixture
def plan(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[_ApiMock, Path, dict[str, dict[str, object]]]:
    fs = _FsMock()
    buf = BytesIO()
    Image.new("RGBA", (3, 5), "red").save(buf, format="DDS")
    fs.dds.return_value = buf.getvalue()
    monkeypatch.setattr(assets, "CdnFileSystem", Mock(return_value=fs))
    monkeypatch.setattr("pypoe.export.context.DataContext", Mock())
    monkeypatch.setattr(assets, "pinned_index_sha256", _zero_digest)
    page = Snapshot("Other topic", 2, 123, "[[File:A.png]]", "timestamp")
    api = _ApiMock(spec=WikiAPI, site=POE2)
    api.image_for_sha1.return_value = None
    api.linked_images.return_value = [(page.title, "A.png"), (page.title, "Photo.jpg")]
    api.snapshots.return_value = {page.title: page}
    api.file_states.return_value = {
        "A.png": None,
        "B.png": "b" * 40,
        "C.png": "",
        "D.png": None,
        "Photo.jpg": None,
    }
    folder = tmp_path / "review"
    mapping = tmp_path / "map.json"
    write_text(
        mapping,
        '{"A.png":"Art/A.dds","B.png":"Art/B.dds","C.png":"Art/C.dds","d.png":"Art/D.dds","D.png":"Art/Other.dds"}',
    )
    assert (
        assets.stage_assets(
            api, tmp_path, DEFAULT_BUILD, folder, [page], mappings=[mapping], check_existing=True
        )
        is not None
    )
    api.login.assert_not_called()
    api.upload_png.assert_not_called()
    api.reset_mock()
    data = load_json((folder / "plan.json").read_text())
    files = data.get("files")
    assert isinstance(files, list)
    rows: dict[str, dict[str, object]] = {}
    for item in cast("list[object]", files):
        assert isinstance(item, dict)
        row = cast("dict[str, object]", cast("object", item))
        name = row.get("name")
        assert isinstance(name, str)
        rows[name] = row
    return api, folder, rows


@pytest.mark.shared_native
@pytest.mark.usefixtures("upload_backend")
def test_review_and_upload_only_missing_and_verify(
    plan: tuple[_ApiMock, Path, dict[str, dict[str, object]]],
) -> None:
    api, folder, rows = plan
    assert {name: r["status"] for name, r in rows.items()} == {
        "A.png": "missing",
        "B.png": "different",
        "C.png": "reserved",
        "D.png": "conflict",
        "Photo.jpg": "unmapped",
    }
    assert rows["A.png"]["dimensions"] == [3, 5]
    assert "Pixels not compared" in str(rows["B.png"]["error"])
    assert "Other topic" in str(rows["A.png"]["owners"])
    assert sorted(p.name for p in (folder / "images").iterdir()) == ["A.png", "B.png"]
    digest = rows["A.png"]["sha1"]
    api.file_states.side_effect = [{"A.png": None}, {"A.png": digest}, {"A.png": digest}]
    publish_files(api, folder)
    publish_files(api, folder, ["A.png"])
    api.upload_png.assert_called_once_with(
        "A.png", (folder / "images" / "A.png").read_bytes(), DEFAULT_BUILD.value
    )
    api.enable_edits.assert_called_once()
    api.save.assert_not_called()


@pytest.mark.parametrize(
    ("reason", "error"),
    [
        ("stale", "changed"),
        ("existing", "no longer missing"),
        ("tamper", "changed since preview"),
        ("not missing", "Select only missing"),
        ("traversal", "Invalid asset filename"),
        ("symlink", "Refusing image symlink"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("upload_backend")
def test_block_before_login(
    plan: tuple[_ApiMock, Path, dict[str, dict[str, object]]], reason: str, error: str
) -> None:
    api, folder, _ = plan
    image = folder / "images" / "A.png"
    selected = ["A.png"]
    api.file_states.return_value = {"A.png": None}
    if reason == "stale":
        api.snapshots.return_value = {"Other topic": None}
    elif reason == "existing":
        api.file_states.return_value = {"A.png": "7" * 40}
    elif reason == "tamper":
        write_bytes(image, b"changed")
    elif reason == "not missing":
        selected = ["B.png"]
    elif reason == "traversal":
        path = folder / "plan.json"
        write_text(path, path.read_text().replace("A.png", "../A.png"))
    else:
        image.unlink()
        image.symlink_to(folder / "images" / "B.png")
    _, digest = assets.load_plan(folder)
    with pytest.raises(ValueError, match=error):
        pytest.fail(str(assets.check_uploads(api, folder, selected, digest, DEFAULT_BUILD.value)))
    api.login.assert_not_called()
    api.upload_png.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("upload_backend")
def test_upload_verification_failure_never_retries(
    plan: tuple[_ApiMock, Path, dict[str, dict[str, object]]],
) -> None:
    api, folder, _ = plan
    api.file_states.return_value = {"A.png": None}
    with pytest.raises(ValueError, match="Cannot verify"):
        publish_files(api, folder, ["A.png"])
    api.upload_png.assert_called_once()


@pytest.mark.shared_native("art.assets.drafts")
@pytest.mark.usefixtures("check_native_calls")
def test_read_nested_wiki_and_same_build_jsonl(tmp_path: Path) -> None:
    draft = tmp_path / "drafts" / "gem.wiki"
    draft.parent.mkdir()
    write_text(draft, "{{Item}}")
    batch = tmp_path / "pages.jsonl"
    row = {"build": DEFAULT_BUILD.value, "status": "unheld", "title": "Forest", "text": "{{Area}}"}
    write_text(batch, json.dumps(row) + "\n")
    assert list(assets.drafts([draft.parent, batch], DEFAULT_BUILD)) == [
        (str(draft), "{{Item}}"),
        (f"{batch}:1 (Forest)", "{{Area}}"),
    ]
    for change in (
        {"build": "1.0.0.0"},
        {"status": "held"},
        {"match_only": True},
        {"hold": "check this"},
        {"review": "needs review"},
        {"local_only": "no publish"},
    ):
        write_text(batch, json.dumps(row | change))
        with pytest.raises(ValueError, match="expected an unheld draft"):
            pytest.fail(str(list(assets.drafts([batch], DEFAULT_BUILD))))


@pytest.mark.shared_native("art.assets.drafts")
@pytest.mark.usefixtures("check_native_calls")
def test_folder_includes_split_articles_but_not_held_drafts_notes_or_lua(tmp_path: Path) -> None:
    nested = tmp_path / "sub"
    nested.mkdir()
    article = nested / "item_Snow.txt"
    area = tmp_path / "area_Ice.txt"
    gem = nested / "Ice Gem (0010).wiki"
    for path in (article, area, gem):
        write_text(path, path.stem)
    for name in ("notes.txt", "item_Cold.lua", "area_Home - review.txt", "Cold - review.wiki"):
        write_bytes(nested / name, b"\xff")
    assert list(assets.drafts([tmp_path], DEFAULT_BUILD)) == [
        (str(file), file.stem) for file in (area, gem, article)
    ]
    with pytest.raises(ValueError, match="review"):
        pytest.fail(str(list(assets.drafts([nested / "area_Home - review.txt"], DEFAULT_BUILD))))


@pytest.mark.shared_native("art.assets.drafts")
@pytest.mark.usefixtures("check_native_calls")
def test_artwork_rejects_malformed_gem_export_manifests(tmp_path: Path) -> None:
    write_text(tmp_path / "gem.wiki", "{{Item}}", encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    write_text(manifest, "[]", encoding="utf-8")
    with pytest.raises(ValueError, match="expected a gem export object"):
        pytest.fail(str(list(assets.drafts([tmp_path], DEFAULT_BUILD))))
    write_text(manifest, "{}", encoding="utf-8")
    with pytest.raises(ValueError, match="missing gem_format"):
        pytest.fail(str(list(assets.drafts([tmp_path], DEFAULT_BUILD))))
    manifest.unlink()
    write_text(tmp_path / "gems.json", "{}", encoding="utf-8")
    with pytest.raises(ValueError, match="missing audit_version"):
        pytest.fail(str(list(assets.drafts([tmp_path], DEFAULT_BUILD))))


@pytest.mark.shared_native("art.assets.drafts")
@pytest.mark.usefixtures("check_native_calls")
def test_artwork_does_not_bypass_batch_export_review_metadata(tmp_path: Path) -> None:
    from pypoe.export.batch import PageFiles
    from pypoe.export.draft import Draft

    folder = tmp_path / "batch"
    with ExitStack() as stack:
        pages = PageFiles(folder, stack)
        for draft in (
            Draft("item", "Good", "{{Item}}"),
            Draft("item", "Held", "{{Item}}", hold="check"),
            Draft("item", "Local", "{{Item}}", match_only=True),
        ):
            pages.write(draft.title if draft.titles else None, draft.text.encode(), draft)
    for path in (tmp_path, folder, *folder.iterdir()):
        with pytest.raises(ValueError, match=r"batch export.*--output-dir"):
            pytest.fail(str(list(assets.drafts([path], DEFAULT_BUILD))))
    (folder / "pages.stream").unlink()
    for path in (tmp_path, folder, *folder.glob("*.wiki")):
        with pytest.raises(ValueError, match="batch export"):
            pytest.fail(str(list(assets.drafts([path], DEFAULT_BUILD))))


@pytest.mark.shared_native("art.assets.drafts")
@pytest.mark.usefixtures("check_native_calls")
def test_explicit_symlink_does_not_bypass_review_suffix(tmp_path: Path) -> None:
    held = tmp_path / "Ice - review.wiki"
    write_text(held, "{{Item}}")
    link = tmp_path / "Ice.wiki"
    try:
        link.symlink_to(held)
    except OSError:
        pytest.skip("File symlinks unavailable")
    with pytest.raises(ValueError, match="symlink"):
        pytest.fail(str(list(assets.drafts([link], DEFAULT_BUILD))))


@pytest.mark.shared_native
@pytest.mark.usefixtures("upload_backend")
def test_bound_selection_cannot_follow_a_changed_plan(
    plan: tuple[_ApiMock, Path, dict[str, dict[str, object]]],
) -> None:
    api, folder, _ = plan
    _, digest = assets.load_plan(folder)
    path = folder / "plan.json"
    write_text(path, path.read_text() + "\n")
    with pytest.raises(ValueError, match="plan changed"):
        pytest.fail(str(assets.check_uploads(api, folder, ["A.png"], digest, DEFAULT_BUILD.value)))
    api.enable_edits.assert_not_called()
    api.upload_png.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("upload_backend")
def test_shared_filename_groups_references_and_uploads_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = _ApiMock(spec=WikiAPI, site=POE2)
    api.linked_images.return_value = [("Key one", "Common_key.png"), ("Key two", "Common key.png")]
    api.file_states.return_value = {"Common key.png": None}
    image = BytesIO()
    Image.new("RGBA", (3, 5), "red").save(image, format="PNG")
    render = Mock(return_value=(image.getvalue(), (3, 5)))
    monkeypatch.setattr(assets, "_render", render)

    def fake_article_art(*_: object) -> list[assets.Artwork]:
        return [assets.Artwork("Common key.png", "Art/Key.dds", "inventory_icon")]

    monkeypatch.setattr(assets, "article_art", fake_article_art)
    rows, _ = assets.stage(
        tmp_path, api, Mock(), [], [("Key one", "a"), ("Key two", "b")], [], check_existing=True
    )
    [row] = rows
    row_data = cast("dict[str, object]", cast("object", row))
    assert row_data["owners"] == ["Key one", "Key two"]
    render.assert_called_once()
    write_text(
        tmp_path / "plan.json",
        json.dumps(
            {
                "wiki": POE2.api,
                "build": DEFAULT_BUILD.value,
                "format": 1,
                "revisions": {},
                "files": rows,
            }
        ),
    )
    api.snapshots.return_value = {}
    api.image_for_sha1.return_value = None
    api.file_states.side_effect = [
        {"Common key.png": None},
        {"Common key.png": row_data["sha1"]},
    ]
    publish_files(api, tmp_path)
    api.upload_png.assert_called_once()


@pytest.mark.shared_native
@pytest.mark.usefixtures("upload_backend")
def test_existing_remote_duplicate_blocks_before_login(
    plan: tuple[_ApiMock, Path, dict[str, dict[str, object]]],
) -> None:
    api, folder, rows = plan
    api.file_states.return_value = {"A.png": None}
    api.image_for_sha1.return_value = "Shared.png"
    with pytest.raises(ValueError, match=r"File:Shared\.png"):
        publish_files(api, folder, ["A.png"])
    api.image_for_sha1.assert_called_once_with(rows["A.png"]["sha1"])
    api.login.assert_not_called()
    api.upload_png.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("upload_backend")
def test_duplicate_batch_blocks_before_first_upload(
    plan: tuple[_ApiMock, Path, dict[str, dict[str, object]]],
) -> None:
    api, folder, rows = plan
    path = folder / "plan.json"
    data = load_json(path.read_text())
    files = data.get("files")
    assert isinstance(files, list)
    cast("list[dict[str, object]]", files).append(rows["A.png"] | {"name": "Alias.png"})
    write_text(path, json.dumps(data))
    write_bytes(folder / "images/Alias.png", (folder / "images/A.png").read_bytes())
    api.file_states.return_value = {"A.png": None, "Alias.png": None}
    with pytest.raises(ValueError, match="duplicate images"):
        publish_files(api, folder)
    api.login.assert_not_called()
    api.upload_png.assert_not_called()


@pytest.mark.parametrize(
    ("color", "expected"),
    [("red", "pixel_match"), ("blue", "pixel_mismatch"), ((255, 0, 0, 100), "pixel_mismatch")],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("upload_backend")
def test_compare_pixel_values_instead_of_png_encoding(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    color: str | tuple[int, int, int, int],
    expected: str,
) -> None:
    api = _ApiMock(spec=WikiAPI, site=POE2)
    api.linked_images.return_value = []

    def lookup(names: list[str], *, urls: dict[str, str]) -> dict[str, str | None]:
        del names
        urls["Rune.png"] = "https://www.poe2wiki.net/images/r.png"
        return {"Rune.png": "a" * 40}

    api.file_states.side_effect = lookup

    def png(fill: str | tuple[int, int, int, int], level: int) -> bytes:
        buf = BytesIO()
        Image.new("RGBA", (108, 108), fill).save(buf, format="PNG", compress_level=level)
        return buf.getvalue()

    def render(*_: object) -> tuple[bytes, tuple[int, int]]:
        return png("red", 0), (108, 108)

    api.image_bytes.return_value = png(color, 9)
    monkeypatch.setattr(assets, "_render", render)
    mapping = tmp_path / "map.json"
    write_text(mapping, '{"Rune.png":"Art/Rune.dds"}')
    rows, _ = assets.stage(tmp_path, api, Mock(), [], [], [mapping], check_existing=True)
    first_row = cast("dict[str, object]", cast("object", rows[0]))
    assert first_row["status"] == expected
    assert first_row["remote_sha1"] != first_row["sha1"]


@pytest.mark.parametrize(
    ("pixel", "change"),
    [
        ((8, 8, 8, 0), ""),
        ((0, 0, 0, 1), "outline"),
        ((2, 1, 0, 255), "color"),
        ((0, 0, 0, 254), "opacity"),
    ],
)
@pytest.mark.shared_native
def test_image_comparison_explains_every_visible_change(
    native: Native | None, pixel: tuple[int, int, int, int], change: str
) -> None:
    a = Image.new("RGBA", (3, 3), "black")
    a.putpixel((0, 0), (0, 0, 0, 0))
    b = a.copy()
    b.putpixel((0, 0) if pixel[3] < ALPHA_OUTLINE_THRESHOLD else (1, 1), pixel)

    def png(image: Image.Image) -> bytes:
        buf = BytesIO()
        image.save(buf, format="PNG")
        return buf.getvalue()

    assert assets.pixel_change(png(a), png(b)) == change
    assert assets.pixel_change(png(b), png(a.resize((2, 2)))) == "size"
    if native is not None:
        assert native("art.difference", png(a), png(b)) == change
        assert native("art.difference", png(b), png(a.resize((2, 2)))) == "size"


@pytest.mark.shared_native
def test_reject_untrusted_or_changed_images(native: Native | None) -> None:
    api = WikiAPI()
    api.session = _SessionMock()
    with pytest.raises(ValueError, match="trusted"):
        pytest.fail(str(api.image_bytes("https://elsewhere.test/images/x.png", "0" * 40)))
    api.session.get.assert_not_called()
    from contextlib import nullcontext

    api.session.get.return_value = nullcontext(_ImageResponse())
    with pytest.raises(ValueError, match="changed"):
        pytest.fail(str(api.image_bytes("https://www.poe2wiki.net/images/x.png", "0" * 40)))
    if native is not None:
        assert "trusted" in native.reject(
            "art.download", "https://elsewhere.test/images/x.png", "0" * 40, None
        )
        assert "changed" in native.reject(
            "art.download", "https://www.poe2wiki.net/images/x.png", "0" * 40, b"another file"
        )


@pytest.mark.shared_native
@pytest.mark.usefixtures("upload_backend")
def test_bulk_pixels_use_the_index_and_defer_uncached_originals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.wiki.release.artwork_cache import PreviewPixels

    log = Mock(directory=tmp_path / "build" / "test")
    checks = PreviewPixels(log, bulk=True)
    api = _ApiMock(spec=WikiAPI, title_limit=1)
    api.image_index.return_value = {"Bow.png": "a" * 40, "Club.png": "b" * 40}

    def render(*_: object) -> tuple[bytes, tuple[int, int]]:
        return b"rendered", (12, 12)

    monkeypatch.setattr(assets, "_render", render)
    mapping = tmp_path / "map.json"
    write_text(mapping, '{"Bow.png":"Art/Bow.dds","Club.png":"Art/Club.dds"}')
    rows, _ = assets.stage(
        tmp_path,
        api,
        Mock(),
        [],
        [],
        [mapping],
        check_existing=True,
        links=set(),
        previous=checks,
        image_index={},
    )
    assert checks.deferred == DEFERRED_PIXEL_COUNT
    assert checks.requests == 0
    assert all(
        cast("dict[str, object]", cast("object", r))["status"] == "different"
        and "Pixels not compared" in str(cast("dict[str, object]", cast("object", r))["error"])
        for r in rows
    )
    api.image_index.assert_called_once_with(preview=True)
    api.file_states.assert_not_called()
    api.image_bytes.assert_not_called()


@pytest.mark.shared_native
def test_image_rate_limit_pauses_further_transfers(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import nullcontext

    from pypoe.wiki import api as module
    from pypoe.wiki.release.artwork_cache import PreviewPixels

    checks = PreviewPixels(Mock(directory=tmp_path / "build" / "test"), bulk=False)
    api = WikiAPI()
    api.session = _SessionMock()

    def monotonic() -> int:
        return 10

    monkeypatch.setattr(time, "monotonic", monotonic)
    waits = Mock()
    monkeypatch.setattr(module, "_wait", waits)
    api.next_query = 11
    api.session.get.return_value = nullcontext(
        Mock(status_code=429, headers={"Retry-After": "120"})
    )
    url = "https://www.poe2wiki.net/images/Icon.png"
    with pytest.raises(module.WikiRefusalError, match="ratelimited"):
        pytest.fail(str(checks.compare("Icon.png", "0" * 40, b"", api, url)))
    with pytest.raises(LookupError, match="rate limit"):
        pytest.fail(str(checks.compare("Orb.png", "1" * 40, b"", api, url)))
    waits.assert_called_once_with(1)
    assert api.next_query == RATE_LIMIT_NEXT_QUERY
    assert api.request_stats["images"] == 1
    assert api.session.get.call_count == 1
    assert not api.session.get.call_args.kwargs["allow_redirects"]
    if native is not None:
        assert native(
            "art.rate", 10, 11, [["Icon.png", url, 429, 120], ["Orb.png", url, 200, None]]
        ) == [["ratelimited", "rate limit"], [1], RATE_LIMIT_NEXT_QUERY, 1, False]


def _prepare_high_limit_plan(
    api: _ApiMock, folder: Path, rows: dict[str, dict[str, object]], issue: str | None
) -> tuple[list[dict[str, object]], list[str]]:
    path = folder / "plan.json"
    data = load_json(path.read_bytes())
    files: list[dict[str, object]] = []
    for i in range(6):
        name = f"Icon {i}.png"
        image = folder / "images" / name
        Image.new("RGB", (3, 5), (i, 0, 0)).save(image)
        content = image.read_bytes()
        files.append(
            rows["A.png"]
            | {
                "name": name,
                "sha1": hashlib.sha1(content, usedforsecurity=False).hexdigest(),
                "sha256": hashlib.sha256(content).hexdigest(),
            }
        )
    write_text(path, json.dumps(data | {"files": files}))
    api.image_index.return_value = {
        "Other.png": files[-1]["sha1"] if issue == "duplicate" else "b" * 40
    }
    names: list[str] = []
    for file_row in files:
        name_value = file_row["name"]
        assert isinstance(name_value, str)
        names.append(name_value)
    return files, names


def _high_limit_upload(
    remote: dict[str, str], issue: str | None
) -> Callable[[str, bytes, str], None]:
    def upload(name: str, png: bytes, build: str) -> None:
        del build
        if issue == "interrupted" and len(remote) == INTERRUPTED_BATCH_STRIDE:
            raise ValueError("interrupted")
        remote[name] = hashlib.sha1(png, usedforsecurity=False).hexdigest()
        if issue == "mismatch" and len(remote) == INTERRUPTED_BATCH_STRIDE:
            remote[name] = "c" * 40

    return upload


@dataclass(slots=True)
class _HighLimitState:
    issue: str | None
    names: list[str]
    lookups: list[int]
    verified: list[str]


def _check_high_limit_outcome(
    api: _ApiMock, state: _HighLimitState, apply: Callable[[], None]
) -> None:
    if state.issue is None:
        apply()
        assert state.lookups == [6, 4, 2]
        assert state.verified == state.names
    elif state.issue == "duplicate":
        with pytest.raises(ValueError, match=r"Other\.png"):
            apply()
        api.enable_edits.assert_not_called()
        api.upload_png.assert_not_called()
    elif state.issue == "interrupted":
        with pytest.raises(ValueError, match="interrupted"):
            apply()
        assert state.lookups == [6, 2]
        assert state.verified == state.names[:2]
        assert api.upload_png.call_count == THIRD_UPLOAD
    else:
        with pytest.raises(ValueError, match=r"Cannot verify Icon 1\.png"):
            apply()
        assert state.lookups == [6, 4]
        assert state.verified == [state.names[0], *state.names[2:4]]
        assert api.upload_png.call_count == FOURTH_UPLOAD


@pytest.mark.parametrize("issue", [None, "duplicate", "interrupted", "mismatch"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("upload_backend")
def test_high_limit_upload_batches_check_each_hash_and_stop_on_failure(
    plan: tuple[_ApiMock, Path, dict[str, dict[str, object]]], issue: str | None
) -> None:
    api, folder, rows = plan
    api.list_limit = 5000
    _, names = _prepare_high_limit_plan(api, folder, rows, issue)
    remote: dict[str, str] = {}
    lookups: list[int] = []
    verified: list[str] = []

    def lookup(names_to_check: list[str]) -> dict[str, str | None]:
        lookups.append(len(names_to_check))
        return {name: remote.get(name) for name in names_to_check}

    api.upload_png.side_effect = _high_limit_upload(remote, issue)
    api.file_states.side_effect = lookup

    def apply() -> None:
        publish_files(api, folder, batch_size=4, verified=verified)

    state = _HighLimitState(issue, names, lookups, verified)
    _check_high_limit_outcome(api, state, apply)
    api.image_index.assert_called_once_with()
    api.image_for_sha1.assert_not_called()


@pytest.mark.shared_native
def test_poe1_mapped_art_uses_its_own_client_cdn_and_review(
    native: Native | None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from pypoe.game.source.builds import DEFAULT_BUILD_POE1
    from pypoe.game.source.fetch import FetchGame
    from pypoe.wiki.release.review import Review

    context = Mock()
    fs = _FsMock()
    bundles = Mock(return_value=fs)
    monkeypatch.setattr("pypoe.export.context.DataContext", context)
    monkeypatch.setattr(assets, "CdnFileSystem", bundles)

    def one_digest(*_: object) -> str:
        return "1" * 64

    monkeypatch.setattr(assets, "pinned_index_sha256", one_digest)
    api = _ApiMock(spec=WikiAPI, site=POE1)
    api.linked_images.return_value = []
    api.file_states.return_value = {"Example.png": None}
    buf = BytesIO()
    Image.new("RGBA", (3, 4), "blue").save(buf, format="DDS")
    fs.dds.return_value = buf.getvalue()
    mapping = tmp_path / "source.json"
    write_text(mapping, '{"Example.png":"Art/Mapped.dds"}')
    folder = tmp_path / "review"
    plan, digest = assets.stage_assets(
        api, tmp_path, DEFAULT_BUILD_POE1, folder, [], mappings=[mapping], allow_download=True
    )
    assert context.call_args.kwargs["game"] == 1
    assert bundles.call_args.args[-1] == FetchGame.POE1.cdn_url(DEFAULT_BUILD_POE1)
    assert plan["wiki"] == POE1.api
    assert plan["files"][0]["status"] == "missing"
    saved = Review(folder, report={"game": 1})
    saved.load_artwork(folder, saved=True)
    assert saved.report["site"] == POE1.api
    assert not saved.changes
    with pytest.raises(ValueError, match=r"poe2wiki\.net"):
        pytest.fail(str(assets.load_plan(folder, POE2)))
    api.site = POE2
    with pytest.raises(ValueError, match=r"poe2wiki\.net"):
        pytest.fail(
            str(
                assets.check_uploads(api, folder, ["Example.png"], digest, DEFAULT_BUILD_POE1.value)
            )
        )
    api.upload_png.assert_not_called()
    if native is not None:
        assert native("art.plan", str(folder), 1, str(mapping), DEFAULT_BUILD_POE1.value, True) == [
            1,
            FetchGame.POE1.cdn_url(DEFAULT_BUILD_POE1),
            POE1.api,
            ["missing"],
        ]
        assert "poe2wiki.net" in native.reject(
            "art.plan", str(folder), 2, str(mapping), DEFAULT_BUILD_POE1.value, True
        )


@pytest.fixture
def upload_backend(
    request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch, native: Native | None
) -> Iterator[None]:
    if native is None:
        yield
    else:
        from tests.unit.wiki._uploads import install

        yield from install(native, monkeypatch, request.module)
