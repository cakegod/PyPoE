"""Reconcile English client records with a deliberately small, offline wiki."""

import json
from pathlib import Path

import pytest

from PyPoE.cli.release_inventory import build_inventory
from PyPoE.game.formats.identity import Language
from PyPoE.game.source.builds import PatchVersion
from PyPoE.game.source.manifest import download_needed, pinned_index_sha256
from PyPoE.wiki.poe2.article import article_fields
from PyPoE.wiki.poe2.parser import DataContext
from PyPoE.wiki.poe2.publishing.release.compare import compare_wiki
from PyPoE.wiki.poe2.publishing.release.log import ReleaseLog
from PyPoE.wiki.poe2.publishing.update_api import Snapshot
from PyPoE.wiki.poe2.publishing.wiki_snapshot import SnapshotWiki

pytestmark = pytest.mark.slow
PATCH = PatchVersion("1.0.0.2.8")


@pytest.fixture(scope="module")
def client(poe_path, game_build):
    root = Path(poe_path)
    if game_build != PATCH.value or download_needed(root):
        pytest.skip("Requires the scoped English PoE 2 1.0.0.2.8 cache.")
    return DataContext(poe_path, Language("English"), PATCH), pinned_index_sha256(root, PATCH)


@pytest.mark.filterwarnings("ignore::PyPoE.wiki.poe2.skills.UntranslatedSkillStatWarning")
@pytest.mark.filterwarnings("ignore::PyPoE.game.formats.translations.DuplicateIdentifierWarning")
@pytest.mark.filterwarnings("ignore::PyPoE.game.formats.translations.PartialTagMatchWarning")
def test_pinned_gem_release(client, tmp_path):
    context, digest = client
    inventory = build_inventory(context, {"gems"}, tmp_path, digest)
    assert not inventory.failures
    records = json.loads((tmp_path / "gems.json").read_text(encoding="utf-8"))["records"]
    stats = next(row["fields"] for row in records if row["variant"] == "LightningArrow")
    assert (stats["gem_levels[1].cost_amounts"], stats["gem_levels[20].cost_amounts"]) == (
        "6",
        "40",
    )
    assert stats["skill_id"] == "LightningArrowPlayer"
    assert "Lightning" in stats["skill_section1_text"]

    gems = inventory.pages["gems"]
    arrow = next(g for g in gems if g.title == "Lightning Arrow")
    support = next(g for g in gems if g.title == "Essence Harvest")
    ambiguous = [g for g in gems if g.title == "Unleash"]
    assert len(ambiguous) == 3
    assert article_fields(arrow.text)["projectile_speed"] == "54"
    assert article_fields(support.text)["reservation_multiplier"] == "110"

    # One earlier speed, one current support, three gems sharing one missing title.
    expected = arrow.text + "\n== History ==\nEditor text."
    old = expected.replace("projectile_speed = 54", "projectile_speed = 47")
    wiki = SnapshotWiki(
        [
            Snapshot("Lightning Arrow (skill)", 1, 200, old, "now"),
            Snapshot(support.title, 2, 201, support.text, "now"),
        ]
    )
    with ReleaseLog(tmp_path, PATCH.value, False) as log:
        changes = compare_wiki(wiki, log, [arrow, support, *ambiguous], {"gems"}, create=True)
        assert log.counts["gems"] == {"update": 1, "current": 1, "review": 3}
        [change] = changes["gems"]
        assert change.title == "Lightning Arrow (skill)" and change.text == expected
    problems = (log.directory / "todos.jsonl").read_text(encoding="utf-8").splitlines()
    assert {json.loads(line)["game_id"] for line in problems} == {g.identity[1] for g in ambiguous}
    assert all("Multiple client records" in line for line in problems)
