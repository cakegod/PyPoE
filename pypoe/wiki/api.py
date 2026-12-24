"""Revision-pinned MediaWiki reads and writes, scoped to one English wiki."""

import hashlib
import json
import os
import re
import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from functools import cached_property
from typing import TYPE_CHECKING, TypedDict, TypeGuard, cast
from urllib.parse import quote_plus
lazy from threading import Event

import requests

from pypoe import __version__
from pypoe.support.invalid import invalid
from pypoe.support.progress import report_progress
from pypoe.wiki.columns import is_mapping
from pypoe.wiki.sites import POE2, SITES, Site
lazy from pypoe.wiki.preview_cache import PreviewCache

if TYPE_CHECKING:
    from collections.abc import Iterable, Iterator, Mapping

API_URL = POE2.api
MAX_TITLES = 50
MAX_CAPTURE_REVISIONS = 20
MAX_CAPTURE_TITLE_BYTES = 512
MAX_CAPTURE_BYTES = 64 * 1024**2
MAX_URL_LENGTH = 6000
MAX_ATTEMPTS = 4
HTTP_OK = 200
HTTP_TOO_MANY_REQUESTS = 429
FILE_NAMESPACE = 6
SCRIPT_ERRORS = "Category:Pages with script errors"

# Per-job, not per-session: asyncio.to_thread propagates the supervising task's
# context. Stopping a preview must not cancel a later job on the same connection.
read_stop: ContextVar[Event | None] = ContextVar("wiki_read_stop", default=None)


class PageQuery(TypedDict, total=False):
    pages: list[dict[str, object]]
    normalized: list[dict[str, object]]
    redirects: list[dict[str, object]]


def _is_dict(value: object) -> TypeGuard[dict[object, object]]:
    return isinstance(value, dict)


def _is_list(value: object) -> TypeGuard[list[object]]:
    return isinstance(value, list)


def _dict(value: object, error: str = "Invalid wiki response") -> dict[str, object]:
    if not _is_dict(value):
        raise ValueError(error)
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            invalid(error)
        result[key] = item
    return result


def _dicts(value: object, error: str = "Invalid wiki response") -> list[dict[str, object]]:
    if not _is_list(value):
        raise ValueError(error)
    return [_dict(item, error) for item in value]


def _revision_fields(
    page: Mapping[str, object], error: str
) -> tuple[object, object, object, object, object]:
    revisions = page["revisions"]
    if not _is_list(revisions) or len(revisions) != 1:
        raise ValueError(error)
    revision = _dict(revisions[0], error)
    slots = _dict(revision.get("slots"), error)
    slot = _dict(slots.get("main"), error)
    return (
        page.get("pageid"),
        revision.get("revid"),
        slot.get("contentmodel"),
        slot.get("content"),
        revision.get("timestamp", ""),
    )


def _valid_revision_identity(pid: object, rev: object, page: Mapping[str, object]) -> bool:
    if type(pid) is not int or pid <= 0:
        return False
    if type(rev) is not int or rev <= 0:
        return False
    last = page.get("lastrevid", rev)
    return type(last) is int and last == rev


def _valid_revision_text(page: Mapping[str, object], text: object, model: object) -> bool:
    if not isinstance(text, str) or not isinstance(model, str) or not model:
        return False
    return page.get("contentmodel", model) == model


def _valid_page_response(response: Mapping[str, object], query: object, timestamp: object) -> bool:
    if response.get("warnings"):
        return False
    if response.get("batchcomplete") is False and "continue" not in response:
        return False
    return isinstance(timestamp, str) and bool(timestamp) and _is_dict(query)


def _is_current_image_page(
    values: Mapping[str, str | int], continuation: Mapping[str, object] | None
) -> bool:
    if values.get("prop") != "info|imageinfo" or values.get("iilimit") != 1:
        return False
    if continuation is None or set(continuation) != {"continue", "iistart"}:
        return False
    return (
        isinstance(continuation.get("continue"), str)
        and isinstance(continuation.get("iistart"), str)
        and bool(continuation.get("iistart"))
    )


def _verification_row(
    row: Mapping[str, object],
    *,
    expected: Mapping[int, str],
    timestamp: str,
    found: dict[str, Snapshot | None],
    script_errors: set[str] | None,
) -> None:
    pageid = row.get("pageid")
    title = expected.get(pageid) if type(pageid) is int else None
    if not title or row.get("title") != title or row.get("missing"):
        raise ValueError("Page moved or disappeared during verification")
    if script_errors is not None:
        _check_categories(row, script_errors)
    if row.get("revisions"):
        page = Snapshot.from_page(row, timestamp)
        if (prior := found.get(title)) and not page.same_revision(prior):
            raise ValueError(f"Conflicting saved revisions for {title}")
        found[title] = page


def _wait(delay: float) -> None:
    stop = read_stop.get()
    if stop is None:
        time.sleep(delay)
    elif stop.wait(delay):
        raise ValueError("Wiki read stopped.")


def _batches(names: list[str], limit: int = MAX_TITLES) -> Iterator[str]:
    # Some front ends discard POST bodies on anonymous queries. Keep GET URLs short.
    group: list[str] = []
    length = 0
    for name in names:
        size = len(quote_plus(name)) + 3
        if group and (len(group) == limit or length + size > MAX_URL_LENGTH):
            yield "|".join(group)
            group, length = [], 0
        group.append(name)
        length += size
    if group:
        yield "|".join(group)


class WikiRefusalError(ValueError):
    """The wiki refused an operation with a protocol-level error code."""

    code: str
    info: str

    def __init__(self, code: str, info: str) -> None:
        super().__init__(f"Wiki refused the request ({code}): {info}")
        self.code = code
        self.info = info


# Public compatibility alias for the pre-2.0 exception name.
WikiRefusal = WikiRefusalError


