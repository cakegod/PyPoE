"""Exercise publication against changing revisions without sending network requests."""

from __future__ import annotations

import json
import shlex
from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from hashlib import sha1
from io import BytesIO
from pathlib import Path
from typing import Protocol
from unittest.mock import Mock

import pytest
from PIL import Image

from PyPoE.cli.contract import bulk_export, release_preview
from PyPoE.cli.frontend import main_cli
from PyPoE.export.catalog import SCOPES, Scope
from PyPoE.export.context import DataContext
from PyPoE.export.draft import Draft
from PyPoE.export.inventory import Inventory
from PyPoE.game.formats.dat import Table
from PyPoE.game.formats.identity import Language
from PyPoE.game.schemas.fields import Specification
from PyPoE.game.source.builds import PatchVersion
from PyPoE.game.source.cdn_filesystem import CdnFileSystem
from PyPoE.wiki import workflow
from PyPoE.wiki.api import Snapshot, WikiRefusal
from PyPoE.wiki.poe2.article import ArticleTemplate
from PyPoE.wiki.release import Comparison
from PyPoE.wiki.release.approval import Approval, approve
from PyPoE.wiki.release.review import Review
from PyPoE.wiki.sites import POE1, POE2, Site
from PyPoE.wiki.snapshot import SnapshotWiki

BUILD = PatchVersion("3.30.0.9.2")


class _Unset:
    """Distinguish an omitted compare option from an explicit None."""


_UNSET = _Unset()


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


