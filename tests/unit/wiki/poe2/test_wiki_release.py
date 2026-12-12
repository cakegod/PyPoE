"""Run the real CLI through a small in-memory wiki. No network or game install."""

import json
from dataclasses import replace
from unittest.mock import Mock

import pytest

from PyPoE.cli import fetch, release_build, wiki_update
from PyPoE.cli.frontend import main_cli
from PyPoE.wiki.poe2 import update_api
from PyPoE.wiki.poe2.gem_review import article_fields
from PyPoE.wiki.poe2.release import ItemKey, Projection
from PyPoE.wiki.poe2.release_writer import ReleaseWriter
from PyPoE.wiki.poe2.site import ASSETS
from PyPoE.wiki.poe2.update_api import Snapshot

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
        self.inventory = release_build.Inventory({"gems": [GEM], "items": [BOW]})

    def listings(self, kind, **kwargs):
        return [
            {"title": p.title}
            for p in self.pages.values()
            if p.namespace == kwargs.get("apnamespace", 0)
        ]

    def snapshots(self, titles):
        return {
            t: self.pages.get(
                t, Snapshot(t, 0, 0, "", "now", 10 if t.startswith("Template:") else 0)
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
        assert params["action"] == "parse"
        assert "Editor text" not in params["text"]
        card = '<span class="item-box -gem" data-gem-format="3" data-gem-effect-id="SparkA" data-gem-level-count="1"></span>'
        return {"parse": {"text": card if self.renders else "unknown reader"}}


@pytest.fixture
def wiki(monkeypatch, tmp_path):
    api = Wiki()
    monkeypatch.setattr(update_api, "WikiAPI", lambda: api)
    monkeypatch.setattr(wiki_update, "_cached_patch", lambda patch: tmp_path)
    monkeypatch.setattr(fetch, "pinned_index_sha256", lambda root, patch: "a" * 64)
    monkeypatch.setattr(release_build, "build_inventory", lambda *a: api.inventory)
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
    assert report["counts"]["todos"]["todo"] == 2
    [path] = tmp_path.glob("*/*/plan.jsonl")
    proposed = json.loads(path.read_text())
    assert proposed["title"] == "Old Spark" and proposed["before"] == OLD
    assert "Editor text" in proposed["after"] and "example password" not in path.read_text()


def test_first_release_installs_missing_styles_before_cards_and_repeats_cleanly(wiki, tmp_path):
    del wiki.pages[ASSETS[0].title]
    assert run(tmp_path, "--publish", "--install-site", "--create") == 0
    assert wiki.writes == [(title, "1.0.0.1") for title in [ASSETS[0].title, "Old Spark", "Bow"]]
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
    assert wiki.writes == [("Bow", "1.0.0.1")]
    assert wiki.pages["Old Spark"].text == OLD
    assert reports(tmp_path)[0]["counts"]["gems"]["blocked"] == 1


def test_site_fork_is_not_overwritten(wiki, tmp_path):
    wiki.pages["Module:Skill"] = replace(wiki.pages["Module:Skill"], text="-- Custom reader")
    assert run(tmp_path, "--publish", "--install-site") == 1
    assert not wiki.writes and not wiki.login.called


def test_limit_is_global_and_rerun_finishes_remaining_edits(wiki, tmp_path):
    assert run(tmp_path, "--publish", "--limit", "1", "--create") == 0
    assert wiki.writes == [("Old Spark", "1.0.0.1")]
    assert run(tmp_path, "--publish", "--create") == 0
    assert wiki.writes[-1] == ("Bow", "1.0.0.1")
