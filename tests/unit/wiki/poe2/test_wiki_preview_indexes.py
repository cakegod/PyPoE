from datetime import UTC, datetime, timedelta
lazy from pathlib import Path

import pytest

from pypoe.wiki.api import WikiAPI
from pypoe.wiki.preview_cache import PreviewCache
from pypoe.wiki.snapshot import import_wiki

from ._access import set_attribute

THREE = 3


def response(now: datetime, **values: object) -> dict[str, object]:
    return {
        "batchcomplete": True,
        "curtimestamp": now.isoformat(),
        "query": {"recentchanges": []},
        **values,
    }


@pytest.mark.parametrize(
    "extra",
    [
        {"warnings": {"bad": "incomplete"}},
        {"continue": {"rccontinue": "more"}},
        {"batchcomplete": False},
        {"query": {"recentchanges": [{"type": "log", "ns": 0}]}},
        {"query": {"recentchanges": [{"type": "edit", "ns": 6}]}},
        {"query": {}},
    ],
)
@pytest.mark.shared_native
@pytest.mark.usefixtures("snapshot_backend")
def test_preview_index_rejects_changes_or_incomplete_feed(
    tmp_path: Path, extra: dict[str, object]
) -> None:
    now = datetime.now(UTC)
    cache = PreviewCache(tmp_path / "pages.db", "Account")
    cache.store(6, now.isoformat(), {"A.png": "a" * 40})
    api = WikiAPI()

    def request(
        method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]:
        del method, upload, values
        return response(now, **extra)

    set_attribute(api, "_request", request)
    assert cache.load(api, 6) is None
    assert not cache.reused


@pytest.mark.shared_native
@pytest.mark.usefixtures("snapshot_backend")
def test_preview_file_cache_is_short_lived_account_bound_and_not_used_for_publish(
    tmp_path: Path,
) -> None:
    now = datetime.now(UTC)
    cache = PreviewCache(tmp_path / "pages.db", "Account")
    api = WikiAPI()
    api.preview_cache = cache
    api.list_limit = 1
    rows = [{"ns": 6, "title": f"File:{n}.png", "sha1": n * 40} for n in "ab"]
    responses = [
        response(now, query={"allimages": rows}),
        response(now),
        response(now, query={"allimages": rows[1:]}),
    ]
    calls: list[dict[str, str | int]] = []

    def request(
        method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]:
        del method, upload
        calls.append(dict(values))
        return responses[len(calls) - 1]

    set_attribute(api, "_request", request)
    images = api.image_index(preview=True)
    assert api.image_index(preview=True) == images
    assert cache.reused == [6]
    assert api.image_index() == {"b.png": "b" * 40}
    assert [values["list"] for values in calls] == [
        "allimages",
        "recentchanges",
        "allimages",
    ]
    assert PreviewCache(cache.path, "Other").load(api, 6) is None
    cache.store(6, (now - timedelta(hours=1)).isoformat(), images)
    assert cache.load(api, 6) is None
    assert len(calls) == THREE


@pytest.mark.shared_native
@pytest.mark.usefixtures("snapshot_backend")
def test_quiet_namespace_preview_uses_one_feed_check_and_cached_revisions(tmp_path: Path) -> None:
    now = datetime.now(UTC)
    path = tmp_path / "pages.db"
    api = WikiAPI()
    api.preview_cache = PreviewCache(path, "Account")
    api.list_limit = 1
    info = [{"title": f"Area:Map{i}", "ns": 10012, "pageid": i, "lastrevid": i} for i in [1, 2]]
    main = {"contentmodel": "wikitext", "content": "example"}
    full = [
        row | {"revisions": [{"revid": row["lastrevid"], "slots": {"main": main}}]} for row in info
    ]
    responses = [
        response(now, query={"pages": info}),
        response(now, query={"pages": full}),
        response(now),
    ]
    calls: list[dict[str, str | int]] = []

    def request(
        method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]:
        del method, upload
        calls.append(dict(values))
        return responses[len(calls) - 1]

    set_attribute(api, "_request", request)
    first = list(import_wiki(api, path, [10012], preview=True))
    assert list(import_wiki(api, path, [10012], preview=True)) == first
    assert len(calls) == THREE
    assert calls[-1]["list"] == "recentchanges"
