"""Revision-pinned MediaWiki reads and writes, scoped to one English wiki."""

import hashlib
import os
import re
import time
from collections.abc import Iterable, Iterator, Mapping
from contextvars import ContextVar
from dataclasses import dataclass
from functools import cached_property
from threading import Event
from typing import TypedDict, TypeGuard, cast
from urllib.parse import quote_plus

import requests

from PyPoE import __version__
from PyPoE.support.progress import report_progress
from PyPoE.wiki.preview_cache import PreviewCache
from PyPoE.wiki.sites import POE2, SITES, Site

API_URL = POE2.api
MAX_TITLES = 50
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
            raise ValueError(error)
        result[key] = item
    return result


def _dicts(value: object, error: str = "Invalid wiki response") -> list[dict[str, object]]:
    if not _is_list(value):
        raise ValueError(error)
    return [_dict(item, error) for item in value]


def _wait(delay: float) -> None:
    stop = read_stop.get()
    if stop is None:
        time.sleep(delay)
    elif stop.wait(delay):
        msg = "Wiki read stopped."
        raise ValueError(msg)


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


class WikiRefusal(ValueError):
    code: str
    info: str

    def __init__(self, code: str, info: str) -> None:
        super().__init__(f"Wiki refused the request ({code}): {info}")
        self.code = code
        self.info = info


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

    def same_revision(self, other: "Snapshot") -> bool:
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
    def from_page(cls, page: Mapping[str, object], timestamp: str) -> "Snapshot":
        title, ns = page.get("title"), page.get("ns")
        if not isinstance(title, str) or not title.strip() or type(ns) is not int:
            msg = "Invalid wiki page identity"
            raise ValueError(msg)
        contentmodel = page.get("contentmodel", "wikitext")
        if not isinstance(contentmodel, str):
            msg = f"Invalid wiki page model for {title!r}"
            raise ValueError(msg)
        if page.get("missing"):
            if page.get("revisions") or page.get("pageid"):
                msg = f"Contradictory wiki response for {title!r}"
                raise ValueError(msg)
            return cls(title, 0, 0, "", timestamp, ns, contentmodel)
        error = f"Could not read the current revision of {title!r}"
        try:
            revisions = page["revisions"]
            if not _is_list(revisions) or len(revisions) != 1:
                raise ValueError(error)
            revision = _dict(revisions[0], error)
            slots = _dict(revision.get("slots"), error)
            slot = _dict(slots.get("main"), error)
            pid, rev, model, text = (
                page.get("pageid"),
                revision.get("revid"),
                slot.get("contentmodel"),
                slot.get("content"),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(error) from exc
        if (
            type(pid) is not int
            or pid <= 0
            or type(rev) is not int
            or rev <= 0
            or type(page.get("lastrevid", rev)) is not int
            or page.get("lastrevid", rev) != rev
            or not isinstance(text, str)
            or not isinstance(model, str)
            or not model
            or page.get("contentmodel", model) != model
        ):
            msg = f"Invalid current revision of {title!r}"
            raise ValueError(msg)
        modified = revision.get("timestamp", "")
        return cls(
            title,
            pid,
            rev,
            text,
            timestamp,
            ns,
            model,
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


def page_queries(api: "WikiAPI", **values: str | int) -> Iterator[tuple[PageQuery, str]]:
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
        if (
            response.get("warnings")
            or (response.get("batchcomplete") is False and "continue" not in response)
            or not isinstance(timestamp, str)
            or not timestamp
            or not _is_dict(query)
        ):
            msg = "Incomplete wiki page response. Run again."
            raise ValueError(msg)
        msg = "Incomplete wiki page response. Run again."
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
        if (
            values.get("prop") == "info|imageinfo"
            and values.get("iilimit") == 1
            and continuation is not None
            and set(continuation) == {"continue", "iistart"}
            and isinstance(continuation.get("continue"), str)
            and isinstance(continuation.get("iistart"), str)
            and continuation.get("iistart")
        ):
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
        msg = "Unexpected wiki image namespace"
        raise ValueError(msg)
    for image in _dicts(page.get("images", []), "Unexpected wiki image namespace"):
        image_title = image.get("title")
        if not isinstance(image_title, str) or not image_title.startswith("File:"):
            msg = "Unexpected wiki image namespace"
            raise ValueError(msg)
        yield title, image_title[5:]


def require_article(title: str, page: Snapshot | None) -> Snapshot:
    if page is None or page.missing or page.namespace != 0:
        msg = f"{title!r} is not an existing main-namespace article"
        raise ValueError(msg)
    if page.model != "wikitext":
        msg = f"{title!r} is not a readable wikitext article"
        raise ValueError(msg)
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
    api: "WikiAPI", bases: list[Snapshot], *, script_errors: set[str] | None = None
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
        msg = "Duplicate page ID during verification"
        raise ValueError(msg)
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
                pageid = row.get("pageid")
                title = expected.get(pageid) if type(pageid) is int else None
                if not title or row.get("title") != title or row.get("missing"):
                    msg = "Page moved or disappeared during verification"
                    raise ValueError(msg)
                if script_errors is not None:
                    _check_categories(row, script_errors)
                if row.get("revisions"):
                    page = Snapshot.from_page(row, timestamp)
                    if (prior := found.get(title)) and not page.same_revision(prior):
                        msg = f"Conflicting saved revisions for {title}"
                        raise ValueError(msg)
                    found[title] = page
    if found.keys() != set(titles):
        msg = "Incomplete saved revision lookup"
        raise ValueError(msg)
    return found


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
        for attempt in range(MAX_ATTEMPTS):
            delay: float = float(5 << attempt)
            if reading and method == "GET":
                if (pause := self.next_query - time.monotonic()) > 0:
                    _wait(pause)
                self.next_query = time.monotonic() + 2.25
            if (stop := read_stop.get()) is not None and stop.is_set():
                msg = "Wiki read stopped."
                raise ValueError(msg)
            if writing and isinstance(action, str):
                self.next_write = time.monotonic() + self.write_intervals.get(action, 1.0)
            try:
                response = self.session.request(
                    method,
                    self.site.api,
                    params=data if method == "GET" else None,
                    data=data if method == "POST" else None,
                    timeout=(10, 60),
                    allow_redirects=False,
                    files={"file": (str(values["filename"]), upload, "image/png")}
                    if upload is not None
                    else None,
                )
            except requests.RequestException as exc:
                if (
                    reading
                    and attempt < MAX_ATTEMPTS - 1
                    and not isinstance(exc, requests.exceptions.ProxyError)
                ):
                    _wait(delay)
                    continue
                msg = f"Could not reach {self.site.label}. No edit will be retried automatically."
                raise ValueError(msg) from exc
            retry = response.headers.get("Retry-After", "")
            if retry.isdecimal():
                delay = max(delay, int(retry))
            if response.status_code != HTTP_OK:
                if (
                    reading
                    and attempt < MAX_ATTEMPTS - 1
                    and response.status_code in {HTTP_TOO_MANY_REQUESTS, 502, 503, 504}
                ):
                    if response.status_code == HTTP_TOO_MANY_REQUESTS:
                        delay = max(delay, 60 * (attempt + 1))
                    _wait(delay)
                    continue
                msg = f"{self.site.label} returned HTTP {response.status_code}"
                raise ValueError(msg)
            try:
                raw_result: object = cast("object", response.json())
            except ValueError as exc:
                msg = f"{self.site.label} returned an unreadable response"
                raise ValueError(msg) from exc
            result = _dict(raw_result, f"{self.site.label} returned an unexpected response")
            error_value = result.get("error")
            if not error_value:
                return result
            error = _dict(error_value, f"{self.site.label} returned an unexpected response")
            code = error.get("code")
            if not isinstance(code, str):
                msg = f"{self.site.label} returned an unexpected response"
                raise ValueError(msg)
            if writing and isinstance(action, str) and code == "ratelimited":
                self.write_intervals[action] = max(1.0, self.write_intervals.get(action, 1.0) * 2)
                delay = max(delay, self.write_intervals[action])
                self.next_write = time.monotonic() + delay
            # A replacement authorizes a particular existing version. Even a
            # definite refusal needs a fresh file check before trying again.
            replacing = action == "upload" and ("filekey" in values or "stash" in values)
            if (
                replacing
                or attempt == MAX_ATTEMPTS - 1
                or code not in {"maxlag", "ratelimited", "readonly"}
            ):
                info = error.get("info", "")
                raise WikiRefusal(code, info if isinstance(info, str) else "")
            _wait(delay)
        msg = "unreachable"
        raise AssertionError(msg)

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
            msg = "Enter one wiki page title per argument"
            raise ValueError(msg)
        found: dict[str, Snapshot | None] = {}
        # A single request has no intermediate progress. Keep the caller's
        # stage and global counter instead of resetting it to 0/N for each group.
        batches = list(_batches(names, self.title_limit))
        for titles_encoded in batches:
            if len(batches) > 1:
                report_progress("Reading revisions", len(found), len(names), "pages")
            pages: dict[str, Snapshot] = {}
            partial: list[dict[str, object]] = []
            invalid: set[str] = set()
            normal: dict[str, str] = {}
            redirects: dict[str, str] = {}
            for query, timestamp in page_queries(
                self,
                titles=titles_encoded,
                redirects=1,
                prop="revisions"
                + ("|images" if images is not None else "")
                + ("|categories" if script_errors is not None else ""),
                **({"imlimit": self.list_limit} if images is not None else {}),
                **(
                    {"clcategories": SCRIPT_ERRORS, "cllimit": 500}
                    if script_errors is not None
                    else {}
                ),
                rvprop="ids|content|contentmodel|timestamp",
                rvslots="main",
            ):
                for row in query.get("pages", []):
                    title = row.get("title")
                    if not isinstance(title, str) or not title:
                        msg = "Invalid wiki response title"
                        raise ValueError(msg)
                    if images is not None:
                        images.update(_image_links(row))
                    if script_errors is not None:
                        _check_categories(row, script_errors)
                    if row.get("invalid"):
                        if title in pages or row.get("revisions") or row.get("pageid"):
                            msg = f"Contradictory wiki response for {title!r}"
                            raise ValueError(msg)
                        invalid.add(title)
                    elif row.get("missing") or row.get("revisions"):
                        page = Snapshot.from_page(row, timestamp)
                        if title in invalid or not pages.setdefault(title, page).same_revision(
                            page
                        ):
                            msg = f"Contradictory wiki response for {title!r}"
                            raise ValueError(msg)
                    else:
                        partial.append(row)
                for key, mapping in (("normalized", normal), ("redirects", redirects)):
                    links = _dicts(query.get(key, []), f"Invalid wiki {key} list")
                    for link in links:
                        source, target = link.get("from"), link.get("to")
                        if (
                            not isinstance(source, str)
                            or not source
                            or not isinstance(target, str)
                            or not target
                        ):
                            msg = f"Invalid wiki {key} entry"
                            raise ValueError(msg)
                        if mapping.setdefault(source, target) != target:
                            msg = f"Conflicting wiki target for {source!r}"
                            raise ValueError(msg)
            # A continuation may repeat only the title or page metadata. It
            # cannot change the identity returned with the actual revision.
            for row in partial:
                row_title = row.get("title")
                page = pages.get(row_title) if isinstance(row_title, str) else None
                if (
                    not page
                    or row.get("pageid", page.page_id) != page.page_id
                    or row.get("ns", page.namespace) != page.namespace
                    or row.get("lastrevid", page.revision) != page.revision
                ):
                    msg = f"Conflicting wiki page information for {row_title!r}"
                    raise ValueError(msg)
            targets: set[str] = set()
            for name in titles_encoded.split("|"):
                title = normal.get(name, name)
                seen: set[str] = set()
                while title in redirects and title not in seen:
                    seen.add(title)
                    title = redirects[title]
                targets.add(title)
                page = pages.get(title)
                if page is None and title not in seen and title not in invalid:
                    msg = f"Incomplete wiki response for {name!r}"
                    raise ValueError(msg)
                found[name] = None if title in seen or (seen and page and page.missing) else page
            if pages.keys() - targets:
                msg = "Unexpected wiki page in the title lookup"
                raise ValueError(msg)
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
                        msg = "Article changed during file lookup"
                        raise ValueError(msg)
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
                        msg = f"Unexpected file title: {title!r}"
                        raise ValueError(msg)
                    requested.remove(title)
                    digest: str | None = ""
                    raw_info = row.get("imageinfo")
                    if raw_info and not row.get("redirect"):
                        info = _dicts(raw_info, f"Invalid image metadata for {title}")
                        first = info[0]
                        raw_digest = first.get("sha1", "")
                        if not isinstance(raw_digest, str):
                            msg = f"Invalid image metadata for {title}"
                            raise ValueError(msg)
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
                msg = "Incomplete wiki file lookup"
                raise ValueError(msg)
        return result

    def image_bytes(self, url: str, expected: str) -> bytes:
        """Fetch only the bounded, same-site original pinned by the file lookup.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input.
            WikiRefusal: Raised for invalid or unsupported input."""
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
                    msg = "ratelimited"
                    raise WikiRefusal(msg, "Image requests paused. Try again later.")
                if response.status_code != HTTP_OK:
                    msg = "Wiki image download failed"
                    raise ValueError(msg)
                for block in response.iter_content(64 * 1024):
                    if len(data) + len(block) > 16 * 1024 * 1024:
                        msg = "Wiki image too large for comparison"
                        raise ValueError(msg)
                    data.extend(block)
        except requests.RequestException as exc:
            msg = "Wiki image download failed"
            raise ValueError(msg) from exc
        if hashlib.sha1(data, usedforsecurity=False).hexdigest() != expected:
            msg = "Wiki image changed during comparison"
            raise ValueError(msg)
        return bytes(data)

    def image_index(self, *, preview: bool = False) -> dict[str, str]:
        """Current local files by display name, for one artwork check.

        Returns:
            The computed value.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        if preview and self.preview_cache and (cached := self.preview_cache.load(self, 6)):
            cached_data, _ = cached
            if isinstance(cached_data, Mapping):
                cached_images: dict[str, str] = {
                    key: value for key, value in cached_data.items() if isinstance(value, str)
                }
                return cached_images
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
            query = _dict(result.get("query", {}), "Incomplete wiki image index. Run again.")
            raw_rows = query.get("allimages")
            if (
                result.get("warnings")
                or result.get("batchcomplete") is not True
                or not _is_list(raw_rows)
            ):
                msg = "Incomplete wiki image index. Run again."
                raise ValueError(msg)
            for row in _dicts(raw_rows, "Unexpected wiki image index entry. Run again."):
                title, digest = row.get("title"), row.get("sha1")
                if (
                    row.get("ns") != FILE_NAMESPACE
                    or not isinstance(title, str)
                    or not title.startswith("File:")
                    or not title[5:]
                    or title[5:] in images
                    or not isinstance(digest, str)
                    or not re.fullmatch(r"[0-9a-f]{40}", digest)
                ):
                    msg = "Unexpected wiki image index entry. Run again."
                    raise ValueError(msg)
                images[title[5:]] = digest
            if "continue" not in result:
                if preview and self.preview_cache and timestamp and len(images) > self.list_limit:
                    self.preview_cache.store(6, timestamp, images)
                return images
            try:
                more = _continuation(result["continue"], continuation_seen)
            except ValueError as exc:
                msg = "Invalid wiki image continuation. Run again."
                raise ValueError(msg) from exc
            if set(more) != {"continue", "aicontinue"}:
                msg = "Invalid wiki image continuation. Run again."
                raise ValueError(msg)
            aicontinue = more.get("aicontinue")
            if not isinstance(aicontinue, str) or aicontinue in seen:
                msg = "Invalid wiki image continuation. Run again."
                raise ValueError(msg)
            seen.add(aicontinue)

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
            msg = "Cannot confirm wiki image checksum lookup"
            raise ValueError(msg)
        rows = _dicts(raw_rows, "Unexpected wiki image checksum result")
        if not rows:
            if "continue" in result:
                msg = "Incomplete wiki image checksum lookup"
                raise ValueError(msg)
            return None
        row = rows[0]
        title = row.get("title")
        if (
            row.get("ns") != FILE_NAMESPACE
            or not isinstance(title, str)
            or not title.startswith("File:")
            or row.get("sha1") != digest
        ):
            msg = "Unexpected wiki image checksum result"
            raise ValueError(msg)
        return title[5:]

    def upload_png(self, name: str, data: bytes, build: str) -> None:
        if not self.account or not self.csrf:
            msg = "Log in before uploading"
            raise ValueError(msg)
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
        filename = upload.get("filename", "")
        if (
            upload.get("result") != "Success"
            or response.get("warnings")
            or upload.get("warnings")
            or not isinstance(filename, str)
            or filename.replace("_", " ") != name
        ):
            msg = f"Upload not confirmed for {name}: {upload.get('warnings', upload.get('result'))}. Inspect the wiki before retrying."
            raise ValueError(msg)

    def replace_png(self, name: str, data: bytes, build: str, expected: str) -> None:
        """Publish only the stashed file for an explicitly reviewed replacement.

        Raises:
            ValueError: Raised for invalid or unsupported input."""
        from PyPoE.wiki.images import file_name

        if not self.account or not self.csrf:
            msg = "Log in before replacing an image."
            raise ValueError(msg)
        digest = hashlib.sha1(data, usedforsecurity=False).hexdigest()
        if (
            file_name(name) != name
            or not name.endswith(".png")
            or not re.fullmatch(r"[a-f0-9]{40}", expected)
            or digest == expected
        ):
            msg = "Expected a different version of an existing PNG."
            raise ValueError(msg)

        def only_exists(warnings: object) -> bool:
            if not _is_dict(warnings):
                return False
            values = _dict(warnings)
            exists = values.get("exists")
            return (
                set(values) == {"exists"}
                and isinstance(exists, str)
                and exists.replace("_", " ") == name
            )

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
        key = staged.get("filekey")
        if (
            response.get("warnings")
            or raw_staged is None
            or staged.get("result") != "Warning"
            or not only_exists(staged.get("warnings"))
            or not isinstance(key, str)
            or not key.strip()
        ):
            warnings = staged.get("warnings")
            raise ValueError(
                f"Replacement stopped before publishing {name}. Unexpected upload warnings or missing stash key. {warnings or ''}".rstrip()
            )
        if self.file_states([name]).get(name) != expected:
            msg = f"File:{name} changed. Compare again before replacing it."
            raise ValueError(msg)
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
        filename = result.get("filename")
        if (
            response.get("warnings")
            or raw_result is None
            or result.get("result") != "Success"
            or (result.get("warnings") and not only_exists(result["warnings"]))
            or not isinstance(filename, str)
            or filename.replace("_", " ") != name
        ):
            msg = f"Replacement not confirmed for {name}. Inspect the wiki before retrying."
            raise ValueError(msg)
        # MediaWiki has no conditional overwrite for files. Verify the final
        # hash so a changed or missing upload is never reported as confirmed.
        if self.file_states([name]).get(name) != digest:
            msg = (
                f"Replacement not confirmed for {name}: final file hash differs. Inspect the wiki."
            )
            raise ValueError(msg)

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
                msg = "Incomplete wiki listing response. Run again."
                raise ValueError(msg)
            query = _dict(raw_query)
            if kind not in query:
                msg = "Incomplete wiki listing response. Run again."
                raise ValueError(msg)
            raw_listing = query[kind]
            if kind == "querypage":
                if not _is_dict(raw_listing):
                    msg = "Incomplete wiki listing response. Run again."
                    raise ValueError(msg)
                raw_listing = _dict(raw_listing).get("results")
            if not _is_list(raw_listing):
                msg = "Incomplete wiki listing response. Run again."
                raise ValueError(msg)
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
            msg = "Bot login failed. Check the Bot Password login name and credential."
            raise ValueError(msg)
        raw_login = self._request(
            "POST",
            action="login",
            lgname=username,
            lgpassword=password,
            lgtoken=logintoken,
        ).get("login")
        login = _dict(raw_login) if _is_dict(raw_login) else {}
        if login.get("result") != "Success":
            msg = "Bot login failed. Check the Bot Password login name and credential."
            raise ValueError(msg)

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
            msg = "Could not verify the signed-in wiki account."
            raise ValueError(msg)
        raw_rights = user.get("rights")
        if not _is_list(raw_rights):
            msg = "Could not verify the signed-in wiki account."
            raise ValueError(msg)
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
        if (
            not isinstance(account, str)
            or not account
            or not isinstance(csrf, str)
            or not csrf
            or csrf == "+\\"
            or (self._reader and account != self._reader)
        ):
            msg = "Could not establish an authenticated wiki session"
            raise ValueError(msg)
        self.account, self.csrf = account, csrf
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
            msg = "Log in before publishing"
            raise ValueError(msg)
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
            msg = f"Could not confirm the edit to {base.title}. Check the wiki before retrying."
            raise ValueError(msg)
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
        msg = f"Set {prefix}_READ_USER and {prefix}_READ_PASSWORD for an authenticated read."
        raise ValueError(msg)
    report_progress("Signing in to read wiki pages")
    try:
        rights = api.login_reader(user, password)
        del rights
    except (ValueError, KeyError) as exc:
        msg = "Reader login failed. Check the Bot Password and connection."
        raise ValueError(msg) from exc
