"""One catalogue drives comparisons and the set of writable, site-specific topics."""

from pathlib import Path

import pytest

from pypoe.export.catalog import comparisons
from pypoe.export.draft import Draft
from pypoe.wiki.api import Snapshot
from pypoe.wiki.release import Comparison
from pypoe.wiki.release.approval import approve, read_approval
from pypoe.wiki.release.compare import compare_wiki
from pypoe.wiki.release.log import Change, ReleaseLog
from pypoe.wiki.release.review import Review
from pypoe.wiki.release.selection import Selection
from pypoe.wiki.release.shared_icons import Upload
from pypoe.wiki.sites import POE1, POE2
from pypoe.wiki.snapshot import SnapshotWiki
lazy from tests._native import Native


@pytest.mark.shared_native
def test_poe1_default_comparison_only_includes_local_game_data(native: Native | None) -> None:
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
                pytest.fail(str(Comparison(game=game, topics=(topic,)).targets()))
    if native is not None:
        assert native("route.targets", Comparison(game=1)) == [
            sorted(Comparison(game=1).targets()[0]),
            None,
        ]
        for game in (1, 2):
            assert native("route.comparisons", game) == comparisons(game)
            for topic in comparisons(3 - game).keys() - comparisons(game).keys():
                assert "supported" in native.reject(
                    "route.targets", Comparison(game=game, topics=(topic,))
                )


@pytest.mark.shared_native
def test_poe1_marks_approval_and_module_models_are_site_bound(
    native: Native | None, tmp_path: Path
) -> None:
    pages = [
        Draft("map-series", "Module:Atlas/map series", "return {}", game=1),
        Draft("atlas-nodes", "Module:Atlas/nodes_Origins", "return {1}", game=1),
        Draft("modules", "Module:Bestiary/data", "return {2}", game=1),
        Draft("masteries", "Mastery:Focus", "{{Mastery|id=Focus}}", game=1, internal_name="Focus"),
    ]
    topics = {d.topic for d in pages}
    with ReleaseLog(tmp_path, "3.30.0.9.2", publish=False, site=POE1) as log:
        log.metadata.update(
            topics=sorted(topics),
            language="English",
            create=True,
            data_dir=str(tmp_path),
            bundle_index_sha256="b" * 64,
        )
        api = SnapshotWiki([], site=POE1, complete=[828, 10000])
        assert set(compare_wiki(api, log, pages, topics, create=True)) == topics
        log.report(completed=True)
    review = Review.read(log.directory)
    saved = review.save_selection(review.changes)
    with pytest.raises(ValueError, match="supported"):
        pytest.fail(str(Selection.read(saved.path, topics, create=True, site=POE2)))
    lua = review.save_selection([row for row in review.changes if row.topic == "modules"])
    with pytest.raises(ValueError, match="different wiki"):
        pytest.fail(str(Selection.read(lua.path, {"modules"}, create=True, site=POE2)))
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
        pytest.fail(str(approve(review, review.changes)))
    if native is not None:
        assert "supported" in native.reject(
            "review.selection", str(saved.path), 2, sorted(topics), True
        )
        assert "different wiki" in native.reject(
            "review.selection", str(lua.path), 2, ["modules"], True
        )
        assert native("review.models", str(approval.path), approval.digest) == [
            1,
            len(pages),
            len(pages),
            {
                POE1.normalize(page.title)[0]: (
                    "wikitext" if page.topic == "masteries" else "Scribunto"
                )
                for page in pages
            },
        ]
        assert "live comparison" in native.reject(
            "review.approve", review.report, (log.directory / "plan.jsonl").read_text(), {}
        )


