"""Exercise publication against changing revisions without sending network requests."""

import asyncio
import json
import shlex
from dataclasses import dataclass, replace
from hashlib import sha1
from io import BytesIO
from typing import TYPE_CHECKING, Protocol, TypedDict, Unpack, cast

if TYPE_CHECKING:
    from collections.abc import Callable, Iterable, Mapping, Sequence
    from pathlib import Path

    from textual.pilot import Pilot

    from pypoe.game.formats.dat import Table
    from pypoe.game.schemas.fields import Specification
    from pypoe.game.storage.bundle import Index
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.shell import Shell

from typing import override

import msgspec
import pytest
from PIL import Image

from pypoe.cli.frontend import main_cli
from pypoe.export.catalog import SCOPES, Scope
from pypoe.export.context import DataContext
from pypoe.export.draft import Draft
from pypoe.game.formats.identity import Language
from pypoe.game.source.builds import PatchVersion
from pypoe.game.storage.filesystem import FileSystem
from pypoe.wiki import workflow
from pypoe.wiki.api import Snapshot, WikiAPI, WikiRefusalError
from pypoe.wiki.contract import bulk_export, release_preview
from pypoe.wiki.inventory import Inventory
from pypoe.wiki.poe2.article import ArticleTemplate
from pypoe.wiki.release import Comparison
from pypoe.wiki.release.approval import Approval, approve
from pypoe.wiki.release.review import Decision, Review
from pypoe.wiki.sites import POE1, POE2, Site
from pypoe.wiki.snapshot import SnapshotWiki
from tests.conftest import write_bytes, write_text

BUILD = PatchVersion("3.30.0.9.2")


def _attr(obj: object, name: str) -> object:
    return cast("object", getattr(obj, name))


class _ReviewEntry(Protocol):
    title: str
    status: str

    def detail(self) -> str: ...


class _ReviewOption(Protocol):
    id: str


class _TestTables(Protocol):
    def add(self, name: str, *rows: Mapping[str, object]) -> Table: ...
    def __setitem__(self, key: str, value: object) -> None: ...


def modifier(name: str) -> Draft:
    return Draft(
        "mods",
        "Modifier:" + name,
        "{{Mod|id=" + name + "|domain=1|required_level=3}}",
        internal_name=name,
        game=1,
    )


class _CompareOptions(TypedDict, total=False):
    topics: tuple[str, ...]
    modules: tuple[str, ...]
    series_id: str


class _CompareCallOptions(TypedDict, total=False):
    topics: tuple[str, ...]
    modules: tuple[str, ...]
    series_id: str | None
    patch: PatchVersion | None
    data_dir: str | None
    cache: Path | None
    run_id: str | None
    marks: Path | None
    marks_digest: str | None


class _BuildCallOptions(TypedDict, total=False):
    debug: bool
    targets: Mapping[str, set[str]] | None
    series_id: str | None
    modules: tuple[str, ...]


class _ImageIndex:
    @staticmethod
    def get_file_record(path: str) -> object:
        del path
        return None


class _ImageFS(FileSystem):
    index: Index | None
    dds_fn: Callable[[str], bytes]

    def __init__(self) -> None:
        super().__init__("")
        self.index = None
        self.dds_fn = self._missing

    @staticmethod
    def _missing(path: str) -> bytes:
        del path
        raise FileNotFoundError("No DDS texture was configured")

    @override
    def dds(self, path: str) -> bytes:
        return self.dds_fn(path)

    @override
    def extract_dds(self, data: bytes) -> bytes:
        return data


class _HistoryAPI(WikiAPI):
    _reader: str
    request_calls: list[tuple[str, bytes | None, dict[str, str | int]]]
    edits_enabled: bool
    handler: Callable[[str, bytes | None, Mapping[str, str | int]], dict[str, object]]

    def __init__(
        self, handler: Callable[[str, bytes | None, Mapping[str, str | int]], dict[str, object]]
    ) -> None:
        super().__init__(1)
        self._reader = "Alice"
        self.request_calls = []
        self.edits_enabled = False
        self.handler = handler

    @override
    def _request(
        self, method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]:
        self.request_calls.append((method, upload, dict(values)))
        return self.handler(method, upload, values)

    @override
    def enable_edits(self) -> None:
        self.edits_enabled = True


_TWO_CHANGES = 2
_THREE_CHANGES = 3

A, B = modifier("A"), modifier("B")
OLD = Snapshot(A.title, 1, 7, "Lead\n{{Mod|id=A|domain=1|required_level=1}}\nManual", "now", 10004)


class _LoginSpy:
    calls: list[tuple[str, str]]

    def __init__(self) -> None:
        self.calls = []

    def __call__(self, username: str, password: str) -> frozenset[str]:
        self.calls.append((username, password))
        return frozenset({"edit", "upload"})


class _EnableSpy:
    calls: int

    def __init__(self) -> None:
        self.calls = 0

    @property
    def called(self) -> bool:
        return self.calls > 0

    def __call__(self) -> None:
        self.calls += 1

    def reset_mock(self) -> None:
        self.calls = 0

    def assert_not_called(self) -> None:
        if self.calls:
            raise AssertionError(f"Expected no edit enablement, got {self.calls} calls")


