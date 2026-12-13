"""Run the real CLI through a small in-memory wiki. No network or game install."""

import json
from dataclasses import replace
from unittest.mock import Mock

import pytest

from PyPoE.cli import release_inventory
from PyPoE.cli.commands import wiki_update
from PyPoE.cli.frontend import main_cli
from PyPoE.game.source import manifest
from PyPoE.game.source.builds import DEFAULT_BUILD
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.catalog import CATALOG, DATA_ROOT, Catalog, Dataset, read_manifest
from PyPoE.wiki.poe2.publishing import update_api, wiki_snapshot
from PyPoE.wiki.poe2.publishing.release.contracts import ItemKey, Projection
from PyPoE.wiki.poe2.publishing.release.writer import ReleaseWriter
from PyPoE.wiki.poe2.publishing.update_api import Snapshot
from PyPoE.wiki.poe2.site import ASSETS

OLD = "{{Item|metadata_id=Metadata/Spark|class_id=Active Skill Gem|skill_id=SparkPlayer|level1=True|level1_cost_amounts=9|release_version=Early}}\nEditor text. {{Todo|verify boss}}\n"
GEM = Projection(
    "gems",
    "Spark",
    "{{Item|metadata_id=Metadata/Spark|class_id=Active Skill Gem|skill_id=SparkPlayer|gem_effect_id=SparkA|gem_format=3|gem_level_count=1|gem_levels=level; field; value\n1; cost_amounts; 12}}",
    ItemKey("Metadata/Spark", "SparkPlayer", "SparkA"),
)
BOW = Projection(
    "items",
    "Bow",
    "{{Item|metadata_id=Metadata/Bow|class_id=Bow|attack_speed=1.2}}",
    ItemKey("Metadata/Bow"),
)


