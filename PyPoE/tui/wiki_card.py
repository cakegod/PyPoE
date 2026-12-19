"""Render the published item box with MediaWiki markup and its own stylesheets."""

from __future__ import annotations

import asyncio
import shutil
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, TypeGuard, cast, final
from urllib.parse import quote, urlsplit

import msgspec
import requests

from PyPoE.tui.calls import require_scheduled
from PyPoE.wiki.api import API_URL

if TYPE_CHECKING:
    from playwright.async_api import Browser, Page, Playwright, Route

_ORIGIN = API_URL.removesuffix("/api.php")
_STYLE = "/load.php?lang=en&modules=site.styles&only=styles&skin=timeless"
_USER_AGENT = "PyPoE infobox preview (https://github.com/cakegod/PyPoE)"


_HTTP_OK = 200
_MAX_CARD_HEIGHT = 4096
_MAX_CARD_WIDTH = 700


def wiki_url(title: str) -> str:
    return f"{_ORIGIN}/wiki/{quote(title.replace(' ', '_'), safe='')}"


def get_bytes(url: str, **params: str) -> bytes:
    with requests.Session() as session:
        session.trust_env = False  # Never send credentials from .netrc.
        with session.get(
            url,
            params=params,
            headers={"User-Agent": _USER_AGENT},
            stream=True,
            timeout=(4, 10),
            allow_redirects=False,
        ) as response:
            if response.status_code != _HTTP_OK:
                msg = f"Wiki returned HTTP {response.status_code}"
                raise ValueError(msg)
            data = bytearray()
            for block in response.iter_content(65536):
                data.extend(block)
                if len(data) > 4 * 1024 * 1024:
                    msg = "Wiki resource exceeds 4 MiB"
                    raise ValueError(msg)
            return bytes(data)


@lru_cache(maxsize=32)
def _asset(url: str) -> bytes:
    path = urlsplit(url)
    if not url.startswith(_ORIGIN + "/") or not (
        path.path.startswith(("/images/", "/w/images/", "/w/media/", "/media/", "/resources/"))
        or url == _ORIGIN + _STYLE
    ):
        msg = "Not a wiki asset"
        raise ValueError(msg)
    return get_bytes(url)


def _is_dict(value: object) -> TypeGuard[dict[str, object]]:
    return isinstance(value, dict)


def _markup(title: str) -> str:
    data = msgspec.json.decode(
        get_bytes(
            API_URL,
            action="parse",
            page=title,
            redirects="1",
            prop="text",
            format="json",
            formatversion="2",
        ),
        type=object,
    )
    if not _is_dict(data):
        msg = "No published wiki page for this name"
        raise ValueError(msg)
    parse = data.get("parse")
    if not _is_dict(parse):
        msg = "No published wiki page for this name"
        raise ValueError(msg)
    text = parse.get("text")
    if not isinstance(text, str):
        msg = "No published wiki page for this name"
        raise ValueError(msg)
    return text


async def _launch(pw: Playwright) -> Browser:
    executable = None
    if not await asyncio.to_thread(Path(pw.chromium.executable_path).exists):
        executable = next(
            (
                path
                for binary in (
                    "google-chrome-stable",
                    "google-chrome",
                    "chromium",
                    "chromium-browser",
                )
                if (path := shutil.which(binary))
            ),
            None,
        )
    return await pw.chromium.launch(executable_path=executable, chromium_sandbox=True, timeout=6000)


@final
class GemRenderer:
    """One sandboxed, network-disabled Chromium page for local gem cards."""

    def __init__(self) -> None:
        self.lock = asyncio.Lock()
        self.pw: Playwright | None = None
        self.page: Page | None = None

    async def close(self) -> None:
        if self.pw:
            pw, self.pw = self.pw, None
            self.page = None
            await pw.stop()

    async def prepare(self) -> None:
        from playwright.async_api import Error, async_playwright

        async with self.lock:
            if self.page is None:
                try:
                    self.pw = await async_playwright().start()
                    browser = await _launch(self.pw)
                    page = await browser.new_page(
                        java_script_enabled=False,
                        service_workers="block",
                        device_scale_factor=2,
                        viewport={"width": 660, "height": 1000},
                    )

                    async def abort(route: Route) -> None:
                        await route.abort()

                    require_scheduled(await page.route("**/*", abort), "request routing")
                    self.page = page
                except Error as exc:
                    await self.close()
                    msg = "Chromium failed to start. Install Chrome or run playwright install chromium."
                    raise ValueError(msg) from exc

    async def render(self, html: str) -> bytes:
        from playwright.async_api import Error

        await self.prepare()
        async with self.lock:
            try:
                page = self.page
                if page is None:
                    msg = "Gem renderer unavailable"
                    raise ValueError(msg)
                await page.set_content(html)
                raw_height: object = cast(
                    "object",
                    await page.evaluate("""async () => {
                    const card=document.getElementById('gem-card');
                    card.getBoundingClientRect();
                    await document.fonts.ready;
                    return card.offsetHeight;
                }"""),
                )
                if (
                    not isinstance(raw_height, (int, float))
                    or isinstance(raw_height, bool)
                    or not 0 < raw_height <= _MAX_CARD_HEIGHT
                ):
                    msg = "Gem card exceeds preview size"
                    raise ValueError(msg)
                return await page.screenshot(
                    clip={"x": 0, "y": 0, "width": 660, "height": raw_height}, full_page=True
                )
            except Error as exc:
                await self.close()
                msg = "Could not render gem card"
                raise ValueError(msg) from exc


