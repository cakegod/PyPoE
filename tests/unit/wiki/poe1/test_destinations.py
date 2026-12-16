"""Resolve alternate article titles against one captured wiki."""

from dataclasses import replace

import pytest

from PyPoE.export.draft import Draft, ItemKey
from PyPoE.wiki.api import Snapshot
from PyPoE.wiki.release.compare import compare_wiki
from PyPoE.wiki.release.log import ReleaseLog
from PyPoE.wiki.release.selection import Selection
from PyPoE.wiki.sites import POE1, POE2
from PyPoE.wiki.snapshot import SnapshotWiki

ROOM = Draft(
    "incursion",
    "Workshop",
    "{{Incursion room|id=Work|tier=2}}",
    game=1,
    internal_name="Work",
    alternatives=("Workshop (incursion room)",),
)


def compare(tmp_path, pages, draft=ROOM, *, complete=True, titles=(), selection=None):
    api = SnapshotWiki(pages, site=POE1, complete=[0] if complete else [])
    with ReleaseLog(tmp_path, "3.30.0.9.2", False, site=POE1) as log:
        edits = compare_wiki(
            api,
            log,
            [draft],
            {draft.topic},
            create=True,
            titles_filter=titles,
            selection=selection,
        )
        return edits.get(draft.topic, []), log.counts[draft.topic]


def test_room_uses_the_single_matching_id_without_rewriting_the_draft(tmp_path):
    other = Snapshot(ROOM.title, 1, 5, "{{Incursion room|id=Other|tier=1}}", "now")
    text = "Introduction\n{{Incursion room|id=Work|tier=1}}\nManual"
    alternate = Snapshot(ROOM.alternatives[0], 2, 6, text, "now")
    for pages in ([alternate], [other, alternate], [alternate, other]):
        [edit], _ = compare(tmp_path, pages, titles=(alternate.title,))
        assert edit.base == alternate
        assert edit.text == text.replace("tier=1", "tier=2")
        assert edit.source == ROOM
    edits, counts = compare(tmp_path, [replace(other, text=text), alternate])
    assert not edits and counts["review"] == 1


def test_map_aliases_must_match_the_metadata_and_selected_series(tmp_path):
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
    assert edit.title == old.title and edit.text == text
    primary = replace(old, title=draft.title, page_id=7)
    for wrong in ("Metadata/Beach", "Necropolis"):
        other = replace(old, text=old.text.replace(wrong, "Other"))
        [edit], _ = compare(tmp_path, [primary, other], draft)
        assert edit.title == draft.title
        edits, counts = compare(tmp_path, [other], draft)
        assert not edits and counts["review"] == 1
    edits, counts = compare(tmp_path, [old, primary], draft)
    assert not edits and counts["review"] == 1


def test_creation_needs_proof_that_every_candidate_title_is_absent(tmp_path):
    missing = Snapshot(ROOM.title, 0, 0, "", "now")
    edits, counts = compare(tmp_path, [missing], complete=False)
    assert not edits and counts["review"] == 1
    [edit], counts = compare(tmp_path, [])
    assert edit.title == ROOM.title and counts["create"] == 1
    invalid = Snapshot(ROOM.alternatives[0], 2, 6, "#REDIRECT [[Gone]]", "now", redirect=True)
    edits, counts = compare(tmp_path, [invalid])
    assert not edits and counts["review"] == 1


def test_cosmetic_alternate_and_redirect_are_one_target(tmp_path):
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
    assert edit.title == "Moon Armour" and edit.text == item.text
    edits, counts = compare(tmp_path, [old, replace(alias, redirect=False, text=old.text)], item)
    assert not edits and counts["review"] == 1


def test_rejects_foreign_marks_before_any_lookup(tmp_path):
    with pytest.raises(ValueError, match="different wiki"):
        compare(tmp_path, [], selection=Selection({}, "digest", set(), POE2))