class Wiki:
    def __init__(self):
        self.pages = {
            "Old Spark": Snapshot("Old Spark", 1, 10, OLD, "now"),
            "History": Snapshot("History", 2, 13, "<!-- TODO: link notes -->", "now"),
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
        self.login = Mock()
        self.writes = []
        self.renders = True
        self.inventory = release_inventory.Inventory({"gems": [GEM], "items": [BOW]})

    def listings(self, kind, **kwargs):
        return [
            {"title": p.title}
            for p in self.pages.values()
            if p.namespace == kwargs.get("apnamespace", 0)
        ]

    def snapshots(self, titles):
        return {
            t: self.pages.get(
                t,
                Snapshot(
                    t, 0, 0, "", "now", {"Template": 10, "Module": 828}.get(t.partition(":")[0], 0)
                ),
            )
            for t in titles
        }

    def save(self, base, text, build, **kwargs):
        assert self.login.called and kwargs["bot"]
        self.writes.append((base.title, build))
        self.pages[base.title] = replace(
            base,
            page_id=base.page_id or len(self.pages) + 40,
            revision=base.revision + 1,
            text=text,
        )
        return base.revision + 1

    def _request(self, method, **params):
        if params["action"] == "expandtemplates":
            assert params["text"] == "{{#invoke:PyPoE|version}}"
            return {"expandtemplates": {"wikitext": "1" if self.renders else ""}}
        assert params["action"] == "parse"
        assert "Editor text" not in params["text"]
        card = '<span class="item-box -gem" data-gem-format="3" data-gem-effect-id="SparkA" data-gem-level-count="1"></span>'
        return {"parse": {"text": card if self.renders else "unknown reader"}}


@pytest.fixture
def wiki(monkeypatch, tmp_path):
    api = Wiki()
    monkeypatch.setattr(update_api, "WikiAPI", lambda: api)
    monkeypatch.setattr(wiki_snapshot, "import_wiki", lambda *args: api.pages.values())
    monkeypatch.setattr(wiki_update, "_cached_patch", lambda patch: tmp_path)
    monkeypatch.setattr(manifest, "pinned_index_sha256", lambda root, patch: "a" * 64)
    monkeypatch.setattr(release_inventory, "build_inventory", lambda *a: api.inventory)
    monkeypatch.setattr(ReleaseWriter, "pace", lambda _s: None)
    monkeypatch.setenv("PYPOE_BOT_USER", "Mock@Bot")
    monkeypatch.setenv("PYPOE_BOT_PASSWORD", "example password")
    return api


def run(root, *flags):
    return main_cli(["update", "run", "-o", str(root), "--no-input", *flags])


def reports(root):
    return [json.loads(p.read_text()) for p in sorted(root.glob("*/*/report.json"))]


def test_preview_proposes_an_id_match_and_collects_todos_without_login(wiki, tmp_path):
    assert run(tmp_path) == 0
    assert not wiki.writes and not wiki.login.called
    [report] = reports(tmp_path)
    assert report["counts"]["gems"]["update"] == 1
    assert report["counts"]["items"]["missing"] == 1
    [tasks] = tmp_path.glob("*/*/todos.jsonl")
    marked = [json.loads(line) for line in tasks.read_text().splitlines()]
    assert {t["title"] for t in marked if t["status"] == "todo" and ":" not in t["title"]} == {
        "Old Spark",
        "History",
    }
    [path] = tmp_path.glob("*/*/plan.jsonl")
    proposed = json.loads(path.read_text())
    assert proposed["title"] == "Old Spark" and proposed["before"] == OLD
    assert "Editor text" in proposed["after"] and "example password" not in path.read_text()


def test_first_release_installs_missing_styles_before_cards_and_repeats_cleanly(wiki, tmp_path):
    del wiki.pages[ASSETS[0].title]
    assert run(tmp_path, "--publish", "--install-site", "--create") == 0
    assert wiki.writes == [
        (title, DEFAULT_BUILD.value) for title in [ASSETS[0].title, "Old Spark", "Bow"]
    ]
    result = wiki.pages["Old Spark"].text
    fields = article_fields(result)
    assert fields["release_version"] == "Early" and "level1" not in fields
    assert "Editor text" in result and "12" in fields["gem_levels"]
    assert run(tmp_path, "--publish", "--create") == 0
    assert len(wiki.writes) == 3 and wiki.login.call_count == 1
    assert reports(tmp_path)[-1]["counts"]["gems"]["current"] == 1


def test_bad_render_holds_gems_and_keeps_unrelated_edits_eligible(wiki, tmp_path):
    wiki.renders = False
    assert run(tmp_path, "--publish", "--create") == 1
    assert wiki.writes == [("Bow", DEFAULT_BUILD.value)]
    assert wiki.pages["Old Spark"].text == OLD
    assert reports(tmp_path)[0]["counts"]["gems"]["blocked"] == 1


def test_site_fork_is_not_overwritten(wiki, tmp_path):
    wiki.pages["Module:Skill"] = replace(wiki.pages["Module:Skill"], text="-- Custom reader")
    assert run(tmp_path, "--publish", "--install-site") == 1
    assert not wiki.writes and not wiki.login.called


def test_limit_is_global_and_rerun_finishes_remaining_edits(wiki, tmp_path):
    assert run(tmp_path, "--publish", "--limit", "1", "--create") == 0
    assert wiki.writes == [("Old Spark", DEFAULT_BUILD.value)]
    assert run(tmp_path, "--publish", "--create") == 0
    assert wiki.writes[-1] == ("Bow", DEFAULT_BUILD.value)


def test_next_build_keeps_prose_and_holds_an_editor_override(wiki, tmp_path):
    assert run(tmp_path, "--publish", "--create") == 0
    gem = wiki.pages["Old Spark"]
    bow = wiki.pages["Bow"]
    wiki.pages["Old Spark"] = replace(gem, text=gem.text + "Editor guide", revision=55)
    wiki.pages["Bow"] = replace(bow, text=bow.text.replace("1.2", "1.35"), revision=58)
    updated_gem = replace(GEM, text=GEM.text.replace("; 12", "; 17"))
    updated_bow = replace(BOW, text=BOW.text.replace("1.2", "1.4"))
    wiki.inventory.pages = {"gems": [updated_gem], "items": [updated_bow]}
    assert run(tmp_path, "--publish", "--patch", "1.1.0.7") == 1
    assert wiki.writes[2:] == [("Old Spark", "1.1.0.7")]
    assert "Editor guide" in wiki.pages["Old Spark"].text
    assert "; 17" in wiki.pages["Old Spark"].text
    assert "1.35" in wiki.pages["Bow"].text
    report = reports(tmp_path)[-1]
    assert report["client_delta"] == {"gems": {"changed": 1}, "items": {"changed": 1}}
    [todo] = tmp_path.glob("1.1.0.7/*/todos.jsonl")
    assert f"Edited since {DEFAULT_BUILD.value}: attack_speed" in todo.read_text()
    assert run(tmp_path, "--patch", "1.1.0.8") == 1
    assert reports(tmp_path)[-1]["client_delta"] == {"gems": {"same": 1}, "items": {"changed": 1}}


def test_previews_never_promote_the_candidate_or_erase_removed_pages(wiki, tmp_path):
    assert run(tmp_path, "--publish", "--create") == 0
    wiki.inventory.pages["items"] = [
        Projection(
            "items",
            "New",
            "{{Item|metadata_id=Metadata/New|class_id=Bow}}",
            ItemKey("Metadata/New"),
        )
    ]
    for patch in ("1.0.0.3", "1.2.0.1"):
        assert run(tmp_path, "--patch", patch, "--create") == 0
        assert reports(tmp_path)[-1]["client_delta"]["items"] == {"new": 1, "unmatched": 1}
    assert "Bow" in wiki.pages and "New" not in wiki.pages
    assert len(wiki.writes) == 2


def test_foreign_page_cannot_be_recreated_through_an_old_title(wiki, tmp_path):
    assert run(tmp_path, "--publish", "--create") == 0
    del wiki.pages["Bow"]
    assert run(tmp_path, "--patch", "2.0.0.7", "--publish", "--create") == 1
    assert "Bow" not in wiki.pages
    assert len(wiki.writes) == 2


def make_catalog(wiki, root, build="1.0.0.2.5"):
    catalog = Catalog(root / "datasets", build)
    for name in ("One", "Two"):
        digest = catalog.store('{"' + name + '"}')
        catalog.tables[name] = Dataset(name, digest, 1, "", build)
    wiki.inventory = release_inventory.Inventory(catalog=catalog)
    return catalog


def test_catalog_requires_explicit_first_creation_and_uses_no_login_in_preview(wiki, tmp_path):
    make_catalog(wiki, tmp_path)
    assert run(tmp_path, "--only", "data", "--publish") == 0
    assert reports(tmp_path)[-1]["counts"]["data"]["missing"] == 1
    assert run(tmp_path, "--only", "data", "--create") == 0
    assert reports(tmp_path)[-1]["counts"]["data"]["create"] == 3
    assert not wiki.writes and not wiki.login.called


def test_stage_limit_and_resume_before_single_activation(wiki, tmp_path):
    catalog = make_catalog(wiki, tmp_path)
    flags = ("--only", "data", "--publish", "--create")
    assert run(tmp_path, *flags, "--limit", "1") == 0
    assert CATALOG not in wiki.pages and len(wiki.writes) == 1
    assert run(tmp_path, *flags) == 0
    assert [t for t, _ in wiki.writes] == [DATA_ROOT + d for d in catalog.shards] + [CATALOG]
    assert all(wiki.pages[t].model == "Scribunto" for t, _ in wiki.writes)
    assert read_manifest(wiki.pages[CATALOG].text) == catalog.tables
    assert run(tmp_path, *flags) == 0
    assert len(wiki.writes) == 3
    next_version = make_catalog(wiki, tmp_path, build="1.2.0.1")
    del next_version.tables["Two"]
    next_version.failures.add("Two")
    assert run(tmp_path, "--only", "data", "--publish", "--patch", "1.2.0.1") == 0
    active = read_manifest(wiki.pages[CATALOG].text)
    assert active["Two"].build == "1.0.0.2.5" and active["One"].build == "1.2.0.1"
    assert len(wiki.writes) == 4 and wiki.writes[-1][0] == CATALOG


def test_catalog_blocks_foreign_or_unverifiable_modules(wiki, tmp_path):
    catalog = make_catalog(wiki, tmp_path)
    flags = ("--only", "data", "--publish", "--create")
    wiki.renders = False
    assert run(tmp_path, *flags) == 1
    assert not wiki.writes
    wiki.renders = True
    title = DATA_ROOT + next(iter(catalog.shards))
    wiki.pages[title] = Snapshot(title, 1, 1, "return {1}", "now", 828, "Scribunto")
    assert run(tmp_path, *flags) == 1
    assert not wiki.writes and CATALOG not in wiki.pages
    wiki.pages[CATALOG] = replace(wiki.pages.pop(title), title=CATALOG, text="-- hand edits")
    assert run(tmp_path, *flags) == 1
    assert not wiki.writes