@pytest.mark.parametrize("same_pixels", [False, True])
@pytest.mark.shared_native
def test_inventory_icon_choice_preserves_unrelated_poe1_artwork(
    native: Native | None, tmp_path: Path, *, same_pixels: bool
) -> None:
    digest = "c" * 64
    target = "Cold inventory icon.png"
    choices = {digest: target}
    with ReleaseLog(tmp_path, "3.30.0.9.2", publish=False, site=POE1) as log:
        log.metadata.update(
            topics=["items", "masteries"],
            language="English",
            create=False,
            data_dir=str(tmp_path),
            bundle_index_sha256="b" * 64,
        )
        for page, name in enumerate(("Cold", "Fire"), 1):
            text = f"{{{{Item|name={name}|metadata_id=Metadata/{name}|class_id=Ring|rarity_id=normal}}}}"
            files = [Upload(f"{name} inventory icon.png", digest, "a" * 40)]
            if name == "Fire":
                files.append(
                    Upload(
                        "Fire skill icon.png",
                        digest if same_pixels else "e" * 64,
                        ("a" if same_pixels else "f") * 40,
                    )
                )
            draft = Draft("items", name, text, internal_name=f"Metadata/{name}", game=1)
            assert log.propose(
                Change("items", Snapshot(name, page, 1, text, "now"), text, draft, tuple(files))
            )
        mastery = Snapshot("Mastery:Ice", 3, 1, "{{Mastery|id=Ice|icon=Ice}}", "now")
        ice = Upload(
            "Ice mastery icon.png",
            digest if same_pixels else "d" * 64,
            ("a" if same_pixels else "b") * 40,
        )
        draft = Draft("masteries", mastery.title, mastery.text, internal_name="Ice", game=1)
        assert log.propose(Change("masteries", mastery, mastery.text, draft, (ice,)))
        assert log.finish(completed=True) == 0
    review = Review.read(log.directory)
    original = (log.directory / "plan.jsonl").read_bytes()
    resolved = review.with_shared_icons(review.changes, choices)
    assert {f.name for row in resolved for f in row.uploads} == {
        target,
        "Fire skill icon.png",
        ice.name,
    }
    if native is not None:
        from tests._native import _transport

        assert native("review.icons", review.report, original.decode(), choices) == _transport(
            {row.title: row.uploads for row in resolved}
        )
        if same_pixels:
            assert "single filename for duplicate images" in native.reject(
                "review.approve", review.report, original.decode(), choices
            )
        else:
            assert native("review.approve", review.report, original.decode(), choices) == [
                1,
                1,
                sorted([target, "Fire skill icon.png", ice.name]),
            ]
    if same_pixels:
        with pytest.raises(ValueError, match="single filename for duplicate images"):
            pytest.fail(str(approve(review, review.changes, icons=choices)))
        return
    approval = approve(review, review.changes, icons=choices)
    selected = read_approval(approval.path, approval.digest).selection
    assert selected.site == POE1
    assert selected.edit_count == 1
    assert set(selected.uploads) == {target, "Fire skill icon.png", ice.name}
    assert {row.title: row.uploads for row in resolved} == {
        title: edit.uploads for title, edit in selected.pending.items()
    }
    assert (log.directory / "plan.jsonl").read_bytes() == original


@pytest.mark.parametrize(
    "comparison",
    [
        Comparison(game=2, topics=("module",), modules=("bestiary",)),
        Comparison(game=1, topics=("module",), modules=("tags",)),
        Comparison(game=1, topics=("monster",), modules=("monster",)),
        Comparison(game=1, topics=("map-series",), series_id="Necropolis"),
        Comparison(game=1, topics=("map",), series_id=" "),
        Comparison(game=2, topics=("item",), series_id="Faridun"),
        Comparison(game=1, topics=("gem",), seed_dump=Path("dump.xml")),
    ],
)
@pytest.mark.shared_native
def test_group_and_map_filters_require_their_matching_game_and_topic(
    native: Native | None,
    comparison: Comparison,
) -> None:
    with pytest.raises(ValueError, match=r"Lua group|series ID|seed-dump"):
        pytest.fail(str(comparison.targets()))
    if native is not None:
        from tests._native import _transport

        assert any(
            word in native.reject("route.targets", _transport(comparison))
            for word in ("Lua group", "series ID", "seed-dump")
        )
