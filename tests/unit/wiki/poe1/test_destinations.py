"""Resolve alternate article titles against one captured wiki."""

from dataclasses import replace
lazy from collections import Counter
lazy from collections.abc import Iterable
lazy from pathlib import Path

import pytest

from pypoe.export.draft import Draft, ItemKey
from pypoe.wiki.api import Snapshot
from pypoe.wiki.release.compare import compare_wiki
from pypoe.wiki.release.log import Change, ReleaseLog
from pypoe.wiki.release.selection import Selection
from pypoe.wiki.sites import POE1, POE2
from pypoe.wiki.snapshot import SnapshotWiki
lazy from tests._native import Native

ROOM = Draft(
    "incursion",
    "Workshop",
    "{{Incursion room|id=Work|tier=2}}",
    game=1,
    internal_name="Work",
    alternatives=("Workshop (incursion room)",),
)


def compare(
    tmp_path: Path,
    pages: Iterable[Snapshot],
    draft: Draft = ROOM,
    *,
    complete: bool = True,
    titles: tuple[str, ...] = (),
) -> tuple[list[Change], Counter[str]]:
    api = SnapshotWiki(pages, site=POE1, complete=[0] if complete else [])
    with ReleaseLog(tmp_path, "3.30.0.9.2", publish=False, site=POE1) as log:
        edits = compare_wiki(
            api,
            log,
            [draft],
            {draft.topic},
            create=True,
            titles_filter=titles,
        )
        return edits.get(draft.topic, []), log.counts[draft.topic]


@pytest.mark.shared_native("article.compare")
@pytest.mark.usefixtures("check_native_calls")
def test_room_uses_the_single_matching_id_without_rewriting_the_draft(tmp_path: Path) -> None:
    other = Snapshot(ROOM.title, 1, 5, "{{Incursion room|id=Other|tier=1}}", "now")
    text = "Introduction\n{{Incursion room|id=Work|tier=1}}\nManual"
    alternate = Snapshot(ROOM.alternatives[0], 2, 6, text, "now")
    for pages in ([alternate], [other, alternate], [alternate, other]):
        [edit], _ = compare(tmp_path, pages, titles=(alternate.title,))
        assert edit.base == alternate
        assert edit.text == text.replace("tier=1", "tier=2")
        assert edit.source == ROOM
    edits, counts = compare(tmp_path, [replace(other, text=text), alternate])
    assert not edits
    assert counts["review"] == 1


@pytest.mark.shared_native("article.compare")
@pytest.mark.usefixtures("check_native_calls")
def test_map_aliases_must_match_the_metadata_and_selected_series(tmp_path: Path) -> None:
    text = "{{Item|metadata_id=Metadata/Beach|class_id=Map|map_series=Necropolis|map_tier=5}}"
    draft = Draft(
        "maps",
        "Map:Beach (Necropolis)",
        text,
        game=1,
        internal_name="Metadata/Beach#Necropolis",
        alternatives=("Map:Beach (War for the Atlas)",),
    )
    old = Snapshot(draft.alternatives[0], 5, 6, text.replace("tier=5", "tier=4"), "now", 10016)
    [edit], _ = compare(tmp_path, [old], draft, complete=False)
    assert edit.title == old.title
    assert edit.text == text
    primary = replace(old, title=draft.title, page_id=7)
    for wrong in ("Metadata/Beach", "Necropolis"):
        other = replace(old, text=old.text.replace(wrong, "Other"))
        [edit], _ = compare(tmp_path, [primary, other], draft)
        assert edit.title == draft.title
        edits, counts = compare(tmp_path, [other], draft)
        assert not edits
        assert counts["review"] == 1
    edits, counts = compare(tmp_path, [old, primary], draft)
    assert not edits
    assert counts["review"] == 1


@pytest.mark.shared_native("article.compare")
@pytest.mark.usefixtures("check_native_calls")
def test_creation_needs_proof_that_every_candidate_title_is_absent(tmp_path: Path) -> None:
    missing = Snapshot(ROOM.title, 0, 0, "", "now")
    edits, counts = compare(tmp_path, [missing], complete=False)
    assert not edits
    assert counts["review"] == 1
    [edit], counts = compare(tmp_path, [])
    assert edit.title == ROOM.title
    assert counts["create"] == 1
    invalid = Snapshot(ROOM.alternatives[0], 2, 6, "#REDIRECT [[Gone]]", "now", redirect=True)
    edits, counts = compare(tmp_path, [invalid])
    assert not edits
    assert counts["review"] == 1


@pytest.mark.shared_native("article.compare")
@pytest.mark.usefixtures("check_native_calls")
def test_cosmetic_alternate_and_redirect_are_one_target(tmp_path: Path) -> None:
    item = Draft(
        "items",
        "Moon",
        "{{Item|metadata_id=Metadata/Skin|class_id=Skin|size_x=2}}",
        key=ItemKey("Metadata/Skin"),
        game=1,
        alternatives=("Moon Armour",),
    )
    old = Snapshot("Moon Armour", 7, 9, item.text.replace("size_x=2", "size_x=1"), "now")
    alias = Snapshot("Moon", 8, 10, "#REDIRECT [[Moon Armour]]", "now", redirect=True)
    [edit], _ = compare(tmp_path, [old, alias], item)
    assert edit.title == "Moon Armour"
    assert edit.text == item.text
    edits, counts = compare(tmp_path, [old, replace(alias, redirect=False, text=old.text)], item)
    assert not edits
    assert counts["review"] == 1


@pytest.mark.shared_native
def test_rejects_foreign_marks_before_any_lookup(native: Native | None, tmp_path: Path) -> None:
    api = SnapshotWiki([], site=POE1, complete=[0])
    with (
        ReleaseLog(tmp_path, "3.30.0.9.2", publish=False, site=POE1) as log,
        pytest.raises(ValueError, match="different wiki"),
    ):
        pytest.fail(
            str(
                compare_wiki(
                    api,
                    log,
                    [ROOM],
                    {ROOM.topic},
                    create=True,
                    selection=Selection({}, "digest", set(), POE2),
                )
            )
        )
    if native is not None:
        assert "wiki" in native.reject("article.compare_site", 1, 2, [ROOM])
