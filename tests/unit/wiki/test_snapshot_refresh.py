from typing import TYPE_CHECKING

from pypoe.wiki.api import WikiAPI
from pypoe.wiki.snapshot import import_wiki

if TYPE_CHECKING:
    from pathlib import Path

import pytest


@pytest.mark.shared_native
@pytest.mark.usefixtures("snapshot_backend")
def test_import_cache_rechecks_renamed_and_revised_pages_in_index_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    api = WikiAPI()
    api.title_limit = 2
    rows = {3: ("Three", 1), 1: ("One", 1), 4: ("Four", 1), 2: ("Two", 1)}
    calls: list[str] = []

    def request(method: str, **params: str | int) -> dict[str, object]:
        assert method == "GET"
        wanted = params.get("pageids")
        ids = list(rows)
        if isinstance(wanted, str):
            calls.append(wanted)
            ids = [int(value) for value in wanted.split("|")]
        pages: list[dict[str, object]] = []
        for pid in ids:
            title, revision = rows[pid]
            page: dict[str, object] = {
                "pageid": pid,
                "ns": 0,
                "title": title,
                "lastrevid": revision,
            }
            if wanted:
                slots = {"main": {"contentmodel": "wikitext", "content": f"{title}/{revision}"}}
                page["revisions"] = [{"revid": revision, "slots": slots}]
            pages.append(page)
        return {"query": {"pages": pages}, "curtimestamp": "now"}

    monkeypatch.setattr(api, "_request", request)
    cache = tmp_path / "pages.db"
    assert {page.page_id for page in import_wiki(api, cache, [0])} == rows.keys()
    assert calls == ["3|1", "4|2"]
    calls.clear()
    rows[3] = ("Renamed Three", 1)
    rows[1] = ("One", 2)
    del rows[2]
    rows[9] = ("Nine", 1)
    cache_hit = {page.page_id: page.text for page in import_wiki(api, cache, [0])}
    assert calls == ["3|1", "9"]
    assert cache_hit == {3: "Renamed Three/1", 1: "One/2", 4: "Four/1", 9: "Nine/1"}
