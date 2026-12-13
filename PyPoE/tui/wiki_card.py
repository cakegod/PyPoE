"""Render the published item box with MediaWiki markup and its own stylesheets."""

from __future__ import annotations

import asyncio
import shutil
from functools import lru_cache
from pathlib import Path
from urllib.parse import quote, urlsplit

import requests

from PyPoE.wiki.poe2.publishing.update_api import API_URL

_ORIGIN = API_URL.removesuffix("/api.php")
_STYLE = "/load.php?lang=en&modules=site.styles&only=styles&skin=timeless"
_USER_AGENT = "PyPoE infobox preview (https://github.com/cakegod/PyPoE)"


def wiki_url(title: str) -> str:
    return f"{_ORIGIN}/wiki/{quote(title.replace(' ', '_'), safe='')}"


def _get(url: str, **params: str) -> bytes:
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
            if response.status_code != 200:
                raise ValueError(f"Wiki returned HTTP {response.status_code}")
            data = bytearray()
            for block in response.iter_content(65536):
                data.extend(block)
                if len(data) > 4 * 1024 * 1024:
                    raise ValueError("Wiki resource exceeds 4 MiB")
            return bytes(data)


@lru_cache(maxsize=32)
def _asset(url: str) -> bytes:
    path = urlsplit(url)
    if not url.startswith(_ORIGIN + "/") or not (
        path.path.startswith(("/images/", "/w/images/", "/w/media/", "/media/", "/resources/"))
        or url == _ORIGIN + _STYLE
    ):
        raise ValueError("Not a wiki asset")
    return _get(url)


def _markup(title: str) -> str:
    import json

    data = json.loads(
        _get(
            API_URL,
            action="parse",
            page=title,
            redirects="1",
            prop="text",
            format="json",
            formatversion="2",
        )
    )
    if (
        not isinstance(data, dict)
        or not isinstance(data.get("parse"), dict)
        or not isinstance(data["parse"].get("text"), str)
    ):
        raise ValueError("No published wiki page for this name")
    return data["parse"]["text"]


async def capture(title: str) -> bytes:
    """Use a fresh sandboxed browser, with no executable page scripts or direct network access."""
    from playwright.async_api import Error, Route, async_playwright

    markup = await asyncio.to_thread(_markup, title)
    if "item-box" not in markup:
        raise ValueError("No published item box")
    try:
        async with async_playwright() as pw:
            executable = None
            if not Path(pw.chromium.executable_path).exists():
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
            browser = await pw.chromium.launch(
                executable_path=executable, chromium_sandbox=True, timeout=6000
            )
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
                    if req.resource_type in ("stylesheet", "image", "font"):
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

                await page.route("**/*", intercept)
                await page.goto(_ORIGIN + "/")
                # Inert template: only mount the main card, not the article's other
                # images, recommendation hover boxes, scripts or navigation.
                found = await page.evaluate(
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
                )
                if not found:
                    raise ValueError("No main wiki infobox")
                card = page.locator(".infobox-page-container > .item-box").first
                await card.evaluate("""async el => {
                    await document.fonts.ready;
                    await Promise.allSettled([...el.querySelectorAll('img')].map(img => img.decode()));
                }""")
                await page.wait_for_load_state("networkidle")
                size = await card.bounding_box()
                if not size or size["width"] > 600 or size["height"] > 4096:
                    raise ValueError("Wiki styles unavailable or card too large")
                return await card.screenshot(animations="disabled")
            finally:
                await browser.close()
    except Error as exc:
        raise ValueError(
            "Chromium could not render the wiki. Install Chrome or run playwright install chromium."
        ) from exc