@dataclass(frozen=True, slots=True)
class Snapshot:
    title: str
    page_id: int
    revision: int
    text: str
    server_time: str
    namespace: int = 0
    model: str = "wikitext"
    redirect: bool = False
    modified: str = ""

    @property
    def missing(self) -> bool:
        return self.page_id == 0

    def same_revision(self, other: Snapshot) -> bool:
        """A later read may have a different server time, not different content.

        Returns:
            The computed value."""
        return (
            self.title == other.title
            and self.page_id == other.page_id
            and self.revision == other.revision
            and self.namespace == other.namespace
            and self.model == other.model
            and self.text == other.text
            and self.redirect == other.redirect
        )

    @classmethod
    def from_page(cls, page: Mapping[str, object], timestamp: str) -> Snapshot:
        title, ns = page.get("title"), page.get("ns")
        if not isinstance(title, str) or not title.strip() or type(ns) is not int:
            raise ValueError("Invalid wiki page identity")
        contentmodel = page.get("contentmodel", "wikitext")
        if not isinstance(contentmodel, str):
            invalid(f"Invalid wiki page model for {title!r}")
        if page.get("missing"):
            if page.get("revisions") or page.get("pageid"):
                raise ValueError(f"Contradictory wiki response for {title!r}")
            return cls(title, 0, 0, "", timestamp, ns, contentmodel)
        error = f"Could not read the current revision of {title!r}"
        try:
            pid, rev, model, text, modified = _revision_fields(page, error)
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(error) from exc
        if not _valid_revision_identity(pid, rev, page) or not _valid_revision_text(
            page, text, model
        ):
            raise ValueError(f"Invalid current revision of {title!r}")
        pid_value = cast("int", pid)
        rev_value = cast("int", rev)
        text_value = cast("str", text)
        model_value = cast("str", model)
        return cls(
            title,
            pid_value,
            rev_value,
            text_value,
            timestamp,
            ns,
            model_value,
            bool(page.get("redirect")),
            modified if isinstance(modified, str) else "",
        )


def _continuation(
    more: object,
    seen: set[tuple[tuple[str, str | int], ...]],
    *,
    allow_offset: bool = False,
) -> dict[str, str | int]:
    """Validate a MediaWiki continuation token and reject repeats.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    if not _is_dict(more) or not more:
        msg = "Invalid wiki continuation. Run again."
        raise ValueError(msg)
    token: dict[str, str | int] = {}
    for key, value in _dict(more, "Invalid wiki continuation. Run again.").items():
        if not (key.endswith("continue") or (allow_offset and key.endswith("offset"))):
            msg = "Invalid wiki continuation. Run again."
            raise ValueError(msg)
        if isinstance(value, str) or type(value) is int:
            token[key] = value
        else:
            msg = "Invalid wiki continuation. Run again."
            raise ValueError(msg)
    marker = tuple(sorted(token.items()))
    if marker in seen:
        msg = "Wiki pagination did not advance. Run again."
        raise ValueError(msg)
    seen.add(marker)
    return token


def page_queries(api: WikiAPI, **values: str | int) -> Iterator[tuple[PageQuery, str]]:
    """Page and index reads must not turn a truncated response into an absence.

    Yields:
        The generated values.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    more: dict[str, str | int] = {}
    seen: set[tuple[tuple[str, str | int], ...]] = set()
    while True:
        response = api.request("GET", action="query", curtimestamp=1, **values, **more)
        query, timestamp = response.get("query"), response.get("curtimestamp")
        # A namespace with no pages can legitimately omit the generator result.
        if (
            query is None
            and values.get("generator") == "allpages"
            and response.get("batchcomplete")
        ):
            empty_pages: list[dict[str, object]] = []
            query = {"pages": empty_pages}
        if not _valid_page_response(response, query, timestamp):
            msg = "Incomplete wiki page response. Run again."
            raise ValueError(msg)
        msg = "Incomplete wiki page response. Run again."
        timestamp = cast("str", timestamp)
        query_map = _dict(query, msg)
        pages = _dicts(query_map.get("pages"), msg)
        parsed: PageQuery = {"pages": pages}
        if "normalized" in query_map:
            parsed["normalized"] = _dicts(query_map["normalized"], msg)
        if "redirects" in query_map:
            parsed["redirects"] = _dicts(query_map["redirects"], msg)
        yield parsed, timestamp
        if "continue" not in response:
            return
        raw_continuation = response["continue"]
        continuation = _dict(raw_continuation) if _is_dict(raw_continuation) else None
        # MediaWiki supplies iistart for older versions of a single file.
        # Only the current version is relevant; file_states still checks that
        # every requested title was returned, including confirmed absences.
        if _is_current_image_page(values, continuation):
            return
        more = _continuation(raw_continuation, seen)


def _write_interval(user: Mapping[str, object], action: str) -> float:
    """Use the strictest applicable quota. High read limits do not imply faster writes.

    Returns:
        The computed value."""
    limits = user.get("ratelimits")
    groups = _dict(limits).get(action) if _is_dict(limits) else None
    if not groups:
        rights = user.get("rights")
        return 0.5 if isinstance(rights, list) and "noratelimit" in rights else 1.0
    if not _is_dict(groups):
        return 1.0
    interval = 0.5
    for quota_value in _dict(groups).values():
        quota = _dict(quota_value) if _is_dict(quota_value) else None
        hits = quota.get("hits") if quota is not None else None
        seconds = quota.get("seconds") if quota is not None else None
        if type(hits) is not int or hits <= 0 or type(seconds) is not int or seconds <= 0:
            interval = max(interval, 1.0)
            continue
        interval = max(interval, seconds / hits)
    return interval


def _image_links(page: Mapping[str, object]) -> Iterator[tuple[str, str]]:
    title = page.get("title")
    if not isinstance(title, str):
        invalid("Unexpected wiki image namespace")
    for image in _dicts(page.get("images", []), "Unexpected wiki image namespace"):
        image_title = image.get("title")
        if not isinstance(image_title, str) or not image_title.startswith("File:"):
            raise ValueError("Unexpected wiki image namespace")
        yield title, image_title[5:]


def require_article(title: str, page: Snapshot | None) -> Snapshot:
    if page is None or page.missing or page.namespace != 0:
        raise ValueError(f"{title!r} is not an existing main-namespace article")
    if page.model != "wikitext":
        raise ValueError(f"{title!r} is not a readable wikitext article")
    return page


