"""Read and conditionally edit existing PoE2Wiki articles through the Action API."""

from dataclasses import dataclass

import requests

API_URL = "https://www.poe2wiki.net/api.php"


@dataclass(frozen=True, slots=True)
class Snapshot:
    title: str
    page_id: int
    revision: int
    text: str
    server_time: str


class WikiAPI:
    def __init__(self) -> None:
        self.session = requests.Session()
        self.session.headers["User-Agent"] = (
            "PyPoE guided wiki updater (https://github.com/Project-Path-of-Exile-Wiki/PyPoE)"
        )
        self.account = ""
        self.csrf = ""

    def _request(self, method: str, **values: str | int) -> dict:
        data = {"format": "json", "formatversion": "2", **values}
        try:
            response = self.session.request(
                method,
                API_URL,
                params=data if method == "GET" else None,
                data=data if method == "POST" else None,
                timeout=(10, 30),
                allow_redirects=False,
            )
            if response.status_code != 200:
                raise ValueError(f"PoE2Wiki returned HTTP {response.status_code}")
            result = response.json()
        except requests.RequestException as exc:
            raise ValueError(
                "Could not reach PoE2Wiki. No edit will be retried automatically."
            ) from exc
        if not isinstance(result, dict):
            raise ValueError("PoE2Wiki returned an unexpected response")
        if error := result.get("error"):
            raise ValueError(f"PoE2Wiki refused the request ({error['code']}): {error['info']}")
        return result

    def snapshot(self, title: str) -> Snapshot:
        if not title.strip() or any(ch in title for ch in "|\r\n"):
            raise ValueError("Enter one wiki article title per argument")
        result = self._request(
            "GET",
            action="query",
            titles=title,
            redirects=1,
            prop="revisions",
            rvprop="ids|content|contentmodel",
            rvslots="main",
            curtimestamp=1,
        )
        pages = result["query"]["pages"]
        if len(pages) != 1:
            raise ValueError(f"Could not resolve a single page for {title!r}")
        page = pages[0]
        if page.get("missing") or page.get("invalid") or page.get("ns") != 0:
            raise ValueError(f"{title!r} is not an existing main-namespace article")
        revisions = page.get("revisions", [])
        if len(revisions) != 1:
            raise ValueError(f"Could not read the current revision of {title!r}")
        revision = revisions[0]
        slot = revision["slots"]["main"]
        if slot.get("contentmodel") != "wikitext" or not isinstance(slot.get("content"), str):
            raise ValueError(f"{title!r} is not a readable wikitext article")
        return Snapshot(
            page["title"],
            page["pageid"],
            revision["revid"],
            slot["content"],
            result["curtimestamp"],
        )

    def login(self, username: str, password: str) -> None:
        tokens = self._request("GET", action="query", meta="tokens", type="login")["query"][
            "tokens"
        ]
        login = self._request(
            "POST",
            action="login",
            lgname=username,
            lgpassword=password,
            lgtoken=tokens["logintoken"],
        )["login"]
        if login.get("result") != "Success":
            raise ValueError("Bot login failed. Check the Bot Password login name and credential.")
        query = self._request("GET", action="query", meta="tokens|userinfo", **{"assert": "user"})[
            "query"
        ]
        self.account = query["userinfo"]["name"]
        self.csrf = query["tokens"]["csrftoken"]
        if not self.account or self.csrf == "+\\":
            raise ValueError("Could not establish an authenticated wiki session")

    def save(self, base: Snapshot, text: str, build: str) -> None:
        if not self.account or not self.csrf:
            raise ValueError("Log in before publishing")
        result = self._request(
            "POST",
            action="edit",
            pageid=base.page_id,
            text=text,
            summary=f"PyPoE/ExporterBot/{build}: update reviewed item data",
            baserevid=base.revision,
            starttimestamp=base.server_time,
            nocreate=1,
            maxlag=5,
            token=self.csrf,
            assertuser=self.account,
            **{"assert": "user"},
        )
        if result.get("edit", {}).get("result") != "Success":
            raise ValueError(
                f"Could not confirm the edit to {base.title}. Check the wiki before retrying."
            )