class _BuildSpy:
    inventory: Callable[..., Inventory]
    kwarg_calls: list[dict[str, object]]

    def __init__(self, inventory: Callable[..., Inventory]) -> None:
        self.inventory = inventory
        self.kwarg_calls = []

    def __call__(
        self,
        context: DataContext,
        topics: set[str],
        output: Path,
        digest: str,
        **options: Unpack[_BuildCallOptions],
    ) -> Inventory:
        targets = options.get("targets")
        series_id = options.get("series_id")
        modules = options.get("modules", ())
        self.kwarg_calls.append({"targets": targets, "series_id": series_id, "modules": modules})
        return self.inventory(
            context,
            topics,
            output,
            digest,
            debug=options.get("debug", False),
            targets=targets,
            series_id=series_id,
            modules=modules,
        )


class _UploadSpy:
    upload: Callable[[str, bytes, str], None] | None
    calls: list[tuple[str, bytes, str]]

    def __init__(self) -> None:
        self.upload = None
        self.calls = []

    def set_upload(self, upload: Callable[[str, bytes, str], None]) -> None:
        self.upload = upload

    def __call__(self, name: str, data: bytes, build: str) -> None:
        self.calls.append((name, data, build))
        if self.upload is not None:
            self.upload(name, data, build)

    def assert_called_once(self) -> None:
        if len(self.calls) != 1:
            raise AssertionError(f"Expected one upload, got {len(self.calls)}")

    def assert_not_called(self) -> None:
        if self.calls:
            raise AssertionError(f"Expected no uploads, got {len(self.calls)}")


class Wiki:
    """Provide deterministic MediaWiki responses, including an independently delayed Cargo."""

    title_limit: int = 50
    list_limit: int = 500

    pages: dict[str, Snapshot]
    site: Site
    request_stats: dict[str, int]
    client: Path
    index: Path
    request: Comparison
    directory: Path
    drafts: list[Draft]
    started: list[str]
    saved: list[str]
    previews: list[str]
    rendered: list[str]
    pending: set[str]
    failure: str | None
    login_reader: _LoginSpy
    enable_edits: _EnableSpy
    build: _BuildSpy
    linked_images: Callable[..., list[tuple[object, str]]]
    file_states: Callable[..., Mapping[str, str | None]]
    image_for_sha1: Callable[[str], str | None]
    upload_png: _UploadSpy

    def __init__(self, root: Path) -> None:
        self.pages = {OLD.title: OLD}
        self.site = POE1
        self.request_stats = {}
        self.client = root / "client"
        self.index = self.client / "Bundles2/_.index.bin"
        self.index.parent.mkdir(parents=True)
        write_bytes(self.index, b"pinned")
        self.request = Comparison(
            game=1,
            patch=BUILD,
            data_dir=str(self.client),
            output=root,
            cache=root / "pages.db",
            topics=("mod",),
            create=True,
            run_id="plan",
        )
        self.directory = POE1.state(root) / BUILD.value
        self.drafts = [A, B]
        self.started, self.saved, self.previews, self.rendered = [], [], [], []
        self.pending = set()
        self.failure = None
        self.login_reader = _LoginSpy()
        self.enable_edits = _EnableSpy()
        self.build = _BuildSpy(self.inventory)
        self.linked_images = self._no_links
        self.file_states = self._missing_files
        self.image_for_sha1 = self._no_image
        self.upload_png = _UploadSpy()

    @staticmethod
    def _no_links(_pages: object) -> list[tuple[object, str]]:
        return []

    @staticmethod
    def _missing_files(names: Iterable[str], **_kwargs: object) -> Mapping[str, str | None]:
        missing = dict[str, str | None]()
        for name in names:
            missing[name] = None
        return missing

    @staticmethod
    def _no_image(_digest: str) -> str | None:
        return None

    def inventory(
        self,
        context: DataContext,
        topics: set[str],
        output: object,
        digest: str,
        **options: Unpack[_BuildCallOptions],
    ) -> Inventory:
        del output, digest
        assert context.game == 1
        assert context.patch == BUILD
        result = Inventory()
        targets = options.get("targets")
        for d in self.drafts:
            if d.topic in topics and (not targets or d.identity[1] in targets[d.topic]):
                result.pages[d.topic].append(d)
        return result

    def compare(self, **options: Unpack[_CompareCallOptions]) -> Review:
        request = replace(
            self.request,
            topics=options.get("topics", self.request.topics),
            modules=options.get("modules", self.request.modules),
            series_id=options.get("series_id", self.request.series_id),
            patch=options.get("patch", self.request.patch),
            data_dir=options.get("data_dir", self.request.data_dir),
            cache=options.get("cache", self.request.cache),
            run_id=options.get("run_id", self.request.run_id),
            marks=options.get("marks", self.request.marks),
            marks_digest=options.get("marks_digest", self.request.marks_digest),
        )
        assert request.run_id
        assert workflow.compare(request) == 0
        return Review.read(self.directory / request.run_id)

    @staticmethod
    def publish(
        approval: Approval,
        run_id: str = "publish",
        *,
        limit: int | None = None,
        batch_size: int = 25,
    ) -> int:
        def login(site: Site) -> tuple[str, str]:
            assert site == POE1
            return "publisher", "test-token"

        return workflow.publish(
            approval.path,
            approval.digest,
            login,
            run_id=run_id,
            limit=limit,
            batch_size=batch_size,
        )

    def snapshots(
        self, titles: Sequence[str], *, script_errors: set[str] | None = None
    ) -> dict[str, Snapshot | None]:
        del script_errors
        return SnapshotWiki(
            self.pages.values(), site=self.site, complete=self.site.namespaces
        ).snapshots(titles)

    def save(
        self,
        base: Snapshot,
        text: str,
        build: str,
        *,
        summary: str,
        bot: bool,
    ) -> int:
        del summary
        assert self.enable_edits.called
        assert bot
        assert build == BUILD.value
        journal = self.directory / "edits.jsonl"
        attempt = msgspec.json.decode(journal.read_text().splitlines()[-1], type=dict[str, object])
        assert attempt["title"] == base.title
        assert attempt["revision"] == base.revision
        self.started.append(base.title)
        if self.failure == "before":
            msg = "connection lost"
            raise ValueError(msg)
        if self.failure == "conflict":
            msg = "editconflict"
            raise WikiRefusalError(msg, "changed")
        if base.missing:
            assert base.title not in self.pages
        else:
            assert self.pages[base.title].same_revision(base)
        revision = 50 + len(self.saved)
        self.pages[base.title] = replace(
            base, page_id=base.page_id or revision, revision=revision, text=text
        )
        self.saved.append(base.title)
        if self.failure == "after":
            msg = "connection lost"
            raise ValueError(msg)
        return revision

    def api_request(self, method: str, **params: object) -> dict[str, object]:
        return self._request(method, **params)

    def _request(self, method: str, **params: object) -> dict[str, object]:
        action = params.get("action")
        if action == "parse":
            assert method == "POST"
            result: dict[str, object] = {
                "categories": [],
                "parsewarnings": [],
                "text": "<p>OK</p>",
            }
            oldid = params.get("oldid")
            if isinstance(oldid, int):
                page = next(p for p in self.pages.values() if p.revision == oldid)
                self.rendered.append(page.title)
                result.update(pageid=page.page_id, title=page.title, revid=page.revision)
                if self.failure == "revision":
                    result["revid"] = page.revision - 1
                if self.failure == "parser":
                    result["text"] = '<span class="error">bad</span>'
            else:
                title = params.get("title")
                text = params.get("text")
                if not isinstance(title, str) or not isinstance(text, str):
                    raise TypeError("Expected title and text for preview parse")
                self.previews.append(title)
                assert not self.enable_edits.called or self.saved
                template = text.removeprefix("{{").split("|")[0].strip()
                result.update(
                    title=title,
                    templates=[
                        {
                            "ns": 10.0 if self.failure == "namespace" else 10,
                            "title": "Template:" + template,
                            "exists": self.failure != "missing",
                        }
                    ],
                )
                if self.failure == "warning":
                    result["parsewarnings"] = ["bad"]
            return {"parse": result}
        assert method == "GET"
        assert action == "cargoquery"
        fields = params.get("fields")
        if fields == "mods.id=mid":
            return {"cargoquery": []}
        assert fields == "mods._pageID=pid,mods.id=value"
        where = params.get("where")
        if not isinstance(where, str):
            raise TypeError("Expected a Cargo where clause")
        ids = set(map(int, where.split("(")[1].rstrip(")").split(",")))
        return {
            "cargoquery": [
                {
                    "title": {
                        "pid": str(p.page_id),
                        "value": ArticleTemplate.read(p.text, "Mod").fields["id"],
                    }
                }
                for p in self.pages.values()
                if p.page_id in ids and p.title not in self.pending
            ]
        }