def _check_categories(page: Mapping[str, object], errors: set[str]) -> None:
    msg = "Unexpected category response while checking for script errors"
    categories = _dicts(page.get("categories", []), msg)
    if not all(category.get("title") == SCRIPT_ERRORS for category in categories):
        raise ValueError(msg)
    if categories:
        title = page.get("title")
        if isinstance(title, str):
            errors.add(title)


def recheck_pages(
    api: WikiAPI, bases: list[Snapshot], *, script_errors: set[str] | None = None
) -> dict[str, Snapshot | None]:
    """Use compact IDs when long titles would split an existing-page verification.

    Returns:
        The computed value.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    titles = [p.title for p in bases]
    if (
        any(p.missing for p in bases)
        or sum(len(quote_plus(t)) + 3 for t in titles) <= MAX_URL_LENGTH
    ):
        if script_errors is not None:
            return api.snapshots(titles, script_errors=script_errors)
        return api.snapshots(titles)
    expected = {p.page_id: p.title for p in bases}
    if len(expected) != len(bases):
        raise ValueError("Duplicate page ID during verification")
    found: dict[str, Snapshot | None] = {}
    for ids in _batches(list(map(str, expected)), api.title_limit):
        for query, timestamp in page_queries(
            api,
            pageids=ids,
            prop="revisions|categories" if script_errors is not None else "revisions",
            **(
                {"clcategories": SCRIPT_ERRORS, "cllimit": 500} if script_errors is not None else {}
            ),
            rvprop="ids|content|contentmodel|timestamp",
            rvslots="main",
        ):
            for row in query.get("pages", []):
                _verification_row(
                    row,
                    expected=expected,
                    timestamp=timestamp,
                    found=found,
                    script_errors=script_errors,
                )
    if found.keys() != set(titles):
        raise ValueError("Incomplete saved revision lookup")
    return found


def _retry_delay(response: requests.Response, delay: float) -> float:
    retry = response.headers.get("Retry-After", "")
    return max(delay, int(retry)) if retry.isdecimal() else delay


def _retryable_network(*, reading: bool, attempt: int, exc: requests.RequestException) -> bool:
    if not reading or attempt >= MAX_ATTEMPTS - 1:
        return False
    return not isinstance(exc, requests.exceptions.ProxyError)


def _retryable_status(*, reading: bool, attempt: int, status: int, delay: float) -> float | None:
    if not reading or attempt >= MAX_ATTEMPTS - 1:
        return None
    if status not in {HTTP_TOO_MANY_REQUESTS, 502, 503, 504}:
        return None
    if status == HTTP_TOO_MANY_REQUESTS:
        return max(delay, 60 * (attempt + 1))
    return delay


def _only_exists(warnings: object, name: str) -> bool:
    if not _is_dict(warnings):
        return False
    values = _dict(warnings)
    exists = values.get("exists")
    return (
        set(values) == {"exists"} and isinstance(exists, str) and exists.replace("_", " ") == name
    )


def _upload_confirmed(
    response: Mapping[str, object], upload: Mapping[str, object], name: str
) -> bool:
    if upload.get("result") != "Success" or response.get("warnings") or upload.get("warnings"):
        return False
    filename = upload.get("filename", "")
    return isinstance(filename, str) and filename.replace("_", " ") == name


def _staged_key(
    response: Mapping[str, object],
    raw_staged: object,
    staged: Mapping[str, object],
    name: str,
) -> str:
    key = staged.get("filekey")
    if (
        response.get("warnings")
        or raw_staged is None
        or staged.get("result") != "Warning"
        or not _only_exists(staged.get("warnings"), name)
    ):
        warnings = staged.get("warnings")
        raise ValueError(
            f"Replacement stopped before publishing {name}. Unexpected upload warnings or missing stash key. {warnings or ''}".rstrip()
        )
    if not isinstance(key, str) or not key.strip():
        warnings = staged.get("warnings")
        raise ValueError(
            f"Replacement stopped before publishing {name}. Unexpected upload warnings or missing stash key. {warnings or ''}".rstrip()
        )
    return key


def _replacement_confirmed(
    response: Mapping[str, object], raw_result: object, result: Mapping[str, object], name: str
) -> bool:
    if response.get("warnings") or raw_result is None or result.get("result") != "Success":
        return False
    if result.get("warnings") and not _only_exists(result["warnings"], name):
        return False
    filename = result.get("filename")
    return isinstance(filename, str) and filename.replace("_", " ") == name


def _valid_login_session(account: object, csrf: object, reader: str) -> bool:
    if not isinstance(account, str) or not account:
        return False
    if not isinstance(csrf, str) or not csrf or csrf == "+\\":
        return False
    return not reader or account == reader


def _image_index_rows(result: Mapping[str, object]) -> list[dict[str, object]]:
    if result.get("warnings") or result.get("batchcomplete") is not True:
        raise ValueError("Incomplete wiki image index. Run again.")
    query = _dict(result.get("query", {}), "Incomplete wiki image index. Run again.")
    raw_rows = query.get("allimages")
    if not _is_list(raw_rows):
        raise ValueError("Incomplete wiki image index. Run again.")
    return _dicts(raw_rows, "Unexpected wiki image index entry. Run again.")


def _image_index_entry(row: Mapping[str, object], images: Mapping[str, str]) -> tuple[str, str]:
    error = "Unexpected wiki image index entry. Run again."
    if row.get("ns") != FILE_NAMESPACE:
        raise ValueError(error)
    title, digest = row.get("title"), row.get("sha1")
    if not isinstance(title, str) or not title.startswith("File:") or not title[5:]:
        raise ValueError(error)
    if title[5:] in images:
        raise ValueError(error)
    if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{40}", digest):
        raise ValueError(error)
    return title[5:], digest


def _image_index_more(
    result: Mapping[str, object],
    seen: set[str],
    continuation_seen: set[tuple[tuple[str, str | int], ...]],
) -> dict[str, str | int]:
    try:
        more = _continuation(result["continue"], continuation_seen)
    except ValueError as exc:
        raise ValueError("Invalid wiki image continuation. Run again.") from exc
    if set(more) != {"continue", "aicontinue"}:
        raise ValueError("Invalid wiki image continuation. Run again.")
    aicontinue = more.get("aicontinue")
    if not isinstance(aicontinue, str) or aicontinue in seen:
        raise ValueError("Invalid wiki image continuation. Run again.")
    seen.add(aicontinue)
    return more


class _StreamOption(TypedDict, total=False):
    stream: bool


@dataclass(slots=True)
class _SendRequest:
    api: WikiAPI
    method: str
    data: dict[str, str | int]
    upload: bytes | None
    values: dict[str, str | int]
    reading: bool
    writing: bool
    action: object
    stream: bool = False

    def attempt(self, attempt: int, delay: float) -> tuple[requests.Response | None, float]:
        if self.reading and self.method == "GET":
            pause = self.api.next_query - time.monotonic()
            if pause > 0:
                _wait(pause)
            self.api.next_query = time.monotonic() + 2.25
        if (stop := read_stop.get()) is not None and stop.is_set():
            raise ValueError("Wiki read stopped.")
        if self.writing and isinstance(self.action, str):
            interval = self.api.write_intervals.get(self.action, 1.0)
            self.api.next_write = time.monotonic() + interval
        options: _StreamOption = {"stream": True} if self.stream else {}
        try:
            response = self.api.session.request(
                self.method,
                self.api.site.api,
                params=self.data if self.method == "GET" else None,
                data=self.data if self.method == "POST" else None,
                timeout=(10, 60),
                allow_redirects=False,
                **options,
                files={"file": (str(self.values["filename"]), self.upload, "image/png")}
                if self.upload is not None
                else None,
            )
        except requests.RequestException as exc:
            if not _retryable_network(reading=self.reading, attempt=attempt, exc=exc):
                raise ValueError(
                    f"Could not reach {self.api.site.label}. No edit will be retried automatically."
                ) from exc
            _wait(delay)
            return None, delay
        delay = _retry_delay(response, delay)
        if response.status_code != HTTP_OK:
            if self.stream:
                response.close()
            retry_delay = _retryable_status(
                reading=self.reading, attempt=attempt, status=response.status_code, delay=delay
            )
            if retry_delay is None:
                raise ValueError(f"{self.api.site.label} returned HTTP {response.status_code}")
            _wait(retry_delay)
            return None, retry_delay
        return response, delay

    def handle_error(self, error_value: object, attempt: int, delay: float) -> None:
        response_error = f"{self.api.site.label} returned an unexpected response"
        error = _dict(error_value, response_error)
        code = error.get("code")
        if not isinstance(code, str):
            invalid(response_error)
        if self.writing and isinstance(self.action, str) and code == "ratelimited":
            intervals = self.api.write_intervals
            intervals[self.action] = max(1.0, intervals.get(self.action, 1.0) * 2)
            delay = max(delay, intervals[self.action])
            self.api.next_write = time.monotonic() + delay
        # A replacement authorizes a particular existing version. Even a
        # definite refusal needs a fresh file check before trying again.
        replacing = self.action == "upload" and ("filekey" in self.values or "stash" in self.values)
        if (
            replacing
            or attempt == MAX_ATTEMPTS - 1
            or code not in {"maxlag", "ratelimited", "readonly"}
        ):
            info = error.get("info", "")
            raise WikiRefusalError(code, info if isinstance(info, str) else "")
        _wait(delay)


@dataclass(slots=True)
class _SnapshotBatch:
    images: set[tuple[str, str]] | None
    script_errors: set[str] | None
    pages: dict[str, Snapshot] = field(default_factory=dict)
    partial: list[Mapping[str, object]] = field(default_factory=list)
    invalid: set[str] = field(default_factory=set)
    normal: dict[str, str] = field(default_factory=dict)
    redirects: dict[str, str] = field(default_factory=dict)

    def add_row(self, row: Mapping[str, object], timestamp: str) -> None:
        title = row.get("title")
        if not isinstance(title, str) or not title:
            raise ValueError("Invalid wiki response title")
        if self.images is not None:
            self.images.update(_image_links(row))
        if self.script_errors is not None:
            _check_categories(row, self.script_errors)
        if row.get("invalid"):
            if title in self.pages or row.get("revisions") or row.get("pageid"):
                raise ValueError(f"Contradictory wiki response for {title!r}")
            self.invalid.add(title)
        elif row.get("missing") or row.get("revisions"):
            page = Snapshot.from_page(row, timestamp)
            if title in self.invalid or not self.pages.setdefault(title, page).same_revision(page):
                raise ValueError(f"Contradictory wiki response for {title!r}")
        else:
            self.partial.append(row)

    def add_links(self, key: str, query: Mapping[str, object]) -> None:
        mapping = self.normal if key == "normalized" else self.redirects
        links = _dicts(query.get(key, []), f"Invalid wiki {key} list")
        for link in links:
            source, target = link.get("from"), link.get("to")
            if (
                not isinstance(source, str)
                or not source
                or not isinstance(target, str)
                or not target
            ):
                raise ValueError(f"Invalid wiki {key} entry")
            if mapping.setdefault(source, target) != target:
                raise ValueError(f"Conflicting wiki target for {source!r}")

    def validate(self) -> None:
        for row in self.partial:
            row_title = row.get("title")
            page = self.pages.get(row_title) if isinstance(row_title, str) else None
            if (
                not page
                or row.get("pageid", page.page_id) != page.page_id
                or row.get("ns", page.namespace) != page.namespace
                or row.get("lastrevid", page.revision) != page.revision
            ):
                raise ValueError(f"Conflicting wiki page information for {row_title!r}")

    def resolve(self, name: str) -> tuple[str, Snapshot | None]:
        title = self.normal.get(name, name)
        seen: set[str] = set()
        while title in self.redirects and title not in seen:
            seen.add(title)
            title = self.redirects[title]
        page = self.pages.get(title)
        if page is None and title not in seen and title not in self.invalid:
            raise ValueError(f"Incomplete wiki response for {name!r}")
        return title, None if title in seen or (seen and page and page.missing) else page


def _snapshot_parameters(
    *, images: bool, script_errors: bool, list_limit: int
) -> dict[str, str | int]:
    prop = "revisions" + ("|images" if images else "") + ("|categories" if script_errors else "")
    params: dict[str, str | int] = {
        "redirects": 1,
        "prop": prop,
        "rvprop": "ids|content|contentmodel|timestamp",
        "rvslots": "main",
    }
    if images:
        params["imlimit"] = list_limit
    if script_errors:
        params["clcategories"] = SCRIPT_ERRORS
        params["cllimit"] = 500
    return params


def _capture_title(title: str) -> bool:
    return (
        bool(title)
        and len(title.encode("utf-8")) <= MAX_CAPTURE_TITLE_BYTES
        and title == title.strip()
        and not re.search(r"[\x00-\x1f\x7f#<>\[\]{}|_]", title)
    )


def _read_capture(response: requests.Response) -> bytes:
    with response:
        raw = bytearray()
        for chunk in response.iter_content(chunk_size=65536):
            if (stop := read_stop.get()) is not None and stop.is_set():
                raise ValueError("Wiki read stopped.")
            if len(chunk) > MAX_CAPTURE_BYTES - len(raw):
                raise ValueError("Raw revision response exceeds byte limit")
            raw.extend(chunk)
        return bytes(raw)


class WikiAPI:
    preview_cache: PreviewCache | None = None
    site: Site = POE2
    session: requests.Session
    next_query: float
    next_write: float
    _reader: str
    account: str
    csrf: str
    title_limit: int
    list_limit: int
    write_intervals: dict[str, float]

    def __init__(self, game: int = 2) -> None:
        self.site = SITES[game]
        self.session = requests.Session()
        self.session.headers["User-Agent"] = "PyPoE wiki updater (https://github.com/cakegod/PyPoE)"
        self.next_query = 0.0
        self.next_write = 0.0
        self._reset_login()

    @cached_property
    def request_stats(self) -> dict[str, int]:
        return {"reads": 0, "edits": 0, "uploads": 0, "auth": 0, "elapsed_ms": 0}

    @property
    def reader_name(self) -> str:
        """The canonical account asserted on each authenticated query."""
        return self._reader

    def _reset_login(self) -> None:
        self.account = self.csrf = self._reader = ""
        self.title_limit = MAX_TITLES
        self.list_limit = 500
        self.write_intervals = {"edit": 1.0, "upload": 1.0}

    def request(
        self, method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]:
        """Perform one rate-limited API request.

        Returns:
            The computed value."""
        if upload is None:
            return self._request(method, **values)
        return self._request(method, upload, **values)

    def _request(
        self, method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]:
        # Count logical calls in the caller, including time queued in the TUI.
        action = values.get("action", method)
        if action in {"login", "clientlogin"} or values.get("meta") in {
            "tokens",
            "tokens|userinfo",
            "userinfo",
        }:
            kind = "auth"
        elif action in {"edit", "upload"}:
            kind = "edits" if action == "edit" else "uploads"
        else:
            kind = "reads"
        self.request_stats[kind] += 1
        start = time.perf_counter()
        try:
            return self._send(method, upload, **values)
        finally:
            self.request_stats["elapsed_ms"] += round((time.perf_counter() - start) * 1000)

    def _send(
        self, method: str, upload: bytes | None = None, /, **values: str | int
    ) -> dict[str, object]:
        data: dict[str, str | int] = {"format": "json", "formatversion": "2", "maxlag": 5, **values}
        reading = data.get("action") in {"query", "parse", "expandtemplates", "cargoquery"}
        if reading and self._reader:
            data.update({"assert": "user", "assertuser": self._reader})
        action = data.get("action")
        # The TUI owns this transport across jobs. Pace once here, not again
        # in the CLI child, and account for time spent waiting on the network.
        writing = method == "POST" and action in self.write_intervals
        if writing and (pause := self.next_write - time.monotonic()) > 0:
            _wait(pause)
        request = _SendRequest(self, method, data, upload, values, reading, writing, action)
        for attempt in range(MAX_ATTEMPTS):
            delay: float = float(5 << attempt)
            response, delay = request.attempt(attempt, delay)
            if response is None:
                continue
            try:
                raw_result: object = cast("object", response.json())
            except ValueError as exc:
                raise ValueError(f"{self.site.label} returned an unreadable response") from exc
            result = _dict(raw_result, f"{self.site.label} returned an unexpected response")
            error_value = result.get("error")
            if not error_value:
                return result
            request.handle_error(error_value, attempt, delay)
        raise AssertionError("unreachable")

    def _raw_capture_request(self, values: dict[str, str | int], selector: str) -> _SendRequest:
        selected = values.get(selector)
        if not isinstance(selected, str):
            invalid("Expected exact capture targets")
        keys = selected.split("|")
        if not 1 <= len(keys) <= MAX_CAPTURE_REVISIONS or len(keys) != len(set(keys)):
            raise ValueError("Invalid capture target count")
        if selector == "titles":
            if any(not _capture_title(key) for key in keys):
                raise ValueError("Invalid exact capture title")
        elif any(not re.fullmatch(r"[1-9][0-9]{0,18}", key) for key in keys):
            raise ValueError("Invalid revision IDs")
        expected: dict[str, str | int] = {
            "action": "query",
            "prop": "info|revisions",
            selector: selected,
            "rvprop": "ids|content|contentmodel|timestamp",
            "rvslots": "main",
            "curtimestamp": 1,
            "format": "json",
            "formatversion": "2",
            "maxlag": 5,
        }
        error = "Raw capture requires an anonymous fixed-site exact revision request"
        if values != expected or self.site != POE2 or self._reader or self.account:
            raise ValueError(error)
        if (
            self.session.auth is not None
            or self.session.cookies
            or self.session.trust_env
            or any(key.lower() in {"authorization", "cookie"} for key in self.session.headers)
        ):
            raise ValueError(error)
        return _SendRequest(
            self,
            "GET",
            expected,
            None,
            expected,
            reading=True,
            writing=False,
            action="query",
            stream=True,
        )

    def capture_revision_bytes(self, values: dict[str, str | int]) -> bytes:
        """Anonymous exact-revision GET preserving bounded response bytes.

        Returns:
            Unmodified response body bytes.

        """
        return self._capture_bytes(values, "revids")

    def capture_dependency_bytes(self, values: dict[str, str | int]) -> bytes:
        """Anonymous exact title/pageid GET preserving bounded response bytes.

        Returns:
            Unmodified response body bytes.
        """
        selector = "titles" if "titles" in values else "pageids"
        return self._capture_bytes(values, selector)

    def _capture_bytes(self, values: dict[str, str | int], selector: str) -> bytes:
        request = self._raw_capture_request(values, selector)
        for attempt in range(MAX_ATTEMPTS):
            delay = float(5 << attempt)
            try:
                response, delay = request.attempt(attempt, delay)
                if response is None:
                    continue
                body = _read_capture(response)
            except requests.RequestException as exc:
                if not _retryable_network(reading=True, attempt=attempt, exc=exc):
                    raise ValueError("Could not capture exact wiki revision bytes") from exc
                _wait(delay)
                continue
            finally:
                # Prevent a response's Set-Cookie from authorizing a later request.
                self.session.cookies.clear()
            result = _dict(cast("object", json.loads(body)), "Invalid revision capture")
            error = result.get("error")
            if not error:
                return body
            request.handle_error(error, attempt, delay)
        raise AssertionError("unreachable")

    def snapshots(
        self,
        titles: Iterable[str],
        *,
        images: set[tuple[str, str]] | None = None,
        script_errors: set[str] | None = None,
    ) -> dict[str, Snapshot | None]:
        """Resolve normalization and redirects by name, never by API result order.

        Missing, directly requested titles have page_id zero. Invalid targets, redirect
        loops and redirects to missing pages cannot be created through an alias.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        names = list(dict.fromkeys(titles))
        if any(not t.strip() or any(ch in t for ch in "|#\r\n") for t in names):
            raise ValueError("Enter one wiki page title per argument")
        found: dict[str, Snapshot | None] = {}
        # A single request has no intermediate progress. Keep the caller's
        # stage and global counter instead of resetting it to 0/N for each group.
        batches = list(_batches(names, self.title_limit))
        params = _snapshot_parameters(
            images=images is not None,
            script_errors=script_errors is not None,
            list_limit=self.list_limit,
        )
        for titles_encoded in batches:
            if len(batches) > 1:
                report_progress("Reading revisions", len(found), len(names), "pages")
            batch = _SnapshotBatch(images, script_errors)
            for query, timestamp in page_queries(self, titles=titles_encoded, **params):
                for row in query.get("pages", []):
                    batch.add_row(row, timestamp)
                batch.add_links("normalized", query)
                batch.add_links("redirects", query)
            # A continuation may repeat only the title or page metadata. It
            # cannot change the identity returned with the actual revision.
            batch.validate()
            targets: set[str] = set()
            for name in titles_encoded.split("|"):
                title, value = batch.resolve(name)
                targets.add(title)
                found[name] = value
            if batch.pages.keys() - targets:
                raise ValueError("Unexpected wiki page in the title lookup")
        if len(batches) > 1:
            report_progress("Reading revisions", len(found), len(names), "pages")
        return found

    def snapshot(self, title: str) -> Snapshot:
        return require_article(title, self.snapshots([title])[title])

    def linked_images(self, pages: Iterable[Snapshot]) -> Iterator[tuple[str, str]]:
        """Include images transcluded by templates, even on unsupported article types.

        Yields:
            The generated values.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        targets = {str(p.page_id): p.title for p in pages if not p.missing}
        for ids in _batches(list(targets), self.title_limit):
            for query, _ in page_queries(self, pageids=ids, prop="images", imlimit=self.list_limit):
                for page in query.get("pages", []):
                    title = page.get("title")
                    if (
                        targets.get(str(page.get("pageid"))) != title
                        or not isinstance(title, str)
                        or not title
                    ):
                        raise ValueError("Article changed during file lookup")
                    yield from _image_links(page)

    def file_states(
        self, names: Iterable[str], *, urls: dict[str, str] | None = None
    ) -> dict[str, str | None]:
        """Return SHA-1, '' for reserved names, or None only for confirmed absence.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        titles = list(dict.fromkeys("File:" + name for name in names))
        result: dict[str, str | None] = {}
        for batch in _batches(titles, self.title_limit):
            requested = set(batch.split("|"))
            for query, _ in page_queries(
                self,
                titles=batch,
                prop="info|imageinfo",
                iiprop="sha1|url" if urls is not None else "sha1",
                iilimit=1,
            ):
                for row in query.get("pages", []):
                    title = row.get("title")
                    if (
                        not isinstance(title, str)
                        or row.get("ns") != FILE_NAMESPACE
                        or title not in requested
                        or row.get("invalid")
                    ):
                        raise ValueError(f"Unexpected file title: {title!r}")
                    requested.remove(title)
                    digest: str | None = ""
                    raw_info = row.get("imageinfo")
                    if raw_info and not row.get("redirect"):
                        info = _dicts(raw_info, f"Invalid image metadata for {title}")
                        first = info[0]
                        raw_digest = first.get("sha1", "")
                        if not isinstance(raw_digest, str):
                            raise ValueError(f"Invalid image metadata for {title}")
                        digest = raw_digest
                        if urls is not None and isinstance(url := first.get("url"), str):
                            urls[title[5:]] = url
                    elif (
                        row.get("missing") is True
                        and not row.get("imagerepository")
                        and "pageid" not in row
                        and "imageinfo" not in row
                        and not row.get("redirect")
                    ):
                        digest = None
                    result[title[5:]] = digest
            if requested:
                raise ValueError("Incomplete wiki file lookup")
        return result

    def image_bytes(self, url: str, expected: str) -> bytes:
        """Fetch only the bounded, same-site original pinned by the file lookup.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        if not url.startswith(self.site.origin + "/images/"):
            msg = "No trusted wiki image URL"
            raise ValueError(msg)
        data = bytearray()
        if (pause := self.next_query - time.monotonic()) > 0:
            _wait(pause)
        if (stop := read_stop.get()) is not None and stop.is_set():
            msg = "Wiki read stopped."
            raise ValueError(msg)
        self.next_query = time.monotonic() + 2.25
        self.request_stats["images"] = self.request_stats.get("images", 0) + 1
        try:
            self._stream_image(url, data)
        except requests.RequestException as exc:
            raise ValueError("Wiki image download failed") from exc
        if hashlib.sha1(data, usedforsecurity=False).hexdigest() != expected:
            msg = "Wiki image changed during comparison"
            raise ValueError(msg)
        return bytes(data)

    def _stream_image(self, url: str, data: bytearray) -> None:
        with self.session.get(
            url,
            timeout=(10, 20),
            allow_redirects=False,
            stream=True,
            headers={"Accept": "image/png", "Cache-Control": "no-transform"},
        ) as response:
            if response.status_code == HTTP_TOO_MANY_REQUESTS:
                retry = response.headers.get("Retry-After", "")
                wait = max(60, int(retry)) if retry.isdecimal() else 60
                self.next_query = time.monotonic() + wait
                raise WikiRefusalError("ratelimited", "Image requests paused. Try again later.")
            if response.status_code != HTTP_OK:
                raise ValueError("Wiki image download failed")
            for block in response.iter_content(64 * 1024):
                if len(data) + len(block) > 16 * 1024 * 1024:
                    raise ValueError("Wiki image too large for comparison")
                data.extend(block)

    def image_index(self, *, preview: bool = False) -> dict[str, str]:
        """Current local files by display name, for one artwork check.

        Returns:
            The computed value."""
        if preview and self.preview_cache and (cached := self.preview_cache.load(self, 6)):
            cached_data, _ = cached
            if is_mapping(cached_data):
                return {key: value for key, value in cached_data.items() if isinstance(value, str)}
        images: dict[str, str] = {}
        timestamp: str | None = None
        more: dict[str, str | int] = {}
        seen: set[str] = set()
        continuation_seen: set[tuple[tuple[str, str | int], ...]] = set()
        while True:
            report_progress("Indexing wiki artwork", len(images), unit="files")
            result = self._request(
                "GET",
                action="query",
                list="allimages",
                curtimestamp=1,
                aiprop="sha1",
                ailimit=self.list_limit,
                **more,
            )
            if not more:
                raw_timestamp = result.get("curtimestamp")
                timestamp = raw_timestamp if isinstance(raw_timestamp, str) else None
            for row in _image_index_rows(result):
                key, digest = _image_index_entry(row, images)
                images[key] = digest
            if "continue" not in result:
                if preview and self.preview_cache and timestamp and len(images) > self.list_limit:
                    self.preview_cache.store(6, timestamp, images)
                return images
            more = _image_index_more(result, seen, continuation_seen)

    def image_for_sha1(self, digest: str) -> str | None:
        """Find one current local wiki image with these exact bytes, independent of title.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        result = self._request(
            "GET", action="query", list="allimages", aisha1=digest, aiprop="sha1", ailimit=1
        )
        query = _dict(result.get("query", {}), "Cannot confirm wiki image checksum lookup")
        raw_rows = query.get("allimages")
        if result.get("warnings") or not _is_list(raw_rows):
            raise ValueError("Cannot confirm wiki image checksum lookup")
        rows = _dicts(raw_rows, "Unexpected wiki image checksum result")
        if not rows:
            if "continue" in result:
                raise ValueError("Incomplete wiki image checksum lookup")
            return None
        row = rows[0]
        title = row.get("title")
        if (
            row.get("ns") != FILE_NAMESPACE
            or not isinstance(title, str)
            or not title.startswith("File:")
            or row.get("sha1") != digest
        ):
            raise ValueError("Unexpected wiki image checksum result")
        return title[5:]

    def upload_png(self, name: str, data: bytes, build: str) -> None:
        if not self.account or not self.csrf:
            raise ValueError("Log in before uploading")
        # Never pass ignorewarnings, even for an apparently missing name: the file
        # might have appeared after preflight or exist under a different title.
        response = self._request(
            "POST",
            data,
            action="upload",
            filename=name,
            comment=f"PyPoE {__version__}: client artwork (PoE {self.site.game} build {build})",
            text="== Licensing ==\n{{Copyright Grinding Gear Games}}",
            token=self.csrf,
            assertuser=self.account,
            **{"assert": "user"},
        )
        raw_upload = response.get("upload", {})
        upload = _dict(raw_upload) if _is_dict(raw_upload) else {}
        if not _upload_confirmed(response, upload, name):
            raise ValueError(
                f"Upload not confirmed for {name}: {upload.get('warnings', upload.get('result'))}. Inspect the wiki before retrying."
            )

    def replace_png(self, name: str, data: bytes, build: str, expected: str) -> None:
        """Publish only the stashed file for an explicitly reviewed replacement.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        from pypoe.wiki.images import file_name

        if not self.account or not self.csrf:
            raise ValueError("Log in before replacing an image.")
        digest = hashlib.sha1(data, usedforsecurity=False).hexdigest()
        if (
            file_name(name) != name
            or not name.endswith(".png")
            or not re.fullmatch(r"[a-f0-9]{40}", expected)
            or digest == expected
        ):
            raise ValueError("Expected a different version of an existing PNG.")

        params = {
            "action": "upload",
            "filename": name,
            "token": self.csrf,
            "assert": "user",
            "assertuser": self.account,
        }
        # Stash first. A normal upload could create a missing file before we
        # see the warnings. Acknowledge only 'exists' for this exact filename.
        response = self._request("POST", data, stash=1, **params)
        raw_staged = response.get("upload")
        staged = _dict(raw_staged) if _is_dict(raw_staged) else {}
        key = _staged_key(response, raw_staged, staged, name)
        if self.file_states([name]).get(name) != expected:
            raise ValueError(f"File:{name} changed. Compare again before replacing it.")
        # Omit text to preserve the existing file description and licensing.
        response = self._request(
            "POST",
            filekey=key,
            ignorewarnings=1,
            comment=f"PyPoE {__version__}: update client artwork (PoE {self.site.game} build {build})",
            **params,
        )
        raw_result = response.get("upload")
        result = _dict(raw_result) if _is_dict(raw_result) else {}
        if not _replacement_confirmed(response, raw_result, result, name):
            raise ValueError(
                f"Replacement not confirmed for {name}. Inspect the wiki before retrying."
            )
        # MediaWiki has no conditional overwrite for files. Verify the final
        # hash so a changed or missing upload is never reported as confirmed.
        if self.file_states([name]).get(name) != digest:
            raise ValueError(
                f"Replacement not confirmed for {name}: final file hash differs. Inspect the wiki."
            )

    def listings(self, kind: str, **values: str | int) -> Iterator[dict[str, object]]:
        """Follow both MediaWiki continuation keys, including empty intermediate pages.

        Yields:
            The generated values.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        more: dict[str, str | int] = {}
        seen: set[tuple[tuple[str, str | int], ...]] = set()
        while True:
            result = self._request("GET", action="query", list=kind, **values, **more)
            raw_query = result.get("query")
            if "warnings" in result or not _is_dict(raw_query):
                raise ValueError("Incomplete wiki listing response. Run again.")
            query = _dict(raw_query)
            if kind not in query:
                raise ValueError("Incomplete wiki listing response. Run again.")
            raw_listing = query[kind]
            if kind == "querypage":
                if not _is_dict(raw_listing):
                    raise ValueError("Incomplete wiki listing response. Run again.")
                raw_listing = _dict(raw_listing).get("results")
            if not _is_list(raw_listing):
                raise ValueError("Incomplete wiki listing response. Run again.")
            yield from _dicts(raw_listing, "Incomplete wiki listing response. Run again.")
            if "continue" not in result:
                return
            more = _continuation(result["continue"], seen, allow_offset=True)

    def _authenticate(self, username: str, password: str) -> None:
        self._reset_login()
        token_query = _dict(
            self._request("GET", action="query", meta="tokens", type="login").get("query")
        )
        tokens = _dict(token_query.get("tokens"))
        logintoken = tokens.get("logintoken")
        if not isinstance(logintoken, str):
            invalid("Bot login failed. Check the Bot Password login name and credential.")
        raw_login = self._request(
            "POST",
            action="login",
            lgname=username,
            lgpassword=password,
            lgtoken=logintoken,
        ).get("login")
        login = _dict(raw_login) if _is_dict(raw_login) else {}
        if login.get("result") != "Success":
            raise ValueError("Bot login failed. Check the Bot Password login name and credential.")

    def login_reader(self, username: str, password: str) -> frozenset[str]:
        """Use higher read limits only when the Bot Password session grants them.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        self._authenticate(username, password)
        result = self._request(
            "GET", action="query", meta="userinfo", uiprop="rights", **{"assert": "user"}
        )
        query = _dict(result.get("query"))
        user = _dict(query.get("userinfo"))
        name = user.get("name")
        if not isinstance(name, str) or not name:
            raise ValueError("Could not verify the signed-in wiki account.")
        raw_rights = user.get("rights")
        if not _is_list(raw_rights):
            raise ValueError("Could not verify the signed-in wiki account.")
        rights_values: set[str] = set()
        for right in raw_rights:
            if isinstance(right, str):
                rights_values.add(right)
        rights = frozenset(rights_values)
        self._reader = name
        if "apihighlimits" in rights:
            self.title_limit = 500
            self.list_limit = 5000
        return rights

    def login(self, username: str, password: str) -> None:
        self._authenticate(username, password)
        self.enable_edits()

    def enable_edits(self) -> None:
        """Obtain the edit token only once the preflight permits a write.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        result = self._request(
            "GET",
            action="query",
            meta="tokens|userinfo",
            uiprop="rights|ratelimits",
            **{"assert": "user"},
        )
        query = _dict(result.get("query"))
        userinfo = _dict(query.get("userinfo"))
        tokens = _dict(query.get("tokens"))
        account, csrf = userinfo.get("name"), tokens.get("csrftoken")
        if not _valid_login_session(account, csrf, self._reader):
            raise ValueError("Could not establish an authenticated wiki session")
        self.account, self.csrf = cast("str", account), cast("str", csrf)
        self.write_intervals = {
            action: _write_interval(userinfo, action) for action in ("edit", "upload")
        }

    def save(
        self,
        base: Snapshot,
        text: str,
        build: str,
        *,
        summary: str = "update reviewed item data",
        bot: bool = False,
    ) -> int | None:
        if not self.account or not self.csrf:
            raise ValueError("Log in before publishing")
        target: dict[str, str | int] = (
            {"title": base.title, "createonly": 1, "contentmodel": base.model}
            if base.missing
            else {"pageid": base.page_id, "baserevid": base.revision, "nocreate": 1}
        )
        if bot:
            target["bot"] = 1
        result = self._request(
            "POST",
            action="edit",
            text=text,
            summary=f"PyPoE {__version__} ExporterBot (PoE {self.site.game} build {build}): {summary}",
            starttimestamp=base.server_time,
            maxlag=5,
            token=self.csrf,
            assertuser=self.account,
            **{"assert": "user"},
            **target,
        )
        raw_edit = result.get("edit", {})
        edit = _dict(raw_edit) if _is_dict(raw_edit) else {}
        if edit.get("result") != "Success":
            raise ValueError(
                f"Could not confirm the edit to {base.title}. Check the wiki before retrying."
            )
        newrevid = edit.get("newrevid")
        return newrevid if type(newrevid) is int else None


def sign_in_reader(api: WikiAPI) -> None:
    """Only an explicit --login-reader may use these credentials.

    Raises:
        ValueError: Raised for invalid or unsupported input."""
    prefix = api.site.env
    user = os.getenv(prefix + "_READ_USER")
    password = os.getenv(prefix + "_READ_PASSWORD")
    if not user or not password:
        raise ValueError(
            f"Set {prefix}_READ_USER and {prefix}_READ_PASSWORD for an authenticated read."
        )
    report_progress("Signing in to read wiki pages")
    try:
        rights = api.login_reader(user, password)
        del rights
    except (ValueError, KeyError) as exc:
        raise ValueError("Reader login failed. Check the Bot Password and connection.") from exc
