"""Run the real CLI through a small in-memory wiki. No network or game install."""

import gzip
import hashlib
import json
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, replace
from io import BytesIO
from typing import NoReturn, TypedDict, Unpack, cast
from unittest.mock import Mock
lazy from pathlib import Path

import msgspec
import pytest
from PIL import Image

from pypoe.cli.frontend import main_cli
from pypoe.export.draft import Draft, ItemKey
from pypoe.game.source import manifest
from pypoe.game.source.builds import DEFAULT_BUILD
from pypoe.wiki import api as update_api
from pypoe.wiki import artwork as wiki_assets
from pypoe.wiki import inventory as release_inventory
from pypoe.wiki import snapshot as wiki_snapshot
from pypoe.wiki import workflow
from pypoe.wiki.api import Snapshot, WikiAPI, WikiRefusalError
from pypoe.wiki.contract import ReleasePreview, ReleasePublication, release_preview, release_publish
from pypoe.wiki.images import Artwork
from pypoe.wiki.poe2.article import ArticleTemplate, article_fields
from pypoe.wiki.poe2.catalog import (
    CATALOG,
    DATA_ROOT,
    Catalog,
    Dataset,
    TableIssue,
    literal,
    read_manifest,
)
from pypoe.wiki.poe2.site import ASSETS, GEM_ASSETS
from pypoe.wiki.release.approval import Approval, approve
from pypoe.wiki.release.contracts import FAMILIES, merge
from pypoe.wiki.release.review import Decision, Review
from pypoe.wiki.sites import POE2, Site
from pypoe.wiki.snapshot import SnapshotWiki, import_wiki
lazy from tests._native import Native

from ._checks import expect_result
from ._io import write_bytes as _write_bytes
from ._io import write_text as _write_text
from ._spy import Bundle, FakeDataContext, MaybeStrSpy, Spy, VoidSpy

BOT_USER, BOT_PASSWORD = "Mock@Bot", "fake-test-password"
STYLESHEET = "Template:Item/gem-sections.css"
GEM_CARD = (
    '<span class="item-box -gem" data-gem-format="1" '
    'data-gem-effect-id="SparkA" data-gem-level-count="1"></span>'
)
OLD = "{{Item|metadata_id=Metadata/Spark|class_id=Active Skill Gem|skill_id=SparkPlayer|level1=True|level1_cost_amounts=9|release_version=Early}}\nEditor text. {{Todo|verify boss}}\n"
GEM = Draft(
    "gems",
    "Spark",
    "{{Item|metadata_id=Metadata/Spark|class_id=Active Skill Gem|skill_id=SparkPlayer|gem_effect_id=SparkA|gem_format=1|gem_level_count=1|gem_levels=level; field; value\n1; cost_amounts; 12}}",
    ItemKey("Metadata/Spark", "SparkPlayer", "SparkA"),
)
BOW = Draft(
    "items",
    "Bow",
    "{{Item|metadata_id=Metadata/Bow|class_id=Bow|attack_speed=1.2}}",
    ItemKey("Metadata/Bow"),
)


TWO = 2
THREE = 3
FOUR = 4
FIVE = 5
TEN = 10
PAGE_LIMIT = 500
LIST_LIMIT = 5000
SHARD_LIMIT = 501
SHARD_COUNT = 10004
REVISION = 31


@pytest.mark.parametrize(
    "projection",
    [
        replace(GEM, key=ItemKey("Metadata/Spark", "SparkPlayer", "Other")),
        replace(GEM, text=GEM.text + "\nExtra"),
    ],
)
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_existing_gem_requires_the_exported_identity_and_one_infobox(projection: Draft) -> None:
    with pytest.raises(ValueError, match=r"identity|single infobox"):
        expect_result(merge(projection, Snapshot("Old Spark", 1, 10, OLD, "now")))


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize(
    ("old", "new", "reason"),
    [
        ("1; cost_amounts; 12", "2; cost_amounts; 12", "unknown level"),
        ("1; cost_amounts; 12", "1; cost_amounts; NaN", "invalid field"),
        ("|skill_id=SparkPlayer", "", "skill_id"),
        ("|gem_effect_id=SparkA", "", "gem_effect_id"),
        ("gem_format=1", "gem_format=3", "format 1"),
        ("rarity_id=normal", "rarity_id=unique", "rarity"),
    ],
)
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_create_and_update_parse_the_same_complete_gem(
    *, existing: bool, old: str, new: str, reason: str
) -> None:
    base = Snapshot("Spark", 1, 2, OLD, "now") if existing else Snapshot("Spark", 0, 0, "", "now")
    text = GEM.text.replace("{{Item", "{{Item|rarity_id=normal")
    with pytest.raises(ValueError, match=reason):
        expect_result(merge(replace(GEM, text=text.replace(old, new)), base))


@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_uncut_gem_cannot_acquire_a_skill_or_an_implicit_progression() -> None:
    target = Snapshot("Uncut", 0, 0, "", "now")
    text = "{{Item|class_id=UncutSkillGemStackable|metadata_id=Metadata/Uncut|gem_format=1}}"
    uncut = Draft("gems", "Uncut", text, ItemKey("Metadata/Uncut"))
    assert merge(uncut, target) == text
    for extra in ("skill_id=X", "gem_effect_id=Variant", "gem_level_count=1", "level1=True"):
        with pytest.raises(ValueError, match=r"uncut gem|legacy field"):
            expect_result(
                merge(replace(uncut, text=text.replace("}}", "|" + extra + "}}")), target)
            )


@pytest.mark.parametrize(
    "marker", ["release_version=Unreleased", "removal_version=0.1", "is_in_game=unknown"]
)
@pytest.mark.shared_native("article.merge")
@pytest.mark.usefixtures("check_native_calls")
def test_gem_update_respects_article_availability(marker: str) -> None:
    old = OLD.replace("release_version=Early", marker)
    with pytest.raises(ValueError, match=r"historical|unreleased"):
        expect_result(merge(GEM, Snapshot("Spark", 1, 2, old, "now")))


class PreviewOptions(TypedDict, total=False):
    snapshot: str
    live: bool


class Report(TypedDict):
    counts: dict[str, dict[str, int]]
    artwork: dict[str, int | str]
    mode: str
    topics: list[str]
    reviewed: dict[str, object]
    namespace_index: dict[str, int]
    client_delta: dict[str, dict[str, int]]
    read_batch_limit: int
    reader_login_failed: bool
    completed: bool
    run_id: str
    pypoe_version: str
    snapshot: str
    tables: object
    item_index: object
    discovery: object
    list: object
    direct_lookups: object


def load_report(raw: str | bytes) -> Report:
    data = raw.encode() if isinstance(raw, str) else raw
    parsed = msgspec.json.decode(data, type=dict[str, object])
    report = Report(
        counts=msgspec.convert(parsed.get("counts", {}), type=dict[str, dict[str, int]]),
        artwork=msgspec.convert(parsed.get("artwork", {}), type=dict[str, int | str]),
        mode=msgspec.convert(parsed.get("mode", ""), type=str),
        topics=msgspec.convert(parsed.get("topics", []), type=list[str]),
        reviewed=_mapping(parsed.get("reviewed", {})),
        namespace_index=msgspec.convert(parsed.get("namespace_index", {}), type=dict[str, int]),
        client_delta=msgspec.convert(
            parsed.get("client_delta", {}), type=dict[str, dict[str, int]]
        ),
        read_batch_limit=msgspec.convert(parsed.get("read_batch_limit", 0), type=int),
        reader_login_failed=msgspec.convert(parsed.get("reader_login_failed", False), type=bool),
        completed=msgspec.convert(parsed.get("completed", False), type=bool),
        run_id=msgspec.convert(parsed.get("run_id", ""), type=str),
        pypoe_version=msgspec.convert(parsed.get("pypoe_version", ""), type=str),
        snapshot=msgspec.convert(parsed.get("snapshot", ""), type=str),
        tables=parsed.get("tables", {}),
        item_index=parsed.get("item_index", {}),
        discovery=parsed.get("discovery", {}),
        list=parsed.get("list", {}),
        direct_lookups=parsed.get("direct_lookups", {}),
    )
    _mapping(report).update(parsed)
    return report


def load_dict(raw: str | bytes) -> dict[str, object]:
    data = raw.encode() if isinstance(raw, str) else raw
    return msgspec.json.decode(data, type=dict[str, object])


def _mapping(value: object) -> dict[str, object]:
    if not isinstance(value, dict):
        raise TypeError(f"Expected a mapping, got {type(value).__name__}")
    return cast("dict[str, object]", value)


def _sequence(value: object) -> list[object]:
    if not isinstance(value, list):
        raise TypeError(f"Expected a list, got {type(value).__name__}")
    return cast("list[object]", value)


