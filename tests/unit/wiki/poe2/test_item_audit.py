"""Tests for base-item completeness and identity invariants."""

from types import SimpleNamespace

from PyPoE.export.draft import Draft, ItemKey
from PyPoE.wiki.poe2.item_audit import audit_base_items


class Row(dict):
    def __init__(self, *args, rowid=0, **kwargs):
        super().__init__(*args, **kwargs)
        self.rowid = rowid


class Table(list):
    def __init__(self, rows=(), *, indexes=None):
        super().__init__(rows)
        self._indexes = indexes or {}

    @property
    def index(self):
        return self._indexes

    def ensure_index(self, column):
        self._indexes.setdefault(column, {})


def row(name, path, item_class, *, rowid=0):
    return Row(
        {
            "Name": name,
            "Id": "Metadata/Items/Test/" + path,
            "ItemClass": {"Id": item_class},
            "Width": 1,
            "Height": 1,
            "FlavourText": None,
            "DropLevel": 1,
            "InheritsFrom": "Metadata/Items/Test/Base",
            "TagsKeys": [],
            "Implicit_Mods": [],
            "ModDomain": 1,
        },
        rowid=rowid,
    )


def draft(name, path, item_class, *, hold=""):
    metadata = "Metadata/Items/Test/" + path
    text = (
        "{{Item|name="
        + name
        + "|class_id="
        + item_class
        + "|metadata_id="
        + metadata
        + "}}"
    )
    return Draft("items", name, text, ItemKey(metadata), hold=hold)


def context(rows, *, tables=None, definitions=None):
    rr = {"BaseItemTypes.dat64": Table(rows)}
    rr.update(tables or {})
    return SimpleNamespace(rr=rr, it=definitions or {})


def issue_codes(audit):
    return [issue.code for issue in audit.issues]


def test_clean_item_export_has_full_accounting():
    item = row("Test Ring", "Ring", "Ring")
    audit = audit_base_items(
        context([item]), [draft("Test Ring", "Ring", "Ring")], []
    )
    assert audit.clean
    assert (audit.total_rows, audit.visible_rows, audit.drafts, audit.skipped) == (
        1,
        1,
        1,
        0,
    )
    assert audit.as_dict()["clean"] is True
    assert issue_codes(audit) == []


def test_visible_row_without_draft_or_skip_is_reported():
    item = row("Missing Draft", "Missing", "Ring")
    audit = audit_base_items(context([item]), [], [])
    assert not audit.clean
    assert issue_codes(audit) == ["unaccounted_row"]


def test_skipped_row_and_source_contract_are_deduplicated():
    item = row("Quest Key", "QuestKey", "QuestItem")
    metadata = item["Id"]
    ctx = context(
        [item],
        tables={"QuestItems.dat64": Table(indexes={"BaseItemType": {}})},
    )
    audit = audit_base_items(
        ctx,
        [],
        [("items", "Quest Key", f"No matching QuestItems.dat64 record for {metadata}")],
    )
    assert issue_codes(audit) == ["missing_join"]
    assert audit.issues[0].metadata_id == metadata
    assert "QuestItems.dat64" in audit.issues[0].detail


def test_duplicate_identity_and_page_title_are_reported():
    first = row("Same Name", "A", "Ring", rowid=0)
    second = row("Same Name", "A", "Ring", rowid=1)
    ctx = context([first, second])
    audit = audit_base_items(
        ctx,
        [draft("Same Name", "A", "Ring")],
        [("items", "Same Name", "No matching CurrencyItems.dat64 record for " + first["Id"])],
    )
    assert "duplicate_source_identity" in issue_codes(audit)
    # The single matching metadata ID covers both rows; the duplicate source ID
    # remains a separate invariant failure.
    assert audit.issues[0].code == "duplicate_source_identity"


def test_duplicate_page_title_is_reported_for_automatic_drafts():
    first = row("First", "A", "Ring", rowid=0)
    second = row("Second", "B", "Ring", rowid=1)
    d1 = draft("First", "A", "Ring")
    d2 = draft("Second", "B", "Ring")
    d2 = Draft("items", "First", d2.text, d2.key)
    audit = audit_base_items(context([first, second]), [d1, d2], [])
    assert "duplicate_page_title" in issue_codes(audit)


def test_quest_component_on_stackable_currency_is_flagged():
    item = row("Sanguar Resin", "LowQuest", "StackableCurrency")
    metadata = item["Id"]
    ctx = context(
        [item],
        tables={"CurrencyItems.dat64": Table(indexes={"BaseItemType": {0: [object()]}})},
        definitions={
            metadata + ".it": {
                "Base": {"tag": {"quest_item": True}},
                "Quest": {"grant_flag": "Held", "remove_flag": "Used"},
            }
        },
    )
    audit = audit_base_items(
        ctx, [draft("Sanguar Resin", "LowQuest", "StackableCurrency")], []
    )
    assert issue_codes(audit) == ["quest_component_on_currency"]
    assert audit.issues[0].metadata_id == metadata


def test_optional_currency_section_skips_currency_join_requirement():
    item = row("Local Key", "LocalKey", "InstanceLocalItem")
    metadata = item["Id"]
    ctx = context(
        [item],
        tables={"CurrencyItems.dat64": Table(indexes={"BaseItemType": {}})},
        definitions={metadata + ".it": {"Base": {}, "Quest": {}}},
    )
    audit = audit_base_items(
        ctx, [draft("Local Key", "LocalKey", "InstanceLocalItem")], []
    )
    assert audit.clean


def test_missing_attribute_and_held_draft_are_structured_findings():
    weapon = row("Test Bow", "Bow", "Bow")
    ctx = context(
        [weapon],
        tables={"AttributeRequirements.dat64": Table(indexes={"BaseItemType": {}})},
    )
    audit = audit_base_items(
        ctx,
        [draft("Test Bow", "Bow", "Bow", hold="No explicit charm-slot implicit")],
        [],
    )
    codes = issue_codes(audit)
    assert "missing_join" in codes
    assert "missing_implicit_evidence" in codes
    detail = next(issue.detail for issue in audit.issues if issue.code == "missing_join")
    assert detail == "No matching AttributeRequirements.dat64 record"


def test_blank_name_and_unknown_draft_identity_are_reported():
    named = row("Named", "Named", "Ring")
    unnamed = row("", "Unnamed", "Ring", rowid=1)
    ctx = context([named, unnamed])
    audit = audit_base_items(
        ctx,
        [
            draft("Named", "Named", "Ring"),
            draft("Other", "Unknown", "Ring"),
        ],
        [("items", "Metadata/Items/Test/Unnamed", "The client has no item name")],
    )
    codes = issue_codes(audit)
    assert "blank_name" in codes
    assert "unknown_draft_identity" in codes