@pytest.fixture
def wiki(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Wiki:
    wiki = Wiki(tmp_path)

    class FakeAPI:
        def __new__(cls, game: int) -> Wiki:
            assert game == 1
            return wiki

    monkeypatch.setattr("pypoe.wiki.inventory.build_inventory", wiki.build)
    monkeypatch.setattr("pypoe.wiki.api.WikiAPI", FakeAPI)
    return wiki


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_direct_comparison_resolves_an_explicit_client_before_game_defaults(
    wiki: Wiki, tmp_path: Path
) -> None:
    folder = wiki.client.rename(tmp_path / BUILD.value)
    preview = wiki.compare(patch=None, data_dir=str(folder))
    assert preview.report["build"] == BUILD.value
    assert preview.completed


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_explicit_wiki_cache_path_is_not_relocated(wiki: Wiki, tmp_path: Path) -> None:
    cache = tmp_path / "custom" / "revisions.sqlite3"
    preview = wiki.compare(cache=cache, run_id="cache-path")
    assert preview.report["cache_file"] == str(cache.absolute())


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_only_marked_modifiers_are_rebuilt_published_and_verified(wiki: Wiki) -> None:
    review = wiki.compare()
    assert len(review.changes) == _TWO_CHANGES
    assert not wiki.login_reader.calls
    approval = approve(review, [d for d in review.changes if d.title == A.title])
    wiki.drafts.append(modifier("New"))
    assert wiki.publish(approval) == 0
    assert wiki.build.kwarg_calls[-1]["targets"] == {"mods": {"A"}}
    assert wiki.saved == wiki.previews == wiki.rendered == [A.title]
    assert wiki.pages[A.title].text == OLD.text.replace("required_level=1", "required_level=3")
    assert workflow.verify(wiki.directory / "publish", run_id="verified") == 0
    assert wiki.rendered == [A.title, A.title]
    assert wiki.saved == [A.title]
    checked = Review.read(wiki.directory / "verified", mode="verify")
    [result] = checked.references
    assert checked.completed
    assert checked.report["topics"] == ["mods"]
    assert result.status == "verified"
    assert result.title == A.title
    assert not result.selectable
    assert "New revision  50" in result.detail()
    write_bytes(result.path, b"")
    assert not Review.read(checked.directory, mode=None).completed
    assert (wiki.directory.parent / "poewiki.sqlite3").exists()
    assert not (wiki.directory.parent / "poe2wiki.sqlite3").exists()


@pytest.mark.parametrize("key", ["game", "site", "build", "reviewed"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_verify_rejects_mismatched_publication_before_connecting(
    wiki: Wiki, key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    review = wiki.compare()
    approval = approve(review, review.changes)
    assert wiki.publish(approval) == 0
    run = wiki.directory / "publish"
    report = msgspec.json.decode((run / "report.json").read_bytes(), type=dict[str, object])
    report[key] = {
        "game": 2,
        "site": POE2.api,
        "build": "3.30.0.6",
        "reviewed": approval.reference | {"count": 1},
    }[key]
    write_text(run / "report.json", json.dumps(report))
    connect_calls: list[object] = []

    def connect(*_args: object, **_kwargs: object) -> object:
        connect_calls.append(None)
        raise AssertionError("Unexpected wiki connection")

    monkeypatch.setattr(workflow, "_connect", connect)
    with pytest.raises(ValueError, match="does not match"):
        pytest.fail(str(workflow.verify(run)))
    assert not connect_calls


@pytest.mark.parametrize("failure", ["before", "after"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_restart_checks_the_attempt_before_retrying(wiki: Wiki, failure: str) -> None:
    review = wiki.compare()
    approval = approve(review, review.changes)
    wiki.failure = failure
    with pytest.raises(ValueError, match="connection lost"):
        pytest.fail(str(wiki.publish(approval)))
    assert wiki.started == [A.title]
    wiki.failure = None
    wiki.enable_edits.reset_mock()
    assert wiki.publish(approval, "retry") == 0
    assert wiki.saved == [A.title, B.title]
    assert wiki.started.count(A.title) == (2 if failure == "before" else 1)
    assert wiki.publish(approval, "again") == 0
    assert wiki.saved == [A.title, B.title]


@pytest.mark.parametrize(
    "failure", ["missing", "namespace", "warning", "parser", "revision", "conflict", "cargo"]
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_failed_preflight_or_verification_stops_the_next_batch(wiki: Wiki, failure: str) -> None:
    review = wiki.compare()
    approval = approve(review, review.changes)
    if failure == "cargo":
        wiki.pending.add(A.title)
    wiki.failure = failure
    with pytest.raises(
        ValueError, match=r"Template:Mod|render cleanly|Verification incomplete|conflict"
    ):
        pytest.fail(str(wiki.publish(approval, batch_size=1)))
    if failure in {"missing", "namespace", "warning"}:
        assert not wiki.enable_edits.called
        assert not wiki.started
    elif failure == "conflict":
        assert wiki.started == [A.title]
        assert not wiki.saved
    else:
        assert wiki.saved == [A.title]
    if failure == "cargo":
        history = Review.read(wiki.directory / "publish", mode=None)
        counts = cast("dict[str, object]", history.report["counts"])
        mods = cast("dict[str, object]", counts["mods"])
        assert mods["pending"] == 1
        assert not history.references
        # Even without the separate to-do list, a saved revision can be pending.
        write_bytes(history.directory / "todos.jsonl", b"")
        partial = Review.read(history.directory, mode="publish")
        assert not partial.references
        assert partial.publication_results(review.changes)[0].status == "Verification pending"
        wiki.pending.clear()
        assert workflow.verify(wiki.directory / "publish", run_id="verified") == 0
        assert wiki.publish(approval, "resume") == 0
        assert wiki.saved == [A.title, B.title]


@pytest.mark.parametrize("stale", ["revision", "content", "build", "site", "digest"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_stale_approval_blocks_every_write(wiki: Wiki, stale: str) -> None:
    review = wiki.compare()
    approval = approve(review, review.changes)
    if stale == "revision":
        wiki.pages[A.title] = replace(OLD, revision=11)
    elif stale == "content":
        wiki.drafts[1] = replace(B, text=B.text.replace("level=3", "level=9"))
    elif stale == "build":
        write_bytes(wiki.index, b"changed")
    elif stale == "site":
        wiki.site = POE2
    else:
        approval = replace(approval, digest="0" * 64)
    if stale in {"build", "site", "digest"}:
        with pytest.raises(ValueError, match=r"build changed|different wiki|SHA-256"):
            pytest.fail(str(wiki.publish(approval)))
        assert not wiki.login_reader.calls
    else:
        assert wiki.publish(approval) == 1
    assert not wiki.enable_edits.called
    assert not wiki.started


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_replay_preserves_map_series_named_lua_groups_and_excludes_editor_modules(
    wiki: Wiki,
) -> None:
    titles = [
        "Module:Atlas/map series",
        "Module:Atlas/nodes_Necropolis",
        "Module:Minimap/minimap_icons",
    ]
    wiki.drafts = [
        Draft(topic, title, "return {1}", game=1)
        for topic, title in zip(("map-series", "atlas-nodes", "modules"), titles, strict=True)
    ]
    options: _CompareOptions = {
        "topics": ("map-series", "atlas", "module"),
        "series_id": "Necropolis",
        "modules": ("minimap",),
    }
    review = wiki.compare(**options)
    selected = [row for row in review.changes if row.topic == "modules"]
    marks = review.save_selection(selected)
    recheck = wiki.compare(
        run_id="checked",
        marks=marks.path,
        marks_digest=marks.digest,
        topics=("module",),
        modules=("minimap",),
    )
    assert [row.title for row in recheck.changes] == [POE1.normalize(titles[-1])[0]]
    assert recheck.report["modules"] == ["minimap"]
    approval = approve(review, review.changes)
    assert approval.creates == _THREE_CHANGES
    assert wiki.publish(approval) == 0
    assert wiki.build.kwarg_calls[-1]["modules"] == ("minimap",)
    assert wiki.build.kwarg_calls[-1]["series_id"] == "Necropolis"
    assert wiki.saved == [POE1.normalize(title)[0] for title in titles]
    assert all(wiki.pages[t].model == "Scribunto" for t in wiki.saved)
    assert not wiki.rendered
    assert not wiki.previews
    original = wiki.drafts
    wiki.drafts = [Draft("modules", "Module:Other/data", "return {}", game=1)]
    other = wiki.compare(topics=("module",), modules=("monster",), run_id="other")
    other_counts = cast("dict[str, object]", other.report["counts"])
    other_modules = cast("dict[str, object]", other_counts["modules"])
    assert not other_modules.get("unmatched")
    wiki.drafts = original
    module = wiki.saved[-1]
    wiki.pages[module] = replace(wiki.pages[module], text="return require('manual')", revision=100)
    wiki.drafts = [replace(d, text="return {2}") for d in wiki.drafts]
    followup = wiki.compare(**options, run_id="next")
    assert [d.title for d in followup.changes] == wiki.saved[:2]
    assert any(p.title == module and "maintainer" in p.detail() for p in followup.problems)


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_new_catalogue_scope_replays_without_implying_other_records_were_removed(
    wiki: Wiki, monkeypatch: pytest.MonkeyPatch
) -> None:
    initial = wiki.compare()
    assert wiki.publish(approve(initial, initial.changes)) == 0
    monkeypatch.setitem(SCOPES, "named", Scope("mod", "named modifiers", "by_name", games=(1,)))

    def named(
        context: DataContext,
        topics: set[str],
        output: object,
        digest: str,
        **options: Unpack[_BuildCallOptions],
    ) -> Inventory:
        assert topics == {"named"}
        return wiki.inventory(context, {"mods"}, output, digest, **options)

    wiki.build.inventory = named
    wiki.drafts = [replace(A, text=A.text.replace("required_level=3", "required_level=4"))]
    partial = wiki.compare(topics=("named",), run_id="filtered")
    assert partial.report["scope"] == "named"
    partial_counts = cast("dict[str, object]", partial.report["counts"])
    assert partial_counts["mods"] == {"update": 1}
    assert [row.title for row in partial.changes] == [A.title]
    assert wiki.publish(approve(partial, partial.changes), "update") == 0
    assert wiki.saved == [A.title, B.title, A.title]


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_limited_batch_resumes_only_the_remaining_creation(wiki: Wiki) -> None:
    review = wiki.compare()
    approval = approve(review, review.changes)
    assert wiki.publish(approval, limit=1) == 0
    assert wiki.saved == [A.title]
    assert wiki.publish(approval, "next", limit=1) == 0
    assert wiki.build.kwarg_calls[-1]["targets"] == {"mods": {"B"}}
    assert wiki.saved == [A.title, B.title]


@pytest.fixture
def images(wiki: Wiki, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    fs = _ImageFS()
    monkeypatch.setattr(fs, "index", _ImageIndex())

    def fake_cdn(root: object, temp: object, cdn: object, *, fallback: object = None) -> FileSystem:
        del root, temp, cdn, fallback
        return fs

    monkeypatch.setattr("pypoe.wiki.artwork.CdnFileSystem", fake_cdn)
    files: dict[str, str] = {}

    def no_links(_pages: object) -> list[tuple[object, str]]:
        return []

    def file_states(names: Iterable[str], **_kwargs: object) -> Mapping[str, str | None]:
        return {name: files.get(name) for name in names}

    def image_for(digest: str) -> str | None:
        return next((key for key, value in files.items() if value == digest), None)

    wiki.linked_images = no_links
    wiki.file_states = file_states
    wiki.image_for_sha1 = image_for

    def upload(name: str, data: bytes, build: str) -> None:
        assert wiki.enable_edits.called
        assert name not in files
        assert build == BUILD.value
        attempt = msgspec.json.decode(
            (wiki.directory / "edits.jsonl").read_text().splitlines()[-1],
            type=dict[str, object],
        )
        assert attempt["title"] == "File:" + name
        assert attempt["status"] == "attempted"
        files[name] = sha1(data, usedforsecurity=False).hexdigest()
        assert files[name] == attempt["sha1"]
        if wiki.failure == "upload":
            raise ValueError("lost response")

    def dds(path: str) -> bytes:
        del path
        image = Image.new("RGBA", (120, 110), "red" if wiki.failure == "texture" else "green")
        buffer = BytesIO()
        image.save(buffer, format="DDS")
        return buffer.getvalue()

    fs.dds_fn = dds
    wiki.upload_png.set_upload(upload)
    return files


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_artwork_preview_reads_the_local_mastery_export(
    wiki: Wiki,
    images: dict[str, str],
    tmp_path: Path,
    dat_tables: Callable[[Specification], _TestTables],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = DataContext(str(tmp_path), Language("English"), BUILD, game=1)
    data.quantifiers = {}
    rows = dat_tables(data.specification)
    monkeypatch.setattr(data, "rr", rows)
    [mastery] = rows["PassiveSkillMasteryGroups.dat64"] = rows.add(
        "PassiveSkillMasteryGroups.datc64",
        {"Id": "Focus", "Art": {"InactiveIcon": "Art/Snow.dds"}, "MasteryEffects": []},
    )
    assert (
        rows.add("PassiveSkills.datc64", {"Id": "Cold", "Name": "Winter", "MasteryGroup": mastery})
        is not None
    )

    def data_context(*_args: object, **_kwargs: object) -> DataContext:
        return data

    monkeypatch.setattr("pypoe.export.context.DataContext", data_context)
    export = bulk_export(
        "mastery",
        game=1,
        data_dir=tmp_path,
        language="English",
        patch=None,
        output_dir=tmp_path / "drafts",
    )
    assert main_cli(export.argv) == 0
    [draft] = export.directory.iterdir()
    assert draft.name == "mastery_Focus.txt"
    preview = release_preview(
        "artwork",
        game=1,
        patch=BUILD.value,
        data_dir=wiki.client,
        state_dir=tmp_path,
        live=True,
        drafts=(export.directory,),
    )
    assert main_cli(preview.argv) == 0
    review = Review.read(preview.directory)
    [proposal] = review.changes
    assert proposal.title == "File:Snow mastery icon.png"
    assert not review.problems
    assert not images
    wiki.enable_edits.assert_not_called()


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_review_and_recover_missing_atlas_png_without_rewriting_current_lua(
    wiki: Wiki, images: dict[str, str], *, existing: bool
) -> None:
    draft = Draft(
        "atlas-nodes",
        "Module:Atlas/nodes_Faridun",
        "return {}",
        game=1,
        files=(("Beach.png", "Art/Beach.dds"),),
    )
    wiki.drafts = [draft]
    title = POE1.normalize(draft.title)[0]
    if existing:
        wiki.pages[title] = Snapshot(title, 2, 12, "return {}\n", "now", 828, "Scribunto")
    review = wiki.compare(topics=("atlas",))
    [entry] = review.changes
    assert not review.errors
    assert entry.uploads[0].name == "Beach.png"
    approval = approve(review, [entry])
    assert approval.limit == (1 if existing else 2)
    wiki.failure = "upload"
    with pytest.raises(ValueError, match="lost response"):
        pytest.fail(str(wiki.publish(approval)))
    assert not wiki.saved
    assert images == {"Beach.png": entry.uploads[0].sha1}
    png = wiki.upload_png.calls[0][1]
    assert Image.open(BytesIO(png)).size == (78, 78)
    wiki.failure = None
    assert wiki.publish(approval, "retry") == 0
    assert wiki.saved == ([] if existing else [title])
    assert workflow.verify(wiki.directory / "retry", run_id="verify") == 0
    wiki.upload_png.assert_called_once()
    assert not wiki.compare(topics=("atlas",), run_id="current").changes


@pytest.mark.parametrize("failure", ["texture", "collision", "removed"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_changed_module_artwork_holds_the_entire_selection(
    wiki: Wiki, images: dict[str, str], failure: str
) -> None:
    draft = Draft(
        "modules",
        "Module:Mercenaries/skills",
        "return {}",
        game=1,
        files=(("Blue.png", "Art/Blue.dds"),),
    )
    wiki.drafts = [draft, B]
    review = wiki.compare(topics=("module", "mod"), modules=("mercenaries",))
    approval = approve(review, review.changes)
    assert approval.limit == _THREE_CHANGES
    if failure == "collision":
        images["Blue.png"] = "a" * 40
    elif failure == "removed":
        wiki.drafts[0] = replace(draft, files=())
    else:
        wiki.failure = failure
    assert wiki.publish(approval) == 1
    assert not wiki.enable_edits.called
    assert not wiki.started
    wiki.upload_png.assert_not_called()


@dataclass(frozen=True, slots=True)
class _LuaPageCase:
    key: str
    options: _CompareOptions
    topic: str
    title: str


@dataclass(slots=True)
class _LuaTuiSetup:
    wiki: Wiki
    app: Shell
    calls: list[Sequence[str]]
    selected: list[Decision]


@dataclass(slots=True)
class _HistoryTuiSetup:
    wiki: Wiki
    app: Shell
    api: _HistoryAPI


def _configure_lua_page_tui(
    wiki: Wiki,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: _LuaPageCase,
) -> _LuaTuiSetup:
    from pypoe.tui.runner import Result
    from pypoe.tui.session import ReaderLogin, Session, Source
    from pypoe.tui.shell import Shell

    wiki.drafts = [
        Draft(case.topic, case.title, "return {1}", game=1),
        Draft(case.topic, "Module:Other/data", "return {2}", game=1),
    ]
    modules = case.options.get("modules")
    if modules is not None:
        review = wiki.compare(topics=(case.key,), modules=modules)
    else:
        series_id = case.options.get("series_id")
        assert series_id is not None
        review = wiki.compare(topics=(case.key,), series_id=series_id)
    selected = [d for d in review.changes if d.title == POE1.normalize(case.title)[0]]
    assert review.save_selection(selected) is not None
    for role in ("READ", "BOT"):
        monkeypatch.setenv(f"PYPOE1_{role}_USER", "Edit@Bot")
        monkeypatch.setenv(f"PYPOE1_{role}_PASSWORD", "fake")
    session = Session()
    session.reports = tmp_path
    session.source = Source(1, wiki.client, BUILD.value)
    session.reader = ReaderLogin("Edit@Bot", "fake", 50, frozenset({"edit", "createpage"}), game=1)
    calls: list[Sequence[str]] = []

    async def runner(argv: Sequence[str], *, durable: bool = False) -> Result:
        await asyncio.sleep(0)
        assert durable
        calls.append(argv)
        return Result(main_cli(argv), b"", b"")

    app = Shell(session=session, runner=runner)
    return _LuaTuiSetup(wiki, app, calls, selected)


async def _verify_lua_publish_flow(
    setup: _LuaTuiSetup, pilot: Pilot[None], case: _LuaPageCase
) -> None:
    from pypoe.tui.controls import Confirm
    from pypoe.tui.publish import PublishBatch
    from pypoe.tui.review import ReviewScreen
    from tests.unit.tui.helpers import wait_workers

    app = setup.app
    wiki = setup.wiki
    await pilot.press(*"history", "enter", "down", "enter")
    await wait_workers(app)
    await pilot.pause()
    screen = app.screen
    assert isinstance(screen, ReviewScreen)
    assert screen.can_resume
    assert screen.chosen == set(setup.selected)
    await pilot.press("tab", "enter")
    confirm = app.screen
    assert isinstance(confirm, Confirm)
    assert "1 selected page" in confirm.message
    assert not setup.calls
    await pilot.press("down", "enter")
    if app.write_task:
        await app.write_task
    await pilot.pause()
    screen = app.screen
    assert isinstance(screen, ReviewScreen)
    assert screen.can_publish
    assert len(screen.chosen) == 1
    assert not wiki.started
    assert wiki.build.kwarg_calls[-1].items() >= case.options.items()
    await pilot.press("tab", "enter")
    batch = app.screen
    assert isinstance(batch, PublishBatch)
    assert not wiki.started
    await pilot.press("down", "enter")
    if app.write_task:
        await app.write_task
    await pilot.pause()
    assert [argv[1] for argv in setup.calls] == ["compare", "publish"]
    assert wiki.saved == [setup.selected[0].title]
    result_screen = app.screen
    assert isinstance(result_screen, ReviewScreen)
    assert "Published 1 page" in str(result_screen.status.content)


@pytest.mark.parametrize(
    "case",
    [
        _LuaPageCase(
            "module", {"modules": ("minimap",)}, "modules", "Module:Minimap/minimap_icons"
        ),
        _LuaPageCase(
            "atlas", {"series_id": "Necropolis"}, "atlas-nodes", "Module:Atlas/nodes_Necropolis"
        ),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
async def test_tui_rechecks_and_publishes_only_the_marked_lua_page(
    wiki: Wiki,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    case: _LuaPageCase,
) -> None:
    pytest.importorskip("textual")
    setup = _configure_lua_page_tui(wiki, tmp_path, monkeypatch, case)
    async with setup.app.run_test(size=(110, 30)) as pilot:
        await _verify_lua_publish_flow(setup, pilot, case)


def _configure_history_tui(wiki: Wiki, tmp_path: Path, *, offline: bool) -> _HistoryTuiSetup:
    from pypoe.tui.session import ReaderLogin, Session, Source
    from pypoe.tui.shell import Shell

    review = wiki.compare()
    approval = approve(review, [d for d in review.changes if d.title == A.title])
    wiki.pending.add(A.title)
    with pytest.raises(ValueError, match="Verification incomplete"):
        pytest.fail(str(wiki.publish(approval)))
    wiki.pending.clear()
    assert wiki.client.rename(tmp_path / "removed") is not None
    wiki.enable_edits.reset_mock()
    page = wiki.pages[A.title]

    def read(
        method: str, upload: bytes | None, values: Mapping[str, str | int]
    ) -> dict[str, object]:
        del upload
        params = dict(values)
        if params.get("action") != "query":
            return wiki.api_request(method, **params)
        assert method == "GET"
        assert params.get("titles") == A.title
        slot = {"content": page.text, "contentmodel": page.model}
        current = {
            "pageid": page.page_id,
            "title": page.title,
            "ns": page.namespace,
            "revisions": [{"revid": page.revision, "slots": {"main": slot}}],
        }
        return {"query": {"pages": [current]}, "curtimestamp": "now"}

    api = _HistoryAPI(read)
    session = Session(offline=offline)
    session.reports = tmp_path
    session.source = Source(game=1)
    session.reader = ReaderLogin("Alice@Reader", "fake", 50, api=api, game=1)
    app = Shell(session=session)
    return _HistoryTuiSetup(wiki, app, api)


def _pending_history_actions(screen: object, api: _HistoryAPI) -> list[str]:
    entries = cast("list[_ReviewEntry]", _attr(screen, "entries"))
    assert [e.status for e in entries if e.title == A.title] == ["pending"]
    assert not api.request_calls
    batch_actions = _attr(screen, "batch_actions")
    options = cast("list[_ReviewOption]", _attr(batch_actions, "options"))
    return [o.id for o in options]


def _assert_verified_history_screen(verified: ReviewScreen) -> None:
    verified_entries = cast("list[_ReviewEntry]", _attr(verified, "entries"))
    assert verified.review.completed, [e.detail() for e in verified_entries]
    assert [(e.title, e.status) for e in verified_entries] == [(A.title, "verified")]
    assert not verified.can_verify
    assert not verified.selectable
    assert "Verified 1 write" in str(verified.status.content)


async def _exercise_history_tui(setup: _HistoryTuiSetup, *, offline: bool) -> bool:
    from pypoe.tui.controls import Confirm
    from pypoe.tui.review import ReviewScreen
    from pypoe.tui.wiki_library import History
    from tests.unit.tui.helpers import wait_workers

    app = setup.app
    api = setup.api
    async with app.run_test(size=(110, 30)) as pilot:
        history = History()
        await app.push_screen(history)
        key = next(k for k, (p, _) in history.files.items() if p.name == "publish")
        history.actions.restore(key)
        await pilot.press("enter")
        await wait_workers(app)
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, ReviewScreen)
        assert not screen.selectable
        actions = _pending_history_actions(screen, api)
        if offline:
            assert "verify" not in actions
            return False
        assert "verify" in actions
        await pilot.press("tab", "down", "enter")
        confirm = app.screen
        assert isinstance(confirm, Confirm)
        assert "Alice@Reader" in confirm.message
        assert POE1.domain in confirm.message
        assert not api.request_calls
        await pilot.press("down", "enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        verified = app.screen
        assert verified is not screen
        assert isinstance(verified, ReviewScreen), screen.status.content
        _assert_verified_history_screen(verified)
        await pilot.press("escape", "escape")
        assert app.screen is history
        assert any(p == verified.review.directory for p, _ in history.files.values())
    assert not api.edits_enabled
    return True


@pytest.mark.parametrize("offline", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
async def test_history_rechecks_pending_cargo_with_no_installed_client_or_edit_rights(
    wiki: Wiki, tmp_path: Path, *, offline: bool
) -> None:
    pytest.importorskip("textual")
    setup = _configure_history_tui(wiki, tmp_path, offline=offline)
    completed = await _exercise_history_tui(setup, offline=offline)
    if not completed:
        return
    wiki.enable_edits.assert_not_called()
    assert wiki.rendered == [A.title, A.title]
    assert wiki.saved == [A.title]


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_cli_runs_the_poe1_workflow_and_never_uses_poe2_credentials(
    wiki: Wiki,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    folder = wiki.client.rename(tmp_path / BUILD.value)
    for prefix in ("PYPOE", "PYPOE1"):
        monkeypatch.setenv(prefix + "_BOT_USER", prefix + "@Bot")
        monkeypatch.setenv(prefix + "_BOT_PASSWORD", prefix + "-secret")
    assert (
        main_cli(
            [
                "wiki",
                "compare",
                "--game",
                "1",
                "--topic",
                "mod",
                "--live",
                "--create",
                "--data-dir",
                str(folder),
                "--state-dir",
                str(tmp_path),
                "--run-id",
                "preview",
            ]
        )
        == 0
    )
    run = wiki.directory / "preview"
    assert not wiki.login_reader.calls
    assert not wiki.saved
    assert main_cli(["wiki", "review", str(run), "--approve", A.title]) == 0
    output = capsys.readouterr().out
    assert POE1.api in output
    assert POE2.api not in output
    command = shlex.split(output.splitlines()[-1])
    assert command[:3] == ["pypoe", "wiki", "publish"]
    assert "--game" not in command
    assert main_cli([*command[1:], "--no-input", "--run-id", "changes"]) == 0
    assert wiki.login_reader.calls == [("PYPOE1@Bot", "PYPOE1-secret")]
    assert wiki.saved == [A.title]
    assert main_cli(["wiki", "verify", str(wiki.directory / "changes")]) == 0
    assert wiki.rendered == [A.title, A.title]
    assert "secret" not in output + capsys.readouterr().out
    assert not any(b"-secret" in p.read_bytes() for p in wiki.directory.rglob("*.json*"))


@pytest.mark.shared_native
@pytest.mark.usefixtures("isolated_cli")
def test_cli_rejects_a_mislabeled_directory_before_any_wiki_connection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    args = ["wiki", "compare", "--game", "1", "--topic", "mod", "--live"]
    client = tmp_path / BUILD.value
    (client / "Bundles2").mkdir(parents=True)
    write_bytes(client / "Bundles2/_.index.bin", b"pinned")
    calls: list[object] = []

    def unexpected(*_args: object, **_kwargs: object) -> object:
        calls.append(None)
        raise AssertionError("unexpected sign-in or read")

    monkeypatch.setattr("pypoe.wiki.api.WikiAPI", unexpected)
    assert (
        main_cli([*args, "--data-dir", str(client), "--patch", "1.2", "--state-dir", str(tmp_path)])
        == 1
    )
    assert not calls