A, B = modifier("A"), modifier("B")
OLD = Snapshot(A.title, 1, 7, "Lead\n{{Mod|id=A|domain=1|required_level=1}}\nManual", "now", 10004)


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
    login_reader: Mock
    enable_edits: Mock
    build: Mock
    linked_images: Mock
    file_states: Callable[..., Mapping[str, str | None]]
    image_for_sha1: Callable[[str], str | None]
    upload_png: Mock

    def __init__(self, root: Path) -> None:
        self.pages = {OLD.title: OLD}
        self.site = POE1
        self.request_stats = {}
        self.client = root / "client"
        self.index = self.client / "Bundles2/_.index.bin"
        self.index.parent.mkdir(parents=True)
        self.index.write_bytes(b"pinned")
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
        self.login_reader = Mock(return_value={"edit", "upload"})
        self.enable_edits = Mock()
        self.build = Mock(side_effect=self.inventory)

    def inventory(
        self,
        context: DataContext,
        topics: set[str],
        output: object,
        digest: str,
        debug: bool,
        *,
        targets: Mapping[str, set[str]] | None = None,
        series_id: str | None = None,
        modules: tuple[str, ...] = (),
    ) -> Inventory:
        del output, digest, debug, series_id, modules
        assert context.game == 1
        assert context.patch == BUILD
        result = Inventory()
        for d in self.drafts:
            if d.topic in topics and (not targets or d.identity[1] in targets[d.topic]):
                result.pages[d.topic].append(d)
        return result

    def compare(
        self,
        *,
        topics: tuple[str, ...] | _Unset = _UNSET,
        modules: tuple[str, ...] | _Unset = _UNSET,
        series_id: str | _Unset | None = _UNSET,
        patch: PatchVersion | _Unset | None = _UNSET,
        data_dir: str | _Unset | None = _UNSET,
        cache: Path | _Unset | None = _UNSET,
        run_id: str | _Unset | None = _UNSET,
        marks: Path | _Unset | None = _UNSET,
        marks_digest: str | _Unset | None = _UNSET,
    ) -> Review:
        request = replace(
            self.request,
            topics=self.request.topics if isinstance(topics, _Unset) else topics,
            modules=self.request.modules if isinstance(modules, _Unset) else modules,
            series_id=self.request.series_id if isinstance(series_id, _Unset) else series_id,
            patch=self.request.patch if isinstance(patch, _Unset) else patch,
            data_dir=self.request.data_dir if isinstance(data_dir, _Unset) else data_dir,
            cache=self.request.cache if isinstance(cache, _Unset) else cache,
            run_id=self.request.run_id if isinstance(run_id, _Unset) else run_id,
            marks=self.request.marks if isinstance(marks, _Unset) else marks,
            marks_digest=self.request.marks_digest
            if isinstance(marks_digest, _Unset)
            else marks_digest,
        )
        assert request.run_id
        assert workflow.compare(request) == 0
        return Review.read(self.directory / request.run_id)

    def publish(
        self,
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
        assert self.enable_edits.called
        assert bot
        assert build == BUILD.value
        journal = self.directory / "edits.jsonl"
        attempt = json.loads(journal.read_text().splitlines()[-1])
        assert attempt["title"] == base.title
        assert attempt["revision"] == base.revision
        self.started.append(base.title)
        if self.failure == "before":
            msg = "connection lost"
            raise ValueError(msg)
        if self.failure == "conflict":
            msg = "editconflict"
            raise WikiRefusal(msg, "changed")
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

    def _request(self, method: str, **params: object) -> dict[str, object]:
        if params["action"] == "parse":
            assert method == "POST"
            result = {"categories": [], "parsewarnings": [], "text": "<p>OK</p>"}
            if "oldid" in params:
                page = next(p for p in self.pages.values() if p.revision == params["oldid"])
                self.rendered.append(page.title)
                result.update(pageid=page.page_id, title=page.title, revid=page.revision)
                if self.failure == "revision":
                    result["revid"] = page.revision - 1
                if self.failure == "parser":
                    result["text"] = '<span class="error">bad</span>'
            else:
                self.previews.append(params["title"])
                assert not self.enable_edits.called or self.saved
                template = params["text"].removeprefix("{{").split("|")[0].strip()
                result.update(
                    title=params["title"],
                    templates=[
                        {
                            "ns": 10,
                            "title": "Template:" + template,
                            "exists": self.failure != "missing",
                        }
                    ],
                )
                if self.failure == "warning":
                    result["parsewarnings"] = ["bad"]
            return {"parse": result}
        assert method == "GET"
        assert params["action"] == "cargoquery"
        if params["fields"] == "mods.id=mid":
            return {"cargoquery": []}
        assert params["fields"] == "mods._pageID=pid,mods.id=value"
        ids = set(map(int, params["where"].split("(")[1].rstrip(")").split(",")))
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

    monkeypatch.setattr("PyPoE.export.inventory.build_inventory", wiki.build)
    monkeypatch.setattr("PyPoE.wiki.api.WikiAPI", FakeAPI)
    return wiki


def test_direct_comparison_resolves_an_explicit_client_before_game_defaults(
    wiki: Wiki, tmp_path: Path
) -> None:
    folder = wiki.client.rename(tmp_path / BUILD.value)
    preview = wiki.compare(patch=None, data_dir=str(folder))
    assert preview.report["build"] == BUILD.value
    assert preview.completed


def test_explicit_wiki_cache_path_is_not_relocated(wiki: Wiki, tmp_path: Path) -> None:
    cache = tmp_path / "custom" / "revisions.sqlite3"
    preview = wiki.compare(cache=cache, run_id="cache-path")
    assert preview.report["cache_file"] == str(cache.absolute())


def test_only_marked_modifiers_are_rebuilt_published_and_verified(wiki: Wiki) -> None:
    review = wiki.compare()
    assert len(review.changes) == 2
    assert not wiki.login_reader.called
    approval = approve(review, [d for d in review.changes if d.title == A.title])
    wiki.drafts.append(modifier("New"))
    assert wiki.publish(approval) == 0
    assert wiki.build.call_args.kwargs["targets"] == {"mods": {"A"}}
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
    result.path.write_bytes(b"")
    assert not Review.read(checked.directory, mode=None).completed
    assert (wiki.directory.parent / "poewiki.sqlite3").exists()
    assert not (wiki.directory.parent / "poe2wiki.sqlite3").exists()


@pytest.mark.parametrize("key", ["game", "site", "build", "reviewed"])
def test_verify_rejects_mismatched_publication_before_connecting(
    wiki: Wiki, key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    review = wiki.compare()
    approval = approve(review, review.changes)
    assert wiki.publish(approval) == 0
    run = wiki.directory / "publish"
    report = json.loads((run / "report.json").read_bytes())
    report[key] = {
        "game": 2,
        "site": POE2.api,
        "build": "3.30.0.6",
        "reviewed": approval.reference | {"count": 1},
    }[key]
    (run / "report.json").write_text(json.dumps(report))
    connect = Mock()
    monkeypatch.setattr(workflow, "_connect", connect)
    with pytest.raises(ValueError, match="does not match"):
        workflow.verify(run)
    connect.assert_not_called()


@pytest.mark.parametrize("failure", ["before", "after"])
def test_restart_checks_the_attempt_before_retrying(wiki: Wiki, failure: str) -> None:
    review = wiki.compare()
    approval = approve(review, review.changes)
    wiki.failure = failure
    with pytest.raises(ValueError, match="connection lost"):
        wiki.publish(approval)
    assert wiki.started == [A.title]
    wiki.failure = None
    wiki.enable_edits.reset_mock()
    assert wiki.publish(approval, "retry") == 0
    assert wiki.saved == [A.title, B.title]
    assert wiki.started.count(A.title) == (2 if failure == "before" else 1)
    assert wiki.publish(approval, "again") == 0
    assert wiki.saved == [A.title, B.title]


@pytest.mark.parametrize(
    "failure", ["missing", "warning", "parser", "revision", "conflict", "cargo"]
)
def test_failed_preflight_or_verification_stops_the_next_batch(wiki: Wiki, failure: str) -> None:
    review = wiki.compare()
    approval = approve(review, review.changes)
    if failure == "cargo":
        wiki.pending.add(A.title)
    wiki.failure = failure
    with pytest.raises(
        ValueError, match=r"Template:Mod|render cleanly|Verification incomplete|conflict"
    ):
        wiki.publish(approval, batch_size=1)
    if failure in {"missing", "warning"}:
        assert not wiki.enable_edits.called
        assert not wiki.started
    elif failure == "conflict":
        assert wiki.started == [A.title]
        assert not wiki.saved
    else:
        assert wiki.saved == [A.title]
    if failure == "cargo":
        history = Review.read(wiki.directory / "publish", mode=None)
        assert history.report["counts"]["mods"]["pending"] == 1
        assert not history.references
        # Even without the separate to-do list, a saved revision can be pending.
        (history.directory / "todos.jsonl").write_bytes(b"")
        partial = Review.read(history.directory, mode="publish")
        assert not partial.references
        assert partial.publication_results(review.changes)[0].status == "Verification pending"
        wiki.pending.clear()
        assert workflow.verify(wiki.directory / "publish", run_id="verified") == 0
        assert wiki.publish(approval, "resume") == 0
        assert wiki.saved == [A.title, B.title]


@pytest.mark.parametrize("stale", ["revision", "content", "build", "site", "digest"])
def test_stale_approval_blocks_every_write(wiki: Wiki, stale: str) -> None:
    review = wiki.compare()
    approval = approve(review, review.changes)
    if stale == "revision":
        wiki.pages[A.title] = replace(OLD, revision=11)
    elif stale == "content":
        wiki.drafts[1] = replace(B, text=B.text.replace("level=3", "level=9"))
    elif stale == "build":
        wiki.index.write_bytes(b"changed")
    elif stale == "site":
        wiki.site = POE2
    else:
        approval = replace(approval, digest="0" * 64)
    if stale in {"build", "site", "digest"}:
        with pytest.raises(ValueError, match=r"build changed|different wiki|SHA-256"):
            wiki.publish(approval)
        assert not wiki.login_reader.called
    else:
        assert wiki.publish(approval) == 1
    assert not wiki.enable_edits.called
    assert not wiki.started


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
    options = {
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
    assert approval.creates == 3
    assert wiki.publish(approval) == 0
    assert wiki.build.call_args.kwargs["modules"] == ("minimap",)
    assert wiki.build.call_args.kwargs["series_id"] == "Necropolis"
    assert wiki.saved == [POE1.normalize(title)[0] for title in titles]
    assert all(wiki.pages[t].model == "Scribunto" for t in wiki.saved)
    assert not wiki.rendered
    assert not wiki.previews
    original = wiki.drafts
    wiki.drafts = [Draft("modules", "Module:Other/data", "return {}", game=1)]
    other = wiki.compare(topics=("module",), modules=("monster",), run_id="other")
    assert not other.report["counts"]["modules"].get("unmatched")
    wiki.drafts = original
    module = wiki.saved[-1]
    wiki.pages[module] = replace(wiki.pages[module], text="return require('manual')", revision=100)
    wiki.drafts = [replace(d, text="return {2}") for d in wiki.drafts]
    followup = wiki.compare(**options, run_id="next")
    assert [d.title for d in followup.changes] == wiki.saved[:2]
    assert any(p.title == module and "maintainer" in p.detail() for p in followup.problems)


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
        debug: bool,
        *,
        targets: Mapping[str, set[str]] | None = None,
        series_id: str | None = None,
        modules: tuple[str, ...] = (),
    ) -> Inventory:
        assert topics == {"named"}
        return wiki.inventory(
            context,
            {"mods"},
            output,
            digest,
            debug,
            targets=targets,
            series_id=series_id,
            modules=modules,
        )

    wiki.build.side_effect = named
    wiki.drafts = [replace(A, text=A.text.replace("required_level=3", "required_level=4"))]
    partial = wiki.compare(topics=("named",), run_id="filtered")
    assert partial.report["scope"] == "named"
    assert partial.report["counts"]["mods"] == {"update": 1}
    assert [row.title for row in partial.changes] == [A.title]
    assert wiki.publish(approve(partial, partial.changes), "update") == 0
    assert wiki.saved == [A.title, B.title, A.title]


def test_limited_batch_resumes_only_the_remaining_creation(wiki: Wiki) -> None:
    review = wiki.compare()
    approval = approve(review, review.changes)
    assert wiki.publish(approval, limit=1) == 0
    assert wiki.saved == [A.title]
    assert wiki.publish(approval, "next", limit=1) == 0
    assert wiki.build.call_args.kwargs["targets"] == {"mods": {"B"}}
    assert wiki.saved == [A.title, B.title]


@pytest.fixture
def images(wiki: Wiki, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    fs = Mock(spec=CdnFileSystem)
    fs.index = Mock()
    monkeypatch.setattr(
        "PyPoE.wiki.artwork.CdnFileSystem", lambda root, temp, cdn, *, fallback=None: fs
    )
    files = {}
    wiki.linked_images = Mock(return_value=[])
    wiki.file_states = lambda names, **kwargs: {n: files.get(n) for n in names}
    wiki.image_for_sha1 = lambda digest: next((k for k, v in files.items() if v == digest), None)

    def upload(name: str, data: bytes, build: str) -> None:
        assert wiki.enable_edits.called
        assert name not in files
        assert build == BUILD.value
        attempt = json.loads((wiki.directory / "edits.jsonl").read_text().splitlines()[-1])
        assert attempt["title"] == "File:" + name
        assert attempt["status"] == "attempted"
        files[name] = sha1(data, usedforsecurity=False).hexdigest()
        assert files[name] == attempt["sha1"]
        if wiki.failure == "upload":
            msg = "lost response"
            raise ValueError(msg)

    def dds(path: str) -> bytes:
        del path
        image = Image.new("RGBA", (120, 110), "red" if wiki.failure == "texture" else "green")
        buffer = BytesIO()
        image.save(buffer, format="DDS")
        return buffer.getvalue()

    fs.dds.side_effect = dds
    wiki.upload_png = Mock(side_effect=upload)
    return files


def test_artwork_preview_reads_the_local_mastery_export(
    wiki: Wiki,
    images: dict[str, str],
    tmp_path: Path,
    dat_tables: Callable[[Specification], _TestTables],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = DataContext(str(tmp_path), Language("English"), BUILD, game=1)
    data.quantifiers = {}
    data.rr = rows = dat_tables(data.specification)
    [mastery] = rows["PassiveSkillMasteryGroups.dat64"] = rows.add(
        "PassiveSkillMasteryGroups.datc64",
        {"Id": "Focus", "Art": {"InactiveIcon": "Art/Snow.dds"}, "MasteryEffects": []},
    )
    rows.add("PassiveSkills.datc64", {"Id": "Cold", "Name": "Winter", "MasteryGroup": mastery})
    monkeypatch.setattr("PyPoE.wiki.poe1.parser.DataContext", lambda *a, **kw: data)
    monkeypatch.setattr("PyPoE.wiki.artwork.DataContext", lambda *a, **kw: data)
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
def test_review_and_recover_missing_atlas_png_without_rewriting_current_lua(
    wiki: Wiki, images: dict[str, str], existing: bool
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
        wiki.publish(approval)
    assert not wiki.saved
    assert images == {"Beach.png": entry.uploads[0].sha1}
    png = wiki.upload_png.call_args.args[1]
    assert Image.open(BytesIO(png)).size == (78, 78)
    wiki.failure = None
    assert wiki.publish(approval, "retry") == 0
    assert wiki.saved == ([] if existing else [title])
    assert workflow.verify(wiki.directory / "retry", run_id="verify") == 0
    wiki.upload_png.assert_called_once()
    assert not wiki.compare(topics=("atlas",), run_id="current").changes


@pytest.mark.parametrize("failure", ["texture", "collision", "removed"])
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
    assert approval.limit == 3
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


@pytest.mark.parametrize(
    ("key", "options", "topic", "title"),
    [
        ("module", {"modules": ("minimap",)}, "modules", "Module:Minimap/minimap_icons"),
        ("atlas", {"series_id": "Necropolis"}, "atlas-nodes", "Module:Atlas/nodes_Necropolis"),
    ],
)
async def test_tui_rechecks_and_publishes_only_the_marked_lua_page(
    wiki: Wiki,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    key: str,
    options: dict[str, object],
    topic: str,
    title: str,
) -> None:
    pytest.importorskip("textual")
    from PyPoE.tui.publish import PublishBatch
    from PyPoE.tui.review import ReviewScreen
    from PyPoE.tui.runner import Result
    from PyPoE.tui.session import ReaderLogin, Session, Source
    from PyPoE.tui.shell import Shell

    wiki.drafts = [
        Draft(topic, title, "return {1}", game=1),
        Draft(topic, "Module:Other/data", "return {2}", game=1),
    ]
    review = wiki.compare(topics=(key,), **options)
    selected = [d for d in review.changes if d.title == POE1.normalize(title)[0]]
    review.save_selection(selected)
    for role in ("READ", "BOT"):
        monkeypatch.setenv(f"PYPOE1_{role}_USER", "Edit@Bot")
        monkeypatch.setenv(f"PYPOE1_{role}_PASSWORD", "fake")
    session = Session()
    session.reports = tmp_path
    session.source = Source(1, wiki.client, BUILD.value)
    session.reader = ReaderLogin("Edit@Bot", "fake", 50, frozenset({"edit", "createpage"}), game=1)
    calls = []

    async def runner(argv, *, durable=False):
        assert durable
        calls.append(argv)
        return Result(main_cli(argv), b"", b"")

    app = Shell(session=session, runner=runner)

    async with app.run_test(size=(110, 30)) as pilot:
        await pilot.press(*"history", "enter", "down", "enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        assert isinstance(app.screen, ReviewScreen)
        assert app.screen.can_resume
        assert app.screen.chosen == set(selected)
        await pilot.press("tab", "enter")
        assert "1 selected page" in app.screen.message
        assert not calls
        await pilot.press("down", "enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, ReviewScreen) and screen.can_publish, screen.status.content
        assert len(screen.chosen) == 1
        assert not wiki.started
        assert wiki.build.call_args.kwargs.items() >= options.items()
        await pilot.press("tab", "enter")
        assert isinstance(app.screen, PublishBatch)
        assert not wiki.started
        await pilot.press("down", "enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        assert [argv[1] for argv in calls] == ["compare", "publish"]
        assert wiki.saved == [selected[0].title]
        assert "Published 1 page" in str(app.screen.status.content)


@pytest.mark.parametrize("offline", [False, True])
async def test_history_rechecks_pending_cargo_with_no_installed_client_or_edit_rights(
    wiki: Wiki, tmp_path: Path, offline: bool
) -> None:
    pytest.importorskip("textual")
    from PyPoE.tui.review import ReviewScreen
    from PyPoE.tui.session import ReaderLogin, Session, Source
    from PyPoE.tui.shell import Shell
    from PyPoE.tui.wiki_library import History

    review = wiki.compare()
    approval = approve(review, [d for d in review.changes if d.title == A.title])
    wiki.pending.add(A.title)
    with pytest.raises(ValueError, match="Verification incomplete"):
        wiki.publish(approval)
    wiki.pending.clear()
    wiki.client.rename(tmp_path / "removed")
    wiki.enable_edits.reset_mock()
    page = wiki.pages[A.title]

    def read(method: str, **params: object) -> dict[str, object]:
        if params["action"] != "query":
            return wiki._request(method, **params)
        assert method == "GET"
        assert params["titles"] == A.title
        slot = {"content": page.text, "contentmodel": page.model}
        current = {
            "pageid": page.page_id,
            "title": page.title,
            "ns": page.namespace,
            "revisions": [{"revid": page.revision, "slots": {"main": slot}}],
        }
        return {"query": {"pages": [current]}, "curtimestamp": "now"}

    api = Mock(reader_name="Alice", site=POE1)
    api._request.side_effect = read
    session = Session(offline=offline)
    session.reports = tmp_path
    session.source = Source(game=1)
    session.reader = ReaderLogin("Alice@Reader", "fake", 50, api=api, game=1)
    app = Shell(session=session)

    async with app.run_test(size=(110, 30)) as pilot:
        history = History()
        await app.push_screen(history)
        key = next(k for k, (p, _) in history.files.items() if p.name == "publish")
        history.actions.restore(key)
        await pilot.press("enter")
        await app.workers.wait_for_complete()
        await pilot.pause()
        screen = app.screen
        assert isinstance(screen, ReviewScreen)
        assert not screen.selectable
        assert [e.status for e in screen.entries if e.title == A.title] == ["pending"]
        assert not api._request.called
        actions = [o.id for o in screen.batch_actions.options]
        if offline:
            assert "verify" not in actions
            return
        assert "verify" in actions
        await pilot.press("tab", "down", "enter")
        assert "Alice@Reader" in app.screen.message
        assert POE1.domain in app.screen.message
        api._request.assert_not_called()
        await pilot.press("down", "enter")
        if app.write_task:
            await app.write_task
        await pilot.pause()
        verified = app.screen
        assert verified is not screen and isinstance(verified, ReviewScreen), screen.status.content
        assert verified.review.completed, [e.detail() for e in verified.entries]
        assert [(e.title, e.status) for e in verified.entries] == [(A.title, "verified")]
        assert not verified.can_verify
        assert not verified.selectable
        assert "Verified 1 write" in str(verified.status.content)
        await pilot.press("escape", "escape")
        assert app.screen is history
        assert any(p == verified.review.directory for p, _ in history.files.values())
    api.enable_edits.assert_not_called()
    wiki.enable_edits.assert_not_called()
    assert wiki.rendered == [A.title] * (1 if offline else 2)
    assert wiki.saved == [A.title]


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
    assert not wiki.login_reader.called
    assert not wiki.saved
    assert main_cli(["wiki", "review", str(run), "--approve", A.title]) == 0
    output = capsys.readouterr().out
    assert POE1.api in output
    assert POE2.api not in output
    command = shlex.split(output.splitlines()[-1])
    assert command[:3] == ["pypoe", "wiki", "publish"]
    assert "--game" not in command
    assert main_cli([*command[1:], "--no-input", "--run-id", "changes"]) == 0
    wiki.login_reader.assert_called_once_with("PYPOE1@Bot", "PYPOE1-secret")
    assert wiki.saved == [A.title]
    assert main_cli(["wiki", "verify", str(wiki.directory / "changes")]) == 0
    assert wiki.rendered == [A.title, A.title]
    assert "secret" not in output + capsys.readouterr().out
    assert not any(b"-secret" in p.read_bytes() for p in wiki.directory.rglob("*.json*"))


def test_cli_rejects_a_mislabeled_directory_before_any_wiki_connection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    args = ["wiki", "compare", "--game", "1", "--topic", "mod", "--live"]
    client = tmp_path / BUILD.value
    (client / "Bundles2").mkdir(parents=True)
    (client / "Bundles2/_.index.bin").write_bytes(b"pinned")
    api = Mock(side_effect=AssertionError("unexpected sign-in or read"))
    monkeypatch.setattr("PyPoE.wiki.api.WikiAPI", api)
    assert (
        main_cli([*args, "--data-dir", str(client), "--patch", "1.2", "--state-dir", str(tmp_path)])
        == 1
    )
    api.assert_not_called()