async def capture(title: str) -> bytes:
    markup = await asyncio.to_thread(_markup, title)
    if "item-box" not in markup:
        msg = "No published item box"
        raise ValueError(msg)
    return await render_card(markup)


async def render_card(markup: str) -> bytes:
    """Use a fresh sandboxed browser, with no executable page scripts or direct network access.

    Returns:
        The computed value.

    Raises:
        RuntimeError: Raised for invalid or unsupported input.
        ValueError: Raised for invalid or unsupported input.
    """
    from playwright.async_api import Error, async_playwright

    try:
        async with async_playwright() as pw:
            browser = await _launch(pw)
            try:
                page = await browser.new_page(
                    java_script_enabled=False,
                    service_workers="block",
                    viewport={"width": 1280, "height": 1000},
                )
                page.set_default_timeout(10000)

                async def intercept(route: Route) -> None:
                    req = route.request
                    if req.url == _ORIGIN + "/" and req.resource_type == "document":
                        await route.fulfill(
                            content_type="text/html",
                            body=f'<!DOCTYPE html><html lang="en" class="client-nojs"><head><link rel="stylesheet" href="{_STYLE}"></head><body class="skin-timeless"><div class="mw-body-content"><div class="mw-parser-output"><div class="infobox-page-container"></div></div></div></body></html>',
                        )
                        return
                    if req.resource_type in {"stylesheet", "image", "font"}:
                        try:
                            data = await asyncio.to_thread(_asset, req.url)
                        except (ValueError, OSError):
                            pass
                        else:
                            await route.fulfill(
                                body=data,
                                content_type={
                                    "stylesheet": "text/css",
                                    "font": "font/woff2",
                                    "image": "image/png",
                                }[req.resource_type],
                            )
                            return
                    await route.abort()

                require_scheduled(await page.route("**/*", intercept), "request routing")
                if await page.goto(_ORIGIN + "/") is None:
                    msg = "The browser did not load the card origin page."
                    raise RuntimeError(msg)
                # Inert template: only mount the main card, not the article's other
                # images, recommendation hover boxes, scripts or navigation.
                found: object = cast(
                    "object",
                    await page.evaluate(
                        """html => {
                    const template = document.createElement('template');
                    template.innerHTML = html;
                    const card = template.content.querySelector('.infobox-page-container > .item-box');
                    if (!card) return false;
                    card.querySelectorAll('script,iframe,object,embed,link,base').forEach(n => n.remove());
                    card.querySelectorAll('img').forEach(i => i.loading='eager');
                    document.head.append(...template.content.querySelectorAll('style[data-mw-deduplicate]'));
                    document.querySelector('.infobox-page-container').append(card);
                    return true;
                }""",
                        markup,
                    ),
                )
                if found is not True:
                    msg = "No main wiki infobox"
                    raise ValueError(msg)
                card = page.locator(".infobox-page-container > .item-box").first
                await card.evaluate("""async el => {
                    el.getBoundingClientRect();
                    await document.fonts.ready;
                    await Promise.allSettled([...el.querySelectorAll('img')].map(img => img.decode()));
                }""")
                await page.wait_for_load_state("networkidle")
                size = await card.bounding_box()
                if not size or size["width"] > _MAX_CARD_WIDTH or size["height"] > _MAX_CARD_HEIGHT:
                    msg = "Wiki styles unavailable or card too large"
                    raise ValueError(msg)
                return await card.screenshot(animations="disabled")
            finally:
                await browser.close()
    except Error as exc:
        msg = (
            "Chromium could not render the wiki. Install Chrome or run playwright install chromium."
        )
        raise ValueError(msg) from exc