def _text(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError(f"Expected text, got {type(value).__name__}")
    return value


def _get(value: object, *keys: str | int) -> object:
    current = value
    for key in keys:
        current = _sequence(current)[key] if isinstance(key, int) else _mapping(current)[key]
    return current


def _float(value: object) -> float:
    if not isinstance(value, (int, float, str)):
        raise TypeError(f"Expected a number, got {type(value).__name__}")
    return float(value)


class Wiki:
    site: Site = POE2
    reader_name: str = "Mock"
    title_limit: int = 50
    list_limit: int = 500
    request_stats: dict[str, int]
    bundle: Bundle
    pages: dict[str, Snapshot]
    login: VoidSpy
    login_reader: Spy[frozenset[str]]
    enable_edits: VoidSpy
    writes: list[tuple[str, str]]
    events: list[tuple[str, str]]
    card_html: str
    reader_version: str
    inventory: release_inventory.Inventory
    files: dict[str, str]
    artwork: list[Artwork]
    render_errors: set[str]
    pending: set[str]
    rendered: list[str]
    linked_images: Spy[list[tuple[str, str]]]
    image_for_sha1: MaybeStrSpy
    image_index: Spy[dict[str, str]]
    image_bytes: Spy[bytes]
    upload_png: VoidSpy
    file_states: Spy[dict[str, str | None]]
    listings: Spy[Iterator[dict[str, object]]]
    snapshots: Spy[dict[str, Snapshot | None]]
    request: Spy[dict[str, object]]
    save: Spy[int]

    def __init__(self) -> None:
        self.request_stats = {}
        self.bundle = Bundle()
        self.image_index = Spy(return_value={})
        self.image_bytes = Spy(return_value=b"")
        self.pages = {
            "Old Spark": Snapshot("Old Spark", 1, 10, OLD, "now"),
            "History": Snapshot("History", 2, 13, "<!-- TODO: link notes -->", "now"),
            "Module:Game": Snapshot(
                "Module:Game",
                701,
                23,
                """game.constants.item.classes = {
    ['Bow'] = {
        id = 1,
    },
    ['InstanceLocalItem'] = {
        id = 2,
    },
    ['Currency'] = {
        id = 3,
        disabled = true,
    },
}
""",
                "now",
                828,
                "Scribunto",
            ),
            "Module:Game/tags": Snapshot(
                "Module:Game/tags",
                702,
                29,
                "local data = {\n\tdefault = {},\n}\nreturn data",
                "now",
                828,
                "Scribunto",
            ),
        }
        for i, asset in enumerate(ASSETS, 20):
            self.pages[asset.title] = Snapshot(
                asset.title,
                i,
                42,
                asset.text,
                "now",
                828 if asset.model == "Scribunto" else 10,
                asset.model,
            )
        self.login = VoidSpy(side_effect=self._login)
        self.login_reader = Spy(side_effect=self._login_reader)
        self.enable_edits = VoidSpy(side_effect=self._enable_edits)
        self.writes = []
        self.events = []
        self.card_html = GEM_CARD
        self.reader_version = "1"
        self.inventory = release_inventory.Inventory({"gems": [GEM], "items": [BOW]})
        self.files = {}
        self.artwork = []
        self.render_errors = set()
        self.pending = set()
        self.rendered = []
        self.linked_images = Spy(return_value=[])
        self.image_for_sha1 = MaybeStrSpy()
        self.upload_png = VoidSpy(side_effect=self._upload)
        self.file_states = Spy(wraps=self._file_states)
        self.listings = Spy(wraps=self._listings)
        self.snapshots = Spy(wraps=self._snapshots)
        self.request = Spy(wraps=self._handle_request)
        self.save = Spy(wraps=self._save)

    def _file_states(
        self, names: Iterable[str], *, urls: bool | None = None
    ) -> dict[str, str | None]:
        del urls
        return {name: self.files.get(name) for name in names}

    def _enable_edits(self) -> None:
        self.login(BOT_USER, BOT_PASSWORD)

    def _upload(self, name: str, data: bytes, build: str) -> None:
        assert self.enable_edits.called
        assert name not in self.files
        assert build == DEFAULT_BUILD.value
        self.events.append(("upload", name))
        self.files[name] = hashlib.sha1(data, usedforsecurity=False).hexdigest()

    def _login_reader(self, username: str, password: str) -> frozenset[str]:
        assert (username, password) == (BOT_USER, BOT_PASSWORD)
        self.title_limit, self.list_limit = 500, 5000
        return frozenset({"edit", "upload", "apihighlimits"})

    def _login(self, username: str, password: str) -> None:
        assert (username, password) == (BOT_USER, BOT_PASSWORD)
        self.events.append(("login", username))

    def _listings(self, kind: str, **kwargs: str | int) -> Iterator[dict[str, object]]:
        return SnapshotWiki(self.pages.values()).listings(kind, **kwargs)

    def _snapshots(
        self,
        titles: Iterable[str],
        *,
        script_errors: set[str] | None = None,
        images: set[tuple[str, str]] | None = None,
    ) -> dict[str, Snapshot | None]:
        del script_errors
        if images is not None:
            images.update(self.linked_images(titles))
        return SnapshotWiki(self.pages.values(), complete=self.site.namespaces).snapshots(titles)

    def _save(self, base: Snapshot, text: str, build: str, *, summary: str, bot: bool) -> int:
        assert self.login.called
        assert bot
        assert summary
        self.writes.append((base.title, build))
        self.events.append(("edit", base.title))
        if base.missing:
            if base.title in self.pages:
                raise WikiRefusalError("articleexists", "A different editor created this page")
        else:
            current = self.pages.get(base.title)
            if current is None or (current.page_id, current.revision) != (
                base.page_id,
                base.revision,
            ):
                raise WikiRefusalError("editconflict", "A different editor changed this page")
        self.pages[base.title] = replace(
            base,
            page_id=base.page_id or max(p.page_id for p in self.pages.values()) + 1,
            revision=max(p.revision for p in self.pages.values()) + 1,
            text=text,
        )
        return self.pages[base.title].revision

    @property
    def _request(self) -> Spy[dict[str, object]]:
        return self.request

    def _handle_request(self, method: str, **params: str | int) -> dict[str, object]:
        if params == {
            "action": "expandtemplates",
            "text": "{{#invoke:PyPoE|version}}",
            "prop": "wikitext",
        }:
            assert method == "GET"
            return {"expandtemplates": {"wikitext": self.reader_version}}
        if params.get("list") == "allpages":
            return {
                "query": {
                    "allpages": [{"title": t} for t in self.pages if t.startswith(DATA_ROOT)]
                },
                "batchcomplete": True,
                "curtimestamp": "now",
            }
        if params["action"] == "parse" and "oldid" in params:
            assert method == "POST"
            page = next(p for p in self.pages.values() if p.revision == params["oldid"])
            self.rendered.append(page.title)
            return {
                "parse": {
                    "pageid": page.page_id,
                    "title": page.title,
                    "revid": page.revision,
                    "categories": [],
                    "parsewarnings": ["Parser warning"] if page.title in self.render_errors else [],
                    "text": "<p>OK</p>",
                }
            }
        if (
            params["action"] == "cargoquery"
            and isinstance(params["fields"], str)
            and params["fields"].endswith("=value")
        ):
            family = next(
                f for f in FAMILIES.values() if f.cargo.startswith(str(params["tables"]) + ".")
            )
            selected = set(map(int, str(params["where"]).split("(")[1].rstrip(")").split(",")))
            return {
                "cargoquery": [
                    {
                        "title": {
                            "pid": str(p.page_id),
                            "value": ArticleTemplate.read(p.text, family.template).fields[
                                family.cargo.split(".")[1]
                            ],
                        }
                    }
                    for p in self.pages.values()
                    if p.page_id in selected and p.title not in self.pending
                ]
            }
        if params["action"] == "cargoquery":
            return {
                "cargoquery": [
                    {
                        "title": {
                            "pid": "1",
                            "metadata": "Metadata/Spark",
                            "kind": "Active Skill Gem",
                            "rarity": "normal",
                        }
                    }
                ]
            }
        text = params.pop("text")
        if not isinstance(text, str):
            raise TypeError("Expected text parameter")
        assert method == "POST"
        assert params == {
            "action": "parse",
            "title": "Old Spark",
            "contentmodel": "wikitext",
            "prop": "text",
            "disableeditsection": 1,
        }
        assert "Editor text" not in text
        assert "{{Todo|" not in text
        fields = article_fields(text)
        assert fields["gem_effect_id"] == "SparkA"
        assert fields["gem_format"] == "1"
        assert fields["gem_level_count"] == "1"
        title = params["title"]
        if not isinstance(title, str):
            raise TypeError("Expected title parameter")
        self.events.append(("parse", title))
        return {"parse": {"text": self.card_html}}


@pytest.fixture
def wiki(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Wiki:
    api = Wiki()

    class FakeAPI:
        def __new__(cls, game: int = 2) -> Wiki:
            assert game == TWO
            return api

    monkeypatch.setattr(update_api, "WikiAPI", FakeAPI)

    def imported(
        *args: object,
        items_only: bool = False,
        exclude: set[int] | None = None,
        stats: object = None,
        preview: bool = False,
    ) -> Iterable[Snapshot]:
        del args, stats, preview
        if items_only:
            assert exclude is not None
            return [
                p
                for p in api.pages.values()
                if p.text.startswith("{{Item|") and p.page_id not in exclude
            ]
        return api.pages.values()

    def cached_patch(_patch: object, _game: int = 2) -> Path:
        return tmp_path

    def pinned_digest(_root: object, _patch: object) -> str:
        return "a" * 64

    def article_art(_context: object, _text: str) -> list[Artwork]:
        return api.artwork

    monkeypatch.setattr(wiki_snapshot, "import_wiki", imported)
    monkeypatch.setattr(workflow, "_cached_patch", cached_patch)
    monkeypatch.setattr(manifest, "pinned_index_sha256", pinned_digest)
    monkeypatch.setattr(wiki_assets, "pinned_index_sha256", manifest.pinned_index_sha256)
    monkeypatch.setattr("pypoe.export.context.DataContext", FakeDataContext)
    buf = BytesIO()
    Image.new("RGBA", (4, 4), "green").save(buf, format="DDS")
    api.bundle.dds.return_value = buf.getvalue()
    monkeypatch.setattr(wiki_assets, "CdnFileSystem", Spy(return_value=api.bundle))
    monkeypatch.setattr(wiki_assets, "article_art", article_art)

    def inventory(
        _context: object,
        topics: Iterable[str],
        _output: object,
        _digest: str,
        *,
        debug: bool,
        targets: object = None,
        modules: Iterable[str] = (),
        series_id: str | None = None,
    ) -> release_inventory.Inventory:
        del targets, modules, series_id, debug
        return release_inventory.Inventory(
            pages={topic: pages for topic, pages in api.inventory.pages.items() if topic in topics},
            skipped=api.inventory.skipped,
            catalog=api.inventory.catalog if "data" in topics else None,
        )

    monkeypatch.setattr(release_inventory, "build_inventory", inventory)
    monkeypatch.setenv("PYPOE_BOT_USER", BOT_USER)
    monkeypatch.setenv("PYPOE_BOT_PASSWORD", BOT_PASSWORD)
    return api


def publish_approval(approval: Approval, *flags: str) -> int:
    return main_cli(
        ["wiki", "publish", str(approval.path), "--sha256", approval.digest, "--no-input", *flags]
    )


_TEST_CATALOG_BUILD = "1.0.0.2.5"


def run(root: Path, action: str, *flags: str | Approval) -> int:
    """Simulated editor. A rollout compares and explicitly approves every eligible row.

    Returns:
        The computed value.
    """
    approval = flags[0] if flags and isinstance(flags[0], Approval) else None
    values = [flag for flag in flags if isinstance(flag, str)]
    if approval is not None:
        if action == "publish":
            return publish_approval(approval, *values)
        review = Review.read(approval.path.parent)
        marks = review.save_selection(
            [row for row in review.changes if row.title in approval.selection.pending]
        )
        values = [
            "--topic",
            "item",
            "--topic",
            "gem",
            "--create",
            "--marks",
            str(marks.path),
            "--marks-sha256",
            marks.digest,
            *values,
        ]
    if "data" in values and "--patch" not in values:
        values.extend(["--patch", _TEST_CATALOG_BUILD])
    if action == "rollout":
        compare = list(values)
        publish: list[str] = []
        for option in ("--limit", "--batch-size"):
            if option in compare:
                i = compare.index(option)
                publish.extend(compare[i : i + 2])
                del compare[i : i + 2]
        status = run(root, "preview", *compare)
        patch = values[values.index("--patch") + 1] if "--patch" in values else DEFAULT_BUILD.value
        review = Review.read(max((root / patch).glob("*/report.json")).parent)
        if not review.completed or not review.changes:
            return status
        return publish_approval(approve(review, review.changes), *publish) or status
    assert action == "preview"
    source = [] if "--wiki-snapshot" in values else ["--live"]
    cache = [] if "--cache-file" in values else ["--cache-file", str(root / "pages.db")]
    return main_cli(["wiki", "compare", "--state-dir", str(root), *cache, *source, *values])


def reports(root: Path) -> list[Report]:
    return [load_report(p.read_text()) for p in sorted(root.glob("*/*/report.json"))]


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_preview_proposes_an_id_match_and_collects_todos_without_login(
    wiki: Wiki, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, "preview") == 0
    assert "Preview only." in capsys.readouterr().out
    assert not wiki.writes
    assert not wiki.login.called
    [report] = reports(tmp_path)
    assert report["counts"]["gems"]["update"] == 1
    assert report["counts"]["items"]["missing"] == 1
    [tasks] = tmp_path.glob("*/*/todos.jsonl")
    marked = [load_dict(line) for line in tasks.read_text().splitlines()]
    assert {
        _text(t["title"]) for t in marked if t["status"] == "todo" and ":" not in _text(t["title"])
    } == {
        "Old Spark",
        "History",
    }
    [path] = tmp_path.glob("*/*/plan.jsonl")
    proposed = load_dict(path.read_text())
    assert proposed["title"] == "Old Spark"
    assert proposed["before"] == OLD
    assert proposed["page_id"] == 1
    assert proposed["revision"] == TEN
    assert "Editor text. {{Todo|verify boss}}" in _text(proposed["after"])
    assert BOT_PASSWORD not in path.read_text()
    assert not list(tmp_path.glob("*/edits.jsonl"))


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_renamed_gem_with_a_changed_skill_is_held_even_if_creation_is_allowed(
    wiki: Wiki, tmp_path: Path
) -> None:
    old = wiki.pages["Old Spark"]
    text = OLD.replace("SparkPlayer", "OldSparkPlayer|gem_effect_id=SparkA")
    wiki.pages[old.title] = replace(old, text=text)

    assert run(tmp_path, "preview", "--topic", "gem", "--create") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    assert not plan.read_bytes()
    problem = load_dict(plan.with_name("todos.jsonl").read_text())
    assert (problem["title"], problem["status"]) == ("Old Spark", "review")
    assert "variant" in _text(problem["reason"])
    assert not wiki.writes
    assert not wiki.login.called


@pytest.mark.parametrize("marker", ["removal_version=0.1.0", "is_in_game=false", "is_in_game=0"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_removed_gems_are_reported_separately_from_variant_conflicts(
    wiki: Wiki, tmp_path: Path, marker: str
) -> None:
    old = wiki.pages["Old Spark"]
    wiki.pages[old.title] = replace(old, text=OLD.replace("|level1=True", "|" + marker))
    assert run(tmp_path, "preview", "--topic", "gem", "--create") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    assert not plan.read_bytes()
    problem = load_dict(plan.with_name("todos.jsonl").read_text())
    assert "historical" in _text(problem["reason"])
    assert problem["game_id"] == GEM.identity[1]


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_snapshot_preview_reads_gzip_and_publish_refuses_it_before_opening_wiki(
    wiki: Wiki, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    snapshot_file = tmp_path / "pages.jsonl.gz"
    with gzip.open(snapshot_file, "wt", encoding="utf-8") as file:
        for page in wiki.pages.values():
            expect_result(file.write(json.dumps(asdict(page)) + "\n"))
    open_live = Spy[object](side_effect=AssertionError("Snapshot must not use a live wiki"))
    monkeypatch.setattr(update_api, "WikiAPI", open_live)
    import_live = Spy[object](side_effect=AssertionError("Snapshot must not import live pages"))
    monkeypatch.setattr(wiki_snapshot, "import_wiki", import_live)

    preview = tmp_path / "preview"
    assert run(preview, "preview", "--wiki-snapshot", str(snapshot_file), "--topic", "gem") == 0
    [report] = reports(preview)
    assert report["mode"] == "preview"
    assert report["counts"]["gems"]["update"] == 1
    assert "items" not in report["counts"]

    saved = Review.read(next(preview.glob("*/*/plan.jsonl")).parent)
    with pytest.raises(ValueError, match="live comparison"):
        expect_result(approve(saved, saved.changes))
    open_live.assert_not_called()
    import_live.assert_not_called()


def _capture(page: Snapshot) -> bytes:
    return gzip.compress((json.dumps(asdict(page)) + "\n").encode())


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_two_previews_find_their_own_decisions_after_a_late_failure(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshot = tmp_path / "sample wiki.jsonl.gz"
    _write_bytes(snapshot, _capture(wiki.pages["Old Spark"]))
    monkeypatch.setattr(update_api, "WikiAPI", Spy[object](side_effect=AssertionError("Live read")))

    def request() -> ReleasePreview:
        return release_preview(
            "gem",
            patch=DEFAULT_BUILD.value,
            data_dir=tmp_path,
            state_dir=tmp_path / "releases",
            snapshot=snapshot,
        )

    complete, partial = request(), request()
    assert complete.directory.parent == partial.directory.parent
    assert complete.directory != partial.directory
    # Finish out of order. Neither caller should need to list the release directory.
    with monkeypatch.context() as scoped:
        scoped.setattr(
            workflow, "_site", Spy[object](side_effect=ValueError("Readers unavailable"))
        )
        assert main_cli(partial.argv) == 1
    assert main_cli(complete.argv) == 0
    for job, completed in ((complete, True), (partial, False)):
        report = load_report(job.report.read_bytes())
        assert report["completed"] is completed
        assert report["run_id"] == job.directory.name
        assert report["topics"] == ["gems"]
        assert report["snapshot"] == str(snapshot)
        assert report["counts"]["gems"] == {"update": 1}
        change = load_dict((job.directory / "plan.jsonl").read_bytes())
        assert change["title"] == "Old Spark"
        assert change["before"] == OLD
        assert "cost_amounts; 12" in _text(change["after"])
        assert ("Readers unavailable" in (job.directory / "todos.jsonl").read_text()) != completed
    saved = partial.report.read_bytes()
    assert main_cli(partial.argv) == 1
    assert partial.report.read_bytes() == saved
    assert not wiki.writes
    assert not wiki.login.called


@pytest.mark.parametrize("name", ["", "..", "../stale", "a/b", r"a\b", "NUL", "a" * 81])
@pytest.mark.shared_native
@pytest.mark.usefixtures("isolated_cli")
def test_run_name_cannot_escape_the_build_or_replace_a_report(tmp_path: Path, name: str) -> None:
    with pytest.raises(SystemExit) as exc:
        expect_result(run(tmp_path, "preview", "--run-id", name))
    assert exc.value.code == TWO
    assert not list(tmp_path.iterdir())


@pytest.mark.shared_native
@pytest.mark.usefixtures("isolated_cli")
def test_bad_client_does_not_open_live_wiki_or_try_another_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = Spy[object](side_effect=AssertionError("Unexpected live request"))
    monkeypatch.setattr(update_api, "WikiAPI", api)
    job = release_preview(
        "gem", patch="1.0.0.2.8", live=True, data_dir=tmp_path, state_dir=tmp_path
    )
    _write_text(tmp_path / "manifest.json", '{"patch":"1.0.0.2.6","files":{},"tables":{}}')
    assert main_cli(job.argv) == 1
    assert not load_report(job.report.read_bytes())["completed"]
    assert "cache contains 1.0.0.2.6" in (job.directory / "todos.jsonl").read_text()
    api.assert_not_called()


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_snapshot_matches_underscore_titles_without_proposing_a_new_article(
    wiki: Wiki, tmp_path: Path
) -> None:
    wiki.inventory.pages["items"] = [replace(BOW, title="Silver Bow")]
    saved = tmp_path / "pages.jsonl.gz"
    # Separate gzip members are fine when they describe distinct pages.
    _write_bytes(
        saved,
        _capture(Snapshot("Silver_Bow", 1, 10, BOW.text, "now"))
        + _capture(Snapshot("Missing", 0, 0, "", "now"))
        + _capture(Snapshot("Other", 0, 0, "", "now")),
    )
    for _ in range(2):
        assert (
            run(tmp_path, "preview", "--wiki-snapshot", str(saved), "--topic", "item", "--create")
            == 0
        )
    assert [r["counts"] for r in reports(tmp_path)] == [{"items": {"current": 1}}] * 2
    assert [p.read_bytes() for p in tmp_path.glob("*/*/plan.jsonl")] == [b"", b""]


@pytest.mark.parametrize(
    ("title", "page_id"),
    [(None, None), ("Silver Bow", 1), ("Silver_Bow", 2), ("Moved Bow", 1)],
    ids=["empty", "another-revision", "same-title", "same-id"],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_empty_or_overlapping_captures_fail_before_planning(
    wiki: Wiki,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    title: str,
    page_id: int | None,
) -> None:
    del wiki
    saved = tmp_path / "pages.jsonl.gz"
    data = gzip.compress(b"")
    if title:
        assert page_id is not None
        current = Snapshot("Silver Bow", 1, 10, BOW.text, "now")
        stale = Snapshot(title, page_id, 7, BOW.text.replace("1.2", "1.1"), "earlier")
        data = _capture(current) + _capture(stale)
    _write_bytes(saved, data)
    assert (
        run(tmp_path, "preview", "--wiki-snapshot", str(saved), "--topic", "item", "--create") == 1
    )
    error = capsys.readouterr().err
    assert saved.name in error
    assert ("line 2" if title else "Empty") in error
    [report] = reports(tmp_path)
    assert not report["completed"]
    assert report["counts"] == {"run": {"error": 1}}
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    assert not plan.read_bytes()
    assert saved.read_bytes() == data


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_missing_reader_requires_manual_install_before_any_approved_writes(
    wiki: Wiki, tmp_path: Path
) -> None:
    styles = wiki.pages.pop(STYLESHEET)
    _, flags = reviewed_articles(tmp_path)
    assert run(tmp_path, "publish", *flags) == 1
    assert not wiki.writes
    assert not wiki.enable_edits.called
    assert STYLESHEET not in wiki.pages
    wiki.pages[STYLESHEET] = styles
    assert run(tmp_path, "publish", *flags) == 0
    assert wiki.writes == [("Old Spark", DEFAULT_BUILD.value), ("Bow", DEFAULT_BUILD.value)]
    result = wiki.pages["Old Spark"].text
    fields = article_fields(result)
    assert fields["release_version"] == "Early"
    assert "level1" not in fields
    assert "Editor text" in result
    assert "12" in fields["gem_levels"]
    assert run(tmp_path, "publish", *flags) == 0
    assert len(wiki.writes) == TWO
    assert wiki.login.call_count == 1
    assert reports(tmp_path)[-1]["counts"]["gems"]["current"] == 1


@pytest.mark.parametrize(
    "rendered",
    [
        pytest.param("unknown reader", id="no-card"),
        pytest.param(GEM_CARD.replace("SparkA", "DifferentEffect"), id="wrong-effect"),
        pytest.param(GEM_CARD + '<span class="scribunto-error"></span>', id="lua-error-with-card"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_bad_render_holds_the_entire_approved_selection(
    wiki: Wiki, tmp_path: Path, rendered: str
) -> None:
    wiki.card_html = rendered
    assert run(tmp_path, "rollout", "--create") == 1
    assert wiki.writes == []
    assert wiki.pages["Old Spark"].text == OLD
    assert reports(tmp_path)[-1]["counts"]["gems"]["blocked"] == 1
    tasks = max(tmp_path.glob("*/*/todos.jsonl"))
    [block] = [load_dict(line) for line in tasks.read_text().splitlines() if '"blocked"' in line]
    assert block["title"] == "Old Spark"
    assert "did not render" in _text(block["reason"])


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_site_fork_is_not_overwritten(wiki: Wiki, tmp_path: Path) -> None:
    wiki.pages["Module:Skill"] = replace(wiki.pages["Module:Skill"], text="-- Custom reader")
    assert run(tmp_path, "rollout", "--topic", "gem") == 1
    assert not wiki.writes
    assert not wiki.login.called
    assert wiki.events == []
    assert wiki.pages["Module:Skill"].text == "-- Custom reader"


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_limit_is_global_and_rerun_finishes_remaining_edits(wiki: Wiki, tmp_path: Path) -> None:
    assert run(tmp_path, "rollout", "--limit", "1", "--create") == 0
    assert wiki.writes == [("Old Spark", DEFAULT_BUILD.value)]
    assert "Bow" not in wiki.pages
    limited = reports(tmp_path)[-1]
    assert limited["counts"]["items"]["deferred"] == 1
    assert run(tmp_path, "rollout", "--create") == 0
    assert wiki.writes == [("Old Spark", DEFAULT_BUILD.value), ("Bow", DEFAULT_BUILD.value)]


def reviewed_articles(root: Path, topic: str | None = None) -> tuple[Path, tuple[Approval, ...]]:
    flags = ("--topic", "gem", "--topic", "item", "--create")
    assert run(root, "preview", *flags) == 0
    [original] = root.glob("*/*/plan.jsonl")
    review = Review.read(original.parent)
    selected = [d for d in review.changes if not topic or d.topic == topic]
    return original, (approve(review, selected),)


@pytest.mark.parametrize(
    ("topic", "projection", "namespace"),
    [
        ("gem", GEM, 0),
        ("item", BOW, 0),
        ("mod", Draft("mods", "Modifier:Strong", "{{Mod|id=Strong|stat1_min=12}}"), 10004),
        (
            "passive",
            Draft("passives", "Passive Skill:Power", "{{Passive skill|id=Power|stat1_value=12}}"),
            10002,
        ),
        ("area", Draft("areas", "Area:Lake", "{{Area|id=Lake|area_level=12}}"), 10012),
        (
            "ascendancy",
            Draft("ascendancies", "Deadeye", "{{Ascendancy class|name=Deadeye|flavour_text=12}}"),
            0,
        ),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_article_topics_share_the_review_and_verified_save_path(
    wiki: Wiki, tmp_path: Path, topic: str, projection: Draft, namespace: int
) -> None:
    wiki.inventory.pages = {projection.topic: [projection]}
    if topic != "gem":
        old = projection.text.replace("1.2", "1.1").replace("12", "9") + "\nEditor text."
        wiki.pages[projection.title] = Snapshot(projection.title, 5, 6, old, "now", namespace)
    preview = release_preview(
        topic, patch=DEFAULT_BUILD.value, data_dir=tmp_path, state_dir=tmp_path, live=True
    )
    assert main_cli(preview.argv) == 0
    review = Review.read(preview.directory)
    [decision] = review.changes
    assert not wiki.login_reader.called
    assert decision.selectable
    assert decision.topic == projection.topic
    assert "-{{" in decision.detail()
    chosen = review.save_selection([decision])
    assert chosen.updates == 1
    assert not chosen.creates
    assert chosen.path.read_bytes() == (preview.directory / "plan.jsonl").read_bytes()
    again = review.save_selection([decision])
    assert chosen.digest == again.digest
    assert chosen.path != again.path
    chosen = approve(review, review.changes)
    publish = release_publish(
        preview, approval=chosen.path, digest=chosen.digest, limit=1, create=False
    )
    assert "--no-input" in publish.argv
    assert "--install-site" not in publish.argv
    assert main_cli(publish.argv) == 0
    wiki.login_reader.assert_called_once_with(BOT_USER, BOT_PASSWORD)
    wiki.enable_edits.assert_called_once()
    assert reports(tmp_path)[-1]["read_batch_limit"] == PAGE_LIMIT
    assert wiki.writes == [(decision.title, DEFAULT_BUILD.value)]
    assert "Editor text." in wiki.pages[decision.title].text
    published = Review.read(publish.directory, mode="publish")
    assert published.completed
    assert _get(published.report, "counts", projection.topic, "saved") == 1
    with pytest.raises(ValueError, match="completed preview"):
        expect_result(published.save_selection(published.changes))


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_selected_rows_and_file_are_pinned_through_confirmation(wiki: Wiki, tmp_path: Path) -> None:
    job = release_preview(
        "gem", patch=DEFAULT_BUILD.value, data_dir=tmp_path, state_dir=tmp_path, live=True
    )
    assert main_cli(job.argv) == 0
    report = Review.read(job.directory)
    [change] = report.changes
    saved = report.save_selection([change])
    approved = approve(report, [change])
    plan = report.directory / "plan.jsonl"
    _write_bytes(plan, plan.read_bytes().replace(b"; 12", b"; 99"))
    with pytest.raises(ValueError, match="changed"):
        expect_result(change.detail())
    with pytest.raises(ValueError, match="changed"):
        expect_result(report.save_selection([change]))
    assert not list(report.directory.glob("*.part"))
    publish = release_publish(
        job, approval=approved.path, digest=approved.digest, create=False, limit=1
    )
    recheck = release_preview(
        "gem",
        patch=job.patch,
        data_dir=tmp_path,
        state_dir=tmp_path,
        live=True,
        reviewed=saved.path,
        reviewed_sha256=saved.digest,
        login_reader=True,
    )
    # This still parses as the same JSON row. The original file fingerprint must win.
    _write_bytes(saved.path, b" " + saved.path.read_bytes())
    assert main_cli(recheck.argv) == 1
    assert main_cli(publish.argv) == 1
    assert not publish.directory.exists()
    assert not wiki.login.called
    assert not wiki.login_reader.called


@pytest.mark.shared_native("contract.release_preview", "contract.release_publish")
@pytest.mark.usefixtures("check_native_calls")
def test_publication_requires_a_live_article_preview_and_an_explicit_limit(tmp_path: Path) -> None:
    def request(topic: str, **options: Unpack[PreviewOptions]) -> ReleasePreview:
        return release_preview(
            topic, patch=DEFAULT_BUILD.value, data_dir=tmp_path, state_dir=tmp_path, **options
        )

    def publish(
        job: ReleasePreview, *, create: bool = False, limit: int = 1, digest: str = "f" * 64
    ) -> ReleasePublication:
        return release_publish(
            job, approval=job.directory / "chosen", digest=digest, limit=limit, create=create
        )

    for rejected in (
        request("gem", snapshot="pages"),
        request("todo", live=True),
    ):
        with pytest.raises(ValueError, match="live comparison"):
            expect_result(publish(rejected))
    preview = request("item", live=True)
    for limit in (True, 0, -1):
        with pytest.raises(ValueError, match="positive"):
            expect_result(publish(preview, limit=limit))
    with pytest.raises(ValueError, match="creation"):
        expect_result(publish(preview, create=True))
    with pytest.raises(ValueError, match="verified"):
        expect_result(publish(preview, digest=""))


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_reviewed_subset_uses_the_real_article_title_and_excludes_other_edits(
    wiki: Wiki, tmp_path: Path
) -> None:
    selected, flags = reviewed_articles(tmp_path, "gems")
    [spark] = [
        row for row in selected.read_bytes().splitlines() if load_dict(row)["topic"] == "gems"
    ]
    assert run(tmp_path, "preview", *flags) == 0
    assert "items" not in reports(tmp_path)[-1]["counts"]
    assert not wiki.login.called
    assert run(tmp_path, "publish", *flags) == 0
    assert wiki.writes == [("Old Spark", DEFAULT_BUILD.value)]
    assert wiki.pages["Old Spark"].text == load_dict(spark)["after"]
    assert reports(tmp_path)[-1]["reviewed"]["count"] == 1
    assert "Bow" not in wiki.pages


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_reviewed_pilot_can_resume_without_repeating_writes(wiki: Wiki, tmp_path: Path) -> None:
    _, flags = reviewed_articles(tmp_path)
    assert run(tmp_path, "publish", *flags, "--limit", "1") == 0
    assert wiki.writes == [("Old Spark", DEFAULT_BUILD.value)]
    assert run(tmp_path, "publish", *flags) == 0
    assert run(tmp_path, "publish", *flags) == 0
    assert wiki.writes == [("Old Spark", DEFAULT_BUILD.value), ("Bow", DEFAULT_BUILD.value)]
    latest = reports(tmp_path)[-1]
    assert latest["counts"]["items"] == {"current": 1}
    full = sorted(tmp_path.glob("*/*/plan.jsonl"))
    report = Review.read(full[-1].parent, mode="publish")
    originals = Review.read(full[0].parent).changes
    results = report.publication_results(originals)
    assert [row.status for row in results] == ["Current", "Current"]
    assert not report.verified
    assert all("No edit" in row.detail() for row in results)


@pytest.mark.parametrize(
    "change",
    [
        "revision",
        "identity",
        "live",
        "source",
        "deleted",
        "held",
        "tampered",
        "collision",
        "client_duplicate",
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_stale_reviewed_row_blocks_the_whole_batch_before_edit_token(
    wiki: Wiki, tmp_path: Path, change: str
) -> None:
    selection, flags = reviewed_articles(tmp_path)
    page = wiki.pages["Old Spark"]
    if change == "revision":
        wiki.pages[page.title] = replace(page, revision=page.revision + 1)
    elif change == "identity":
        wiki.pages[page.title] = replace(page, page_id=1000)
    elif change == "live":
        wiki.pages[page.title] = replace(page, text=page.text + "Editor addition")
    elif change == "source":
        wiki.inventory.pages["gems"] = [replace(GEM, text=GEM.text.replace("; 12", "; 77"))]
    elif change == "deleted":
        del wiki.pages[page.title]
    elif change == "held":
        wiki.inventory.pages["gems"] = [replace(GEM, hold="Check this gem")]
    elif change == "client_duplicate":
        wiki.inventory.pages["gems"].append(replace(GEM, title="Another name"))
    elif change == "tampered":
        _write_bytes(selection, selection.read_bytes().replace(b"; 12", b"; 777"))
    else:
        wiki.pages["Duplicate"] = replace(page, title="Duplicate", page_id=1000)
    assert run(tmp_path, "publish", *flags) == 1
    if change == "tampered":
        assert not wiki.login_reader.called
        assert not wiki.writes
        return
    wiki.login_reader.assert_called_once_with(BOT_USER, BOT_PASSWORD)
    assert not wiki.enable_edits.called
    assert not wiki.login.called
    assert not wiki.events
    assert not wiki.writes
    counts = reports(tmp_path)[-1]["counts"]
    assert counts["gems"]["conflict"] == 1
    assert counts["items"]["blocked"] == 1


@pytest.mark.parametrize(
    "invalid",
    ["blank", "partial", "duplicate", "alias", "wrong_topic", "creation", "site", "all", "bool"],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_invalid_reviewed_selection_stops_before_wiki_access(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, invalid: str
) -> None:
    selected, flags = reviewed_articles(tmp_path)
    rows = [load_dict(line) for line in selected.read_bytes().splitlines()]
    gem = next(r for r in rows if r["topic"] == "gems")
    if invalid == "blank":
        rows.clear()
    elif invalid == "partial":
        del gem["after"]
    elif invalid == "duplicate":
        rows.append(gem)
    elif invalid == "alias":
        rows.append(gem | {"title": "Old_Spark", "page_id": 666})
    elif invalid == "wrong_topic":
        gem["topic"] = "mods"
    elif invalid in {"creation", "site", "all"}:
        report_path = selected.parent / "report.json"
        report = load_report(report_path.read_bytes())
        _mapping(report).update(
            {"creation": {"create": False}, "site": {"game": 1}, "all": {"topics": ["mods"]}}[
                invalid
            ]
        )
        _write_text(report_path, json.dumps(report))
    else:
        gem["page_id"] = True
    if invalid not in {"creation", "site", "all"}:
        _write_text(selected, "".join(json.dumps(r) + "\n" for r in rows))
    access = Spy[object](side_effect=AssertionError("Must validate the selection first"))
    monkeypatch.setattr(update_api, "WikiAPI", access)
    assert run(tmp_path, "publish", *flags) == 1
    access.assert_not_called()
    assert not wiki.writes


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_prior_client_text_can_be_refreshed_but_manual_text_gets_a_review_diff(
    wiki: Wiki, tmp_path: Path
) -> None:
    source = replace(BOW, text=BOW.text[:-2] + "|description=Intro<br>Effect|help_text=Use}}")
    wiki.inventory.pages = {"items": [source]}
    wiki.pages["Bow"] = Snapshot(
        "Bow", 5, 6, source.text.replace("1.2", "1.1").replace("Use", "Editor guidance"), "now"
    )
    assert run(tmp_path, "rollout", "--topic", "item") == 0
    old = wiki.pages["Bow"]
    assert "Editor guidance" in old.text
    assert "1.2" in old.text
    wiki.pages["Bow"] = replace(old, revision=20, text=old.text + "\nHistory.")
    updated = replace(source, text=source.text.replace("Effect", "Changed").replace("Use", "Apply"))
    wiki.inventory.pages = {"items": [updated]}
    preview = release_preview(
        "item", patch=DEFAULT_BUILD.value, data_dir=tmp_path, state_dir=tmp_path, live=True
    )
    assert main_cli(preview.argv) == 0
    review = Review.read(preview.directory)
    [issue] = review.problems
    [change] = review.changes
    assert not issue.selectable
    assert issue.has_diff
    assert "-Editor guidance" in issue.detail()
    assert "+Apply" in issue.detail()
    assert "Changed" in change.detail()
    assert "Apply" not in change.detail()
    chosen = review.save_selection([change])
    chosen = approve(review, review.changes)
    publish = release_publish(
        preview, approval=chosen.path, digest=chosen.digest, limit=1, create=False
    )
    assert main_cli(publish.argv) == 0
    assert wiki.pages["Bow"].text == old.text.replace("Effect", "Changed") + "\nHistory."
    # A successful unrelated edit must not turn preserved notes into generated text.
    assert run(tmp_path, "preview", "--topic", "item") == 0
    assert reports(tmp_path)[-1]["counts"]["items"] == {"review": 1}


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_truncated_or_edited_tooltip_is_review_only(wiki: Wiki, tmp_path: Path) -> None:
    source = replace(BOW, text=BOW.text[:-2] + "|description=Intro<br>Effect|help_text=Use}}")
    wiki.inventory.pages = {"items": [source]}
    assert run(tmp_path, "rollout", "--topic", "item", "--create") == 0
    old = wiki.pages["Bow"]
    wiki.pages["Bow"] = replace(old, revision=21, text=old.text.replace("Use", "Added note"))
    wiki.inventory.pages["items"] = [
        replace(source, text=source.text.replace("<br>Effect", "").replace("Use", "Changed"))
    ]
    assert run(tmp_path, "preview", "--topic", "item") == 0
    assert reports(tmp_path)[-1]["counts"]["items"] == {"review": 1}
    todo = next(p for p in tmp_path.glob("*/*/todos.jsonl") if p.stat().st_size)
    [problem] = Review.read(todo.parent).problems
    assert "-Effect" in problem.detail()
    assert "-Added note" in problem.detail()
    assert len(wiki.writes) == 1


@pytest.mark.parametrize("reason", ["Client drop level 24 conflicts with manual value 20", ""])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_review_shows_the_actual_inputs_and_a_recovery_step(
    wiki: Wiki, tmp_path: Path, reason: str
) -> None:
    source = replace(
        BOW, hold=reason, text=BOW.text.replace("1.2", "1.4").replace("}}", "|drop_level=24}}")
    )
    old = BOW.text.replace("}}", "|drop_level=20}}")
    if not reason:
        old = old.replace("=Bow|", "=Crossbow|")
    wiki.inventory.pages = {"items": [source]}
    wiki.pages["Bow"] = Snapshot("Bow", 5, 37, old + "\nHistory.", "now")
    assert run(tmp_path, "preview", "--topic", "item") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    review = Review.read(plan.parent)
    [entry] = review.problems
    assert not entry.selectable
    assert not plan.read_bytes()
    assert not wiki.writes
    detail = review.detail(entry)
    assert "How to resolve" in detail
    assert "Wiki revision  37" in detail
    assert "drop_level" in detail
    assert "Wiki    20" in detail
    assert "Client  24" in detail
    if reason:
        assert "level" in entry.summary
        assert "manual" in detail
    else:
        assert "class_id" in detail
        assert "Crossbow" in detail


@pytest.mark.parametrize("reverse", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_compare_chooses_id_over_title_when_both_routes_collide(
    wiki: Wiki, tmp_path: Path, *, reverse: bool
) -> None:
    wiki.pages["Old Bow"] = Snapshot(
        "Old Bow", 33, 40, BOW.text.replace("1.2", "1.1") + "\nEditor text", "now"
    )
    wiki.pages["Bow"] = Snapshot(
        "Bow", 34, 41, BOW.text.replace("Metadata/Bow", "Metadata/Decoy"), "now"
    )
    title_match = Draft("items", "Old Bow", "", ItemKey("Metadata/Unindexed"))
    wiki.inventory.pages = {"items": [title_match, BOW] if reverse else [BOW, title_match]}
    assert run(tmp_path, "preview", "--topic", "item", "--create", "--discovery", "exhaustive") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    proposal = load_dict(plan.read_text())
    assert proposal["title"] == "Old Bow"
    assert proposal["source_title"] == "Bow"
    assert proposal["after"] == BOW.text + "\nEditor text"
    [note] = plan.with_name("todos.jsonl").read_text().splitlines()
    problem = load_dict(note)
    assert problem["game_id"] == "Metadata/Unindexed"
    assert problem["reason"] == "Another client record matches this article by ID"
    assert not wiki.writes


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_ambiguous_articles_are_named_but_neither_is_an_edit_target(
    wiki: Wiki, tmp_path: Path
) -> None:
    wiki.inventory.pages = {"items": [BOW]}
    for i, title in enumerate(("Old bow", "Other bow"), 1):
        wiki.pages[title] = Snapshot(title, i + 20, i + 31, BOW.text, "now")
    assert run(tmp_path, "preview", "--topic", "item", "--create") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    [entry] = Review.read(plan.parent).problems
    assert not plan.read_bytes()
    assert not entry.selectable
    assert "Old bow" in entry.detail()
    assert "Other bow" in entry.detail()


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_next_build_keeps_prose_and_holds_an_editor_override(wiki: Wiki, tmp_path: Path) -> None:
    assert run(tmp_path, "rollout", "--create") == 0
    gem = wiki.pages["Old Spark"]
    bow = wiki.pages["Bow"]
    wiki.pages["Old Spark"] = replace(gem, text=gem.text + "Editor guide", revision=55)
    wiki.pages["Bow"] = replace(bow, text=bow.text.replace("1.2", "1.35"), revision=58)
    updated_gem = replace(GEM, text=GEM.text.replace("; 12", "; 17"))
    updated_bow = replace(BOW, text=BOW.text.replace("1.2", "1.4"))
    wiki.inventory.pages = {"gems": [updated_gem], "items": [updated_bow]}
    assert run(tmp_path, "rollout", "--patch", "1.1.0.7") == 1
    assert wiki.writes[2:] == [("Old Spark", "1.1.0.7")]
    assert "Editor guide" in wiki.pages["Old Spark"].text
    assert "; 17" in wiki.pages["Old Spark"].text
    assert "1.35" in wiki.pages["Bow"].text
    compared, submitted = reports(tmp_path)[-2:]
    assert compared["client_delta"] == {"gems": {"changed": 1}, "items": {"changed": 1}}
    assert submitted["client_delta"] == {"gems": {"changed": 1}}
    todo = next(p for p in tmp_path.glob("1.1.0.7/*/todos.jsonl") if p.stat().st_size)
    assert f"Edited since {DEFAULT_BUILD.value}: attack_speed" in todo.read_text()
    [conflict] = [d for d in Review.read(todo.parent).problems if d.status == "conflict"]
    assert not conflict.selectable
    assert conflict.has_diff
    with todo.open("rb") as stream:
        record = load_dict(conflict.line(stream))
    assert record["conflicts"] == {
        "attack_speed": {"confirmed": "1.2", "wiki": "1.35", "proposed": "1.4"}
    }
    detail = conflict.detail()
    assert "attack_speed" in detail
    assert "Confirmed  1.2" in detail
    assert "Wiki       1.35" in detail
    assert "Proposed   1.4" in detail
    assert "Metadata/Bow" in detail
    assert str(bow.revision) in detail
    assert "-{{Item" in detail
    assert "+{{Item" in detail
    assert run(tmp_path, "preview", "--patch", "1.1.0.8") == 1
    assert reports(tmp_path)[-1]["client_delta"] == {"gems": {"same": 1}, "items": {"changed": 1}}


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_previews_never_promote_the_candidate_or_erase_removed_pages(
    wiki: Wiki, tmp_path: Path
) -> None:
    assert run(tmp_path, "rollout", "--create") == 0
    wiki.inventory.pages["items"] = [
        Draft(
            "items",
            "New",
            "{{Item|metadata_id=Metadata/New|class_id=Bow}}",
            ItemKey("Metadata/New"),
        )
    ]
    [journal] = tmp_path.glob("*/edits.jsonl")
    history = journal.read_bytes()
    pages = wiki.pages.copy()
    for patch in ("1.0.0.3", "1.2.0.1"):
        assert run(tmp_path, "preview", "--patch", patch, "--create") == 0
        [report_path] = (tmp_path / patch).glob("*/report.json")
        assert _get(load_dict(report_path.read_text()), "client_delta", "items") == {
            "new": 1,
            "unmatched": 1,
        }
    assert wiki.pages == pages
    assert len(wiki.writes) == TWO
    assert wiki.login.call_count == 1
    assert journal.read_bytes() == history
    assert list(tmp_path.glob("*/edits.jsonl")) == [journal]


@pytest.mark.parametrize("reason", ["empty", "held", "invalid title"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_empty_client_topic_does_not_infer_removal_or_current_state(
    wiki: Wiki, tmp_path: Path, reason: str
) -> None:
    other = Draft(
        "items",
        "Spare",
        "{{Item|metadata_id=Metadata/Spare|class_id=Bow}}",
        ItemKey("Metadata/Spare"),
    )
    wiki.inventory.pages["items"] = [BOW, other]
    assert run(tmp_path, "rollout", "--create") == 0
    before = wiki.writes.copy()
    wiki.inventory.pages["items"] = {
        "empty": [],
        "held": [replace(BOW, hold="Missing client data")],
        "invalid title": [replace(BOW, title="Bad#title")],
    }[reason]
    assert run(tmp_path, "preview", "--patch", "1.1.0.7") == 0
    report = reports(tmp_path)[-1]
    assert report["client_delta"] == {"items": {"not_compared": 2}, "gems": {"same": 1}}
    assert set(report["counts"]["items"]) == {"review"}
    [todo] = tmp_path.glob("1.1.0.7/*/todos.jsonl")
    assert "2 previous records not compared" in todo.read_text()
    assert run(tmp_path, "preview", "--patch", "1.1.0.8", "--topic", "gem") == 0
    assert reports(tmp_path)[-1]["client_delta"] == {"gems": {"same": 1}}
    assert wiki.writes == before


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_foreign_page_cannot_be_recreated_through_an_old_title(wiki: Wiki, tmp_path: Path) -> None:
    assert run(tmp_path, "rollout", "--create") == 0
    del wiki.pages["Bow"]
    assert run(tmp_path, "rollout", "--patch", "2.0.0.7", "--create") == 1
    assert "Bow" not in wiki.pages
    assert len(wiki.writes) == TWO


@dataclass(frozen=True, slots=True)
class CatalogOptions:
    issues: Mapping[str, TableIssue] | None = None
    split: bool = False
    extra: int = 0


def make_catalog(
    wiki: Wiki,
    root: Path,
    build: str = _TEST_CATALOG_BUILD,
    *,
    options: CatalogOptions | None = None,
) -> Catalog:
    settings = options or CatalogOptions()
    issues = settings.issues or {}
    names = ("One", "Two", *(f"Table{i}" for i in range(settings.extra)))
    expected = frozenset((*names, *issues))
    catalog = Catalog(root / "datasets", build, expected=expected)
    for name in names:
        if name in issues:
            continue
        if settings.split and name == "Two":
            rows = catalog.store('{{"First",3}}')
            keys = catalog.store('{["First"]=1}')
            digest = catalog.store(literal({"parts": [[1, rows]], "keyParts": [['Fi"rst', keys]]}))
            catalog.record(name, Dataset(name, digest, 1, "Id", build))
        else:
            digest = catalog.store('{\n"' + name + '"}')
            catalog.record(name, Dataset(name, digest, 1, "", build))
    for name, issue in issues.items():
        catalog.record(name, issue)
    wiki.inventory = release_inventory.Inventory(catalog=catalog)
    return catalog


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_catalog_requires_explicit_first_creation_and_uses_no_login_in_preview(
    wiki: Wiki, tmp_path: Path
) -> None:
    expect_result(make_catalog(wiki, tmp_path))
    assert run(tmp_path, "rollout", "--topic", "data") == 0
    assert reports(tmp_path)[-1]["counts"]["data"]["missing"] == 1
    assert run(tmp_path, "preview", "--topic", "data", "--create") == 0
    assert reports(tmp_path)[-1]["counts"]["data"]["create"] == THREE
    assert not wiki.writes
    assert not wiki.login.called


@pytest.mark.parametrize("damage", ["same-size", "bad-utf8", "line-endings"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_catalog_preview_rejects_a_changed_local_shard(
    wiki: Wiki, tmp_path: Path, capsys: pytest.CaptureFixture[str], damage: str
) -> None:
    catalog = make_catalog(wiki, tmp_path)
    digest = catalog.tables["Two"].digest
    path = catalog.shards[digest]
    original = path.read_bytes()
    altered = {
        "same-size": original.replace(b"Two", b"Six"),
        "bad-utf8": b"\xff",
        "line-endings": original.replace(b"\n", b"\r\n"),
    }
    _write_bytes(path, altered[damage])

    flags = ("preview", "--topic", "data", "--create")
    assert run(tmp_path, *flags) == 1
    assert "--publish" not in capsys.readouterr().out
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    titles = {load_dict(row)["title"] for row in plan.read_text().splitlines()}
    assert DATA_ROOT + digest not in titles
    assert CATALOG not in titles
    tasks = [load_dict(line) for line in plan.with_name("todos.jsonl").read_text().splitlines()]
    by_title = {_text(t["title"]): t for t in tasks}
    error = by_title[DATA_ROOT + digest]
    assert error["status"] == "error"
    assert "SHA-256" in _text(error["reason"])
    assert by_title[CATALOG]["status"] == "blocked"

    _write_bytes(path, original)
    assert run(tmp_path, *flags) == 0
    assert reports(tmp_path)[-1]["counts"]["data"] == {"create": 3}
    assert not wiki.writes
    assert not wiki.login.called


@pytest.mark.parametrize("first", [True, False])
@pytest.mark.parametrize("issue", [TableIssue.ERROR, TableIssue.UNKNOWN])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_catalog_cannot_omit_an_unreadable_table(
    wiki: Wiki, tmp_path: Path, *, first: bool, issue: TableIssue
) -> None:
    catalog = make_catalog(wiki, tmp_path)
    if not first:
        assert run(tmp_path, "rollout", "--topic", "data", "--create") == 0
        catalog = make_catalog(wiki, tmp_path, build="1.2.0.1")
    catalog = make_catalog(
        wiki,
        tmp_path,
        catalog.build,
        options=CatalogOptions(issues={"FilterSearchOptions": issue}),
    )
    prior = wiki.writes.copy()
    flags = ("--topic", "data", "--create", "--patch", catalog.build)
    assert run(tmp_path, "rollout", *flags) == 1
    assert reports(tmp_path)[-1]["counts"]["data"] == {"blocked": 1}
    assert wiki.writes == prior
    catalog = make_catalog(
        wiki,
        tmp_path,
        catalog.build,
        options=CatalogOptions(issues={"newtable": TableIssue.ABSENT}),
    )
    assert run(tmp_path, "rollout", *flags) == 0
    assert read_manifest(wiki.pages[CATALOG].text) == catalog.tables


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_stage_limit_and_resume_before_single_activation(wiki: Wiki, tmp_path: Path) -> None:
    catalog = make_catalog(wiki, tmp_path)
    flags = ("rollout", "--topic", "data", "--create")
    assert run(tmp_path, *flags, "--limit", "1") == 0
    assert CATALOG not in wiki.pages
    assert len(wiki.writes) == 1
    assert run(tmp_path, *flags) == 0
    assert [t for t, _ in wiki.writes] == [DATA_ROOT + d for d in catalog.shards] + [CATALOG]
    assert all(wiki.pages[t].model == "Scribunto" for t, _ in wiki.writes)
    assert read_manifest(wiki.pages[CATALOG].text) == catalog.tables
    assert run(tmp_path, *flags) == 0
    assert len(wiki.writes) == THREE
    expect_result(
        make_catalog(
            wiki,
            tmp_path,
            build="1.2.0.1",
            options=CatalogOptions(issues={"Two": TableIssue.ERROR}),
        )
    )
    assert run(tmp_path, "rollout", "--topic", "data", "--patch", "1.2.0.1") == 0
    active = read_manifest(wiki.pages[CATALOG].text)
    assert active["Two"].build == _TEST_CATALOG_BUILD
    assert active["One"].build == "1.2.0.1"
    assert len(wiki.writes) == FOUR
    assert wiki.writes[-1][0] == CATALOG


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_catalog_blocks_foreign_or_unverifiable_modules(wiki: Wiki, tmp_path: Path) -> None:
    catalog = make_catalog(wiki, tmp_path)
    flags = ("rollout", "--topic", "data", "--create")
    for unknown in ("", "99"):
        wiki.reader_version = unknown
        assert run(tmp_path, *flags) == 1
        assert not wiki.writes
    wiki.reader_version = "1"
    title = DATA_ROOT + next(iter(catalog.shards))
    wiki.pages[title] = Snapshot(title, 1, 1, "return {1}", "now", 828, "Scribunto")
    assert run(tmp_path, "preview", "--topic", "data", "--create") == 1
    assert reports(tmp_path)[-1]["counts"]["data"]["blocked"] == 1
    assert run(tmp_path, *flags) == 1
    assert not wiki.writes
    assert CATALOG not in wiki.pages
    wiki.pages[CATALOG] = replace(wiki.pages.pop(title), title=CATALOG, text="-- hand edits")
    assert run(tmp_path, *flags) == 1
    assert not wiki.writes


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_catalog_does_not_activate_a_shard_whose_saved_revision_cannot_be_verified(
    wiki: Wiki, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    catalog = make_catalog(wiki, tmp_path)
    read = wiki.snapshots

    def mismatched_readback(titles: Iterable[str]) -> dict[str, Snapshot | None]:
        return {
            title: replace(page, revision=page.revision + 1)
            if title.startswith(DATA_ROOT) and page is not None and not page.missing
            else page
            for title, page in read(titles).items()
        }

    monkeypatch.setattr(wiki, "snapshots", mismatched_readback)

    assert run(tmp_path, "rollout", "--topic", "data", "--create") == 1
    assert [title for title, _ in wiki.writes] == [DATA_ROOT + digest for digest in catalog.shards]
    assert CATALOG not in wiki.pages
    report = reports(tmp_path)[-1]
    assert report["counts"]["data"]["error"] == TWO
    assert report["counts"]["run"]["error"] == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_concurrent_article_creation_is_left_untouched(
    wiki: Wiki, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    save = wiki.save
    other = Snapshot("Bow", 99, 900, "{{Item|metadata_id=Metadata/OtherBow|class_id=Bow}}", "now")

    def concurrent_create(base: Snapshot, text: str, build: str, **kwargs: object) -> int:
        if base.title == "Bow":
            assert base.missing
            wiki.pages["Bow"] = other
        return save(base, text, build, **kwargs)

    monkeypatch.setattr(wiki, "save", concurrent_create)

    assert run(tmp_path, "rollout", "--topic", "item", "--create") == 1
    assert wiki.pages["Bow"] == other
    report = reports(tmp_path)[-1]
    assert report["counts"]["items"] == {"create": 1, "conflict": 1}
    [journal] = tmp_path.glob("*/edits.jsonl")
    [attempt] = [load_dict(row) for row in journal.read_text().splitlines()]
    assert attempt["title"] == "Bow"
    assert attempt["saved"] is None


@pytest.mark.parametrize("bad", ["duplicate", "disabled", "dynamic", "truncated", "missing"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_unrecognized_reader_blocks_writes(wiki: Wiki, tmp_path: Path, bad: str) -> None:
    module = wiki.pages["Module:Game"]
    text = module.text
    if bad == "duplicate":
        text = text.replace("Currency", "Bow")
    elif bad == "disabled":
        text = text.replace("true", "1")
    elif bad == "dynamic":
        text = text.replace("id = 1", "id = calculated()")
    elif bad == "truncated":
        text = text[:-2]
    wiki.pages[module.title] = replace(module, text=text)
    if bad == "missing":
        del wiki.pages[module.title]
    assert run(tmp_path, "rollout", "--topic", "item", "--create") == 1
    assert not wiki.login.called
    assert not wiki.writes
    assert "Module:Game" in next(tmp_path.glob("*/*/todos.jsonl")).read_text()


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_base_item_review_reports_installed_classes_tags_and_cargo(
    wiki: Wiki, tmp_path: Path
) -> None:
    def item(name: str, kind: str, extra: str) -> Draft:
        return Draft(
            "items",
            name,
            "{{Item|metadata_id=Metadata/" + name + "|class_id=" + kind + extra + "}}",
            ItemKey("Metadata/" + name),
        )

    wiki.inventory.pages["items"] = [
        item("Normal", "Bow", "|tags=default|implicit1=Present"),
        item("Missing", "TowerShield", "|tags=default, crest|implicit1=NewMod"),
        item("Disabled", "Currency", ""),
        item("Duplicate", "Bow", "|implicit1=Double"),
        item("Malformed", "Bow", '|implicit1=Unknown"'),
    ]
    wiki.request = Spy(
        return_value={
            "cargoquery": [{"title": {"mid": mid}} for mid in ("Present", "Double", "Double")]
        }
    )
    assert run(tmp_path, "preview", "--topic", "item", "--create", "--discovery", "quick") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    review = Review.read(plan.parent)
    assert [r.title for r in review.changes] == ["Normal"]
    reasons = {r.title: r.detail() for r in review.problems}
    assert all(s in reasons["Missing"] for s in ("TowerShield", "crest", "NewMod"))
    assert "disabled" in reasons["Disabled"]
    assert "Currency" in reasons["Disabled"]
    assert "Multiple" in reasons["Duplicate"]
    assert "Double" in reasons["Duplicate"]
    assert "implicit1" in reasons["Malformed"]
    wiki.request.assert_called_once()
    assert wiki.request.call_args is not None
    assert wiki.request.call_args.kwargs["where"] == 'mods.id IN ("Double","NewMod","Present")'
    assert not wiki.writes
    assert not wiki.login_reader.called


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_aldur_rune_needs_the_installed_tag_and_a_clean_full_page_render(
    wiki: Wiki, tmp_path: Path
) -> None:
    title = "Legacy of Ashrend"
    key = ItemKey("Metadata/Items/Test/Aldur")
    text = "{{Item|metadata_id=" + key.metadata + "|class_id=Rune|tags=default, aldurs_legacy_str}}"
    wiki.inventory.pages["items"] = [Draft("items", title, text, key)]
    game = wiki.pages["Module:Game"]
    wiki.pages[game.title] = replace(game, text=game.text.replace("Bow", "Rune"))
    assert run(tmp_path, "preview", "--topic", "item", "--create") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    review = Review.read(plan.parent)
    assert not review.changes
    assert any("aldurs_legacy_str" in p.detail() for p in review.problems)

    tags = wiki.pages["Module:Game/tags"]
    wiki.pages[tags.title] = replace(
        tags, text=tags.text.replace("default", "aldurs_legacy_str = {},\n\tdefault")
    )
    assert run(tmp_path, "preview", "--topic", "item", "--create") == 0
    review = Review.read(max(tmp_path.glob("*/*/plan.jsonl")).parent)
    assert [r.title for r in review.changes] == [title]
    wiki.render_errors.add(title)
    assert publish_approval(approve(review, review.changes)) == 1
    assert wiki.rendered == [title]
    assert reports(tmp_path)[-1]["counts"]["items"]["error"] == 1


@pytest.mark.parametrize("failure", ["class", "tag", "missing", "ambiguous", "invalid"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_changed_item_dependencies_block_the_whole_marked_batch(
    wiki: Wiki, tmp_path: Path, failure: str
) -> None:
    first = replace(BOW, text=BOW.text[:-2] + "|tags=default|implicit1=First}}")
    second = replace(
        BOW,
        title="Next",
        key=ItemKey("Metadata/Next"),
        text=BOW.text.replace("Metadata/Bow", "Metadata/Next"),
    )
    wiki.inventory.pages["items"] = [first, second]
    original = wiki.request
    stored = [{"title": {"mid": "First"}}]

    def request(method: str, **params: str | int) -> dict[str, object]:
        if params.get("tables") == "mods":
            assert params["where"] == 'mods.id IN ("First")'
            return {"cargoquery": stored}
        return original(method, **params)

    wiki.request = Spy(wraps=request)
    assert run(tmp_path, "preview", "--topic", "item", "--create") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    review = Review.read(plan.parent)
    assert len(review.changes) == TWO
    chosen = approve(review, review.changes)
    if failure == "class":
        page = wiki.pages["Module:Game"]
        wiki.pages[page.title] = replace(page, text=page.text.replace("Bow", "Other"))
    elif failure == "tag":
        page = wiki.pages["Module:Game/tags"]
        wiki.pages[page.title] = replace(page, text=page.text.replace("default", "other"))
    elif failure == "missing":
        stored.clear()
    elif failure == "ambiguous":
        stored.extend(stored.copy())
    else:
        stored.append({"title": {"mid": "Unexpected"}})
    assert publish_approval(chosen) == 1
    assert wiki.login_reader.called
    assert not wiki.enable_edits.called
    assert not wiki.writes
    assert not wiki.upload_png.called
    if failure != "invalid":
        assert reports(tmp_path)[-1]["counts"]["items"] == (
            {"conflict": 2} if failure == "class" else {"blocked": 1, "conflict": 1}
        )


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_live_item_preview_only_queries_titles_outside_the_index(
    wiki: Wiki, tmp_path: Path
) -> None:
    wiki.pages["Bow"] = Snapshot("Bow", 3, 5, BOW.text, "now")
    wiki.snapshots = Spy(wraps=wiki.snapshots)
    wiki.listings = Spy[Iterator[dict[str, object]]](
        side_effect=AssertionError("Already discovered item pages")
    )
    assert run(tmp_path, "preview", "--topic", "item", "--topic", "gem") == 0
    # The subsequent site check reads the gem reader assets separately.
    assert wiki.snapshots.call_args_list[0].args == ({"Spark": None},)
    [report] = reports(tmp_path)
    assert report["counts"]["items"] == {"current": 1}
    assert report["counts"]["gems"] == {"update": 1}


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_quick_skips_discovery_but_exhaustive_finds_renamed_gem(wiki: Wiki, tmp_path: Path) -> None:
    wiki.request = Spy[dict[str, object]](side_effect=AssertionError("Unexpected Cargo lookup"))
    assert run(tmp_path, "preview", "--topic", "gem", "--discovery", "quick") == 0
    assert run(tmp_path, "preview", "--topic", "gem", "--discovery", "exhaustive") == 0
    quick, exhaustive = reports(tmp_path)
    assert quick["counts"]["gems"] == {"missing": 1}
    assert _get(quick, "unmatched_records") == 1
    assert exhaustive["counts"]["gems"] == {"update": 1}
    assert not wiki.login.called


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_smart_falls_back_on_unavailable_cargo(wiki: Wiki, tmp_path: Path) -> None:
    wiki.request = Spy[dict[str, object]](
        side_effect=WikiRefusalError("unknown_action", "no Cargo")
    )
    assert run(tmp_path, "preview", "--topic", "gem") == 0
    [report] = reports(tmp_path)
    assert report["discovery"] == "exhaustive"
    assert report["counts"]["gems"] == {"update": 1}


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_smart_filters_unrelated_pages_but_keeps_duplicates_and_unclassified(wiki: Wiki) -> None:
    from pypoe.wiki.release.discovery import unrelated_items

    def row(pid: int, kind: str | None, metadata: str | None = None) -> dict[str, object]:
        return {"title": {"pid": str(pid), "kind": kind, "metadata": metadata, "rarity": "normal"}}

    wiki.list_limit = 3
    wiki.request = Spy(
        side_effect=[
            {"cargoquery": [row(1, "Bow"), row(2, "Bow"), row(3, None)]},
            {
                "cargoquery": [
                    row(1, "Active Skill Gem"),
                    row(4, "Bow", "Metadata/Spark"),
                    row(3, "Bow"),
                ]
            },
            {"cargoquery": [row(4, "Bow"), row(2, "Bow")]},
        ]
    )
    assert unrelated_items(cast("WikiAPI", cast("object", wiki)), [GEM], {"gems"}) == {2}
    assert [call.kwargs["offset"] for call in wiki.request.call_args_list] == [0, THREE, 2 * THREE]


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_smart_falls_back_when_cargo_repeats_a_full_page(wiki: Wiki, tmp_path: Path) -> None:
    fake = {"title": {"pid": "99", "kind": "Bow", "metadata": "Metadata/Unknown"}}
    wiki.list_limit = 1
    wiki.request = Spy(side_effect=[{"cargoquery": [fake]}, {"cargoquery": [fake]}])
    assert run(tmp_path, "preview", "--topic", "gem") == 0
    [report] = reports(tmp_path)
    assert report["discovery"] == "exhaustive"
    assert report["counts"]["gems"] == {"update": 1}
    assert [call.kwargs["offset"] for call in wiki.request.call_args_list[:2]] == [0, 1]
    assert not wiki.writes


@pytest.mark.shared_native
def test_reader_login_failure_is_blocked_not_an_uncertain_edit(
    native: Native | None, tmp_path: Path
) -> None:
    from pypoe.wiki.release.review import Decision, PublicationStatus, Review

    change = Decision("Area:Town", "Update", tmp_path / "plan.jsonl", 0, "areas", b"")
    review = Review(tmp_path, report={"reader_login_failed": True})
    [outcome] = review.publication_results([change])
    assert outcome.status == PublicationStatus.BLOCKED
    assert "Sign-in failed" in outcome.outcome
    assert "may have reached" not in outcome.outcome
    if native is not None:
        assert native("review.outcome", review.report, change) == [outcome.status, outcome.outcome]


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_reader_failure_signals_setup_without_logging_credentials(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYPOE_READ_USER", BOT_USER)
    monkeypatch.setenv("PYPOE_READ_PASSWORD", BOT_PASSWORD)
    wiki.login_reader = Spy[frozenset[str]](side_effect=ValueError(BOT_PASSWORD))
    assert run(tmp_path, "preview", "--topic", "gem", "--login-reader") == 1
    [report] = reports(tmp_path)
    assert report["reader_login_failed"]
    assert not report["completed"]
    assert BOT_PASSWORD not in json.dumps(report)
    [todos] = tmp_path.glob("*/*/todos.jsonl")
    assert BOT_PASSWORD not in todos.read_text()
    assert not wiki.login.called


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_reviewed_areas_only_fetch_and_report_marked_zones(wiki: Wiki, tmp_path: Path) -> None:
    zones = ["MapSwarm", "MapMezzanine", "Other"]
    wiki.inventory.pages["areas"] = [
        Draft("areas", f"Area:{zone}", "{{Area|id=" + zone + "}}") for zone in zones
    ]
    wiki.inventory.skipped.append(("areas", "G1_10", "Internal zone"))
    flags = ("--topic", "area", "--create")
    assert run(tmp_path, "preview", *flags) == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    review = Review.read(plan.parent)
    assert review.problems[0].title == "G1_10"
    chosen = approve(review, review.changes[:2])
    wiki.snapshots = Spy(wraps=wiki.snapshots)
    assert publish_approval(chosen) == 0
    expected = ["Area:MapSwarm", "Area:MapMezzanine"]
    assert [
        list(cast("Iterable[object]", call.args[0])) for call in wiki.snapshots.call_args_list
    ] == [expected, expected]
    assert [title for title, _ in wiki.writes] == expected
    assert reports(tmp_path)[-1]["counts"] == {"areas": {"create": 2, "saved": 2}}


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_publication_login_failure_never_falls_back_to_anonymous_reads(
    wiki: Wiki, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, flags = reviewed_articles(tmp_path)
    wiki.login_reader.side_effect = ValueError(BOT_PASSWORD)
    wiki.snapshots = Spy[dict[str, Snapshot | None]](
        side_effect=AssertionError("Unauthenticated read")
    )
    wiki.listings = Spy[Iterator[dict[str, object]]](
        side_effect=AssertionError("Unauthenticated listing")
    )
    assert run(tmp_path, "publish", *flags) == 1
    assert not wiki.enable_edits.called
    assert not wiki.writes
    output = capsys.readouterr()
    assert BOT_PASSWORD not in output.out + output.err
    assert BOT_PASSWORD not in json.dumps(reports(tmp_path))
    [todo] = max(tmp_path.glob("*/*/todos.jsonl")).read_text().splitlines()
    assert "sign-in failed" in todo
    assert BOT_PASSWORD not in todo
    first, last = sorted(tmp_path.glob("*/*/plan.jsonl"))
    report = Review.read(last.parent, mode="publish")
    outcomes = report.publication_results(Review.read(first.parent).changes)
    assert [row.status for row in outcomes] == ["Blocked", "Blocked"]


@dataclass(slots=True)
class _RecordedWikiRequests:
    wiki: Wiki
    rows: dict[int, Snapshot]
    requests: list[str]
    original: Callable[..., dict[str, object]]

    def __call__(self, method: str, **params: str | int) -> dict[str, object]:
        assert self.wiki.login_reader.called
        assert self.wiki.title_limit == PAGE_LIMIT
        action = params["action"]
        if action == "cargoquery":
            self._check_cargo(params)
        if action == "query":
            return self._query(params)
        return self.original(method, **params)

    @staticmethod
    def _check_cargo(params: Mapping[str, str | int]) -> None:
        fields = params["fields"]
        assert isinstance(fields, str)
        assert fields.endswith("=value")

    def _query(self, params: Mapping[str, str | int]) -> dict[str, object]:
        content = "pageids" in params
        if content:
            pageids = params["pageids"]
            assert isinstance(pageids, str)
            ids = list(map(int, pageids.split("|")))
            assert len(ids) <= self.wiki.title_limit
            self.requests.append("content")
        else:
            assert params["prop"] == "info"
            assert params["geilimit"] == LIST_LIMIT
            ids = list(self.rows)
            self.requests.append("index")
        return {
            "curtimestamp": "now",
            "query": {"pages": [self._page_info(pid, content=content) for pid in ids]},
        }

    def _page_info(self, pid: int, *, content: bool) -> dict[str, object]:
        page = self.rows[pid]
        info: dict[str, object] = {
            "pageid": pid,
            "title": page.title,
            "lastrevid": page.revision,
            "ns": 0,
        }
        if content:
            slot = {"content": page.text, "contentmodel": "wikitext"}
            info["revisions"] = [{"revid": page.revision, "slots": {"main": slot}}]
        return info


def _seed_unmarked_rows(wiki: Wiki, source: Draft, rows: dict[int, Snapshot]) -> None:
    for i in range(1250):
        name = f"Unmarked {i}"
        metadata = f"Metadata/Other{i}"
        rows[i + 100] = Snapshot(
            name, i + 100, i + 200, BOW.text.replace("Metadata/Bow", metadata), "now"
        )
        wiki.inventory.pages[source.topic].append(
            replace(source, title=name, key=ItemKey(metadata))
        )


@pytest.mark.parametrize("topic", ["gem", "item"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_marked_item_checks_only_read_the_real_selected_title(
    wiki: Wiki, tmp_path: Path, topic: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Record both direct article lookups and reads by ID through the real cache."""
    wiki.pages["Bow"] = Snapshot("Bow", 4, 6, BOW.text.replace("1.2", "1.1"), "now")
    selected, flags = reviewed_articles(tmp_path, topic + "s")
    row = next(
        line
        for line in selected.read_bytes().splitlines()
        if load_dict(line)["topic"] == topic + "s"
    )
    target = load_dict(row)["title"]
    assert target == ("Old Spark" if topic == "gem" else "Bow")
    source = GEM if topic == "gem" else BOW
    rows = {1: wiki.pages["Old Spark"], 4: wiki.pages["Bow"]}
    _seed_unmarked_rows(wiki, source, rows)
    original = wiki.request
    requests: list[str] = []
    recorded = _RecordedWikiRequests(wiki, rows, requests, original)

    monkeypatch.setattr(wiki_snapshot, "import_wiki", import_wiki)
    monkeypatch.setenv("PYPOE_READ_USER", BOT_USER)
    monkeypatch.setenv("PYPOE_READ_PASSWORD", BOT_PASSWORD)
    wiki.request = Spy(wraps=recorded)
    wiki.listings = Spy[Iterator[dict[str, object]]](
        side_effect=AssertionError("Unbounded title lookup")
    )
    original_snapshots = wiki.snapshots
    lookups: list[list[str]] = []

    def snapshots(
        titles: Iterable[str], *, script_errors: set[str] | None = None
    ) -> dict[str, Snapshot | None]:
        del script_errors
        assert wiki.login_reader.called
        lookups.append(list(titles))
        return original_snapshots(lookups[-1])

    wiki.snapshots = Spy(wraps=snapshots)
    for action, extra in (("preview", ["--login-reader"]), ("publish", [])):
        lookups.clear()
        wiki.login_reader.reset_mock()
        requests.clear()
        assert run(tmp_path, action, *flags, *extra) == 0
        wiki.login_reader.assert_called_once_with(BOT_USER, BOT_PASSWORD)
        cold = action == "preview"
        assert requests == ["index"] + ["content"] * (3 if cold else 0)
        expected = [[target]]
        if topic == "gem":
            expected.append([asset.title for asset in GEM_ASSETS])
        else:
            expected.append(["Module:Game", "Module:Game/tags"])
        if action == "publish":
            expected.append([target])
        assert lookups == expected
        report = reports(tmp_path)[-1]
        assert report["direct_lookups"] == 1
        assert report["topics"] == [source.topic]
        assert _get(report, "item_index", "downloads") == (len(rows) if cold else 0)
        assert "unselected" not in report["counts"][source.topic]
    assert wiki.writes == [(target, DEFAULT_BUILD.value)]


@pytest.mark.parametrize("topic", ["items", "gems"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_stale_cargo_cannot_hide_a_competing_identity_in_reviewed_batch(
    wiki: Wiki, tmp_path: Path, topic: str
) -> None:
    _, flags = reviewed_articles(tmp_path)
    text = OLD if topic == "gems" else BOW.text
    wiki.pages["Another"] = Snapshot("Another", 99, 123, text, "now")
    stale = {"pid": "99", "metadata": "Metadata/Other", "kind": "Bow", "rarity": "unique"}
    wiki.request = Spy(return_value={"cargoquery": [{"title": stale}]})
    for action in ("preview", "publish"):
        assert run(tmp_path, action, *flags) == 1
        counts = reports(tmp_path)[-1]["counts"]
        assert counts[topic]["conflict"] == 1
        assert counts["items" if topic == "gems" else "gems"]["blocked"] == 1
    assert not wiki.writes
    assert not wiki.enable_edits.called
    wiki.request.assert_not_called()


@pytest.mark.parametrize("mismatch", ["missing", "unindexed", "content", "revision", "id", "moved"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_reviewed_direct_lookup_must_agree_with_the_index(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mismatch: str
) -> None:
    _, flags = reviewed_articles(tmp_path)
    page = wiki.pages["Old Spark"]
    if mismatch == "missing":
        wiki.snapshots = Spy(return_value={})
    elif mismatch == "unindexed":

        def unindexed(*_args: object, **_kwargs: object) -> list[Snapshot]:
            return []

        monkeypatch.setattr(wiki_snapshot, "import_wiki", unindexed)
    else:

        def changed_import(*_args: object, **_kwargs: object) -> list[Snapshot]:
            if mismatch == "content":
                return [replace(page, text=OLD + "Note")]
            if mismatch == "revision":
                return [replace(page, revision=page.revision + 1)]
            if mismatch == "id":
                return [replace(page, page_id=4343)]
            return [replace(page, title="Moved Spark")]

        monkeypatch.setattr(wiki_snapshot, "import_wiki", changed_import)
    assert run(tmp_path, "publish", *flags) == 1
    assert not wiki.writes
    assert not wiki.enable_edits.called
    assert not reports(tmp_path)[-1]["completed"]


@pytest.mark.parametrize("part", ["root", "rows", "keys"])
@pytest.mark.parametrize("damage", ["missing", "changed"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_failed_table_can_only_be_retained_with_intact_dependencies(
    wiki: Wiki, tmp_path: Path, part: str, damage: str
) -> None:
    old = make_catalog(wiki, tmp_path, options=CatalogOptions(split=True))
    _, rows, keys, root = old.shards
    assert run(tmp_path, "rollout", "--topic", "data", "--create") == 0
    previous = wiki.pages[CATALOG]
    current = make_catalog(
        wiki, tmp_path, build="1.2.0.1", options=CatalogOptions(issues={"Two": TableIssue.ERROR})
    )
    damaged = DATA_ROOT + {"root": root, "rows": rows, "keys": keys}[part]
    original = wiki.pages.pop(damaged)
    if damage == "changed":
        wiki.pages[damaged] = replace(original, text=original.text + " ")
    prior_writes = wiki.writes.copy()
    assert run(tmp_path, "rollout", "--topic", "data", "--patch", current.build) == 1
    assert wiki.pages[CATALOG] == previous
    assert wiki.writes == prior_writes
    wiki.pages[damaged] = original
    assert run(tmp_path, "rollout", "--topic", "data", "--patch", current.build) == 0
    assert read_manifest(wiki.pages[CATALOG].text)["Two"] == old.tables["Two"]


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_catalog_preview_reports_cumulative_module_progress(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    catalog = make_catalog(wiki, tmp_path)
    for number in range(41):
        expect_result(catalog.store(str(number)))
    wiki.request = Spy(return_value={"query": {"allpages": [{"title": DATA_ROOT + "partial"}]}})
    progress = Mock()
    monkeypatch.setattr("pypoe.wiki.release.publish_catalog.report_progress", progress)
    assert run(tmp_path, "preview", "--topic", "data", "--create") == 0
    assert [
        event.args[1:]
        for event in progress.call_args_list
        if event.args[0] == "Comparing game table modules"
    ] == [(count, 43, "modules") for count in (0, 43)]


@pytest.mark.parametrize(
    "extra",
    [
        {},
        {"continue": {"apcontinue": "more"}},
        {"warnings": {"query": "unsupported"}},
        {"batchcomplete": False},
        {"query": {}},
        {"query": {"allpages": [{"title": DATA_ROOT + "existing"}]}},
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_first_catalog_fast_path_requires_explicit_empty_prefix(
    wiki: Wiki, tmp_path: Path, extra: dict[str, object]
) -> None:
    catalog = make_catalog(wiki, tmp_path)
    for number in range(41):
        expect_result(catalog.store(str(number)))
    wiki.snapshots = Spy(wraps=wiki.snapshots)
    wiki.request = Spy(
        return_value={
            "batchcomplete": True,
            "curtimestamp": "now",
            "query": {"allpages": []},
            **extra,
        }
    )
    assert run(tmp_path, "preview", "--topic", "data", "--create") == 0
    wiki.request.assert_called_once_with(
        "GET",
        action="query",
        list="allpages",
        apnamespace=828,
        apprefix="PyPoE/data/",
        aplimit=1,
        curtimestamp=1,
    )
    groups: list[object] = []
    for call in wiki.snapshots.call_args_list:
        if not call.args:
            continue
        group = call.args[0]
        if not isinstance(group, list):
            continue
        items = cast("list[object]", group)
        if items and isinstance(items[0], str) and items[0].startswith(DATA_ROOT):
            groups.append(items)
    assert len(groups) == (1 if extra else 0)
    assert _get(reports(tmp_path)[-1], "counts", "data") == {"create": 44}
    assert not wiki.writes


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_catalog_publication_never_assumes_empty_prefix(wiki: Wiki, tmp_path: Path) -> None:
    catalog = make_catalog(wiki, tmp_path, options=CatalogOptions(extra=21))
    title = DATA_ROOT + next(iter(catalog.shards))
    wiki.pages[title] = Snapshot(title, 1, 1, "unexpected", "now", 828, "Scribunto")
    assert run(tmp_path, "rollout", "--topic", "data", "--create") == 1
    assert not wiki.writes
    assert reports(tmp_path)[-1]["counts"]["data"]["blocked"] == 1


def bow_with_art(
    wiki: Wiki, tmp_path: Path, *, current: bool = False
) -> tuple[ReleasePreview, Review]:
    wiki.pages["Bow"] = Snapshot(
        "Bow", 3, 5, BOW.text if current else BOW.text.replace("1.2", "1.1"), "now"
    )
    wiki.artwork = [Artwork("Bow inventory icon.png", "Art/Bow.dds", "inventory_icon")]
    preview = release_preview(
        "item", patch=DEFAULT_BUILD.value, data_dir=tmp_path, state_dir=tmp_path, live=True
    )
    assert main_cli(preview.argv) == 0
    return preview, Review.read(preview.directory)


@pytest.mark.parametrize("current", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_one_review_verifies_missing_png_before_any_article_edit(
    wiki: Wiki, tmp_path: Path, *, current: bool
) -> None:
    preview, review = bow_with_art(wiki, tmp_path, current=current)
    [change] = review.changes
    [upload] = change.uploads
    assert change.status == ("Artwork" if current else "Update")
    assert change.selectable
    assert upload.name == "Bow inventory icon.png"
    assert _get(review.report, "counts", "items") == {change.status.lower(): 1}
    png = preview.directory / "artwork/images" / upload.name
    assert upload.sha256 == hashlib.sha256(png.read_bytes()).hexdigest()
    assert upload.name in change.detail()
    assert ("No page edit" in change.detail()) == current
    assert ("-{{Item" in change.detail()) != current
    saved = review.save_selection([change])
    assert saved.count == 1
    assert saved.artwork_only == int(current)
    assert review.restore(saved.path) == ({change}, saved.digest)
    assert not wiki.writes
    assert not wiki.login.called
    assert not wiki.upload_png.called
    saved = approve(review, [change])
    request = release_publish(
        preview, approval=saved.path, digest=saved.digest, create=False, limit=1 if current else 2
    )
    assert main_cli(request.argv) == 0
    results = Review.read(request.directory, mode="publish").publication_results([change])
    assert results[0].status == ("Artwork verified" if current else "Published")
    assert "Verified · Bow inventory icon.png" in results[0].outcome
    assert wiki.events[1] == ("upload", upload.name)
    if current:
        assert not wiki.writes
        assert wiki.pages["Bow"].revision == FIVE
    else:
        assert wiki.events[2] == ("edit", "Bow")
    # Idempotent retries must not attempt a second upload or a no-op page edit.
    assert publish_approval(saved) == 0
    assert wiki.upload_png.call_count == 1
    assert len(wiki.writes) == (0 if current else 1)
    assert run(tmp_path, "preview", "--topic", "item") == 0
    assert reports(tmp_path)[-1]["counts"]["items"] == {"current": 1}
    # A saved text baseline cannot hide a deleted file.
    wiki.files.clear()
    assert run(tmp_path, "preview", "--topic", "item") == 0
    assert reports(tmp_path)[-1]["counts"]["items"] == {"artwork": 1}


@pytest.mark.parametrize(
    "failure", ["changed_pixels", "appeared", "unverified", "limit", "wrong_name", "duplicate"]
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_failed_artwork_preflight_or_upload_never_commits_the_article(
    wiki: Wiki, tmp_path: Path, failure: str
) -> None:
    preview, review = bow_with_art(wiki, tmp_path)
    [change] = review.changes
    saved = approve(review, [change])
    [file] = change.uploads
    if failure == "changed_pixels":
        buf = BytesIO()
        Image.new("RGBA", (4, 4), "red").save(buf, format="DDS")
        wiki.bundle.dds.return_value = buf.getvalue()
    elif failure == "appeared":
        wiki.files[file.name] = "d" * 40
    elif failure == "unverified":
        wiki.upload_png.side_effect = lambda *_: None
    elif failure == "wrong_name":
        wiki.artwork.clear()
    elif failure == "duplicate":
        wiki.image_for_sha1.return_value = "Other.png"
    request = release_publish(
        preview,
        approval=saved.path,
        digest=saved.digest,
        create=False,
        limit=1 if failure == "limit" else 2,
    )
    assert main_cli(request.argv) == 1
    assert not wiki.writes
    if failure != "unverified":
        assert not wiki.enable_edits.called
        assert not wiki.upload_png.called
    else:
        [outcome] = Review.read(request.directory, mode="publish").publication_results([change])
        assert outcome.status == "Unverified"
        assert "Not verified" in outcome.outcome
        assert wiki.upload_png.call_count == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_missing_artwork_without_local_texture_is_never_counted_current(
    wiki: Wiki, tmp_path: Path
) -> None:
    wiki.bundle.dds.side_effect = FileNotFoundError("Missing bundle")
    _, review = bow_with_art(wiki, tmp_path, current=True)
    assert _get(review.report, "counts", "items") == {"artwork_needed": 1}
    [problem] = review.problems
    assert problem.title == "Bow"
    assert "Missing bundle" in problem.detail()
    assert "Bow inventory icon.png" in problem.detail()
    assert not problem.selectable
    assert not review.changes
    assert not wiki.upload_png.called


@pytest.mark.parametrize("current", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_reserved_file_needs_review_without_suggesting_an_upload(
    wiki: Wiki, tmp_path: Path, *, current: bool
) -> None:
    name = "Bow inventory icon.png"
    wiki.files[name] = ""
    _, review = bow_with_art(wiki, tmp_path, current=current)
    [decision] = review.problems if current else review.changes
    assert name in decision.detail()
    assert "reserved" in decision.detail().lower()
    assert _get(review.report, "counts", "items") == {
        ("artwork_needed" if current else "update"): 1
    }
    assert _get(review.report, "artwork", "missing") == 0
    assert not decision.uploads
    assert not wiki.writes
    assert not wiki.upload_png.called


@pytest.mark.parametrize("current", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_client_artwork_error_is_visible_even_without_a_file(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, current: bool
) -> None:
    reason = "Ambiguous inventory artwork"
    monkeypatch.setattr(
        wiki_assets, "article_art", Spy[list[Artwork]](side_effect=ValueError(reason))
    )
    _, review = bow_with_art(wiki, tmp_path, current=current)
    [decision] = review.problems if current else review.changes
    assert decision.title == "Bow"
    assert reason in decision.detail()
    assert _get(review.report, "counts", "items") == {
        ("artwork_needed" if current else "update"): 1
    }
    assert not decision.uploads
    assert not wiki.writes
    assert not wiki.upload_png.called


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_no_default_art_is_only_a_note_in_an_explicit_artwork_check(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wiki_assets, "article_art", Spy(return_value=[]))
    _, review = bow_with_art(wiki, tmp_path, current=True)
    assert _get(review.report, "counts", "items") == {"current": 1}
    assert not review.problems
    draft = tmp_path / "bow.wiki"
    _write_text(draft, BOW.text)
    job = release_preview(
        "artwork",
        patch=DEFAULT_BUILD.value,
        data_dir=tmp_path,
        state_dir=tmp_path,
        live=True,
        drafts=(draft,),
    )
    assert main_cli(job.argv) == 0
    [problem] = Review.read(job.directory).problems
    assert "No automatic client artwork" in problem.detail()


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_shared_missing_filename_is_uploaded_only_once_for_the_selected_articles(
    wiki: Wiki, tmp_path: Path
) -> None:
    second = replace(
        BOW,
        title="Bow 2",
        text=BOW.text.replace("Metadata/Bow", "Metadata/Bow2"),
        key=ItemKey("Metadata/Bow2"),
    )
    wiki.inventory.pages["items"].append(second)
    wiki.pages["Bow 2"] = Snapshot("Bow 2", 4, 8, second.text, "now")
    preview, review = bow_with_art(wiki, tmp_path, current=True)
    assert len(review.changes) == TWO
    saved = approve(review, review.changes)
    request = release_publish(
        preview, approval=saved.path, digest=saved.digest, create=False, limit=1
    )
    assert main_cli(request.argv) == 0
    assert not wiki.writes
    assert wiki.upload_png.call_count == 1
    outcomes = Review.read(request.directory, mode="publish").publication_results(review.changes)
    assert [r.status for r in outcomes] == ["Artwork verified", "Artwork verified"]


def shared_keys(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[ReleasePreview, Review]:
    def art(_context: object, text: str) -> list[Artwork]:
        name = article_fields(text)["name"]
        assert "inventory_icon" not in article_fields(text)
        return [Artwork(f"{name} inventory icon.png", f"Art/{name}.dds", "inventory_icon")]

    monkeypatch.setattr(wiki_assets, "article_art", art)
    keys: list[Draft] = []
    for name in ("Lazarin", "Morukoa", "Rathmire"):
        text = f"{{{{Item|name={name}|class_id=InstanceLocalItem|rarity_id=normal|metadata_id=Metadata/{name}}}}}"
        keys.append(Draft("items", name, text, ItemKey(f"Metadata/{name}")))
    wiki.inventory.pages["items"] = keys
    wiki.pages["Morukoa"] = Snapshot("Morukoa", 300, 5, keys[1].text, "now")
    preview = release_preview(
        "item",
        patch=DEFAULT_BUILD.value,
        data_dir=tmp_path,
        state_dir=tmp_path,
        live=True,
        create=True,
    )
    assert main_cli(preview.argv) == 0
    review = Review.read(preview.directory)
    assert len(review.changes) == THREE
    return preview, review


@pytest.mark.parametrize("stem", ["Morukoa", "Vault Key"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_reviewed_shared_icon_has_one_verified_upload_and_exact_article_links(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stem: str
) -> None:
    from pypoe.wiki.release.shared_icons import icon_filename, shared_icons

    preview, review = shared_keys(wiki, tmp_path, monkeypatch)
    [digest] = shared_icons(review.changes)
    target = icon_filename(stem)
    choices = {digest: target}
    changes = review.with_shared_icons(review.changes, choices)
    assert len(changes) == THREE
    original = (preview.directory / "plan.jsonl").read_bytes()
    saved = approve(review, review.changes, icons=choices)
    assert saved.creates == TWO
    assert len(saved.selection.pending) - saved.selection.edit_count == int(stem == "Morukoa")
    assert (preview.directory / "plan.jsonl").read_bytes() == original
    selection = saved.selection
    assert list(selection.uploads) == [target]
    assert selection.edit_count == (2 if stem == "Morukoa" else 3)
    request = release_publish(
        preview,
        approval=saved.path,
        digest=saved.digest,
        create=True,
        limit=1 + selection.edit_count,
    )
    assert main_cli(request.argv) == 0
    assert wiki.upload_png.call_count == 1
    assert wiki.events[1] == ("upload", target)
    assert len(wiki.writes) == selection.edit_count
    from pypoe.wiki.release.selection import PlanRow
    from pypoe.wiki.sites import POE2

    for line in original.splitlines():
        row = PlanRow.read(load_dict(line), POE2).choose(choices)
        assert wiki.pages[row.title].text == row.after
        assert article_fields(row.after).get("inventory_icon", row.title) == stem
    results = Review.read(request.directory, mode="publish").publication_results(changes)
    assert all(f"Verified · {target}" in r.outcome for r in results)
    assert publish_approval(saved) == 0
    assert wiki.upload_png.call_count == 1
    assert len(wiki.writes) == selection.edit_count


@pytest.mark.parametrize("failure", ["changed", "different", "occupied", "unapproved", "limit"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_shared_icon_rechecks_every_article_and_pixel_before_writing(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    preview, review = shared_keys(wiki, tmp_path, monkeypatch)
    target = "Shared inventory icon.png"
    saved = approve(review, review.changes, icons={review.changes[0].uploads[0].sha256: target})
    if failure == "changed":
        wiki.pages["Morukoa"] = replace(wiki.pages["Morukoa"], revision=6)
    if failure == "different":
        fs = wiki.bundle
        old = fs.dds.return_value
        data = BytesIO()
        Image.new("RGBA", (4, 4), "red").save(data, format="DDS")

        def dds_data(path: str) -> bytes:
            return data.getvalue() if "Rathmire" in path else old

        fs.dds.side_effect = dds_data
    if failure == "occupied":
        wiki.files[target] = "d" * 40
    if failure == "unapproved":
        _write_text(
            saved.path, saved.path.read_text().replace("Shared inventory", "Unapproved inventory")
        )
    request = release_publish(
        preview,
        approval=saved.path,
        digest=saved.digest,
        create=True,
        limit=3 if failure == "limit" else 4,
    )
    assert main_cli(request.argv) == 1
    assert not wiki.writes
    assert not wiki.enable_edits.called
    assert not wiki.upload_png.called


@pytest.mark.shared_native
def test_shared_icon_eligibility_checks_topic_and_filename(native: Native | None) -> None:
    from pypoe.wiki.release.shared_icons import is_shared_icon

    assert is_shared_icon("items", "A inventory icon.png")
    assert is_shared_icon("gems", "A inventory icon.png")
    assert not is_shared_icon("mods", "A inventory icon.png")
    assert not is_shared_icon("areas", "A inventory icon.png")
    assert not is_shared_icon("items", "A.png")
    assert not is_shared_icon("items", None)
    if native is not None:
        for topic in ("gems", "items", "mods", "areas"):
            for filename in ("A inventory icon.png", "A.png", None):
                assert native("icon.shared", topic, filename) == is_shared_icon(topic, filename)


@pytest.mark.parametrize("shared_icon", [None, 3, "", "Bad.png"])
@pytest.mark.shared_native
def test_selection_rejects_invalid_shared_icon_values_as_reviewed_row(
    native: Native | None, tmp_path: Path, shared_icon: object
) -> None:
    from pypoe.wiki.release.selection import Selection

    path = tmp_path / "reviewed.jsonl"
    row = {
        "topic": "items",
        "title": "A",
        "page_id": 1,
        "revision": 1,
        "before": "old",
        "after": "new",
        "shared_icon": shared_icon,
    }
    _write_text(path, json.dumps(row) + "\n")
    with pytest.raises(ValueError, match="Invalid review row 1"):
        expect_result(Selection.read(path, {"items"}, create=False))
    if native is not None:
        assert "Invalid review row 1" in native.reject(
            "selection.read", str(path), ["items"], False
        )


@pytest.mark.shared_native
def test_shared_name_only_changes_the_approved_inventory_field(native: Native | None) -> None:
    from pypoe.wiki.release.shared_icons import icon_filename, link_icon

    target = "Vault Key inventory icon.png"
    for value in ("vault Key", "Vault_Key.png", target, "Vault Key.PNG"):
        assert icon_filename(value) == target
    for value in ("", "___", "Foo|size_x=3", "File:Foo.png", "X\nY", "../foo", "a" * 250):
        with pytest.raises(ValueError, match="name"):
            expect_result(icon_filename(value))
    original = "Before\n{{Item\n|name = Key\n|tags = default\n}}\nAfter"
    linked = link_icon(original, target)
    assert linked == original.replace("}}", "|inventory_icon = Vault Key\n}}")
    assert link_icon(linked, target) == linked
    with pytest.raises(ValueError, match="manual review"):
        expect_result(link_icon(linked, "Another inventory icon.png"))
    if native is not None:
        for alias in ("vault Key", "Vault_Key.png", target, "Vault Key.PNG"):
            assert native("icon.filename", alias) == target
        for invalid in ("", "___", "Foo|size_x=3", "File:Foo.png", "X\nY", "../foo", "a" * 250):
            assert "name" in native.reject("icon.filename", invalid)
        for old in (original, linked):
            assert native("icon.link", old, target) == linked
        assert "manual review" in native.reject("icon.link", linked, "Another inventory icon.png")


@pytest.mark.parametrize("stale", [False, True])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_previously_current_item_reuses_already_uploaded_icon_as_a_link_edit(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, stale: bool
) -> None:
    _, reviewed = shared_keys(wiki, tmp_path, monkeypatch)
    target = "Strawberry inventory icon.png"
    [file] = reviewed.changes[0].uploads
    wiki.files[target] = file.sha1
    wiki.image_for_sha1.reset_mock()
    wiki.image_for_sha1.return_value = target
    preview = release_preview(
        "item",
        patch=DEFAULT_BUILD.value,
        data_dir=tmp_path,
        state_dir=tmp_path,
        live=True,
        create=True,
    )
    assert main_cli(preview.argv) == 0
    wiki.image_for_sha1.assert_called_once_with(file.sha1)
    review = Review.read(preview.directory)
    assert review.completed
    original = next(row for row in review.changes if row.title == "Morukoa")
    assert original.status == "Update"
    assert not original.uploads
    assert original.reuse_icon
    assert original.reuse_icon.name == target
    assert "inventory_icon=Strawberry" in original.detail()
    saved = approve(review, [original])
    assert saved.selection.edit_count == 1
    assert not saved.creates
    request = release_publish(
        preview, approval=saved.path, digest=saved.digest, create=False, limit=1
    )
    if stale:
        wiki.files.clear()
    assert main_cli(request.argv) == int(stale)
    assert not wiki.upload_png.called
    if stale:
        assert not wiki.writes
        assert not wiki.enable_edits.called
    else:
        assert len(wiki.writes) == 1
        assert article_fields(wiki.pages["Morukoa"].text)["inventory_icon"] == "Strawberry"


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_high_limit_artwork_preview_checks_only_unlisted_names(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYPOE_READ_USER", BOT_USER)
    monkeypatch.setenv("PYPOE_READ_PASSWORD", BOT_PASSWORD)
    _, review = shared_keys(wiki, tmp_path, monkeypatch)
    [upload] = next(c for c in review.changes if c.title == "Morukoa").uploads
    wiki.image_for_sha1.reset_mock()
    indexed = {f"Icon {i}.png": "a" * 40 for i in range(500)}
    wiki.linked_images.return_value = [("Morukoa", name) for name in [*indexed, "Reserved.png"]]
    wiki.image_index = Spy(return_value={**indexed, "Shared inventory icon.png": upload.sha1})
    wiki.files["Reserved.png"] = ""
    wiki.file_states = Spy(wraps=wiki.file_states)
    assert run(tmp_path, "preview", "--topic", "item", "--login-reader") == 0
    wiki.image_index.assert_called_once_with(preview=True)
    wiki.file_states.assert_called_once_with([upload.name, "Reserved.png"], urls=None)
    wiki.image_for_sha1.assert_not_called()
    report = reports(tmp_path)[-1]
    assert report["artwork"]["indexed_images"] == SHARD_LIMIT
    assert report["artwork"]["missing"] == 1
    assert report["counts"]["items"] == {"missing": 2, "update": 1}


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_large_mod_preview_refreshes_only_changed_revisions(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(wiki_snapshot, "import_wiki", import_wiki)
    monkeypatch.setenv("PYPOE_READ_USER", BOT_USER)
    monkeypatch.setenv("PYPOE_READ_PASSWORD", BOT_PASSWORD)
    wiki.inventory.pages["mods"] = [
        Draft("mods", f"Modifier:Strong{i}", "{{Mod|id=Strong" + str(i) + "}}") for i in range(502)
    ]
    revision = 42
    reads: list[int | str] = []

    def recorded(method: str, **params: str | int) -> dict[str, object]:
        assert method == "GET"
        assert params["action"] == "query"
        if "pageids" in params:
            pageids = params["pageids"]
            assert isinstance(pageids, str)
            ids = list(map(int, pageids.split("|")))
            reads.append(len(ids))
        else:
            assert params["gapnamespace"] == SHARD_COUNT
            assert params["gaplimit"] == LIST_LIMIT
            ids = range(1, 502)
            reads.append("index")
        rows: list[dict[str, object]] = []
        for i in ids:
            rev = revision if i == 1 else 1
            row: dict[str, object] = {
                "pageid": i,
                "ns": 10004,
                "title": f"Modifier:Strong{i}",
                "lastrevid": rev,
            }
            if "pageids" in params:
                main = {"contentmodel": "wikitext", "content": wiki.inventory.pages["mods"][i].text}
                row["revisions"] = [{"revid": rev, "slots": {"main": main}}]
            rows.append(row)
        return {"curtimestamp": "now", "query": {"pages": rows}}

    wiki.request = Spy(wraps=recorded)
    wiki.snapshots = Spy[dict[str, Snapshot | None]](
        side_effect=AssertionError("Unexpected title lookup")
    )
    flags = ("--topic", "mod", "--login-reader", "--cache-file", str(tmp_path / "wiki.db"))
    assert run(tmp_path, "preview", *flags) == 0
    assert reads == ["index", 500, 1]
    reads.clear()
    assert run(tmp_path, "preview", *flags) == 0
    assert reads == ["index"]
    reads.clear()
    revision += 1
    assert run(tmp_path, "preview", *flags) == 0
    assert reads == ["index", 1]
    report = reports(tmp_path)[-1]
    assert report["namespace_index"] == {"candidates": 501, "cached": 500, "downloads": 1}
    assert report["counts"]["mods"] == {"current": 501, "missing": 1}


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_namespace_preview_leaves_redirects_and_unusual_titles_to_wiki(wiki: Wiki) -> None:
    alias = Snapshot("Modifier:Old", 1, 2, "#REDIRECT [[History]]", "now", 10004, redirect=True)
    wiki.pages[alias.title] = alias
    wiki.snapshots = Spy(wraps=wiki.snapshots)
    preview = wiki_snapshot.NamespacePreview(cast("WikiAPI", cast("object", wiki)), [alias], 10004)
    result = preview.snapshots([alias.title, "Modifier:New", "Modifier:É", "History"])
    wiki.snapshots.assert_called_once_with([alias.title, "Modifier:É", "History"])
    old, new = result[alias.title], result["Modifier:New"]
    assert old
    assert old.title == "History"
    assert new
    assert new.missing


@pytest.mark.shared_native
def test_catalog_shard_groups_bound_expected_bytes_and_title_count(
    native: Native | None, tmp_path: Path
) -> None:
    from pypoe.wiki.poe2.catalog import PAGE_BYTES
    from pypoe.wiki.release.publish_catalog import shard_groups

    catalog = Catalog(tmp_path, DEFAULT_BUILD.value)
    for i in range(20):
        expect_result(catalog.store(str(i).rjust(PAGE_BYTES - len("return "), "0")))
    for i in range(51):
        expect_result(catalog.store(str(i)))
    assert [len(group) for group in shard_groups(catalog)] == [20, 50, 1]
    if native is not None:
        assert native("catalog.groups", [p.stat().st_size for p in catalog.shards.values()]) == [
            20,
            50,
            1,
        ]


@pytest.mark.parametrize("failure", ["delayed", "parser"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_verify_rechecks_exact_revision_and_blocks_next_batch(
    wiki: Wiki, tmp_path: Path, failure: str
) -> None:
    _, (approval,) = reviewed_articles(tmp_path)
    held = wiki.pending if failure == "delayed" else wiki.render_errors
    held.add("Old Spark")
    assert publish_approval(approval, "--batch-size", "1") == 1
    assert wiki.writes == [("Old Spark", DEFAULT_BUILD.value)]
    folder = max(tmp_path.glob("*/*/report.json")).parent
    result = Review.read(folder, mode="publish")
    status = "pending" if failure == "delayed" else "error"
    assert _get(result.report, "counts", "gems", status) == 1
    assert not result.completed
    original = Review.read(approval.path.parent)
    first, second = result.publication_results(original.changes)
    assert first.status == ("Verification pending" if failure == "delayed" else "Saved with errors")
    assert second.status == "Unverified"
    wiki.enable_edits.reset_mock()
    assert main_cli(["wiki", "verify", str(folder)]) == 1
    assert publish_approval(approval) == 1
    assert not wiki.enable_edits.called
    held.clear()
    assert main_cli(["wiki", "verify", str(folder)]) == 0
    assert wiki.rendered == ["Old Spark"] * 4
    assert not wiki.enable_edits.called
    assert publish_approval(approval) == 0
    assert [t for t, _ in wiki.writes] == ["Old Spark", "Bow"]
    assert wiki.rendered[-2:] == ["Old Spark", "Bow"]


@pytest.mark.parametrize(
    ("bad_field", "status"),
    [("pageid", "error"), ("revid", "error"), ("pid", "pending"), ("duplicate", "error")],
    ids=["boolean-render-id", "float-revision", "boolean-cargo-id", "duplicate-cargo-id"],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_verify_rejects_malformed_or_ambiguous_revision_evidence(
    wiki: Wiki, tmp_path: Path, bad_field: str, status: str
) -> None:
    _, (approval,) = reviewed_articles(tmp_path)
    wiki.pending.add("Old Spark")
    assert publish_approval(approval, "--batch-size", "1") == 1
    folder = max(tmp_path.glob("*/*/report.json")).parent
    clean = wiki.request
    wiki.pending.clear()
    wiki.enable_edits.reset_mock()

    def malformed(method: str, **params: str | int) -> dict[str, object]:
        result = clean(method, **params)
        if bad_field in {"pageid", "revid"} and params["action"] == "parse":
            parsed = _mapping(result["parse"])
            parsed[bad_field] = True if bad_field == "pageid" else _float(parsed["revid"])
        elif params["action"] == "cargoquery" and str(params["fields"]).endswith("=value"):
            rows = _sequence(result["cargoquery"])
            [row] = rows
            if bad_field == "pid":
                _mapping(_get(row, "title"))["pid"] = True
            elif bad_field == "duplicate":
                rows.append(row)
        return result

    wiki.request = Spy(wraps=malformed)
    assert main_cli(["wiki", "verify", str(folder)]) == 1
    assert reports(tmp_path)[-1]["counts"]["gems"][status] == 1
    wiki.request = clean
    assert main_cli(["wiki", "verify", str(folder)]) == 0
    assert wiki.writes == [("Old Spark", DEFAULT_BUILD.value)]
    assert not wiki.enable_edits.called


@pytest.mark.parametrize("committed", [True, False])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_uncertain_write_checks_live_state_before_retry(
    wiki: Wiki, tmp_path: Path, *, committed: bool
) -> None:
    _, (approval,) = reviewed_articles(tmp_path)
    save = wiki.save

    def interrupt(*args: object, **kwargs: object) -> NoReturn:
        journal = approval.path.parent.parent / "edits.jsonl"
        [attempt] = [load_dict(row) for row in journal.read_bytes().splitlines()]
        assert attempt["saved"] is None
        assert attempt["approval"] == approval.digest
        if committed:
            expect_result(save(*args, **kwargs))
        raise ValueError("Connection lost")

    wiki.save = Spy(side_effect=interrupt)
    assert publish_approval(approval) == 1
    wiki.save = save
    journal = approval.path.parent.parent / "edits.jsonl"
    prefix = journal.read_bytes() * 2048  # Recover across multiple backup blocks.
    damaged = prefix + b'{"title":"\xc3'
    _write_bytes(journal, damaged)
    assert publish_approval(approval) == 0
    [backup] = journal.parent.glob("*/edits.original.jsonl")
    assert backup.read_bytes() == damaged
    recovered = journal.read_bytes()
    assert recovered.startswith(prefix)
    assert all(load_dict(line) for line in recovered.splitlines())
    assert [t for t, _ in wiki.writes] == ["Old Spark", "Bow"]
    assert not wiki.pending


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_identical_but_unjournaled_revision_is_stale(wiki: Wiki, tmp_path: Path) -> None:
    plan, (approval,) = reviewed_articles(tmp_path)
    row = next(
        load_dict(line)
        for line in plan.read_bytes().splitlines()
        if load_dict(line)["title"] == "Old Spark"
    )
    page = wiki.pages["Old Spark"]
    wiki.pages[page.title] = replace(page, text=row["after"], revision=page.revision + 1)
    assert publish_approval(approval) == 1
    assert not wiki.writes
    assert not wiki.enable_edits.called


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_catalog_requires_approved_dependencies_and_pins_activation(
    wiki: Wiki, tmp_path: Path
) -> None:
    catalog = make_catalog(wiki, tmp_path)
    assert run(tmp_path, "preview", "--topic", "data", "--create") == 0
    review = Review.read(next(tmp_path.glob("*/*/plan.jsonl")).parent)
    first, second, manifest_change = review.changes
    assert manifest_change.title == CATALOG
    assert publish_approval(approve(review, [first, manifest_change])) == 1
    assert not wiki.writes
    assert not wiki.enable_edits.called
    approval = approve(review, review.changes)
    assert publish_approval(approval, "--limit", "1") == 0
    assert wiki.writes == [(first.title, _TEST_CATALOG_BUILD)]
    assert CATALOG not in wiki.pages
    assert publish_approval(approval) == 0
    assert [t for t, _ in wiki.writes] == [first.title, second.title, CATALOG]
    assert read_manifest(wiki.pages[CATALOG].text) == catalog.tables
    assert publish_approval(approval) == 0
    assert len(wiki.writes) == THREE


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_catalog_stale_manifest_prevents_even_staging(wiki: Wiki, tmp_path: Path) -> None:
    catalog = make_catalog(wiki, tmp_path)
    assert run(tmp_path, "preview", "--topic", "data", "--create") == 0
    review = Review.read(next(tmp_path.glob("*/*/plan.jsonl")).parent)
    approval = approve(review, review.changes)
    wiki.pages[CATALOG] = Snapshot(CATALOG, 10, 15, catalog.manifest({}), "now", 828, "Scribunto")
    assert publish_approval(approval) == 1
    assert not wiki.writes
    assert not wiki.enable_edits.called


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_module_creations_are_reviewed_and_editor_code_is_never_replaced(
    wiki: Wiki, tmp_path: Path
) -> None:
    source = Draft("modules", "Module:Game/ingredients", "local data = {a=1}\nreturn data")
    wiki.inventory.pages = {"modules": [source]}
    assert run(tmp_path, "preview", "--topic", "module", "--create") == 0
    review = Review.read(next(tmp_path.glob("*/*/report.json")).parent)
    approval = approve(review, review.changes)
    assert publish_approval(approval) == 0
    page = wiki.pages[source.title]
    assert page.model == "Scribunto"
    assert page.text == source.text
    wiki.pages[source.title] = replace(page, revision=100, text="-- Site code\n" + page.text)
    wiki.inventory.pages = {"modules": [replace(source, text=source.text.replace("1", "2"))]}
    assert run(tmp_path, "preview", "--topic", "module", "--create") == 0
    current = Review.read(max(tmp_path.glob("*/*/report.json")).parent)
    assert not current.changes
    assert current.problems[0].title == source.title
    assert len(wiki.writes) == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_publish_selection_is_bound_to_source_before_credentials(
    wiki: Wiki, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _, (approval,) = reviewed_articles(tmp_path)

    def changed_digest(*_args: object) -> str:
        return "b" * 64

    monkeypatch.setattr(manifest, "pinned_index_sha256", changed_digest)
    assert publish_approval(approval) == 1
    assert not wiki.login_reader.called
    assert not wiki.writes


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_review_single_page_from_cli_then_verify_only_approved_target(
    wiki: Wiki, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run(tmp_path, "preview", "--topic", "gem", "--topic", "item", "--create") == 0
    folder = next(tmp_path.glob("*/*/plan.jsonl")).parent
    assert main_cli(["wiki", "review", str(folder), "--page", "Old Spark"]) == 0
    assert "gem_levels" in capsys.readouterr().out
    assert not list(folder.glob("approval-*"))
    assert main_cli(["wiki", "review", str(folder), "--approve", "Old Spark"]) == 0
    import shlex

    command = shlex.split(capsys.readouterr().out.splitlines()[-1])
    assert command[:3] == ["pypoe", "wiki", "publish"]
    assert main_cli([*command[1:], "--no-input"]) == 0
    assert wiki.writes == [("Old Spark", DEFAULT_BUILD.value)]
    out = max(tmp_path.glob("*/*/report.json")).parent
    assert main_cli(["wiki", "verify", str(out)]) == 0
    assert wiki.rendered == ["Old Spark", "Old Spark"]
    assert len(wiki.writes) == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_individual_fields_use_same_review_and_preserve_unselected_values(
    wiki: Wiki, tmp_path: Path
) -> None:
    page = replace(
        BOW, text=BOW.text.replace("}}", "|physical_damage_min=8|physical_damage_max=12}}")
    )
    wiki.inventory.pages = {"items": [page]}
    old = page.text.replace("1.2", "1.1").replace("min=8", "min=6") + "\nBody text"
    wiki.pages["Long Bow"] = Snapshot("Long Bow", 40, 50, old, "now")
    assert (
        run(
            tmp_path,
            "preview",
            "--topic",
            "item",
            "--page",
            "Long Bow",
            "--field",
            "physical_damage_min",
        )
        == 0
    )
    review = Review.read(next(tmp_path.glob("*/*/report.json")).parent)
    [proposal] = review.changes
    assert proposal.title == "Long Bow"
    assert publish_approval(approve(review, [proposal])) == 0
    assert wiki.pages["Long Bow"].text == old.replace("min=6", "min=8")


def _compare_icon_states(
    name: str, payload: bytes, outcome: str
) -> Callable[..., dict[str, str | None]]:
    def states(
        _names: Iterable[str], *, urls: dict[str, str] | None = None
    ) -> dict[str, str | None]:
        if urls is not None:
            urls[name] = "https://www.poe2wiki.net/images/Bow.png"
        digest = (
            hashlib.sha1(payload, usedforsecurity=False).hexdigest()
            if outcome == "pixel_mismatch"
            else "b" * 40
        )
        return {name: digest}

    return states


def _changed_icon_states(name: str) -> Callable[..., dict[str, str | None]]:
    def new_file(
        _names: Iterable[str], *, urls: dict[str, str] | None = None
    ) -> dict[str, str | None]:
        if urls is not None:
            urls[name] = "https://www.poe2wiki.net/images/Bow.png"
        return {name: "d" * 40}

    return new_file


def _assert_repeated_icon_preview(tmp_path: Path, review: Review, currency: Decision) -> None:
    repeat = release_preview(
        "item", patch=DEFAULT_BUILD.value, data_dir=tmp_path, state_dir=tmp_path, live=True
    )
    assert main_cli(repeat.argv) == 0
    again = Review.read(repeat.directory)
    assert again.completed
    assert len(again.problems) == len(review.problems)
    assert _get(again.report, "artwork", "cached") == 1
    assert _get(again.report, "artwork", "image_requests") == 0
    assert len(again.pictures(again.matched[0])) == len(review.pictures(currency))


@pytest.mark.parametrize("outcome", ["different", "pixel_mismatch", "pixel_match"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_compare_pages_checks_existing_icon_even_when_text_is_current(
    wiki: Wiki, tmp_path: Path, outcome: str
) -> None:
    name = "Bow inventory icon.png"
    wiki.pages["Bow"] = Snapshot("Bow", 3, 5, BOW.text, "now")
    wiki.artwork = [Artwork(name, "Art/Bow.dds", "inventory_icon")]
    wiki.linked_images.return_value = [("Unrelated recipe", name)]
    buf = BytesIO()
    Image.new("RGBA", (4, 4), "green" if outcome == "pixel_match" else "red").save(buf, "PNG")

    wiki.file_states = Spy(side_effect=_compare_icon_states(name, buf.getvalue(), outcome))
    wiki.image_bytes = Spy(return_value=buf.getvalue())
    if outcome == "different":
        wiki.image_bytes.side_effect = ValueError("Wiki image changed during comparison")
    preview = release_preview(
        "item", patch=DEFAULT_BUILD.value, data_dir=tmp_path, state_dir=tmp_path, live=True
    )
    assert main_cli(preview.argv) == 0
    review = Review.read(preview.directory)
    assert review.completed
    assert not review.changes
    assert not wiki.upload_png.called
    [currency] = review.matched
    assert currency.title == "Bow"
    assert not currency.selectable
    assert "Article text matches" in review.detail(currency)
    assert "Unrelated recipe" not in review.article_images
    wiki.image_bytes.assert_called_once()
    if outcome == "pixel_match":
        assert not review.problems
    else:
        [issue] = review.problems
        assert not issue.selectable
        assert issue.title == "File:" + name
        [(folder, row), *originals] = review.pictures(issue)
        assert review.pictures(currency) == review.pictures(issue)
        if outcome == "pixel_mismatch":
            [original] = originals
            assert wiki_assets.read_image(*original) == buf.getvalue()
        else:
            assert not originals
        assert row["status"] == outcome
        assert "Bow" in _sequence(row["owners"])
        assert wiki_assets.read_image(folder, row)
        assert "pixel" in review.detail(issue).lower()
    _assert_repeated_icon_preview(tmp_path, review, currency)
    wiki.image_bytes.assert_called_once()

    wiki.file_states = Spy(side_effect=_changed_icon_states(name))
    changed = release_preview(
        "item", patch=DEFAULT_BUILD.value, data_dir=tmp_path, state_dir=tmp_path, live=True
    )
    assert main_cli(changed.argv) == 0
    assert wiki.image_bytes.call_count == TWO
    assert _get(Review.read(changed.directory).report, "artwork", "cached") == 0


@dataclass(slots=True)
class _SavedArtworkScenario:
    wiki: Wiki
    tmp_path: Path
    name: str
    file: Snapshot
    page: Snapshot
    original: Path
    path: Path
    original_png: bytes


def _initial_artwork_scenario(wiki: Wiki, tmp_path: Path) -> _SavedArtworkScenario:
    name = "Bow inventory icon.png"
    wiki.pages["Bow"] = Snapshot("Bow", 3, 5, BOW.text, "now")
    file = Snapshot("File:" + name, 12, 31, "Summary", "now", 6)
    wiki.pages[file.title] = file
    wiki.artwork = [Artwork(name, "Art/Bow.dds", "inventory_icon")]
    wiki.files[name] = "b" * 40
    assert run(tmp_path, "preview", "--topic", "artwork", "--page", "Bow", "--check-existing") == 0
    [original] = tmp_path.glob("*/*/artwork/plan.json")
    path = original.parent / "images" / name
    return _SavedArtworkScenario(
        wiki, tmp_path, name, file, wiki.pages["Bow"], original, path, path.read_bytes()
    )


def _case_match(scenario: _SavedArtworkScenario) -> None:
    assert _get(load_dict(scenario.original.read_text()), "files", 0, "file_revision") == REVISION


def _case_new_file_revision(scenario: _SavedArtworkScenario) -> None:
    scenario.file = replace(scenario.file, revision=32)


def _case_other_version(scenario: _SavedArtworkScenario) -> None:
    meta = scenario.original.parents[1] / "report.json"
    report = load_report(meta.read_text())
    report["pypoe_version"] = "0.0.0"
    _write_text(meta, json.dumps(report))


def _case_changed_build(scenario: _SavedArtworkScenario) -> None:
    plan = load_dict(scenario.original.read_text())
    plan["index_sha256"] = "9" * 64
    _write_text(scenario.original, json.dumps(plan))
    meta = scenario.original.parents[1] / "report.json"
    report = load_report(meta.read_text())
    report["artwork"]["plan_sha256"] = hashlib.sha256(scenario.original.read_bytes()).hexdigest()
    _write_text(meta, json.dumps(report))


def _case_new_revision(scenario: _SavedArtworkScenario) -> None:
    scenario.page = replace(scenario.page, revision=7)


def _case_other_texture(scenario: _SavedArtworkScenario) -> None:
    scenario.wiki.artwork = [Artwork(scenario.name, "Art/Next.dds", "inventory_icon")]


def _case_corrupt_png(scenario: _SavedArtworkScenario) -> None:
    _write_bytes(scenario.path, b"edited")


def _case_linked_png(scenario: _SavedArtworkScenario) -> None:
    target = scenario.tmp_path / "outside.png"
    expect_result(scenario.path.rename(target))
    scenario.path.symlink_to(target)


def _case_changed_plan(scenario: _SavedArtworkScenario) -> None:
    _write_bytes(scenario.original, scenario.original.read_bytes() + b"\n")


def _case_changed_file(scenario: _SavedArtworkScenario) -> None:
    scenario.wiki.files[scenario.name] = "c" * 40
    assert run(scenario.tmp_path, "preview", "--topic", "item") == 0


def _case_newer_check(scenario: _SavedArtworkScenario) -> None:
    assert run(scenario.tmp_path, "preview", "--topic", "item") == 0


def _case_file_redirect(scenario: _SavedArtworkScenario) -> None:
    scenario.file = replace(scenario.file, redirect=True)


def _noop_case(scenario: _SavedArtworkScenario) -> None:
    del scenario


_ARTWORK_CASES: Mapping[str, Callable[[_SavedArtworkScenario], None]] = {
    "match": _case_match,
    "new file revision": _case_new_file_revision,
    "other version": _case_other_version,
    "changed build": _case_changed_build,
    "new revision": _case_new_revision,
    "other texture": _case_other_texture,
    "corrupt PNG": _case_corrupt_png,
    "linked PNG": _case_linked_png,
    "changed plan": _case_changed_plan,
    "changed file": _case_changed_file,
    "newer check": _case_newer_check,
    "file redirect": _case_file_redirect,
}


def _prepare_artwork_case(wiki: Wiki, tmp_path: Path, case: str) -> _SavedArtworkScenario:
    scenario = _initial_artwork_scenario(wiki, tmp_path)
    _ARTWORK_CASES.get(case, _noop_case)(scenario)
    return scenario


def _assert_saved_artwork_review(
    review: Review, preview: ReleasePreview, scenario: _SavedArtworkScenario
) -> None:
    [issue] = review.problems
    assert issue.title == scenario.file.title
    assert not issue.selectable
    assert "saved" in review.detail(issue).lower()
    assert "Bow" in review.detail(issue)
    [(folder, row)] = review.pictures(issue)
    assert folder == scenario.original.parent
    assert row["saved_run"] == scenario.original.parents[1].name
    assert not (preview.directory / "artwork" / "images").exists()
    assert wiki_assets.read_image(folder, row) == scenario.original_png
    _write_bytes(scenario.path, b"edited after comparison")
    with pytest.raises(ValueError, match="changed since preview"):
        expect_result(wiki_assets.read_image(folder, row))


def _assert_artwork_problems(review: Review, case: str) -> None:
    assert not any(review.pictures(x) for x in review.problems)
    assert _get(review.report, "artwork", "checked") == 0
    if case in {"corrupt PNG", "linked PNG"}:
        assert "verification failed" in review.detail(review.problems[0])


@pytest.mark.parametrize(
    "case",
    [
        "match",
        "changed build",
        "new revision",
        "other texture",
        "corrupt PNG",
        "changed file",
        "file redirect",
        "changed plan",
        "newer check",
        "linked PNG",
        "new file revision",
        "other version",
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_snapshot_comparison_reuses_only_verified_existing_artwork(
    wiki: Wiki, tmp_path: Path, case: str
) -> None:
    scenario = _prepare_artwork_case(wiki, tmp_path, case)
    wiki.file_states = Spy[dict[str, str | None]](
        side_effect=AssertionError("No online file lookups")
    )
    snapshot = tmp_path / "offline.jsonl"
    _write_text(
        snapshot,
        "".join(json.dumps(asdict(v)) + "\n" for v in (scenario.page, scenario.file)),
    )
    preview = release_preview(
        "item", patch=DEFAULT_BUILD.value, data_dir=tmp_path, state_dir=tmp_path, snapshot=snapshot
    )
    assert main_cli(preview.argv) == 0
    review = Review.read(preview.directory)
    assert review.completed
    assert not review.changes
    wiki.file_states.assert_not_called()
    assert not wiki.upload_png.called
    if case in {"match", "newer check"}:
        _assert_saved_artwork_review(review, preview, scenario)
    else:
        _assert_artwork_problems(review, case)


@pytest.mark.parametrize("case", ["conflict", "unavailable"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_existing_artwork_failure_is_reported_on_changed_article(
    wiki: Wiki, tmp_path: Path, case: str
) -> None:
    name = "Bow inventory icon.png"
    wiki.pages["Bow"] = Snapshot("Bow", 3, 5, BOW.text.replace("1.2", "1.3"), "now")
    wiki.artwork = [Artwork(name, "Art/Bow.dds", "inventory_icon")]
    if case == "conflict":
        wiki.artwork.append(Artwork(name, "Art/Other.dds", "inventory_icon"))
        expected = "Multiple client sources"
    else:
        wiki.bundle.dds.side_effect = ValueError("bad texture")
        expected = "bad texture"
    wiki.files[name] = "b" * 40
    assert run(tmp_path, "preview", "--topic", "item", "--check-existing") == 0
    review = Review.read(next(tmp_path.glob("*/*/report.json")).parent)
    [change] = review.changes
    assert any(name in note and expected in note for note in change.artwork_notes)
    [issue] = [p for p in review.problems if p.title == "File:" + name]
    assert expected in issue.detail()
    assert _get(review.report, "artwork", "unavailable") == 1


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_hash_mismatch_with_unverified_pixels_is_not_current_or_an_upload(
    wiki: Wiki, tmp_path: Path
) -> None:
    mapping = tmp_path / "textures.json"
    _write_text(mapping, json.dumps({"Resin.png": "Art/Resin.dds"}))
    wiki.files["Resin.png"] = "b" * 40
    assert run(tmp_path, "preview", "--mapping", str(mapping), "--check-existing") == 0
    review = Review.read(next(tmp_path.glob("*/*/report.json")).parent)
    assert _get(review.report, "counts", "artwork") == {"review": 1}
    [issue] = review.problems
    assert "Pixels not compared" in issue.detail()
    [(folder, row)] = review.pictures(issue)
    assert row["status"] == "different"
    assert (folder / "images" / _text(row["name"])).is_file()
    assert not issue.selectable
    assert not review.changes
    assert not wiki.upload_png.called


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_standalone_artwork_rebuilds_png_and_records_attempt_and_verification(
    wiki: Wiki, tmp_path: Path
) -> None:
    mapping = tmp_path / "textures.json"
    _write_text(mapping, json.dumps({"File one.png": "Art/Icons/FileOne.dds"}))
    assert run(tmp_path, "preview", "--mapping", str(mapping)) == 0
    review = Review.read(next(tmp_path.glob("*/*/report.json")).parent)
    [row] = review.changes
    assert row.status == "Artwork"
    assert row.title == "File:File one.png"
    approval = approve(review, [row])
    assert approval.limit == 1
    assert not approval.creates
    assert publish_approval(approval) == 0
    assert not wiki.writes
    assert wiki.upload_png.call_count == 1
    log = review.directory.parent / "edits.jsonl"
    attempted, finished = (load_dict(line) for line in log.read_bytes().splitlines())
    assert attempted["status"] == "attempted"
    assert finished["status"] == "verified"
    assert attempted["approval"] == finished["approval"] == approval.digest
    assert publish_approval(approval) == 0
    assert wiki.upload_png.call_count == 1
    publications = sorted(review.directory.parent.glob("*/report.json"))[1:]
    assert len(publications) == TWO
    for path in publications:
        report = Review.read(path.parent, mode="publish")
        [outcome] = report.publication_results([row])
        assert outcome.status == "Artwork verified"
        assert [(d.title, d.status) for d in report.references] == [("File one.png", "verified")]
        report.verified_files["File one.png"] = "0" * 64
        assert report.publication_results([row])[0].status == "Unverified"


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_current_catalog_cannot_stage_a_different_index_under_the_same_patch(
    wiki: Wiki, tmp_path: Path
) -> None:
    expect_result(make_catalog(wiki, tmp_path, build="1.0.0.4.3"))
    assert run(tmp_path, "rollout", "--topic", "data", "--create", "--patch", "1.0.0.4.3") == 1
    assert reports(tmp_path)[-1]["counts"]["data"] == {"blocked": 1}
    assert not wiki.writes
    assert not wiki.enable_edits.called


@pytest.mark.parametrize("damage", ["symlink", "plan"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_approval_refuses_redirected_file_or_appended_plan(
    wiki: Wiki, tmp_path: Path, damage: str
) -> None:
    from pypoe.wiki.release.approval import read_approval

    plan, (approval,) = reviewed_articles(tmp_path)
    path = approval.path
    if damage == "symlink":
        path = path.with_name("linked.json")
        try:
            path.symlink_to(approval.path)
        except OSError as exc:
            pytest.skip(f"Cannot create a symbolic link: {exc}")
        message = "Choose an approval saved by wiki review"
    else:
        _write_bytes(plan, plan.read_bytes() + b"{}\n")
        message = "does not match its comparison"
    with pytest.raises(ValueError, match=message):
        expect_result(read_approval(path, approval.digest))
    assert not wiki.writes


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_approval_matches_only_its_site_build_and_review(wiki: Wiki, tmp_path: Path) -> None:
    del wiki
    _, (approval,) = reviewed_articles(tmp_path)
    reference = {
        "path": str(approval.path),
        "sha256": approval.digest,
        "count": len(approval.selection.pending),
    }
    report = dict(approval.report) | {"reviewed": reference}
    assert approval.matches(report)
    assert not approval.matches(report | {"site": "wrong site"})
    assert not approval.matches(report | {"build": "different build"})
    assert not approval.matches(report | {"reviewed": reference | {"count": 0}})


@pytest.mark.parametrize("damage", ["format", "game", "page_id", "duplicate", "offset", "title"])
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_approval_rejects_ambiguous_types_even_with_matching_file_hash(
    wiki: Wiki, tmp_path: Path, damage: str
) -> None:
    from pypoe.wiki.release.approval import read_approval

    _, (approval,) = reviewed_articles(tmp_path)
    record = load_dict(approval.path.read_bytes())
    if damage == "format":
        record["format"] = True
    elif damage == "game":
        record["game"] = _float(record["game"])
    elif damage == "page_id":
        operation = _mapping(_sequence(record["operations"])[0])
        operation["page_id"] = _float(operation["page_id"])
    elif damage == "offset":
        _mapping(_sequence(record["rows"])[0])["offset"] = False
    elif damage == "title":
        _mapping(_sequence(record["rows"])[0])["title"] = "Unreviewed title"
    raw = json.dumps(record).encode()
    if damage == "duplicate":
        raw = b'{"format": 99,' + raw[1:]
    _write_bytes(approval.path, raw)
    message = "outside the approved scope" if damage == "title" else "Expected|Duplicate JSON key"
    with pytest.raises(ValueError, match=message):
        expect_result(read_approval(approval.path, hashlib.sha256(raw).hexdigest()))
    assert not wiki.writes


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_approval_preserves_canonical_json_and_rejects_changed_report_types(
    wiki: Wiki, tmp_path: Path
) -> None:
    del wiki
    plan, (approval,) = reviewed_articles(tmp_path)
    raw = approval.path.read_bytes()
    assert (
        raw
        == (
            json.dumps(load_dict(raw), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            + "\n"
        ).encode()
    )
    review = Review.read(plan.parent)
    _write_text(plan.parent / "report.json", json.dumps(review.report | {"completed": 1}))
    with pytest.raises(ValueError, match="report changed"):
        expect_result(approve(review, review.changes))


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("", ""),
        ("name=Bow", "name=Other"),
        ("Metadata/Bow", "Metadata/Other"),
        ("drop_enabled=false", "drop_enabled=true"),
        ("removal_version=0.3.0", "removal_version=1.5.0"),
        ("row|0.3.0", "row|0.2.0"),
        ("* Drop disabled.", "Updated stats."),
        ("* Drop disabled.", "<!--* Drop disabled.-->"),
        ("* Drop disabled.", "<nowiki>\n* Drop disabled.\n</nowiki>"),
        ("* Drop disabled.", "{{Note|\n* Drop disabled.\n}}"),
        ("* Drop disabled.", "* Drop disabled.\n* Reintroduced."),
        ("{{Version", "{{nobots}}\n{{Version"),
        ("==Version history==", "<!-- ==Version history=="),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_retired_base_rejects_invalid_markers_and_dated_removal(
    wiki: Wiki, tmp_path: Path, old: str, new: str
) -> None:
    draft = replace(BOW, text=BOW.text.replace("|class_id", "|name=Bow|class_id"))
    wiki.inventory.pages["items"] = [draft]
    page = (
        draft.text[:-2]
        + "|release_version=0.1.0|removal_version=0.3.0|drop_enabled=false}}\n==Version history==\n{{Version history table row|0.3.0|\n* Drop disabled.\n}}"
    )
    article = page.replace(old, new)
    if new.startswith("<!-- =="):
        article += "-->"
    wiki.pages["Bow"] = Snapshot("Bow", 7, 8, article, "now")
    assert run(tmp_path, "preview", "--topic", "item", "--create") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    assert not plan.read_bytes()
    assert not wiki.writes
    row = load_dict(plan.with_name("coverage.jsonl").read_text())
    if not old:
        assert row["status"] == "historical"
        assert "attack_speed" in _sequence(row["checked_fields"])
        assert "0.3.0" in _text(row["reason"])
        assert not plan.with_name("todos.jsonl").read_bytes()
        review = Review.read(plan.parent)
        assert not review.errors
        assert not review.changes
        assert not review.problems
        [reference] = review.references
        assert reference.status == "historical"
        assert not reference.selectable
        with pytest.raises(ValueError, match="historical"):
            expect_result(merge(draft, wiki.pages["Bow"]))
    else:
        assert row["status"] == "review"
        assert load_dict(plan.with_name("todos.jsonl").read_text()) == row


@pytest.mark.parametrize("explicit_removal", [False, True])
@pytest.mark.parametrize(
    ("later_line", "expected"),
    [
        ("Reintroduced.", "review"),
        ("<!-- Reintroduced. -->", "historical"),
        ('<span class="hidden">Reintroduced.</span>', "historical"),
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_retired_base_checks_later_rows_before_accepting_removal(
    wiki: Wiki, tmp_path: Path, later_line: str, expected: str, *, explicit_removal: bool
) -> None:
    draft = replace(BOW, text=BOW.text.replace("|class_id", "|name=Bow|class_id"))
    wiki.inventory.pages["items"] = [draft]
    removal = "|removal_version=0.3.0" if explicit_removal else ""
    page = (
        "{{Historical content}}\n"
        + draft.text[:-2]
        + "|release_version=0.1.0|drop_enabled=false"
        + removal
        + "}}\n"
        + "==Version history==\n"
        + "{{Version history table row|0.1.0|\n* Removed from the game.\n}}\n"
        + "{{Version history table row|0.3.0|\n* Drop disabled.\n}}\n"
        + "{{Version history table row|upcoming|\n* "
        + later_line
        + "\n}}"
    )
    wiki.pages["Bow"] = Snapshot("Bow", 7, 8, page, "now")
    assert run(tmp_path, "preview", "--topic", "item", "--create") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    assert not plan.read_bytes()
    assert not wiki.writes
    row = load_dict(plan.with_name("coverage.jsonl").read_text())
    assert row["status"] == expected
    if expected == "historical":
        assert "Version 0.3.0 records “Drop disabled.”" in _text(row["reason"])


@pytest.mark.shared_native
@pytest.mark.usefixtures("wiki_backend")
def test_retired_base_allows_historical_mechanics_drift(wiki: Wiki, tmp_path: Path) -> None:
    draft = replace(BOW, text=BOW.text.replace("|class_id", "|name=Bow|class_id"))
    wiki.inventory.pages["items"] = [draft]
    page = (
        draft.text[:-2]
        + "|release_version=0.1.0|removal_version=0.3.0|drop_enabled=false}}\n"
        + "==Version history==\n{{Version history table row|0.3.0|\n* Drop disabled.\n}}"
    )
    wiki.pages["Bow"] = Snapshot("Bow", 7, 8, page.replace("1.2", "1.5"), "now")
    assert run(tmp_path, "preview", "--topic", "item", "--create") == 0
    [plan] = tmp_path.glob("*/*/plan.jsonl")
    assert not plan.read_bytes()
    assert not wiki.writes
    row = load_dict(plan.with_name("coverage.jsonl").read_text())
    assert row["status"] == "historical"
    assert "attack_speed" in _sequence(row["checked_fields"])
    assert "0.3.0" in _text(row["reason"])
    assert not plan.with_name("todos.jsonl").read_bytes()
