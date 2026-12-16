"""One catalogue drives comparisons and the set of writable, site-specific topics."""

import pytest

from PyPoE.export.catalog import comparisons
from PyPoE.export.draft import Draft
from PyPoE.wiki.release import Comparison
from PyPoE.wiki.release.approval import approve, read_approval
from PyPoE.wiki.release.compare import compare_wiki
from PyPoE.wiki.release.log import ReleaseLog
from PyPoE.wiki.release.review import Review
from PyPoE.wiki.release.selection import Selection
from PyPoE.wiki.sites import POE1, POE2
from PyPoE.wiki.snapshot import SnapshotWiki


def test_poe1_default_comparison_only_includes_local_game_data():
    assert Comparison(game=1).targets() == (
        {
            "items",
            "gems",
            "skills",
            "mods",
            "passives",
            "areas",
            "monsters",
            "masteries",
            "incursion",
            "maps",
            "map-series",
            "atlas-nodes",
            "modules",
        },
        None,
    )
    assert comparisons(1)["artwork"] == "artwork"
    assert comparisons(2)["implicit"] == "mods"
    for game in (1, 2):
        for topic in comparisons(3 - game).keys() - comparisons(game).keys():
            with pytest.raises(ValueError, match="supported"):
                Comparison(game=game, topics=(topic,)).targets()


def test_poe1_marks_approval_and_module_models_are_site_bound(tmp_path):
    pages = [
        Draft("map-series", "Module:Atlas/map series", "return {}", game=1),
        Draft("atlas-nodes", "Module:Atlas/nodes_Origins", "return {1}", game=1),
        Draft("modules", "Module:Bestiary/data", "return {2}", game=1),
        Draft("masteries", "Mastery:Focus", "{{Mastery|id=Focus}}", game=1, internal_name="Focus"),
    ]
    topics = {d.topic for d in pages}
    with ReleaseLog(tmp_path, "3.30.0.9.2", False, site=POE1) as log:
        log.metadata.update(
            topics=sorted(topics),
            language="English",
            create=True,
            data_dir=str(tmp_path),
            bundle_index_sha256="b" * 64,
        )
        api = SnapshotWiki([], site=POE1, complete=[828, 10000])
        assert set(compare_wiki(api, log, pages, topics, create=True)) == topics
        log.report(True)
    review = Review.read(log.directory)
    saved = review.save_selection(review.changes)
    with pytest.raises(ValueError, match="supported"):
        Selection.read(saved.path, topics, create=True, site=POE2)
    lua = review.save_selection([row for row in review.changes if row.topic == "modules"])
    with pytest.raises(ValueError, match="different wiki"):
        Selection.read(lua.path, {"modules"}, create=True, site=POE2)
    approval = approve(review, review.changes)
    assert read_approval(approval.path, approval.digest).selection.site == POE1
    assert approval.limit == approval.creates == len(pages)
    for page in pages:
        assert approval.selection.includes(page.topic, page.title)
        assert approval.selection.pending[POE1.normalize(page.title)[0]].model == (
            "wikitext" if page.topic == "masteries" else "Scribunto"
        )
    review.report["scope"] = "implicit"
    with pytest.raises(ValueError, match="live comparison"):
        approve(review, review.changes)


@pytest.mark.parametrize(
    ("game", "topic", "options"),
    [
        (2, "module", {"modules": ("bestiary",)}),
        (1, "module", {"modules": ("tags",)}),
        (1, "monster", {"modules": ("monster",)}),
        (1, "map-series", {"series_id": "Necropolis"}),
        (1, "map", {"series_id": " "}),
        (2, "item", {"series_id": "Faridun"}),
        (1, "gem", {"seed_dump": "dump.xml"}),
    ],
)
def test_group_and_map_filters_require_their_matching_game_and_topic(game, topic, options):
    with pytest.raises(ValueError, match=r"Lua group|series ID|seed-dump"):
        Comparison(game=game, topics=(topic,), **options).targets()
